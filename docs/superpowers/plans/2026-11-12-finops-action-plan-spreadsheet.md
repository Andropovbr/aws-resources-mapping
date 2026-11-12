# FinOps Action Plan Spreadsheet Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implementar a compilação unificada de oportunidades FinOps e recursos órfãos em uma lista amigável e acionável, entregue tanto como aba destacada na planilha consolidada (`inventario_<conta>.xlsx`) quanto em arquivo autônomo (`plano_acao_finops_<conta>.xlsx`).

**Architecture:** Criar o modelo `FinOpsActionItem` em `src/models.py` e o compilador de domínio em `src/finops_action_plan.py` que mescla, enriquece e ordena os recursos elegíveis por economia financeira (USD/mês decrescente). Atualizar `src/exporters/excel.py` para desenhar os cards de KPIs e a tabela com colunas técnicas e de governança, gerando a aba `"Plano de Ação FinOps"` e a planilha independente. Integrar no fluxo de `src/main.py`.

**Tech Stack:** Python 3.10+, OpenPyXL, Dataclasses, Pytest.

**Spec:** [docs/superpowers/specs/2026-11-12-finops-action-plan-spreadsheet-design.md](file:///C:/Users/andre.luiz/Documents/github/resources%20multicanais/docs/superpowers/specs/2026-11-12-finops-action-plan-spreadsheet-design.md)

## Global Constraints

- **Zero novas dependências de terceiros:** Utilizar exclusivamente a biblioteca padrão e `openpyxl` já existente.
- **Deduplicação e Ordenação:** A lista deve ordenar os recursos do maior retorno financeiro (`monthly_savings_usd` decrescente) para o menor, com *Quick Wins* no topo.
- **Dois Entregáveis:** Aba `"Plano de Ação FinOps"` em `inventario_<conta>.xlsx` e arquivo autônomo `output/spreadsheets/plano_acao_finops_<conta>.xlsx`.
- **Formatação Visual:** Colunas técnicas estilizadas em azul corporativo (`#1B365D`), colunas de governança em ardósia (`#2C5E8A`), congelamento de painel e formatação numérica como moeda (`$#,##0.00`).
- **Resiliência:** Tratamento gracioso de `PermissionError` para arquivos abertos no Microsoft Excel.
- **Preservação de Regressão:** Todos os 105 testes existentes devem continuar passando.

---

### Task 1: Modelo `FinOpsActionItem` e Compilador `finops_action_plan.py`

**Files:**
- Modify: `src/models.py`
- Create: `src/finops_action_plan.py`
- Create: `tests/test_finops_action_plan.py`

**Interfaces:**
- Produces: `FinOpsActionItem` dataclass, `build_finops_action_plan(finops_analysis: FinOpsAnalysisResult, orphan_analysis: OrphanAnalysisResult, inventory: InventoryReportData) -> List[FinOpsActionItem]`
- Consumes: `FinOpsAnalysisResult`, `OrphanAnalysisResult`, `InventoryReportData`, `ResourceRecord`

- [ ] **Step 1: Write the failing tests in `tests/test_finops_action_plan.py`**

```python
from pathlib import Path
import pytest

from src.models import (
    ResourceRecord,
    InventoryReportData,
    FinOpsOpportunity,
    FinOpsAnalysisResult,
    OrphanCandidate,
    OrphanPlaybookGuide,
    OrphanAnalysisResult,
    FinOpsActionItem
)
from src.finops_action_plan import build_finops_action_plan

def test_build_finops_action_plan_empty():
    inv = InventoryReportData(
        account_id="111",
        total_resources=0,
        unique_arns=0,
        regions={},
        services={},
        macro_domains={},
        finops_summary={},
        clusters=[],
        all_resources=[]
    )
    finops = FinOpsAnalysisResult(
        account_id="111",
        total_opportunities=0,
        immediate_actions_count=0,
        needs_analysis_count=0,
        total_estimated_monthly_savings_usd=0.0,
        pillar_consumption_opportunities=[],
        pillar_rightsizing_opportunities=[],
        pillar_cost_reduction_opportunities=[],
        playbooks=[]
    )
    orphan = OrphanAnalysisResult(
        account_id="111",
        total_candidates=0,
        confirmed_orphans_count=0,
        potential_orphans_count=0,
        total_estimated_monthly_waste_usd=0.0,
        categories_breakdown={},
        playbooks=[]
    )
    plan = build_finops_action_plan(finops, orphan, inv)
    assert plan == []

def test_build_finops_action_plan_merges_and_sorts_correctly():
    r1 = ResourceRecord(
        identifier="vol-012345",
        arn="arn:aws:ec2:ca-central-1:111:volume/vol-012345",
        resource_type="ec2:volume",
        region="ca-central-1",
        aws_account="111",
        resource_name="disco-legado",
        service="ec2",
        macro_domain="Armazenamento",
        inferred_app="Portal Vendas"
    )
    r2 = ResourceRecord(
        identifier="i-99999",
        arn="arn:aws:ec2:ca-central-1:111:instance/i-99999",
        resource_type="ec2:instance",
        region="ca-central-1",
        aws_account="111",
        resource_name="servidor-dev",
        service="ec2",
        macro_domain="Aplicação",
        inferred_app="API Vendas"
    )
    inv = InventoryReportData(
        account_id="111",
        total_resources=2,
        unique_arns=2,
        regions={"ca-central-1": 2},
        services={"ec2": 2},
        macro_domains={"Armazenamento": 1, "Aplicação": 1},
        finops_summary={},
        clusters=[],
        all_resources=[r1, r2]
    )

    orphan_cand = OrphanCandidate(
        category="Armazenamento EBS",
        resource_type="ec2:volume",
        resource_identifier="vol-012345",
        resource_name="disco-legado",
        region="ca-central-1",
        status="available (órfão)",
        confidence_rationale="Volume EBS em estado 'available' desanexado de qualquer instância",
        estimated_monthly_waste_usd=50.0,
        playbook_id="PB-ORPHAN-EBS-01"
    )
    orphan_pb = OrphanPlaybookGuide(
        playbook_id="PB-ORPHAN-EBS-01",
        title="Limpeza de Volumes EBS Não Anexados",
        category="Armazenamento EBS",
        target_resources=["vol-012345"],
        inspection_console_path="EC2 > Volumes",
        inspection_cli_command="aws ec2 describe-volumes --volume-ids vol-012345",
        decision_criteria="Se não houver planos de reuso, crie snapshot e delete",
        safe_cleanup_cli_command="aws ec2 delete-volume --volume-id vol-012345",
        safety_recommendation="Snapshot prévio obrigatório"
    )
    orphan = OrphanAnalysisResult(
        account_id="111",
        total_candidates=1,
        confirmed_orphans_count=1,
        potential_orphans_count=0,
        total_estimated_monthly_waste_usd=50.0,
        categories_breakdown={"Armazenamento EBS": [orphan_cand]},
        playbooks=[orphan_pb]
    )

    finops_opp = FinOpsOpportunity(
        pillar="Superdimensionamento",
        title="Modernização de Instâncias EC2 para Famílias Atuais (t2 ➔ t3/t4g)",
        description="Migrar instâncias t2 para t3 ou t4g (Graviton)",
        evidence_status="[AÇÃO IMEDIATA]",
        effort_level="Baixo (Quick Win)",
        impact_level="Médio",
        estimated_monthly_savings_usd=120.0,
        affected_resources_count=1,
        resource_identifiers=["i-99999"],
        playbook_id="PB-02"
    )
    finops = FinOpsAnalysisResult(
        account_id="111",
        total_opportunities=1,
        immediate_actions_count=1,
        needs_analysis_count=0,
        total_estimated_monthly_savings_usd=120.0,
        pillar_consumption_opportunities=[],
        pillar_rightsizing_opportunities=[finops_opp],
        pillar_cost_reduction_opportunities=[],
        playbooks=[]
    )

    plan = build_finops_action_plan(finops, orphan, inv)
    assert len(plan) == 2

    # Verifica ordenação: maior economia primeiro ($120 > $50)
    assert plan[0].resource_id == "i-99999"
    assert plan[0].monthly_savings_usd == 120.0
    assert plan[0].annual_savings_usd == 1440.0
    assert "Modernizar" in plan[0].recommended_action or "Rightsizing" in plan[0].recommended_action
    assert plan[0].inferred_app == "API Vendas"

    assert plan[1].resource_id == "vol-012345"
    assert plan[1].monthly_savings_usd == 50.0
    assert plan[1].annual_savings_usd == 600.0
    assert plan[1].recommended_action == "Excluir / Decomissionar"
    assert "delete-volume" in plan[1].playbook_command or "describe-volumes" in plan[1].playbook_command
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_finops_action_plan.py -v`  
Expected: FAIL (`ModuleNotFoundError: No module named 'src.finops_action_plan'`)

- [ ] **Step 3: Implement `src/models.py` and `src/finops_action_plan.py`**

Em `src/models.py`, adicionar:
```python
@dataclass
class FinOpsActionItem:
    resource_id: str
    resource_name: str
    service: str
    region: str
    inferred_app: str
    category: str
    recommended_action: str
    priority: str
    monthly_savings_usd: float
    annual_savings_usd: float
    rationale: str
    playbook_command: str
```

Em `src/finops_action_plan.py`, implementar `build_finops_action_plan`:
- Indexar `inv.all_resources` por `identifier` para busca rápida O(1).
- Mapear candidatos órfãos de `orphan_analysis.categories_breakdown`.
- Mapear oportunidades dos 3 pilares de `finops_analysis`.
- Deduplicar itens e ordenar por `monthly_savings_usd` decrescente.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_finops_action_plan.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/models.py src/finops_action_plan.py tests/test_finops_action_plan.py
git commit -m "feat(finops): add FinOpsActionItem model and build_finops_action_plan compiler"
```

---

### Task 2: Aba e Gerador de Planilha em `src/exporters/excel.py`

**Files:**
- Modify: `src/exporters/excel.py`
- Modify: `tests/test_excel_exporter.py`

**Interfaces:**
- Produces: `generate_action_plan_workbook(action_plan: List[FinOpsActionItem], output_file: str, account_display: str = "") -> str`
- Modifies: `generate_excel_workbook(data: InventoryReportData, output_file: str, topology_analysis: Optional[TopologyAnalysisResult] = None, action_plan: Optional[List[FinOpsActionItem]] = None) -> None`

- [ ] **Step 1: Write the failing tests in `tests/test_excel_exporter.py`**

Adicionar testes:
- `test_generate_excel_with_action_plan_tab`: Valida que a aba `"Plano de Ação FinOps"` é criada como segunda aba, com cabeçalhos de colunas técnicas e de governança.
- `test_generate_action_plan_workbook_standalone`: Valida criação do arquivo `plano_acao_finops_<conta>.xlsx` independente com os cards de KPI e dados de itens.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_excel_exporter.py::test_generate_action_plan_workbook_standalone -v`  
Expected: FAIL (função não encontrada ou argumento inesperado)

- [ ] **Step 3: Implement Excel rendering in `src/exporters/excel.py`**

1. Criar helper `_populate_action_plan_sheet(ws, action_plan: List[FinOpsActionItem], account_display: str)`:
   - Adiciona título executivo na linha 1.
   - Adiciona métricas resumidas (Total Elegível, Economia Mensal, Economia Anual, Quick Wins, Para Exclusão) nas linhas 2 a 5.
   - Adiciona cabeçalhos de coluna na linha 7:
     - Colunas Técnicas (A-L): Fundo `#1B365D`, texto branco.
     - Colunas de Governança (M-P): Fundo `#2C5E8A`, texto branco.
   - Itera sobre os itens adicionando linhas com formatação monetária nas colunas de economia (`$#,##0.00`).
   - Aplica auto-filtro (`ws.auto_filter.ref`) e congelamento de painel na linha 8 (`ws.freeze_panes = "A8"`).
   - Ajusta largura das colunas.
2. Na função `generate_excel_workbook`:
   - Aceitar `action_plan: Optional[List[FinOpsActionItem]] = None`.
   - Se fornecido, criar a aba `"Plano de Ação FinOps"` na posição 1 (`wb.create_sheet(title="Plano de Ação FinOps", index=1)`).
3. Criar `generate_action_plan_workbook(action_plan: List[FinOpsActionItem], output_file: str, account_display: str = "") -> str`:
   - Cria nova pasta de trabalho com a aba `"Plano de Ação FinOps"`.
   - Salva com tratamento amigável de `PermissionError`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_excel_exporter.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/exporters/excel.py tests/test_excel_exporter.py
git commit -m "feat(excel): add Plano de Acao FinOps sheet and standalone action plan workbook generator"
```

---

### Task 3: Integração no Pipeline Principal e CLI

**Files:**
- Modify: `src/main.py`
- Modify: `tests/test_e2e.py`

**Interfaces:**
- Consumes: `build_finops_action_plan`, `generate_action_plan_workbook`, `generate_excel_workbook`
- Produces: Pipeline completo gerando ambos os arquivos com logs de console.

- [ ] **Step 1: Write failing e2e tests in `tests/test_e2e.py`**

Adicionar asserção em `test_run_pipeline_end_to_end`:
- `assert (out_dir / "spreadsheets" / "plano_acao_finops_testaccount.xlsx").exists()`
- Verificar que a aba `"Plano de Ação FinOps"` existe na planilha `inventario_testaccount.xlsx`.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_e2e.py::test_run_pipeline_end_to_end -v`  
Expected: FAIL (arquivo standalone não existe)

- [ ] **Step 3: Update `src/main.py`**

1. Importar `build_finops_action_plan` de `src.finops_action_plan` e `generate_action_plan_workbook` de `src.exporters.excel`.
2. Em `run_pipeline`:
   - Compilar o plano de ação:
     ```python
     action_plan = build_finops_action_plan(finops_analysis, orphan_analysis, report_data)
     print(f"[+] Plano de Ação FinOps compilado: {len(action_plan)} recursos identificados com potencial de otimização/descarte")
     ```
   - Repassar `action_plan` para `generate_excel_workbook(report_data, excel_file, topology_analysis=topology_analysis, action_plan=action_plan)`.
   - Gerar a planilha autônoma:
     ```python
     action_plan_excel_path = spreadsheets_dir / f"plano_acao_finops_{clean_account_name}.xlsx"
     generate_action_plan_workbook(action_plan, str(action_plan_excel_path), account_display=account_info.display_title)
     print(f"[OK] Planilha dedicada de Plano de Ação FinOps gerada: {action_plan_excel_path}")
     ```
   - Atualizar a tupla de retorno se apropriado.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_e2e.py -v`  
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/main.py tests/test_e2e.py
git commit -m "feat(main): integrate finops action plan compiling and standalone spreadsheet into pipeline"
```

---

### Task 4: Atualização da Documentação e Validação Global

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Update `README.md`**
- Adicionar a planilha `output/spreadsheets/plano_acao_finops_<conta>.xlsx` na tabela de Entregáveis Gerados e na árvore de diretórios.
- Explicar a nova aba `"Plano de Ação FinOps"` na seção de Excel e no fluxo de trabalho FinOps.
- Atualizar a contagem total de testes no badge.

- [ ] **Step 2: Run full test suite**

Run: `pytest -v`  
Expected: PASS (100% dos testes passando sem regressões)

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: document finops action plan spreadsheet and integrated excel tab"
```
