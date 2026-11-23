# Especificação de Design: Relatório Consolidado de Discovery, Uso vs. Remoção e Planilha de Controle por Recurso

**Data:** 2026-11-23  
**Autor:** Antigravity & Time Técnico Multicanais  
**Ambiente:** Contas AWS Multicanais (`accounts.json` / `contas/`)  
**Status:** Aguardando Revisão do Usuário  

---

## 1. Visão Geral e Contexto

O pipeline **AWS Resource Mapping & FinOps** já conta com seis módulos analíticos independentes:
1. **Inventário & Classificação FinOps** (`src/ingestion.py`, `src/correlator.py`, `src/finops.py`)
2. **Topologia de Aplicações & Ownership** (`src/topology_analyzer.py`)
3. **Oportunidades Estratégicas FinOps** (`src/finops_analyzer.py`)
4. **Detecção de Recursos Órfãos** (`src/orphan_analyzer.py` + `src/finops_action_plan.py`)
5. **Auditoria e Correlação de Vulnerabilidades PLA** (`src/vulnerability_analyzer.py`, opcional via `--vulnerabilities-file`)
6. **Defasagem Tecnológica (EOL) & Modernização** (`src/modernization_analyzer.py`)

Embora cada módulo gere relatórios técnicos especializados, falta um **entregável executivo único por conta AWS** que:
- Documente os achados gerais do *discovery*.
- Separe de forma clara o que **está em uso** do que **pode ser removido/desativado**.
- Consolide recomendações sem contradições por **Prioridade, Risco e Impacto**.
- Forneça uma **planilha de controle recurso a recurso** com listas suspensas (`Sim`/`Não` e `Decisão Final`) para registro da validação junto às equipes técnicas.

---

## 2. Objetivos e Requisitos

### 2.1 Requisitos Funcionais

1. **Consolidação Multi-Fonte em Memória por Conta AWS:**
   - Cruzar `InventoryReportData`, `TopologyAnalysisResult`, `FinOpsAnalysisResult`, `OrphanAnalysisResult`, `List[FinOpsActionItem]`, `ModernizationAnalysisResult` e (quando informado) `VulnerabilityAccountReport`.
   - Indexar recursos por `arn` (chave primária quando válida e não `"-"`) com fallback para `identifier`, garantindo correlação O(1) e tolerância a registros sem ARN.

2. **Separação Determinística de Uso vs. Remoção:**
   - Classificar todo `ResourceRecord` canônico em exatamente um dos 5 estados de `usage_status`:
     - `Governança Corporativa (Baseline)`
     - `Pode Ser Removido (Confirmado Órfão)`
     - `Candidato a Remoção / Desativação`
     - `Em Uso - Requer Ação`
     - `Em Uso (Saudável)`
   - Segregar os recursos de `Governança Corporativa (Baseline)` em seção resumida no relatório e em aba própria na planilha (`Governança Corporativa`), mantendo a aba principal (`Controle de Recursos`) focada nos recursos gerenciáveis pelas equipes.

3. **Matriz Determinística de Risco, Impacto e Prioridade:**
   - Calcular `risk_level` (`Crítico`, `Alto`, `Médio`, `Baixo`), `impact_level` (`Alto`, `Médio`, `Baixo`) e `priority` (`P1 - Imediata`, `P2 - Alta`, `P3 - Média`, `P4 - Baixa`) de forma objetiva e reproduzível a partir dos sinais dos analisadores.

4. **Recomendações Consolidadas Sem Contradições:**
   - Aplicar regra de precedência para sobreposições: se um recurso é `Pode Ser Removido (Confirmado Órfão)` ou `Candidato a Remoção / Desativação` e também possui vulnerabilidades PLA ou componentes EOL, a recomendação consolidada prioriza **avaliar descomissionamento antes de investir em patching ou upgrade**.
   - Agrupar ações em iniciativas consolidadas (`ConsolidatedRecommendation`) ordenadas por `Prioridade` → `Risco` → `Economia Mensal Estimada (USD)`.

