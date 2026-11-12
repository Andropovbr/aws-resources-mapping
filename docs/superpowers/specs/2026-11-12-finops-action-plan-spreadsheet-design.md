# Especificação de Design: Plano de Ação FinOps Unificado e Planilha de Recursos Acionáveis

**Data:** 2026-11-12  
**Autor:** Antigravity & Time Técnico Multicanais  
**Ambiente Inicial:** Contas AWS Multicanais  
**Status:** Validado e Aprovado pelo Usuário  

---

## 1. Visão Geral e Contexto

O pipeline de auditoria e FinOps consolidou com sucesso relatórios executivos analíticos em Markdown e DOCX, o detector de oportunidades estratégicas (`src/finops_analyzer.py`), o identificador de recursos órfãos com playbooks de remediação (`src/orphan_analyzer.py`) e a topologia de arquitetura de aplicações (`src/topology_analyzer.py`).

Entretanto, as equipes operacionais e squads parceiras necessitam de uma ferramenta de trabalho de campo operacional: uma **lista amigável e acionável recurso a recurso**, permitindo bater o olho no ID, no nome amigável, no serviço, na ação recomendada (*Excluir*, *Redimensionar*, *Modernizar*, *Analisar*), na estimativa monetária individual e em campos prontos para preenchimento da governança pelo time.

Esta especificação define o design para:
1. Criar o modelo tipado `FinOpsActionItem` e o motor de compilação em `src/finops_action_plan.py`.
2. Adicionar a aba proeminente `"Plano de Ação FinOps"` na planilha consolidada `output/spreadsheets/inventario_<conta>.xlsx`.
3. Gerar a planilha autônoma dedicada `output/spreadsheets/plano_acao_finops_<conta>.xlsx`.
4. Integrar o processo no pipeline principal (`src/main.py`) com tratamento resiliente de arquivos abertos no Microsoft Excel.

---

## 2. Objetivos e Requisitos

### 2.1 Requisitos Funcionais

1. **Compilação Unificada de Ações Operacionais:**
   - Unificar os recursos órfãos detectados por `orphan_analyzer.py` (volumes desanexados, Elastic IPs não associados, Load Balancers vazios, snapshots obsoletos) e as oportunidades de otimização de `finops_analyzer.py` (migração gp2 ➔ gp3, modernização de famílias de instâncias EC2, revisão de RDS Multi-AZ em não-prod).
   - Mapear cada elemento para uma ação recomendada explícita:
     - `Excluir / Decomissionar` (para recursos órfãos / desperdício direto)
     - `Modernizar (gp2 ➔ gp3)` (para volumes de geração anterior)
     - `Redimensionar / Rightsizing` (para instâncias superdimensionadas ou famílias legadas)
     - `Revisar Multi-AZ` (para bases não produtivas com redundância desnecessária)
     - `Investigar Ociosidade` (para recursos identificados com uso ocioso)

2. **Ordenação por Impacto Financeiro (ROI):**
   - Ordenar os recursos decrescentemente pelo valor de economia mensal estimada (`monthly_savings_usd`), mantendo *Quick Wins* no topo, permitindo ação imediata nos itens de maior retorno com menor esforço.

3. **Entregável em Dois Formatos:**
   - **Aba Integrada:** Aba `"Plano de Ação FinOps"` na pasta de trabalho consolidada `inventario_<conta>.xlsx`, posicionada imediatamente após a aba "Resumo Executivo".
   - **Planilha Autônoma:** Arquivo independente `output/spreadsheets/plano_acao_finops_<conta>.xlsx`, facilitando o compartilhamento direto com squads e lideranças operacionais.

4. **Estrutura de Colunas e Usabilidade Operacional:**
   - **Colunas Técnicas (A a L - Fundo Azul Corporativo `#1B365D`, texto branco bold):**
     1. Identificador do Recurso
     2. Nome do Recurso (Tag Name)
     3. Serviço AWS
     4. Região
     5. Aplicação / Squad
     6. Categoria da Oportunidade
     7. Ação Recomendada
     8. Complexidade / Prioridade (*Quick Win*, *Médio*, *Estratégico*)
     9. Economia Estimada (USD/mês) — Formato numérico `$#,##0.00`
     10. Economia Estimada (USD/ano) — Formato numérico `$#,##0.00`
     11. Justificativa / Racional Técnico
     12. Comando CLI / Playbook Sugerido
   - **Colunas de Governança (M a P - Fundo Ardósia `#2C5E8A`, texto branco bold, em branco para preenchimento manual):**
     13. Decisão do Time
     14. Responsável Técnico / Squad
     15. Status da Ação (*Pendente*, *Em Andamento*, *Concluído*)
     16. Observações & Justificativas

5. **Cards de KPIs no Topo da Planilha:**
   - Bloco executivo nas linhas 1 a 5 contendo: Total de Recursos Elegíveis, Economia Mensal Consolidada (USD/mês), Economia Anual Consolidada (USD/ano), Total de Quick Wins e Total de Recursos para Exclusão Direta.
   - Congelamento de painel (*freeze panes*) na linha 8 e filtros automáticos habilitados.

6. **Resiliência e Tratamento de Erros:**
   - Captura amigável de `PermissionError` caso a planilha esteja aberta no Microsoft Excel no momento da execução, instruindo o usuário a fechar o arquivo sem quebrar a execução com stacktrace.