5. **Planilha de Controle com Validação pelas Equipes (`controle_recursos_<conta>.xlsx`):**
   - Incluir colunas editáveis com `openpyxl.worksheet.datavalidation.DataValidation` (tipo `"list"`):
     - `Validado com a Equipe?`: opções `"Sim,Não"`, valor inicial `"Não"`.
     - `Decisão Final`: opções `"Pendente,Manter,Remover / Desativar,Otimizar / Modernizar"`, valor inicial `"Pendente"`.
     - Colunas complementares: `Responsável Validação`, `Data Validação`, `Observações da Equipe`.
   - Aba `Dashboard Executivo` deve conter fórmulas dinâmicas (`COUNTIF` / `COUNTIFS`) conectadas à aba `Controle de Recursos` para acompanhar o progresso da validação (`Sim`/`Não` e `Decisão Final`) em tempo real no Excel.

6. **Relatório Executivo Consolidado (`relatorio_consolidado_<conta>.md` + `.docx`):**
   - Gerar documento Markdown completo e convertê-lo automaticamente para Word (`.docx`) via `convert_markdown_to_docx` na pasta `output/docs/<conta>/`.

### 2.2 Requisitos Não Funcionais

- **Zero I/O adicional ou chamadas de rede:** O consolidador opera exclusivamente sobre objetos já produzidos em memória no `run_pipeline`.
- **Resiliência a ausência de PLA:** Quando `--vulnerabilities-file` não for passado (`vuln_report is None`), o relatório e a planilha devem indicar explicitamente `"PLA não informado nesta execução"` sem falhar ou gerar valores nulos inválidos.
- **Compatibilidade com arquitetura existente:** Reutilizar constantes e helpers de estilo de `src/exporters/excel.py` e `convert_markdown_to_docx` de `src/exporters/docx_report.py`.

---

## 3. Arquitetura e Componentes

```mermaid
flowchart LR
    INV["InventoryReportData"] --> CONS["Consolidated Analyzer<br/>(src/consolidated_analyzer.py)"]
    TOPO["TopologyAnalysisResult"] --> CONS
    FIN["FinOpsAnalysisResult"] --> CONS
    ORP["OrphanAnalysisResult"] --> CONS
    ACT["FinOpsActionItem[]"] --> CONS
    MOD["ModernizationAnalysisResult"] --> CONS
    VULN["VulnerabilityAccountReport (opcional)"] --> CONS

    CONS --> RES["ConsolidatedReportResult<br/>(src/consolidated_models.py)"]
    RES --> MD["Exportador Markdown<br/>(src/exporters/consolidated_report.py)"]
    RES --> XLSX["Exportador Excel Controle<br/>(src/exporters/consolidated_excel.py)"]
    MD --> DOCX["convert_markdown_to_docx"]

    MD --> OUT_MD["output/markdowns/<conta>/relatorio_consolidado_<conta>.md"]
    DOCX --> OUT_DOCX["output/docs/<conta>/relatorio_consolidado_<conta>.docx"]
    XLSX --> OUT_XLSX["output/spreadsheets/<conta>/controle_recursos_<conta>.xlsx"]
```

### 3.1 Novos Arquivos

| Arquivo | Responsabilidade |
|---|---|
| `src/consolidated_models.py` | Constantes canônicas de status/prioridade/risco/impacto e dataclasses de saída |
| `src/consolidated_analyzer.py` | Correlação por recurso, classificação de uso, matriz de risco/impacto/prioridade e consolidação de recomendações |
| `src/exporters/consolidated_report.py` | Renderização do relatório executivo consolidado em Markdown |
| `src/exporters/consolidated_excel.py` | Geração do workbook `controle_recursos_<conta>.xlsx` com 4 abas, fórmulas e dropdowns |
| `tests/test_consolidated_analyzer.py` | Testes unitários de classificação, matriz Risco/Impacto/Prioridade, precedência órfão+risco e execução com/sem PLA |
| `tests/test_consolidated_exporters.py` | Testes de estrutura do Markdown, abas, fórmulas `COUNTIF`/`COUNTIFS` e `DataValidation` do Excel |

### 3.2 Arquivos Alterados