---

## 3. Arquitetura e Estrutura dos Módulos

```
src/
├── models.py                     # [ATUALIZADO] Modelo FinOpsActionItem
├── finops_action_plan.py         # [NOVO] Compilador e priorizador do backlog FinOps
├── exporters/
│   ├── excel.py                  # [ATUALIZADO] Aba "Plano de Ação FinOps" e gerador autônomo
│   └── ...
└── main.py                       # [ATUALIZADO] Integração no pipeline e log executivo
```

### 3.1 Modelo de Dados (`src/models.py`)

```python
@dataclass
class FinOpsActionItem:
    resource_id: str
    resource_name: str
    service: str
    region: str
    inferred_app: str
    category: str              # "Recurso Órfão / Desperdício" ou "Oportunidade FinOps"
    recommended_action: str     # "Excluir / Decomissionar", "Modernizar (gp2 ➔ gp3)", etc.
    priority: str              # "Quick Win (Baixo Esforço)", "Médio", "Estratégico"
    monthly_savings_usd: float
    annual_savings_usd: float
    rationale: str
    playbook_command: str
```

### 3.2 Módulo `src/finops_action_plan.py`

#### Interface Pública
```python
def build_finops_action_plan(
    finops_analysis: FinOpsAnalysisResult,
    orphan_analysis: OrphanAnalysisResult,
    inventory: InventoryReportData
) -> List[FinOpsActionItem]:
```

#### Regras de Compilação:
1. **Recursos Órfãos:**
   - Itera sobre todas as categorias em `orphan_analysis.categories_breakdown`.
   - Para cada `OrphanCandidate`, gera um `FinOpsActionItem` com:
     - `category = "Recurso Órfão / Desperdício"`
     - `recommended_action = "Excluir / Decomissionar"`
     - `priority = "Quick Win (Baixo Esforço)"`
     - `monthly_savings_usd = candidate.estimated_monthly_waste_usd`
     - `annual_savings_usd = candidate.estimated_monthly_waste_usd * 12.0`
     - `rationale = candidate.confidence_rationale`
     - `playbook_command` extraído do playbook correspondente (`playbook_id`).
2. **Oportunidades FinOps:**
   - Itera sobre os pilares em `finops_analysis` (`pillar_consumption_opportunities`, `pillar_rightsizing_opportunities`, `pillar_cost_reduction_opportunities`).
   - Para cada oportunidade, expande os `resource_identifiers`:
     - Calcula economia proporcional individual (`monthly_savings_usd = opp.estimated_monthly_savings_usd / len(opp.resource_identifiers)` se aplicável).
     - Determina ação recomendada com base no título/pilar (ex: `"Modernizar (gp2 ➔ gp3)"`, `"Redimensionar / Rightsizing"`, `"Revisar Multi-AZ"`).
     - Consulta `inventory.all_resources` para enriquecer Nome, Região, Serviço e Aplicação.
3. **Deduplicação & Ordenação:**
   - Evita entradas duplicadas para o mesmo recurso e ação.
   - Ordena por `monthly_savings_usd` (decrescente) e por `priority` (*Quick Win* primeiro).

---

### 3.3 Exportador Excel (`src/exporters/excel.py`)

1. **Aba `"Plano de Ação FinOps"` em `inventario_<conta>.xlsx`:**
   - Inserida na posição 2 (logo após "Resumo Executivo").
   - Renderiza cabeçalho com KPI cards, títulos corporativos, congelamento de painel, formatação monetária e auto-filtro.
2. **Função `generate_action_plan_workbook`:**
   ```python
   def generate_action_plan_workbook(
       action_plan: List[FinOpsActionItem],
       output_file: str,
       account_display: str = ""
   ) -> str:
   ```
   - Gera o arquivo `output/spreadsheets/plano_acao_finops_<conta>.xlsx` de forma autocontida.
   - Aplica proteção para `PermissionError` com mensagem orientativa.

---

### 3.4 Pipeline Principal (`src/main.py`)

1. Executa `build_finops_action_plan`.
2. Repassa `action_plan` para `generate_excel_workbook`.
3. Executa `generate_action_plan_workbook` salvando na pasta `spreadsheets_dir`.
4. Emite mensagem informativa com contagem de itens gerados.

---

## 4. Estratégia de Testes

1. **Testes Unitários (`tests/test_finops_action_plan.py`):**
   - Compilação correta a partir de candidatos órfãos e de oportunidades FinOps.
   - Enriquecimento de metadados a partir do inventário.
   - Ordenação correta por economia mensal decrescente.
   - Comportamento em caso de dados vazios.

2. **Testes de Integração (`tests/test_excel_exporter.py`):**
   - Verificação da aba `"Plano de Ação FinOps"` na planilha consolidada.
   - Verificação do arquivo autônomo `plano_acao_finops_<conta>.xlsx` (colunas, KPIs, formatação).
   - Teste de `PermissionError` em arquivo bloqueado.

3. **Testes End-to-End (`tests/test_e2e.py`):**
   - Execução do pipeline completo validando a geração dos dois arquivos no sistema de arquivos.
   - Preservação de 100% de sucesso da suíte de testes.