| Arquivo | Alteração |
|---|---|
| `src/main.py` | Chamar `build_consolidated_report`, `export_consolidated_report_markdown`, `generate_consolidated_workbook` e `convert_markdown_to_docx` em `run_pipeline`; anexar `(consolidated_md_path, consolidated_excel_file)` ao final da tupla retornada por `run_pipeline` (passando de 9 para 11 elementos) |
| `tests/test_e2e.py` | Atualizar desempacotamento de `run_pipeline` e validar criação de `relatorio_consolidado_<conta>.md/.docx` e `controle_recursos_<conta>.xlsx` |
| `README.md` | Documentar o novo módulo consolidado, entregáveis e fluxo no diagrama de arquitetura |

---

## 4. Modelo de Dados (`src/consolidated_models.py`)

### 4.1 Constantes Canônicas

- **Status de Uso (`USAGE_STATUS_*`):**
  - `USAGE_GOVERNANCE = "Governança Corporativa (Baseline)"`
  - `USAGE_REMOVE_CONFIRMED = "Pode Ser Removido (Confirmado Órfão)"`
  - `USAGE_REMOVE_CANDIDATE = "Candidato a Remoção / Desativação"`
  - `USAGE_ACTIVE_ACTION = "Em Uso - Requer Ação"`
  - `USAGE_ACTIVE_HEALTHY = "Em Uso (Saudável)"`

- **Prioridade (`PRIORITY_*`):**
  - `PRIORITY_P1 = "P1 - Imediata"`
  - `PRIORITY_P2 = "P2 - Alta"`
  - `PRIORITY_P3 = "P3 - Média"`
  - `PRIORITY_P4 = "P4 - Baixa"`

- **Risco (`RISK_*`):** `"Crítico"`, `"Alto"`, `"Médio"`, `"Baixo"`
- **Impacto (`IMPACT_*`):** `"Alto"`, `"Médio"`, `"Baixo"`

- **Validação pelas Equipes (planilha):**
  - `VALIDATION_OPTIONS = ("Sim", "Não")` (padrão `"Não"`)
  - `DECISION_OPTIONS = ("Pendente", "Manter", "Remover / Desativar", "Otimizar / Modernizar")` (padrão `"Pendente"`)

### 4.2 Dataclasses

- **`ConsolidatedResourceRecord`:**
  - Identificação e ownership: `resource_id`, `resource_name`, `arn`, `service`, `resource_type`, `region`, `macro_domain`, `inferred_app`, `squad`, `owner`, `app_criticality`, `architecture_layer`.
  - Classificação consolidada: `usage_status`, `priority`, `risk_level`, `impact_level`, `recommended_action`, `evidence_summary`, `playbook_ref`.
  - Sinais econômicos: `monthly_savings_usd: float`, `annual_savings_usd: float`, `finops_suggestion: str`, `finops_cost_impact: str`.
  - Sinais de órfão: `is_orphan_confirmed: bool`, `is_orphan_candidate: bool`, `orphan_category: str`.
  - Sinais de modernização: `eol_status: str`, `detected_technologies: str`, `recommended_upgrade: str`.
  - Sinais de vulnerabilidade (PLA): `vuln_count: int`, `vuln_critical_count: int`, `vuln_high_count: int`, `vuln_max_severity: str`, `vuln_sla_breached_count: int`.
  - Flags de sobreposição e validação inicial: `has_orphan_risk_overlap: bool`, `default_validated: str = "Não"`, `default_decision: str = "Pendente"`.

- **`ConsolidatedRecommendation`:**
  - `rec_id: str` (ex.: `REC-001`)
  - `title: str`
  - `theme: str` (`"Higienização & Descarte"`, `"Segurança & Vulnerabilidades"`, `"Modernização & EOL"`, `"Otimização FinOps"`, `"Governança & Ownership"`)
  - `priority: str`, `risk_level: str`, `impact_level: str`
  - `affected_count: int`
  - `estimated_monthly_savings_usd: float`, `estimated_annual_savings_usd: float`
  - `apps_and_squads: List[str]`
  - `recommended_action: str`
  - `rationale: str`
  - `reference_report: str`
  - `sample_resources: List[str]`

- **`ConsolidatedReportResult`:**
  - `account_id: str`, `account_name: Optional[str]`, `account_display: Optional[str]`
  - `generated_at: str`
  - `pla_included: bool`
  - `total_canonical_resources: int`
  - `governance_resources_count: int`
  - `actionable_control_count: int` (total na aba `Controle de Recursos`)
  - `usage_breakdown: Dict[str, int]`
  - `priority_breakdown: Dict[str, int]`
  - `risk_breakdown: Dict[str, int]`
  - `impact_breakdown: Dict[str, int]`
  - `total_monthly_savings_usd: float`
  - `total_annual_savings_usd: float`
  - `orphan_risk_overlap_count: int`
  - `control_resources: List[ConsolidatedResourceRecord]` (ordenado por Prioridade → Risco → Economia USD/mês → Aplicação → ID)
  - `governance_resources: List[ConsolidatedResourceRecord]`
  - `recommendations: List[ConsolidatedRecommendation]`
  - `app_summaries: List[Dict[str, object]]` (resumo por Aplicação/Squad/Criticidade/Qtd Em Uso/Qtd Remoção/Economia/Risco Máximo)
  - `unmatched_pla_assets_count: int` (ativos da PLA sem match no inventário AWS, para visibilidade executiva)
  - Propriedade `display_title` seguindo o mesmo padrão de `InventoryReportData`.

---

## 5. Regras de Negócio e Classificação (`src/consolidated_analyzer.py`)

### 5.1 Indexação e Enriquecimento de Fontes

1. **Topologia (`TopologyAnalysisResult`):** indexar todos os `TopologyComponent` de `applications`, `shared_infrastructure` e `unassigned_components` por `(arn, id)` para obter `squad`, `owner`, `criticality` e `layer`. Fallback para `resource.inferred_app`, `squad="Não Atribuído"`, `criticality="Padrão"`.
2. **Órfãos (`OrphanAnalysisResult`):** percorrer `categories_breakdown`; mapear `resource_identifier` para categoria, `status` (`[CONFIRMADO ÓRFÃO]` vs. `[CANDIDATO A ÓRFÃO]`), `estimated_monthly_waste_usd` e `playbook_id`.
3. **Plano de Ação FinOps (`List[FinOpsActionItem]`):** indexar por `resource_id` agregando `recommended_action` e `playbook_command`. Como `build_finops_action_plan` já incorpora os candidatos órfãos, usar os valores de `monthly_savings_usd` e `annual_savings_usd` do `FinOpsActionItem` quando existir para o recurso, recorrendo ao `estimated_monthly_waste_usd` de `orphan_analysis` (`× 12` para anual) apenas se não houver item correspondente no `action_plan`, evitando qualquer dupla contagem.
4. **Modernização (`ModernizationAnalysisResult`):** agrupar `findings` por `(resource_arn, resource_identifier)`, escolhendo o pior `eol_status` segundo `STATUS_PRIORITY_RANK`, concatenando `product_display + current_version` e registrando o `recommended_version` mais crítico. Também considerar `manual_items` com status `Investigar Manualmente`.
5. **Vulnerabilidades PLA (`VulnerabilityAccountReport`, opcional):** indexar `asset_summaries` por `matched_resource_id` (apenas registros correlacionados no inventário); somar `total_vulnerabilities`, `critical_count`, `high_count`, `sla_breached_count` e calcular `max_severity` via `severity_rank`. Contabilizar ativos `unmatched` no resumo executivo.

### 5.2 Ordem de Precedência para `usage_status`

Avaliada na ordem abaixo para cada recurso:

1. `macro_domain == "Governança"` ➔ **`Governança Corporativa (Baseline)`**
2. Presente em `orphan_analysis` com status `[CONFIRMADO ÓRFÃO]` ➔ **`Pode Ser Removido (Confirmado Órfão)`**
3. Presente em `orphan_analysis` com status `[CANDIDATO A ÓRFÃO]` **OU** `finops_suggestion` contendo `"Órfão"` / `"Teste"` / `"Temporário"` ➔ **`Candidato a Remoção / Desativação`**
4. Possui item no `action_plan`, **OU** `eol_status` em `("EOL / Sem Suporte", "EOL Próximo", "Suportado (Upgrade Recomendado)", "Investigar Manualmente")`, **OU** `vuln_count > 0` com severidade `Média`/`Alta`/`Crítica` ➔ **`Em Uso - Requer Ação`**
5. Caso contrário ➔ **`Em Uso (Saudável)`**

### 5.3 Cálculo de Risco (`risk_level`)

Avaliado do mais grave para o mais brando:
- **`Crítico`:** `vuln_critical_count > 0` **OU** (`eol_status == "EOL / Sem Suporte"` e `app_criticality in {"Alta", "Crítica"}`).
- **`Alto`:** `vuln_high_count > 0` **OU** `eol_status == "EOL / Sem Suporte"` **OU** (`eol_status == "EOL Próximo"` e `app_criticality in {"Alta", "Crítica"}`) **OU** (candidato/confirmado órfão em serviços de superfície de rede/identidade: `elasticloadbalancing`, `ec2:elastic-ip`, `ec2:security-group`, `elasticache`, `memorydb`, `iam`).
- **`Médio`:** `vuln_max_severity == "Média"` **OU** `eol_status in {"EOL Próximo", "Suportado (Upgrade Recomendado)", "Investigar Manualmente"}` **OU** candidato/confirmado órfão de armazenamento/logs/outros.
- **`Baixo`:** demais casos (incluindo recursos saudáveis e baseline de governança).

### 5.4 Cálculo de Impacto (`impact_level`)

Combina impacto financeiro e operacional (prevalece o maior):
- **`Alto`:** `monthly_savings_usd >= 50.0` **OU** `finops_cost_impact == "Alto"` **OU** (`app_criticality in {"Alta", "Crítica"}` e `usage_status != USAGE_ACTIVE_HEALTHY`).
- **`Médio`:** `monthly_savings_usd >= 10.0` **OU** `finops_cost_impact == "Médio"` **OU** `usage_status in {USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE, USAGE_ACTIVE_ACTION}`.
- **`Baixo`:** demais casos.

### 5.5 Cálculo de Prioridade (`priority`)

- **`P1 - Imediata`:** `risk_level == "Crítico"` **OU** (`has_orphan_risk_overlap` — órfão confirmado/candidato com vulnerabilidade `Crítica`/`Alta` ou `EOL / Sem Suporte`) **OU** (`usage_status == USAGE_REMOVE_CONFIRMED` e `impact_level in {"Alto", "Médio"}`).
- **`P2 - Alta`:** `risk_level == "Alto"` **OU** (`impact_level == "Alto"` e `usage_status != USAGE_ACTIVE_HEALTHY` e `usage_status != USAGE_GOVERNANCE`).
- **`P3 - Média`:** `risk_level == "Médio"` **OU** (`impact_level == "Médio"` e `usage_status != USAGE_ACTIVE_HEALTHY` e `usage_status != USAGE_GOVERNANCE`).
- **`P4 - Baixa`:** `usage_status in {USAGE_ACTIVE_HEALTHY, USAGE_GOVERNANCE}` ou itens residuais de baixo risco e baixo impacto.

### 5.6 Regra de Recomendação Sem Contradição

- Se `usage_status in {USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE}` e houver achado de PLA ou EOL (`has_orphan_risk_overlap = True` quando Crítico/Alto/EOL):
  - `recommended_action = "Validar Descomissionamento Imediato (Elimina Custo + Risco antes de patch/upgrade)"`
- Se `usage_status == USAGE_REMOVE_CONFIRMED` (sem sobreposição crítica):
  - `recommended_action` vem do `FinOpsActionItem` / playbook de órfãos (ex.: `"Excluir / Liberar Recurso Órfão"`).
- Se `usage_status == USAGE_REMOVE_CANDIDATE`:
  - `recommended_action = "Validar Ociosidade com Equipe / Remover se não utilizado"`.
- Se `usage_status == USAGE_ACTIVE_ACTION`:
  - Combina ação mais urgente: remediação de vulnerabilidade crítica/alta + upgrade EOL (`"Aplicar Patch/Remediar Vuln. + Atualizar para <versão>"`) ou ação FinOps (`"Modernizar gp2 -> gp3"`, `"Implementar Scheduling"`, etc.).
- Se `usage_status == USAGE_ACTIVE_HEALTHY`:
  - `recommended_action = "Manter em Operação (Monitoramento Contínuo)"`.
- Se `usage_status == USAGE_GOVERNANCE`:
  - `recommended_action = "Manter (Controle Mandatório de Governança)"`.

### 5.7 Consolidação de Iniciativas (`ConsolidatedRecommendation`)

Agrupa recursos acionáveis (`usage_status` fora de `USAGE_ACTIVE_HEALTHY` e `USAGE_GOVERNANCE`) por `(theme, recommended_action_group, priority)` ou por iniciativa estratégica (ex.: sobreposição Órfão+Risco, Órfãos Confirmados por categoria, Candidatos a Remoção/Teste, Remediação PLA Crítica/Alta em ativos ativos, Modernização EOL/EOL Próximo, Otimizações FinOps como gp2➔gp3 / Scheduling / ALB / Multi-AZ). Gera IDs sequenciais `REC-001`, `REC-002`... ordenados por Prioridade (`P1`→`P4`), Risco (`Crítico`→`Baixo`) e Economia Mensal decrescente.

---

## 6. Estrutura dos Entregáveis

### 6.1 Relatório Executivo (`relatorio_consolidado_<conta>.md` e `.docx`)

1. **Cabeçalho e Escopo do Discovery:** identificação da conta, data de referência, volume total de recursos canônicos, divisão entre escopo gerenciável pelas squads vs. baseline corporativo, e fontes consolidadas (indicando explicitamente se PLA foi incluído).
2. **Scorecard Executivo Consolidado:** tabela de KPIs (Total Canônico, Em Uso Saudável, Em Uso - Requer Ação, Candidatos a Remoção, Confirmados Órfãos, Governança Baseline, Economia Mensal/Anual Estimada USD, Recursos com Sobreposição Órfão+Risco, Resumo PLA/EOL).
3. **Separação: Em Uso vs. Candidatos a Remoção:**
   - **3.1 Recursos em Uso (Por Aplicação / Squad):** tabela por aplicação (`Aplicação`, `Squad`, `Owner`, `Criticidade`, `Qtd. Ativos`, `Requer Ação`, `Risco Máx.`, `Economia Potencial USD/mês`).
   - **3.2 Recursos Elegíveis a Remoção / Desativação:** tabela consolidada de confirmados órfãos, candidatos a órfão e recursos temporários/teste (`Recurso`, `Serviço`, `Aplicação`, `Status`, `Risco`, `Prioridade`, `Economia USD/mês`, `Ação`).
   - **3.3 Governança Corporativa (Baseline):** resumo por serviço/domínio de segurança sem listar ruído operacional extenso.
4. **Recomendações Consolidadas por Prioridade, Risco e Impacto:** tabela executiva completa (`ID`, `Prioridade`, `Tema`, `Iniciativa`, `Risco`, `Impacto`, `Recursos`, `Economia USD/mês`, `Squads`, `Referência`) seguida de subseções detalhadas para `P1` e `P2`.
5. **Guia de Governança com as Equipes & Referências Cruzadas:** instrução prática de preenchimento da planilha `controle_recursos_<conta>.xlsx` (colunas `Validado com a Equipe?` e `Decisão Final`) e tabela apontando os relatórios especialistas (`relatorio_oportunidades_finops_*`, `relatorio_recursos_orfaos_*`, `relatorio_arquitetura_aplicacoes_*`, `relatorio_modernizacao_*`, `relatorio_vulnerabilidades_*`).

### 6.2 Planilha de Controle (`controle_recursos_<conta>.xlsx`)

1. **Aba `Dashboard Executivo`:**
   - Título, timestamp e 5 KPI cards superiores (`Total Gerenciável`, `Para Remoção / Descarte`, `Economia Mensal Est. (USD)`, `Prioridade P1 / Crítico`, `% Validado com Equipes` usando fórmula `=COUNTIF('Controle de Recursos'!S2:S<N>,"Sim")/MAX(1,COUNTA('Controle de Recursos'!A2:A<N>))`).
   - Tabela **Progresso da Validação com Equipes** com fórmulas dinâmicas (`COUNTIF`) para `Sim`, `Não` e cada opção de `Decisão Final` (`Pendente`, `Manter`, `Remover / Desativar`, `Otimizar / Modernizar`).
   - Tabelas estáticas geradas na consolidação: **Distribuição por Status de Uso**, **Distribuição por Prioridade** e **Resumo por Aplicação / Squad**.
2. **Aba `Controle de Recursos`:**
   - Cabeçalho congelado (`freeze_panes = "A2"`), auto-filtro habilitado em todas as colunas e largura ajustada via `_autofit_columns`.
   - **Colunas (A até X — 24 colunas):**
     - `A`: ID / Recurso
     - `B`: Nome do Recurso
     - `C`: Serviço AWS
     - `D`: Tipo
     - `E`: Região
     - `F`: Aplicação
     - `G`: Squad
     - `H`: Owner
     - `I`: Criticidade App
     - `J`: Status de Uso
     - `K`: Prioridade
     - `L`: Risco
     - `M`: Impacto
     - `N`: Ação Recomendada
     - `O`: Economia Mensal Est. (USD)
     - `P`: Status EOL / Tecnologia
     - `Q`: Vuln. PLA (Qtd / Máx. Sev.)
     - `R`: Evidências Consolidadas
     - `S`: Validado com a Equipe? *(DataValidation lista `"Sim,Não"`, inicial `"Não"`)*
     - `T`: Decisão Final *(DataValidation lista `"Pendente,Manter,Remover / Desativar,Otimizar / Modernizar"`, inicial `"Pendente"`)*
     - `U`: Responsável Validação *(editável)*
     - `V`: Data Validação *(editável)*
     - `W`: Observações da Equipe *(editável)*
     - `X`: ARN *(referência canônica AWS)*
   - Colunas `S:W` recebem fill de cabeçalho distinto (ex.: verde/teal escuro corporativo) para destacar visualmente a área de preenchimento das squads.
   - Nota técnica sobre `DataValidation`: caso `control_resources` esteja vazio (ex.: conta apenas com recursos de governança), não criar intervalo inválido `S2:S1` — aplicar validação em `S2:S2` ou apenas quando `len(control_resources) > 0`.
3. **Aba `Recomendações Priorizadas`:** tabela de `ConsolidatedRecommendation` com cores por prioridade/risco e colunas formatadas para leitura gerencial.
4. **Aba `Governança Corporativa`:** listagem dos recursos de `governance_resources` (`ID`, `Nome`, `Serviço`, `Tipo`, `Região`, `Status`, `Ação`, `ARN`) garantindo rastreabilidade 100% do inventário.

---

## 7. Estratégia de Testes e Verificação

- **Unitários (`tests/test_consolidated_analyzer.py`):**
  - Precedência exata dos 5 estados de `usage_status`.
  - Cálculo de `risk_level`, `impact_level` e `priority` para cenários limítrofes (ex.: `>= $50/mês`, PLA Crítica, EOL em app crítica, órfão de rede).
  - Sobreposição órfão + vulnerabilidade PLA/EOL garantindo recomendação de descomissionamento prioritário sem contradição.
  - Execução resiliente com `vuln_report=None` (sem PLA).
- **Exportadores (`tests/test_consolidated_exporters.py`):**
  - Conteúdo obrigatório do Markdown consolidado (scorecard, uso vs. remoção, recomendações P1–P4, referência aos especialistas, indicação com/sem PLA).
  - Estrutura de abas do `.xlsx`, presença das fórmulas `COUNTIF`, cabeçalhos `S:W` e objetos `DataValidation` com as listas `"Sim,Não"` e `"Pendente,Manter,Remover / Desativar,Otimizar / Modernizar"`.
- **Integração E2E (`tests/test_e2e.py`):**
  - Validar geração automática de `relatorio_consolidado_<conta>.md`, `relatorio_consolidado_<conta>.docx` e `controle_recursos_<conta>.xlsx` via `run_pipeline` e CLI `main()`.
