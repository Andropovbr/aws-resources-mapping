# Consolidated Discovery Report & Control Spreadsheet Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a consolidated discovery analyzer, executive Markdown/DOCX report exporter, and team-validation Excel control workbook (`controle_recursos_<conta>.xlsx`) integrated into the end-to-end AWS Resource Mapping & FinOps pipeline.

**Architecture:** Introduce a dedicated consolidation layer (`src/consolidated_models.py` and `src/consolidated_analyzer.py`) that consumes in-memory outputs from all existing analyzers (`InventoryReportData`, `TopologyAnalysisResult`, `FinOpsAnalysisResult`, `OrphanAnalysisResult`, `List[FinOpsActionItem]`, `ModernizationAnalysisResult`, and optional `VulnerabilityAccountReport`). Dedicated exporters (`src/exporters/consolidated_report.py` and `src/exporters/consolidated_excel.py`) render the executive Markdown (converted to `.docx` via `convert_markdown_to_docx`) and 4-tab control workbook with Excel `DataValidation` dropdowns and live `COUNTIF` dashboard formulas, wired into `src/main.py`.

**Tech Stack:** Python 3.10+, dataclasses, `openpyxl` (`PatternFill`, `Font`, `Alignment`, `Border`, `DataValidation`), `pytest`, existing `src/exporters/excel.py` styles and `src/exporters/docx_report.py`.

**Spec:** [2026-11-23-consolidated-discovery-report-design.md](file:///C:/Users/andre.luiz/Documents/github/resources%20multicanais/docs/superpowers/specs/2026-11-23-consolidated-discovery-report-design.md)

## Global Constraints

- Operate purely in memory on analyzer outputs inside `run_pipeline`; zero additional network calls or disk reads.
- Segregate `macro_domain == "Governança"` resources into `governance_resources` (and sheet `Governança Corporativa`), keeping `control_resources` (sheet `Controle de Recursos`) focused on actionable/application/shared-infrastructure items.
- Handle `vuln_report=None` gracefully without errors or `None` strings leaking into outputs.
- Reuse existing style constants (`HEADER_FILL`, `HEADER_FONT`, `TITLE_FONT`, `KPI_CARD_FILL`, `KPI_TITLE_FONT`, `KPI_VALUE_FONT`, `KPI_SUB_FONT`, `ZEBRA_FILL`, `BORDER_THIN`, `_autofit_columns`) from `src/exporters/excel.py` and `convert_markdown_to_docx` from `src/exporters/docx_report.py`.
- Avoid double-counting FinOps savings between `orphan_analysis` and `action_plan`: prefer `FinOpsActionItem` values when present, falling back to `OrphanCandidate.estimated_monthly_waste_usd` (`* 12` annual) only when no matching action item exists.
- Guard Excel `DataValidation` ranges when `control_resources` is empty (apply dropdowns only when `len(control_resources) > 0`).
- Append `(consolidated_md_path, consolidated_excel_file)` to `run_pipeline`'s return tuple (11 items total) and update all `tests/test_e2e.py` assertions accordingly.

---

### Task 1: Consolidated Data Models & Canonical Constants

**Files:**
- Create: `src/consolidated_models.py`
- Test: `tests/test_consolidated_models.py`

**Interfaces:**
- Consumes: standard library `dataclasses`, `typing`
- Produces:
  - Constants: `USAGE_GOVERNANCE`, `USAGE_REMOVE_CONFIRMED`, `USAGE_REMOVE_CANDIDATE`, `USAGE_ACTIVE_ACTION`, `USAGE_ACTIVE_HEALTHY`, `USAGE_STATUS_ORDER`
  - Constants: `PRIORITY_P1`, `PRIORITY_P2`, `PRIORITY_P3`, `PRIORITY_P4`, `PRIORITY_RANK`
  - Constants: `RISK_CRITICAL`, `RISK_HIGH`, `RISK_MEDIUM`, `RISK_LOW`, `RISK_RANK`
  - Constants: `IMPACT_HIGH`, `IMPACT_MEDIUM`, `IMPACT_LOW`, `IMPACT_RANK`
  - Constants: `VALIDATION_OPTIONS = ("Sim", "Não")`, `DECISION_OPTIONS = ("Pendente", "Manter", "Remover / Desativar", "Otimizar / Modernizar")`
  - Dataclasses: `ConsolidatedResourceRecord`, `ConsolidatedRecommendation`, `ConsolidatedReportResult` (with `@property def display_title -> str`)

- [ ] **Step 1: Write the failing test**

```python
# tests/test_consolidated_models.py
from src.consolidated_models import (
    DECISION_OPTIONS,
    IMPACT_HIGH,
    IMPACT_RANK,
    PRIORITY_P1,
    PRIORITY_P4,
    PRIORITY_RANK,
    RISK_CRITICAL,
    RISK_LOW,
    RISK_RANK,
    USAGE_ACTIVE_HEALTHY,
    USAGE_GOVERNANCE,
    USAGE_REMOVE_CONFIRMED,
    USAGE_STATUS_ORDER,
    VALIDATION_OPTIONS,
    ConsolidatedRecommendation,
    ConsolidatedReportResult,
    ConsolidatedResourceRecord,
)


def test_consolidated_constants_and_rankings():
    assert VALIDATION_OPTIONS == ("Sim", "Não")
    assert DECISION_OPTIONS == (
        "Pendente",
        "Manter",
        "Remover / Desativar",
        "Otimizar / Modernizar",
    )
    assert PRIORITY_RANK[PRIORITY_P1] > PRIORITY_RANK[PRIORITY_P4]
    assert RISK_RANK[RISK_CRITICAL] > RISK_RANK[RISK_LOW]
    assert IMPACT_RANK[IMPACT_HIGH] == 3
    assert USAGE_REMOVE_CONFIRMED in USAGE_STATUS_ORDER
    assert USAGE_GOVERNANCE in USAGE_STATUS_ORDER
    assert USAGE_ACTIVE_HEALTHY in USAGE_STATUS_ORDER


def test_consolidated_record_defaults_and_report_display_title():
    rec = ConsolidatedResourceRecord(
        resource_id="i-123",
        resource_name="app-web",
        arn="arn:aws:ec2:us-east-1:123456789012:instance/i-123",
        service="ec2",
        resource_type="ec2:instance",
        region="us-east-1",
        macro_domain="Aplicação",
        inferred_app="Canais Digitais",
        squad="Squad Canais",
        owner="lead@corp.com",
        app_criticality="Alta",
        architecture_layer="Computação & Lógica",
        usage_status=USAGE_ACTIVE_HEALTHY,
        priority=PRIORITY_P4,
        risk_level=RISK_LOW,
        impact_level="Baixo",
        recommended_action="Manter em Operação",
        evidence_summary="Ativo associado",
        playbook_ref="-",
    )
    assert rec.default_validated == "Não"
    assert rec.default_decision == "Pendente"
    assert rec.monthly_savings_usd == 0.0
    assert rec.has_orphan_risk_overlap is False

    report_custom = ConsolidatedReportResult(
        account_id="123456789012",
        account_name="multicanais-dev",
        account_display="Conta multicanais-dev (123456789012)",
        generated_at="2026-11-23 16:00",
        pla_included=True,
        total_canonical_resources=10,
        governance_resources_count=2,
        actionable_control_count=8,
    )
    assert report_custom.display_title == "Conta multicanais-dev (123456789012)"

    report_fallback = ConsolidatedReportResult(
        account_id="123456789012",
        account_name="multicanais-dev",
        account_display=None,
        generated_at="2026-11-23 16:00",
        pla_included=False,
        total_canonical_resources=1,
        governance_resources_count=0,
        actionable_control_count=1,
    )
    assert report_fallback.display_title == "Conta multicanais-dev (123456789012)"

    rec_item = ConsolidatedRecommendation(
        rec_id="REC-001",
        title="Descomissionar Órfãos",
        theme="Higienização & Descarte",
        priority=PRIORITY_P1,
        risk_level=RISK_CRITICAL,
        impact_level=IMPACT_HIGH,
        affected_count=1,
        estimated_monthly_savings_usd=25.0,
        estimated_annual_savings_usd=300.0,
        apps_and_squads=["Canais (Squad Canais)"],
        recommended_action="Remover",
        rationale="Órfão confirmado",
        reference_report="relatorio_recursos_orfaos",
        sample_resources=["i-123"],
    )
    assert rec_item.rec_id == "REC-001"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_consolidated_models.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.consolidated_models'`

- [ ] **Step 3: Write minimal implementation in `src/consolidated_models.py`**

```python
# src/consolidated_models.py
"""Modelos e constantes canônicas para o relatório consolidado de discovery e governança."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

USAGE_GOVERNANCE = "Governança Corporativa (Baseline)"
USAGE_REMOVE_CONFIRMED = "Pode Ser Removido (Confirmado Órfão)"
USAGE_REMOVE_CANDIDATE = "Candidato a Remoção / Desativação"
USAGE_ACTIVE_ACTION = "Em Uso - Requer Ação"
USAGE_ACTIVE_HEALTHY = "Em Uso (Saudável)"

USAGE_STATUS_ORDER: Tuple[str, ...] = (
    USAGE_REMOVE_CONFIRMED,
    USAGE_REMOVE_CANDIDATE,
    USAGE_ACTIVE_ACTION,
    USAGE_ACTIVE_HEALTHY,
    USAGE_GOVERNANCE,
)

PRIORITY_P1 = "P1 - Imediata"
PRIORITY_P2 = "P2 - Alta"
PRIORITY_P3 = "P3 - Média"
PRIORITY_P4 = "P4 - Baixa"

PRIORITY_ORDER: Tuple[str, ...] = (
    PRIORITY_P1,
    PRIORITY_P2,
    PRIORITY_P3,
    PRIORITY_P4,
)

PRIORITY_RANK: Dict[str, int] = {
    PRIORITY_P1: 4,
    PRIORITY_P2: 3,
    PRIORITY_P3: 2,
    PRIORITY_P4: 1,
}

RISK_CRITICAL = "Crítico"
RISK_HIGH = "Alto"
RISK_MEDIUM = "Médio"
RISK_LOW = "Baixo"

RISK_ORDER: Tuple[str, ...] = (
    RISK_CRITICAL,
    RISK_HIGH,
    RISK_MEDIUM,
    RISK_LOW,
)

RISK_RANK: Dict[str, int] = {
    RISK_CRITICAL: 4,
    RISK_HIGH: 3,
    RISK_MEDIUM: 2,
    RISK_LOW: 1,
}

IMPACT_HIGH = "Alto"
IMPACT_MEDIUM = "Médio"
IMPACT_LOW = "Baixo"

IMPACT_RANK: Dict[str, int] = {
    IMPACT_HIGH: 3,
    IMPACT_MEDIUM: 2,
    IMPACT_LOW: 1,
}

VALIDATION_OPTIONS: Tuple[str, ...] = ("Sim", "Não")
DECISION_OPTIONS: Tuple[str, ...] = (
    "Pendente",
    "Manter",
    "Remover / Desativar",
    "Otimizar / Modernizar",
)


@dataclass
class ConsolidatedResourceRecord:
    """Visão consolidada por recurso cruzando inventário, topologia, FinOps, órfãos, EOL e PLA."""

    resource_id: str
    resource_name: str
    arn: str
    service: str
    resource_type: str
    region: str
    macro_domain: str
    inferred_app: str
    squad: str
    owner: str
    app_criticality: str
    architecture_layer: str
    usage_status: str
    priority: str
    risk_level: str
    impact_level: str
    recommended_action: str
    evidence_summary: str
    playbook_ref: str
    monthly_savings_usd: float = 0.0
    annual_savings_usd: float = 0.0
    finops_suggestion: str = "-"
    finops_cost_impact: str = "Baixo/Zero"
    is_orphan_confirmed: bool = False
    is_orphan_candidate: bool = False
    orphan_category: str = "-"
    eol_status: str = "-"
    detected_technologies: str = "-"
    recommended_upgrade: str = "-"
    vuln_count: int = 0
    vuln_critical_count: int = 0
    vuln_high_count: int = 0
    vuln_max_severity: str = "-"
    vuln_sla_breached_count: int = 0
    has_orphan_risk_overlap: bool = False
    default_validated: str = "Não"
    default_decision: str = "Pendente"


@dataclass
class ConsolidatedRecommendation:
    """Iniciativa executiva consolidada ordenada por prioridade, risco e impacto financeiro."""

    rec_id: str
    title: str
    theme: str
    priority: str
    risk_level: str
    impact_level: str
    affected_count: int
    estimated_monthly_savings_usd: float
    estimated_annual_savings_usd: float
    apps_and_squads: List[str]
    recommended_action: str
    rationale: str
    reference_report: str
    sample_resources: List[str] = field(default_factory=list)


@dataclass
class ConsolidatedReportResult:
    """Resultado consolidado completo de uma conta AWS."""

    account_id: str
    account_name: Optional[str]
    account_display: Optional[str]
    generated_at: str
    pla_included: bool
    total_canonical_resources: int
    governance_resources_count: int
    actionable_control_count: int
    usage_breakdown: Dict[str, int] = field(default_factory=dict)
    priority_breakdown: Dict[str, int] = field(default_factory=dict)
    risk_breakdown: Dict[str, int] = field(default_factory=dict)
    impact_breakdown: Dict[str, int] = field(default_factory=dict)
    total_monthly_savings_usd: float = 0.0
    total_annual_savings_usd: float = 0.0
    orphan_risk_overlap_count: int = 0
    control_resources: List[ConsolidatedResourceRecord] = field(default_factory=list)
    governance_resources: List[ConsolidatedResourceRecord] = field(default_factory=list)
    recommendations: List[ConsolidatedRecommendation] = field(default_factory=list)
    app_summaries: List[Dict[str, object]] = field(default_factory=list)
    unmatched_pla_assets_count: int = 0

    @property
    def display_title(self) -> str:
        if self.account_display:
            return self.account_display
        if self.account_name and self.account_name != self.account_id:
            return f"Conta {self.account_name} ({self.account_id})"
        return f"Conta {self.account_id}"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_consolidated_models.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add src/consolidated_models.py tests/test_consolidated_models.py
git commit -m "feat(consolidated): add consolidated report models and canonical constants"
```

---

### Task 2: Consolidated Analyzer Engine

**Files:**
- Create: `src/consolidated_analyzer.py`
- Test: `tests/test_consolidated_analyzer.py`

**Interfaces:**
- Consumes:
  - `src.models`: `InventoryReportData`, `ResourceRecord`, `TopologyAnalysisResult`, `FinOpsAnalysisResult`, `OrphanAnalysisResult`, `FinOpsActionItem`
  - `src.modernization_models`: `ModernizationAnalysisResult`, `STATUS_EOL`, `STATUS_EOL_SOON`, `STATUS_UPGRADE_RECOMMENDED`, `STATUS_INVESTIGATE`, `STATUS_PRIORITY_RANK`
  - `src.vulnerability_models`: `VulnerabilityAccountReport`, `severity_rank`
  - `src.consolidated_models`: all constants & dataclasses from Task 1
- Produces:
  - `build_consolidated_report(report_data: InventoryReportData, topology_analysis: TopologyAnalysisResult, finops_analysis: FinOpsAnalysisResult, orphan_analysis: OrphanAnalysisResult, action_plan: List[FinOpsActionItem], modernization_analysis: ModernizationAnalysisResult, vuln_report: Optional[VulnerabilityAccountReport] = None) -> ConsolidatedReportResult`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_consolidated_analyzer.py
from src.consolidated_analyzer import build_consolidated_report
from src.consolidated_models import (
    IMPACT_HIGH,
    IMPACT_LOW,
    IMPACT_MEDIUM,
    PRIORITY_P1,
    PRIORITY_P2,
    PRIORITY_P3,
    PRIORITY_P4,
    RISK_CRITICAL,
    RISK_HIGH,
    RISK_LOW,
    RISK_MEDIUM,
    USAGE_ACTIVE_ACTION,
    USAGE_ACTIVE_HEALTHY,
    USAGE_GOVERNANCE,
    USAGE_REMOVE_CANDIDATE,
    USAGE_REMOVE_CONFIRMED,
)
from src.models import (
    FinOpsActionItem,
    FinOpsAnalysisResult,
    InventoryReportData,
    OrphanAnalysisResult,
    OrphanCandidate,
    ResourceRecord,
    TopologyAnalysisResult,
    TopologyComponent,
    ApplicationTopology,
)
from src.modernization_models import (
    CatalogLoadMetadata,
    ManualInvestigationItem,
    ModernizationAnalysisResult,
    ModernizationFinding,
    STATUS_EOL,
    STATUS_EOL_SOON,
    STATUS_INVESTIGATE,
    STATUS_UP_TO_DATE,
)
from src.vulnerability_models import (
    AssetCorrelationSummary,
    VulnerabilityAccountReport,
    VulnerabilitySummaryMetrics,
)


def _make_base_inputs():
    r_gov = ResourceRecord(
        identifier="AWSControlTowerRole",
        arn="arn:aws:iam::123456789012:role/AWSControlTowerRole",
        resource_type="iam:role",
        region="global",
        aws_account="123456789012",
        service="iam",
        macro_domain="Governança",
        finops_suggestion="Manter (Governança)",
        finops_cost_impact="Baixo/Zero",
    )
    r_orphan_vuln = ResourceRecord(
        identifier="i-orphan-vuln",
        arn="arn:aws:ec2:us-east-1:123456789012:instance/i-orphan-vuln",
        resource_type="ec2:instance",
        region="us-east-1",
        aws_account="123456789012",
        service="ec2",
        resource_name="old-poc-ec2",
        macro_domain="Aplicação",
        inferred_app="Legado",
        finops_suggestion="Investigar (Possível Órfão / Ocioso)",
        finops_cost_impact="Alto",
    )
    r_candidate_net = ResourceRecord(
        identifier="eipalloc-111",
        arn="arn:aws:ec2:us-east-1:123456789012:eip/eipalloc-111",
        resource_type="ec2:elastic-ip",
        region="us-east-1",
        aws_account="123456789012",
        service="ec2",
        resource_name="eip-teste",
        macro_domain="Infraestrutura Compartilhada",
        inferred_app="Não Identificado",
        finops_suggestion="Investigar (Possível Teste / Temporário)",
        finops_cost_impact="Médio",
    )
    r_active_eol = ResourceRecord(
        identifier="canais-db",
        arn="arn:aws:rds:us-east-1:123456789012:db:canais-db",
        resource_type="rds:db",
        region="us-east-1",
        aws_account="123456789012",
        service="rds",
        resource_name="canais-db",
        macro_domain="Aplicação",
        inferred_app="Canais Digitais",
        finops_suggestion="Manter (Em Operação)",
        finops_cost_impact="Alto",
    )
    r_healthy = ResourceRecord(
        identifier="bucket-ok",
        arn="arn:aws:s3:::bucket-ok",
        resource_type="s3:bucket",
        region="us-east-1",
        aws_account="123456789012",
        service="s3",
        resource_name="bucket-ok",
        macro_domain="Aplicação",
        inferred_app="Canais Digitais",
        finops_suggestion="Manter (Em Operação)",
        finops_cost_impact="Baixo/Zero",
    )
    all_res = [r_gov, r_orphan_vuln, r_candidate_net, r_active_eol, r_healthy]

    report_data = InventoryReportData(
        account_id="123456789012",
        total_resources=len(all_res),
        unique_arns=len(all_res),
        regions={"us-east-1": 4, "global": 1},
        services={"ec2": 2, "rds": 1, "s3": 1, "iam": 1},
        macro_domains={"Aplicação": 3, "Infraestrutura Compartilhada": 1, "Governança": 1},
        finops_summary={},
        clusters=[],
        all_resources=all_res,
        account_name="multicanais-dev",
        account_display="Conta multicanais-dev (123456789012)",
    )

    comp_db = TopologyComponent(
        id="canais-db",
        name="canais-db",
        service="rds",
        layer="Banco de Dados & Cache",
        arn=r_active_eol.arn,
        region="us-east-1",
        squad="Squad Canais",
        owner="techlead@corp.com",
        criticality="Crítica",
    )
    comp_s3 = TopologyComponent(
        id="bucket-ok",
        name="bucket-ok",
        service="s3",
        layer="Armazenamento & Apoio",
        arn=r_healthy.arn,
        region="us-east-1",
        squad="Squad Canais",
        owner="techlead@corp.com",
        criticality="Crítica",
    )
    topo = TopologyAnalysisResult(
        account_id="123456789012",
        total_applications=1,
        total_components=2,
        total_connections=0,
        assigned_squads_count=1,
        squad_distribution={"Squad Canais": 2},
        layer_distribution={},
        applications=[
            ApplicationTopology(
                app_name="Canais Digitais",
                slug="canais",
                squad="Squad Canais",
                owner="techlead@corp.com",
                criticality="Crítica",
                description="Core",
                components=[comp_db, comp_s3],
            )
        ],
        shared_infrastructure=[],
        unassigned_components=[],
        account_name="multicanais-dev",
    )

    finops = FinOpsAnalysisResult(
        account_id="123456789012",
        total_opportunities=0,
        immediate_actions_count=0,
        needs_analysis_count=0,
        total_estimated_monthly_savings_usd=0.0,
        pillar_consumption_opportunities=[],
        pillar_rightsizing_opportunities=[],
        pillar_cost_reduction_opportunities=[],
        playbooks=[],
    )

    orphan = OrphanAnalysisResult(
        account_id="123456789012",
        total_candidates=2,
        confirmed_orphans_count=1,
        potential_orphans_count=1,
        total_estimated_monthly_waste_usd=65.0,
        categories_breakdown={
            "Computação": [
                OrphanCandidate(
                    category="Computação",
                    resource_type="ec2:instance",
                    resource_identifier="i-orphan-vuln",
                    resource_name="old-poc-ec2",
                    region="us-east-1",
                    status="[CONFIRMADO ÓRFÃO]",
                    confidence_rationale="Sem uso",
                    estimated_monthly_waste_usd=60.0,
                    playbook_id="PB-1",
                )
            ],
            "Rede": [
                OrphanCandidate(
                    category="Rede",
                    resource_type="ec2:elastic-ip",
                    resource_identifier="eipalloc-111",
                    resource_name="eip-teste",
                    region="us-east-1",
                    status="[CANDIDATO A ÓRFÃO]",
                    confidence_rationale="EIP solto",
                    estimated_monthly_waste_usd=5.0,
                    playbook_id="PB-2",
                )
            ],
        },
        playbooks=[],
    )

    action_plan = [
        FinOpsActionItem(
            resource_id="i-orphan-vuln",
            resource_name="old-poc-ec2",
            service="ec2",
            region="us-east-1",
            inferred_app="Legado",
            category="Órfão Confirmado",
            recommended_action="Descomissionar EC2 Órfã",
            priority="Quick Win (Baixo Esforço)",
            monthly_savings_usd=60.0,
            annual_savings_usd=720.0,
            rationale="Sem uso",
            playbook_command="aws ec2 terminate-instances --instance-ids i-orphan-vuln",
        )
    ]

    mod = ModernizationAnalysisResult(
        account_id="123456789012",
        reference_date="2026-11-23",
        catalog_metadata=CatalogLoadMetadata(source_mode="baseline"),
        findings=[
            ModernizationFinding(
                resource_identifier="canais-db",
                resource_arn=r_active_eol.arn,
                resource_name="canais-db",
                aws_service="rds",
                resource_type="rds:db",
                region="us-east-1",
                inferred_app="Canais Digitais",
                layer="Banco de Dados & Cache",
                product_id="postgresql",
                product_display="PostgreSQL",
                current_version="12.14",
                version_source="Snapshot AWS",
                eol_status=STATUS_EOL,
                eol_date="2024-11-14",
                days_to_eol=-700,
                recommended_version="16",
                recommendation_basis="LTS",
                latest_stable_version="17",
                upgrade_path="12 -> 14 -> 16",
                modernization_notes="EOL expirado",
            ),
            ModernizationFinding(
                resource_identifier="i-orphan-vuln",
                resource_arn=r_orphan_vuln.arn,
                resource_name="old-poc-ec2",
                aws_service="ec2",
                resource_type="ec2:instance",
                region="us-east-1",
                inferred_app="Legado",
                layer="Sistema Operacional",
                product_id="amazon-linux",
                product_display="Amazon Linux",
                current_version="2",
                version_source="PLA",
                eol_status=STATUS_EOL_SOON,
                eol_date="2026-06-30",
                days_to_eol=100,
                recommended_version="2023",
                recommendation_basis="LTS",
                latest_stable_version="2023",
                upgrade_path="AL2 -> AL2023",
                modernization_notes="Órfão",
                is_orphan_candidate=True,
            ),
        ],
        manual_items=[
            ManualInvestigationItem(
                resource_identifier="bucket-ok",
                resource_arn=r_healthy.arn,
                resource_name="bucket-ok",
                aws_service="s3",
                resource_type="s3:bucket",
                region="us-east-1",
                inferred_app="Canais Digitais",
                reason="Ignorar se estático",
                playbook_id="PB-M",
            )
        ],
    )
    # Remove manual_items from bucket-ok so bucket-ok tests HEALTHY cleanly
    mod.manual_items = []

    vuln = VulnerabilityAccountReport(
        account_id="123456789012",
        account_name="multicanais-dev",
        account_display="Conta multicanais-dev (123456789012)",
        metrics=VulnerabilitySummaryMetrics(
            total_vulnerabilities=4,
            open_vulnerabilities=4,
            severity_breakdown={"Crítica": 2, "Alta": 2},
            sla_breached_count=1,
            exposed_vulnerabilities_count=1,
            pentest_exploited_count=0,
            block_eligible_count=0,
            unique_assets_total=2,
            unique_assets_matched=1,
            unique_assets_unmatched=1,
            unique_assets_orphan=1,
            top_vulnerabilities=[],
            top_services=[],
        ),
        asset_summaries=[
            AssetCorrelationSummary(
                asset_key="i-orphan-vuln",
                asset_display_name="old-poc-ec2",
                asset_id_pla="i-orphan-vuln",
                match_status="Matched (ID)",
                matched_resource_id="i-orphan-vuln",
                matched_service="ec2",
                matched_resource_type="ec2:instance",
                matched_region="us-east-1",
                matched_app="Legado",
                is_orphan_candidate=True,
                exposed_asset=True,
                ports=["22"],
                total_vulnerabilities=3,
                max_severity="Crítica",
                critical_count=2,
                high_count=1,
                sla_breached_count=1,
                top_cves=["CVE-2024-0001"],
                support_owner="SRE",
            ),
            AssetCorrelationSummary(
                asset_key="unmatched-host",
                asset_display_name="legacy-onprem",
                asset_id_pla="unmatched-1",
                match_status="Unmatched",
                matched_resource_id="-",
                matched_service="-",
                matched_resource_type="-",
                matched_region="-",
                matched_app="-",
                is_orphan_candidate=False,
                exposed_asset=False,
                ports=[],
                total_vulnerabilities=1,
                max_severity="Alta",
                critical_count=0,
                high_count=1,
                sla_breached_count=0,
                top_cves=[],
                support_owner="-",
            ),
        ],
        correlated_records=[],
        original_headers=[],
    )
    return report_data, topo, finops, orphan, action_plan, mod, vuln


def test_build_consolidated_report_with_pla_and_precedence():
    report_data, topo, finops, orphan, action_plan, mod, vuln = _make_base_inputs()
    res = build_consolidated_report(
        report_data=report_data,
        topology_analysis=topo,
        finops_analysis=finops,
        orphan_analysis=orphan,
        action_plan=action_plan,
        modernization_analysis=mod,
        vuln_report=vuln,
    )

    assert res.pla_included is True
    assert res.total_canonical_resources == 5
    assert res.governance_resources_count == 1
    assert res.actionable_control_count == 4
    assert res.unmatched_pla_assets_count == 1
    assert res.orphan_risk_overlap_count == 1
    # Savings must NOT double count i-orphan-vuln ($60) + eipalloc-111 ($5) = $65
    assert res.total_monthly_savings_usd == 65.0
    assert res.total_annual_savings_usd == 780.0

    by_id = {r.resource_id: r for r in res.control_resources}
    assert "AWSControlTowerRole" not in by_id
    assert res.governance_resources[0].usage_status == USAGE_GOVERNANCE

    # 1. Orphan + Critical PLA -> Remove Confirmed, Critical Risk, High Impact, P1, non-contradictory action
    ov = by_id["i-orphan-vuln"]
    assert ov.usage_status == USAGE_REMOVE_CONFIRMED
    assert ov.risk_level == RISK_CRITICAL
    assert ov.impact_level == IMPACT_HIGH
    assert ov.priority == PRIORITY_P1
    assert ov.has_orphan_risk_overlap is True
    assert "Descomissionamento Imediato" in ov.recommended_action

    # 2. Candidate EIP (network surface orphan) -> Remove Candidate, High Risk, P2
    eip = by_id["eipalloc-111"]
    assert eip.usage_status == USAGE_REMOVE_CANDIDATE
    assert eip.risk_level == RISK_HIGH
    assert eip.impact_level == IMPACT_MEDIUM
    assert eip.priority == PRIORITY_P2

    # 3. Active RDS with EOL on Critical App -> Em Uso - Requer Ação, Critical Risk, P1, Squad Canais
    db = by_id["canais-db"]
    assert db.usage_status == USAGE_ACTIVE_ACTION
    assert db.squad == "Squad Canais"
    assert db.owner == "techlead@corp.com"
    assert db.risk_level == RISK_CRITICAL
    assert db.priority == PRIORITY_P1

    # 4. Healthy S3 bucket -> Em Uso (Saudável), Low Risk, Low Impact, P4
    s3 = by_id["bucket-ok"]
    assert s3.usage_status == USAGE_ACTIVE_HEALTHY
    assert s3.risk_level == RISK_LOW
    assert s3.impact_level == IMPACT_LOW
    assert s3.priority == PRIORITY_P4

    # Consolidated recommendations sorted P1 first
    assert len(res.recommendations) >= 2
    assert res.recommendations[0].priority == PRIORITY_P1
    assert any(app["app_name"] == "Canais Digitais" for app in res.app_summaries)


def test_build_consolidated_report_without_pla_graceful():
    report_data, topo, finops, orphan, action_plan, mod, _ = _make_base_inputs()
    res = build_consolidated_report(
        report_data=report_data,
        topology_analysis=topo,
        finops_analysis=finops,
        orphan_analysis=orphan,
        action_plan=action_plan,
        modernization_analysis=mod,
        vuln_report=None,
    )

    assert res.pla_included is False
    assert res.unmatched_pla_assets_count == 0
    by_id = {r.resource_id: r for r in res.control_resources}
    # Without PLA, i-orphan-vuln only has EOL_SOON + confirmed orphan ($60 -> High impact, P1)
    ov = by_id["i-orphan-vuln"]
    assert ov.vuln_count == 0
    assert ov.vuln_max_severity == "-"
    assert ov.priority == PRIORITY_P1
    assert res.usage_breakdown[USAGE_REMOVE_CONFIRMED] == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_consolidated_analyzer.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.consolidated_analyzer'`

- [ ] **Step 3: Write implementation in `src/consolidated_analyzer.py`**

```python
# src/consolidated_analyzer.py
"""Consolidador multi-fonte de discovery, uso vs. remoção e priorização por risco e impacto."""

from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from src.consolidated_models import (
    IMPACT_HIGH,
    IMPACT_LOW,
    IMPACT_MEDIUM,
    IMPACT_RANK,
    PRIORITY_P1,
    PRIORITY_P2,
    PRIORITY_P3,
    PRIORITY_P4,
    PRIORITY_RANK,
    RISK_CRITICAL,
    RISK_HIGH,
    RISK_LOW,
    RISK_MEDIUM,
    RISK_RANK,
    USAGE_ACTIVE_ACTION,
    USAGE_ACTIVE_HEALTHY,
    USAGE_GOVERNANCE,
    USAGE_REMOVE_CANDIDATE,
    USAGE_REMOVE_CONFIRMED,
    ConsolidatedRecommendation,
    ConsolidatedReportResult,
    ConsolidatedResourceRecord,
)
from src.models import (
    FinOpsActionItem,
    FinOpsAnalysisResult,
    InventoryReportData,
    OrphanAnalysisResult,
    OrphanCandidate,
    ResourceRecord,
    TopologyAnalysisResult,
    TopologyComponent,
)
from src.modernization_models import (
    STATUS_EOL,
    STATUS_EOL_SOON,
    STATUS_INVESTIGATE,
    STATUS_PRIORITY_RANK,
    STATUS_UPGRADE_RECOMMENDED,
    ModernizationAnalysisResult,
    ModernizationFinding,
)
from src.vulnerability_models import (
    AssetCorrelationSummary,
    VulnerabilityAccountReport,
    severity_rank,
)

NETWORK_SURFACE_SERVICES = {"elasticloadbalancing", "elasticache", "memorydb", "iam"}


def _is_valid_key(value: Optional[str]) -> bool:
    return bool(value and value.strip() and value.strip() != "-")


def _index_topology(
    topology_analysis: TopologyAnalysisResult,
) -> Dict[str, TopologyComponent]:
    index: Dict[str, TopologyComponent] = {}
    all_comps: List[TopologyComponent] = []
    for app in topology_analysis.applications:
        all_comps.extend(app.components)
    all_comps.extend(topology_analysis.shared_infrastructure)
    all_comps.extend(topology_analysis.unassigned_components)

    for comp in all_comps:
        if _is_valid_key(comp.arn):
            index[comp.arn] = comp
        if _is_valid_key(comp.id):
            index.setdefault(comp.id, comp)
    return index


def _index_orphans(
    orphan_analysis: OrphanAnalysisResult,
) -> Dict[str, OrphanCandidate]:
    index: Dict[str, OrphanCandidate] = {}
    for candidates in orphan_analysis.categories_breakdown.values():
        for cand in candidates:
            if _is_valid_key(cand.resource_identifier):
                index[cand.resource_identifier] = cand
    return index


def _index_action_plan(
    action_plan: List[FinOpsActionItem],
) -> Dict[str, List[FinOpsActionItem]]:
    index: Dict[str, List[FinOpsActionItem]] = defaultdict(list)
    for item in action_plan:
        if _is_valid_key(item.resource_id):
            index[item.resource_id].append(item)
    return index


def _index_modernization(
    modernization_analysis: ModernizationAnalysisResult,
) -> Tuple[Dict[str, List[ModernizationFinding]], Dict[str, str]]:
    findings_idx: Dict[str, List[ModernizationFinding]] = defaultdict(list)
    for f in modernization_analysis.findings:
        if _is_valid_key(f.resource_arn):
            findings_idx[f.resource_arn].append(f)
        elif _is_valid_key(f.resource_identifier):
            findings_idx[f.resource_identifier].append(f)

    manual_idx: Dict[str, str] = {}
    for m in modernization_analysis.manual_items:
        key = m.resource_arn if _is_valid_key(m.resource_arn) else m.resource_identifier
        if _is_valid_key(key):
            manual_idx[key] = m.reason
    return findings_idx, manual_idx


def _index_vulnerabilities(
    vuln_report: Optional[VulnerabilityAccountReport],
) -> Tuple[Dict[str, List[AssetCorrelationSummary]], int]:
    if vuln_report is None:
        return {}, 0
    matched_idx: Dict[str, List[AssetCorrelationSummary]] = defaultdict(list)
    unmatched_count = 0
    for asset in vuln_report.asset_summaries:
        if asset.match_status == "Unmatched" or not _is_valid_key(asset.matched_resource_id):
            unmatched_count += 1
        else:
            matched_idx[asset.matched_resource_id].append(asset)
    return matched_idx, unmatched_count


def _is_network_surface_resource(rec: ResourceRecord) -> bool:
    svc = (rec.service or "").lower()
    rtype = (rec.resource_type or "").lower()
    if svc in NETWORK_SURFACE_SERVICES:
        return True
    return rtype in {"ec2:elastic-ip", "ec2:security-group", "ec2:network-interface"}


def _classify_usage_status(
    rec: ResourceRecord,
    orphan_cand: Optional[OrphanCandidate],
    action_items: List[FinOpsActionItem],
    eol_status: str,
    vuln_count: int,
    vuln_max_sev: str,
) -> str:
    if rec.macro_domain == "Governança":
        return USAGE_GOVERNANCE

    if orphan_cand is not None:
        status_upper = orphan_cand.status.upper()
        if "CONFIRMADO" in status_upper:
            return USAGE_REMOVE_CONFIRMED
        return USAGE_REMOVE_CANDIDATE

    sugg_lower = (rec.finops_suggestion or "").lower()
    if any(tok in sugg_lower for tok in ("órfão", "orfao", "teste", "temporário", "temporario")):
        return USAGE_REMOVE_CANDIDATE

    actionable_eol = eol_status in {
        STATUS_EOL,
        STATUS_EOL_SOON,
        STATUS_UPGRADE_RECOMMENDED,
        STATUS_INVESTIGATE,
    }
    actionable_vuln = vuln_count > 0 and severity_rank(vuln_max_sev) >= severity_rank("Média")
    if action_items or actionable_eol or actionable_vuln:
        return USAGE_ACTIVE_ACTION

    return USAGE_ACTIVE_HEALTHY


def _compute_risk_level(
    rec: ResourceRecord,
    usage_status: str,
    app_criticality: str,
    eol_status: str,
    vuln_critical: int,
    vuln_high: int,
    vuln_max_sev: str,
) -> str:
    if usage_status == USAGE_GOVERNANCE:
        return RISK_LOW

    crit_app = any(tok in (app_criticality or "").lower() for tok in ("alta", "crítica", "critica", "tier 1"))

    if vuln_critical > 0 or (eol_status == STATUS_EOL and crit_app):
        return RISK_CRITICAL

    is_orphan_group = usage_status in {USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE}
    if (
        vuln_high > 0
        or eol_status == STATUS_EOL
        or (eol_status == STATUS_EOL_SOON and crit_app)
        or (is_orphan_group and _is_network_surface_resource(rec))
    ):
        return RISK_HIGH

    if (
        severity_rank(vuln_max_sev) >= severity_rank("Média")
        or eol_status in {STATUS_EOL_SOON, STATUS_UPGRADE_RECOMMENDED, STATUS_INVESTIGATE}
        or is_orphan_group
    ):
        return RISK_MEDIUM

    return RISK_LOW


def _compute_impact_level(
    usage_status: str,
    monthly_savings_usd: float,
    finops_cost_impact: str,
    app_criticality: str,
) -> str:
    if usage_status == USAGE_GOVERNANCE:
        return IMPACT_LOW

    crit_app = any(tok in (app_criticality or "").lower() for tok in ("alta", "crítica", "critica", "tier 1"))
    cost_lower = (finops_cost_impact or "").lower()

    if monthly_savings_usd >= 50.0 or cost_lower == "alto" or (crit_app and usage_status != USAGE_ACTIVE_HEALTHY):
        return IMPACT_HIGH
    if (
        monthly_savings_usd >= 10.0
        or cost_lower in {"médio", "medio"}
        or usage_status in {USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE, USAGE_ACTIVE_ACTION}
    ):
        return IMPACT_MEDIUM
    return IMPACT_LOW


def _compute_priority(
    usage_status: str,
    risk_level: str,
    impact_level: str,
    has_orphan_risk_overlap: bool,
) -> str:
    if usage_status in {USAGE_GOVERNANCE, USAGE_ACTIVE_HEALTHY}:
        return PRIORITY_P4
    if (
        risk_level == RISK_CRITICAL
        or has_orphan_risk_overlap
        or (usage_status == USAGE_REMOVE_CONFIRMED and impact_level in {IMPACT_HIGH, IMPACT_MEDIUM})
    ):
        return PRIORITY_P1
    if risk_level == RISK_HIGH or impact_level == IMPACT_HIGH:
        return PRIORITY_P2
    if risk_level == RISK_MEDIUM or impact_level == IMPACT_MEDIUM:
        return PRIORITY_P3
    return PRIORITY_P4


def _build_action_and_evidence(
    usage_status: str,
    has_orphan_risk_overlap: bool,
    orphan_cand: Optional[OrphanCandidate],
    action_items: List[FinOpsActionItem],
    eol_status: str,
    recommended_upgrade: str,
    vuln_count: int,
    vuln_max_sev: str,
    finops_rationale: str,
) -> Tuple[str, str, str]:
    evidences: List[str] = []
    playbooks: List[str] = []

    if orphan_cand is not None:
        evidences.append(f"{orphan_cand.status} ({orphan_cand.category})")
        if orphan_cand.playbook_id:
            playbooks.append(orphan_cand.playbook_id)
    if action_items:
        evidences.append("; ".join(dict.fromkeys(i.recommended_action for i in action_items)))
    if eol_status != "-":
        evidences.append(f"EOL: {eol_status}" + (f" -> {recommended_upgrade}" if recommended_upgrade != "-" else ""))
    if vuln_count > 0:
        evidences.append(f"PLA: {vuln_count} vuln(s) (máx: {vuln_max_sev})")

    if not evidences and finops_rationale:
        evidences.append(finops_rationale)

    if usage_status == USAGE_GOVERNANCE:
        return "Manter (Controle Mandatório de Governança)", "; ".join(evidences), "-"

    if usage_status in {USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE}:
        if has_orphan_risk_overlap:
            action = "Validar Descomissionamento Imediato (Elimina Custo + Risco antes de patch/upgrade)"
        elif usage_status == USAGE_REMOVE_CONFIRMED:
            action = action_items[0].recommended_action if action_items else "Excluir / Liberar Recurso Órfão"
        else:
            action = "Validar Ociosidade com Equipe / Remover se não utilizado"
        return action, "; ".join(evidences), ", ".join(playbooks) if playbooks else "-"

    if usage_status == USAGE_ACTIVE_ACTION:
        actions: List[str] = []
        if vuln_count > 0 and severity_rank(vuln_max_sev) >= severity_rank("Média"):
            actions.append(f"Remediar Vuln. PLA ({vuln_max_sev})")
        if eol_status in {STATUS_EOL, STATUS_EOL_SOON, STATUS_UPGRADE_RECOMMENDED}:
            target = f" para {recommended_upgrade}" if recommended_upgrade != "-" else ""
            actions.append(f"Atualizar/Modernizar{target}")
        elif eol_status == STATUS_INVESTIGATE:
            actions.append("Inventariar versão (SO/Runtime)")
        if action_items:
            actions.append(action_items[0].recommended_action)
        return " + ".join(dict.fromkeys(actions)), "; ".join(evidences), ", ".join(playbooks) if playbooks else "-"

    return "Manter em Operação (Monitoramento Contínuo)", "; ".join(evidences) or "Em operação regular", "-"


def _classify_recommendation_theme(rec: ConsolidatedResourceRecord) -> Tuple[str, str, str]:
    if rec.has_orphan_risk_overlap:
        return (
            "Higienização & Segurança (Sobreposição)",
            "Descomissionar ativos órfãos com exposição de vulnerabilidade/EOL",
            "relatorio_recursos_orfaos + relatorio_vulnerabilidades + relatorio_modernizacao",
        )
    if rec.usage_status == USAGE_REMOVE_CONFIRMED:
        return (
            "Higienização & Descarte",
            f"Remover órfãos confirmados ({rec.orphan_category})",
            "relatorio_recursos_orfaos + plano_acao_finops",
        )
    if rec.usage_status == USAGE_REMOVE_CANDIDATE:
        return (
            "Higienização & Descarte",
            "Validar e descomissionar candidatos a órfão / teste",
            "relatorio_recursos_orfaos + relatorio_oportunidades_finops",
        )
    if rec.vuln_critical_count > 0 or rec.vuln_high_count > 0:
        return (
            "Segurança & Vulnerabilidades",
            "Remediar vulnerabilidades Críticas/Altas (PLA) em ativos em uso",
            "relatorio_vulnerabilidades",
        )
    if rec.eol_status in {STATUS_EOL, STATUS_EOL_SOON, STATUS_UPGRADE_RECOMMENDED, STATUS_INVESTIGATE}:
        return (
            "Modernização & EOL",
            f"Tratar defasagem tecnológica ({rec.eol_status})",
            "relatorio_modernizacao",
        )
    return (
        "Otimização FinOps",
        rec.recommended_action,
        "relatorio_oportunidades_finops + plano_acao_finops",
    )


def _build_recommendations(
    control_resources: List[ConsolidatedResourceRecord],
) -> List[ConsolidatedRecommendation]:
    grouped: Dict[Tuple[str, str], List[ConsolidatedResourceRecord]] = defaultdict(list)
    ref_map: Dict[Tuple[str, str], str] = {}

    for rec in control_resources:
        if rec.usage_status in {USAGE_ACTIVE_HEALTHY, USAGE_GOVERNANCE}:
            continue
        theme, title, ref_report = _classify_recommendation_theme(rec)
        key = (theme, title)
        grouped[key].append(rec)
        ref_map[key] = ref_report

    unsorted: List[ConsolidatedRecommendation] = []
    for (theme, title), items in grouped.items():
        best_priority = max(items, key=lambda r: PRIORITY_RANK[r.priority]).priority
        best_risk = max(items, key=lambda r: RISK_RANK[r.risk_level]).risk_level
        best_impact = max(items, key=lambda r: IMPACT_RANK[r.impact_level]).impact_level
        monthly = round(sum(r.monthly_savings_usd for r in items), 2)
        annual = round(sum(r.annual_savings_usd for r in items), 2)
        apps_squads = sorted({f"{r.inferred_app} ({r.squad})" for r in items})
        samples = [r.resource_id for r in items[:5]]
        actions = list(dict.fromkeys(r.recommended_action for r in items))

        unsorted.append(
            ConsolidatedRecommendation(
                rec_id="REC-TMP",
                title=title,
                theme=theme,
                priority=best_priority,
                risk_level=best_risk,
                impact_level=best_impact,
                affected_count=len(items),
                estimated_monthly_savings_usd=monthly,
                estimated_annual_savings_usd=annual,
                apps_and_squads=apps_squads,
                recommended_action=actions[0] if len(actions) == 1 else " | ".join(actions[:3]),
                rationale=f"Consolida {len(items)} recurso(s) priorizados pela combinação de risco {best_risk} e impacto {best_impact}.",
                reference_report=ref_map[(theme, title)],
                sample_resources=samples,
            )
        )

    unsorted.sort(
        key=lambda r: (
            -PRIORITY_RANK[r.priority],
            -RISK_RANK[r.risk_level],
            -r.estimated_monthly_savings_usd,
            -r.affected_count,
            r.title,
        )
    )
    for idx, rec in enumerate(unsorted, start=1):
        rec.rec_id = f"REC-{idx:03d}"
    return unsorted


def _build_app_summaries(
    control_resources: List[ConsolidatedResourceRecord],
) -> List[Dict[str, object]]:
    by_app: Dict[str, List[ConsolidatedResourceRecord]] = defaultdict(list)
    for rec in control_resources:
        by_app[rec.inferred_app or "Não Identificado"].append(rec)

    summaries: List[Dict[str, object]] = []
    for app_name, items in by_app.items():
        in_use_count = sum(1 for r in items if r.usage_status in {USAGE_ACTIVE_HEALTHY, USAGE_ACTIVE_ACTION})
        action_count = sum(1 for r in items if r.usage_status == USAGE_ACTIVE_ACTION)
        remove_count = sum(1 for r in items if r.usage_status in {USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE})
        max_risk = max(items, key=lambda r: RISK_RANK[r.risk_level]).risk_level
        savings = round(sum(r.monthly_savings_usd for r in items), 2)
        squads = sorted({r.squad for r in items if r.squad != "Não Atribuído"})
        owners = sorted({r.owner for r in items if r.owner and r.owner != "-"})
        criticalities = sorted({r.app_criticality for r in items if r.app_criticality != "Padrão"})

        summaries.append(
            {
                "app_name": app_name,
                "squad": ", ".join(squads) if squads else "Não Atribuído",
                "owner": ", ".join(owners) if owners else "-",
                "criticality": criticalities[0] if criticalities else "Padrão",
                "total_count": len(items),
                "in_use_count": in_use_count,
                "action_required_count": action_count,
                "remove_candidate_count": remove_count,
                "max_risk": max_risk,
                "monthly_savings_usd": savings,
            }
        )

    summaries.sort(
        key=lambda s: (
            -RISK_RANK[str(s["max_risk"])],
            -float(s["monthly_savings_usd"]),
            -int(s["total_count"]),
            str(s["app_name"]),
        )
    )
    return summaries


def build_consolidated_report(
    report_data: InventoryReportData,
    topology_analysis: TopologyAnalysisResult,
    finops_analysis: FinOpsAnalysisResult,
    orphan_analysis: OrphanAnalysisResult,
    action_plan: List[FinOpsActionItem],
    modernization_analysis: ModernizationAnalysisResult,
    vuln_report: Optional[VulnerabilityAccountReport] = None,
) -> ConsolidatedReportResult:
    """Consolida todas as frentes de análise em uma visão única por conta AWS."""
    topo_idx = _index_topology(topology_analysis)
    orphan_idx = _index_orphans(orphan_analysis)
    action_idx = _index_action_plan(action_plan)
    mod_findings_idx, mod_manual_idx = _index_modernization(modernization_analysis)
    vuln_idx, unmatched_pla = _index_vulnerabilities(vuln_report)

    control_resources: List[ConsolidatedResourceRecord] = []
    governance_resources: List[ConsolidatedResourceRecord] = []

    for rec in report_data.all_resources:
        comp = topo_idx.get(rec.arn) or topo_idx.get(rec.identifier)
        squad = comp.squad if comp and comp.squad else "Não Atribuído"
        owner = comp.owner if comp and comp.owner else "-"
        app_crit = comp.criticality if comp and comp.criticality else "Padrão"
        arch_layer = comp.layer if comp and comp.layer else "-"

        orphan_cand = orphan_idx.get(rec.identifier)
        act_items = action_idx.get(rec.identifier, [])

        # Deduplicated savings: ActionPlan already incorporates OrphanAnalysis items
        if act_items:
            monthly_sav = round(sum(i.monthly_savings_usd for i in act_items), 2)
            annual_sav = round(sum(i.annual_savings_usd for i in act_items), 2)
        elif orphan_cand is not None:
            monthly_sav = round(float(orphan_cand.estimated_monthly_waste_usd or 0.0), 2)
            annual_sav = round(monthly_sav * 12.0, 2)
        else:
            monthly_sav = 0.0
            annual_sav = 0.0

        mod_findings = mod_findings_idx.get(rec.arn) or mod_findings_idx.get(rec.identifier) or []
        if mod_findings:
            worst = max(mod_findings, key=lambda f: STATUS_PRIORITY_RANK.get(f.eol_status, 0))
            eol_status = worst.eol_status
            detected_tech = ", ".join(dict.fromkeys(f"{f.product_display} {f.current_version}".strip() for f in mod_findings))
            rec_upgrade = worst.recommended_version or "-"
        elif (rec.arn in mod_manual_idx) or (rec.identifier in mod_manual_idx):
            eol_status = STATUS_INVESTIGATE
            detected_tech = "Não inferida"
            rec_upgrade = "Inventariar"
        else:
            eol_status = "-"
            detected_tech = "-"
            rec_upgrade = "-"

        vuln_assets = vuln_idx.get(rec.identifier, [])
        if vuln_assets:
            vuln_count = sum(a.total_vulnerabilities for a in vuln_assets)
            vuln_crit = sum(a.critical_count for a in vuln_assets)
            vuln_high = sum(a.high_count for a in vuln_assets)
            vuln_sla = sum(a.sla_breached_count for a in vuln_assets)
            vuln_max = max(vuln_assets, key=lambda a: severity_rank(a.max_severity)).max_severity
        else:
            vuln_count = vuln_crit = vuln_high = vuln_sla = 0
            vuln_max = "-"

        usage_status = _classify_usage_status(
            rec=rec,
            orphan_cand=orphan_cand,
            action_items=act_items,
            eol_status=eol_status,
            vuln_count=vuln_count,
            vuln_max_sev=vuln_max,
        )

        is_orphan_group = usage_status in {USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE}
        has_overlap = is_orphan_group and (
            vuln_crit > 0 or vuln_high > 0 or eol_status in {STATUS_EOL, STATUS_EOL_SOON}
        )

        risk_level = _compute_risk_level(
            rec=rec,
            usage_status=usage_status,
            app_criticality=app_crit,
            eol_status=eol_status,
            vuln_critical=vuln_crit,
            vuln_high=vuln_high,
            vuln_max_sev=vuln_max,
        )
        impact_level = _compute_impact_level(
            usage_status=usage_status,
            monthly_savings_usd=monthly_sav,
            finops_cost_impact=rec.finops_cost_impact,
            app_criticality=app_crit,
        )
        priority = _compute_priority(
            usage_status=usage_status,
            risk_level=risk_level,
            impact_level=impact_level,
            has_orphan_risk_overlap=has_overlap,
        )

        action_txt, evidence_txt, pb_ref = _build_action_and_evidence(
            usage_status=usage_status,
            has_orphan_risk_overlap=has_overlap,
            orphan_cand=orphan_cand,
            action_items=act_items,
            eol_status=eol_status,
            recommended_upgrade=rec_upgrade,
            vuln_count=vuln_count,
            vuln_max_sev=vuln_max,
            finops_rationale=rec.finops_rationale,
        )

        cons_rec = ConsolidatedResourceRecord(
            resource_id=rec.identifier,
            resource_name=rec.resource_name or rec.identifier,
            arn=rec.arn,
            service=rec.service,
            resource_type=rec.resource_type,
            region=rec.region,
            macro_domain=rec.macro_domain,
            inferred_app=rec.inferred_app,
            squad=squad,
            owner=owner,
            app_criticality=app_crit,
            architecture_layer=arch_layer,
            usage_status=usage_status,
            priority=priority,
            risk_level=risk_level,
            impact_level=impact_level,
            recommended_action=action_txt,
            evidence_summary=evidence_txt,
            playbook_ref=pb_ref,
            monthly_savings_usd=monthly_sav,
            annual_savings_usd=annual_sav,
            finops_suggestion=rec.finops_suggestion,
            finops_cost_impact=rec.finops_cost_impact,
            is_orphan_confirmed=(usage_status == USAGE_REMOVE_CONFIRMED),
            is_orphan_candidate=(usage_status == USAGE_REMOVE_CANDIDATE),
            orphan_category=orphan_cand.category if orphan_cand else "-",
            eol_status=eol_status,
            detected_technologies=detected_tech,
            recommended_upgrade=rec_upgrade,
            vuln_count=vuln_count,
            vuln_critical_count=vuln_crit,
            vuln_high_count=vuln_high,
            vuln_max_severity=vuln_max,
            vuln_sla_breached_count=vuln_sla,
            has_orphan_risk_overlap=has_overlap,
        )

        if usage_status == USAGE_GOVERNANCE:
            governance_resources.append(cons_rec)
        else:
            control_resources.append(cons_rec)

    control_resources.sort(
        key=lambda r: (
            -PRIORITY_RANK[r.priority],
            -RISK_RANK[r.risk_level],
            -r.monthly_savings_usd,
            r.inferred_app,
            r.resource_id,
        )
    )
    governance_resources.sort(key=lambda r: (r.service, r.resource_id))

    usage_breakdown: Dict[str, int] = defaultdict(int)
    priority_breakdown: Dict[str, int] = defaultdict(int)
    risk_breakdown: Dict[str, int] = defaultdict(int)
    impact_breakdown: Dict[str, int] = defaultdict(int)

    for r in control_resources + governance_resources:
        usage_breakdown[r.usage_status] += 1
        priority_breakdown[r.priority] += 1
        risk_breakdown[r.risk_level] += 1
        impact_breakdown[r.impact_level] += 1

    recommendations = _build_recommendations(control_resources)
    app_summaries = _build_app_summaries(control_resources)

    total_monthly = round(sum(r.monthly_savings_usd for r in control_resources), 2)
    total_annual = round(sum(r.annual_savings_usd for r in control_resources), 2)
    overlap_count = sum(1 for r in control_resources if r.has_orphan_risk_overlap)

    return ConsolidatedReportResult(
        account_id=report_data.account_id,
        account_name=report_data.account_name,
        account_display=report_data.account_display,
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        pla_included=(vuln_report is not None),
        total_canonical_resources=len(report_data.all_resources),
        governance_resources_count=len(governance_resources),
        actionable_control_count=len(control_resources),
        usage_breakdown=dict(usage_breakdown),
        priority_breakdown=dict(priority_breakdown),
        risk_breakdown=dict(risk_breakdown),
        impact_breakdown=dict(impact_breakdown),
        total_monthly_savings_usd=total_monthly,
        total_annual_savings_usd=total_annual,
        orphan_risk_overlap_count=overlap_count,
        control_resources=control_resources,
        governance_resources=governance_resources,
        recommendations=recommendations,
        app_summaries=app_summaries,
        unmatched_pla_assets_count=unmatched_pla,
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_consolidated_analyzer.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add src/consolidated_analyzer.py tests/test_consolidated_analyzer.py
git commit -m "feat(consolidated): implement multi-source discovery consolidation analyzer"
```

---

### Task 3: Consolidated Markdown Executive Report Exporter

**Files:**
- Create: `src/exporters/consolidated_report.py`
- Create: `tests/test_consolidated_exporters.py`

**Interfaces:**
- Consumes: `src.consolidated_models.ConsolidatedReportResult` and canonical constants
- Produces: `export_consolidated_report_markdown(result: ConsolidatedReportResult, output_path: str) -> None`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_consolidated_exporters.py
from pathlib import Path
from src.consolidated_analyzer import build_consolidated_report
from src.exporters.consolidated_report import export_consolidated_report_markdown
from tests.test_consolidated_analyzer import _make_base_inputs


def test_export_consolidated_report_markdown_with_and_without_pla(tmp_path: Path):
    report_data, topo, finops, orphan, action_plan, mod, vuln = _make_base_inputs()
    res_pla = build_consolidated_report(
        report_data, topo, finops, orphan, action_plan, mod, vuln_report=vuln
    )
    out_pla = tmp_path / "relatorio_consolidado_dev.md"
    export_consolidated_report_markdown(res_pla, str(out_pla))
    text = out_pla.read_text(encoding="utf-8")

    assert "Relatório Executivo Consolidado de Discovery" in text
    assert "Scorecard Executivo Consolidado" in text
    assert "Separação: O Que Está em Uso vs. O Que Pode Ser Removido" in text
    assert "Recomendações Consolidadas por Prioridade, Risco e Impacto" in text
    assert "Guia de Governança e Referências aos Relatórios Especialistas" in text
    assert "i-orphan-vuln" in text
    assert "canais-db" in text
    assert "REC-001" in text
    assert "PLA incluída" in text

    res_no_pla = build_consolidated_report(
        report_data, topo, finops, orphan, action_plan, mod, vuln_report=None
    )
    out_no_pla = tmp_path / "relatorio_consolidado_no_pla.md"
    export_consolidated_report_markdown(res_no_pla, str(out_no_pla))
    text_no_pla = out_no_pla.read_text(encoding="utf-8")
    assert "PLA não informado nesta execução" in text_no_pla
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_consolidated_exporters.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.exporters.consolidated_report'`

- [ ] **Step 3: Write implementation in `src/exporters/consolidated_report.py`**

```python
# src/exporters/consolidated_report.py
"""Exportador do Relatório Executivo Consolidado de Discovery em Markdown."""

import os
from collections import Counter

from src.consolidated_models import (
    PRIORITY_P1,
    PRIORITY_P2,
    USAGE_ACTIVE_ACTION,
    USAGE_ACTIVE_HEALTHY,
    USAGE_GOVERNANCE,
    USAGE_REMOVE_CANDIDATE,
    USAGE_REMOVE_CONFIRMED,
    ConsolidatedReportResult,
)


def _escape_md_cell(value: object) -> str:
    text = str(value if value is not None else "-")
    text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    return text.replace("|", "\\|")


def export_consolidated_report_markdown(result: ConsolidatedReportResult, output_path: str) -> None:
    """Exporta o relatório executivo consolidado de discovery, uso vs. remoção e recomendações."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    pla_label = (
        f"PLA incluída ({result.unmatched_pla_assets_count} ativo(s) PLA sem match no inventário)"
        if result.pla_included
        else "PLA não informado nesta execução"
    )

    md = []
    md.append(f"# Relatório Executivo Consolidado de Discovery & Governança — {result.display_title}\n")
    md.append(
        "> **Objetivo:** Documentar os achados consolidados do *discovery* AWS, separar recursos **em uso** "
        "daqueles **elegíveis para remoção/desativação**, e priorizar ações por **Prioridade, Risco e Impacto** "
        "com apoio da planilha de controle por recurso.\n"
    )

    # 1. Escopo
    md.append("## 1. Escopo e Fontes Consolidadas\n")
    md.append("| Dimensão | Detalhe |")
    md.append("| :--- | :--- |")
    md.append(f"| **Conta Analisada** | `{_escape_md_cell(result.display_title)}` |")
    md.append(f"| **Data/Hora de Geração** | `{_escape_md_cell(result.generated_at)}` |")
    md.append(f"| **Total de Recursos Canônicos** | `{result.total_canonical_resources}` |")
    md.append(f"| **Fila Gerenciável (Controle das Equipes)** | `{result.actionable_control_count}` |")
    md.append(f"| **Governança Corporativa (Baseline)** | `{result.governance_resources_count}` |")
    md.append(
        "| **Frentes Consolidadas** | Inventário CSV, Topologia & Ownership, FinOps, Órfãos, Modernização/EOL; "
        f"{_escape_md_cell(pla_label)} |"
    )
    md.append("\n")

    # 2. Scorecard
    md.append("## 2. Scorecard Executivo Consolidado\n")
    md.append("| Indicador | Quantidade / Valor | Observações |")
    md.append("| :--- | :--- | :--- |")
    md.append(f"| **Em Uso (Saudável)** | `{result.usage_breakdown.get(USAGE_ACTIVE_HEALTHY, 0)}` | Sem pendências críticas identificadas |")
    md.append(f"| **Em Uso - Requer Ação** | `{result.usage_breakdown.get(USAGE_ACTIVE_ACTION, 0)}` | Otimização FinOps, EOL ou Vulnerabilidade |")
    md.append(f"| **Candidato a Remoção / Desativação** | `{result.usage_breakdown.get(USAGE_REMOVE_CANDIDATE, 0)}` | Suspeita de ociosidade ou recurso temporário/teste |")
    md.append(f"| **Pode Ser Removido (Confirmado Órfão)** | `{result.usage_breakdown.get(USAGE_REMOVE_CONFIRMED, 0)}` | Comprovação direta de ausência de vínculo |")
    md.append(f"| **Sobreposição Órfão + Risco (Quick Win Duplo)** | `{result.orphan_risk_overlap_count}` | Remoção elimina custo e risco simultaneamente |")
    md.append(f"| **Economia Potencial Estimada** | `US$ {result.total_monthly_savings_usd:,.2f}/mês` (`US$ {result.total_annual_savings_usd:,.2f}/ano`) | Base: Órfãos + Plano de Ação FinOps |")
    md.append(f"| **Prioridade P1 - Imediata** | `{result.priority_breakdown.get(PRIORITY_P1, 0)}` recurso(s) | Risco Crítico ou remoção imediata de alto/médio impacto |")
    md.append(f"| **Prioridade P2 - Alta** | `{result.priority_breakdown.get(PRIORITY_P2, 0)}` recurso(s) | Risco Alto ou impacto operacional/financeiro Alto |")
    md.append("\n")

    # 3. Separação Uso vs Remoção
    md.append("## 3. Separação: O Que Está em Uso vs. O Que Pode Ser Removido\n")
    md.append("### 3.1 Recursos em Uso por Aplicação / Squad\n")
    if result.app_summaries:
        md.append("| Aplicação | Squad | Owner | Criticidade | Total | Em Uso | Requer Ação | Candidatos Remoção | Risco Máx. | Economia Est. (USD/mês) |")
        md.append("| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- | ---: |")
        for app in result.app_summaries:
            md.append(
                f"| {_escape_md_cell(app['app_name'])} | {_escape_md_cell(app['squad'])} | "
                f"{_escape_md_cell(app['owner'])} | {_escape_md_cell(app['criticality'])} | "
                f"{app['total_count']} | {app['in_use_count']} | {app['action_required_count']} | "
                f"{app['remove_candidate_count']} | {_escape_md_cell(app['max_risk'])} | "
                f"{float(app['monthly_savings_usd']):,.2f} |"
            )
        md.append("\n")
    else:
        md.append("Nenhum recurso gerenciável identificado.\n\n")

    removal_items = [
        r for r in result.control_resources
        if r.usage_status in {USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE}
    ]
    md.append("### 3.2 Recursos Elegíveis a Remoção / Desativação\n")
    if removal_items:
        md.append("| Recurso | Serviço | Aplicação | Status de Uso | Risco | Prioridade | Economia (USD/mês) | Ação Recomendada |")
        md.append("| :--- | :--- | :--- | :--- | :--- | :--- | ---: | :--- |")
        for r in removal_items:
            md.append(
                f"| `{_escape_md_cell(r.resource_id)}` | {_escape_md_cell(r.service)} | "
                f"{_escape_md_cell(r.inferred_app)} | {_escape_md_cell(r.usage_status)} | "
                f"{_escape_md_cell(r.risk_level)} | {_escape_md_cell(r.priority)} | "
                f"{r.monthly_savings_usd:,.2f} | {_escape_md_cell(r.recommended_action)} |"
            )
        md.append("\n")
    else:
        md.append("Nenhum recurso candidato a remoção identificado nesta execução.\n\n")

    md.append("### 3.3 Governança Corporativa (Baseline Mantido)\n")
    if result.governance_resources:
        gov_by_service = Counter(r.service for r in result.governance_resources)
        md.append(
            f"Foram segregados **{result.governance_resources_count}** recursos mandatórios de baseline/segurança "
            "(não incluídos na fila de validação das squads, listados na aba `Governança Corporativa` da planilha):\n"
        )
        for svc, qty in gov_by_service.most_common():
            md.append(f"- `{_escape_md_cell(svc)}`: {qty} recurso(s)")
        md.append("\n")
    else:
        md.append("Nenhum recurso de governança corporativa segregado.\n\n")

    # 4. Recomendações Consolidadas
    md.append("## 4. Recomendações Consolidadas por Prioridade, Risco e Impacto\n")
    if result.recommendations:
        md.append("| ID | Prioridade | Tema | Iniciativa | Risco | Impacto | Recursos | Economia (USD/mês) | Squads / Apps | Referência |")
        md.append("| :--- | :--- | :--- | :--- | :--- | :--- | ---: | ---: | :--- | :--- |")
        for rec in result.recommendations:
            apps_txt = ", ".join(rec.apps_and_squads[:3])
            if len(rec.apps_and_squads) > 3:
                apps_txt += f" (+{len(rec.apps_and_squads) - 3})"
            md.append(
                f"| `{rec.rec_id}` | {_escape_md_cell(rec.priority)} | {_escape_md_cell(rec.theme)} | "
                f"{_escape_md_cell(rec.title)} | {_escape_md_cell(rec.risk_level)} | {_escape_md_cell(rec.impact_level)} | "
                f"{rec.affected_count} | {rec.estimated_monthly_savings_usd:,.2f} | "
                f"{_escape_md_cell(apps_txt)} | `{_escape_md_cell(rec.reference_report)}` |"
            )
        md.append("\n")

        top_recs = [r for r in result.recommendations if r.priority in {PRIORITY_P1, PRIORITY_P2}]
        if top_recs:
            md.append("### Detalhamento Prioritário (P1 e P2)\n")
            for rec in top_recs:
                md.append(
                    f"- **`{rec.rec_id}` — {rec.title}** ({rec.priority} | Risco: {rec.risk_level} | "
                    f"Impacto: {rec.impact_level} | Economia: US$ {rec.estimated_monthly_savings_usd:,.2f}/mês): "
                    f"{rec.recommended_action}. Amostra: `{', '.join(rec.sample_resources)}`."
                )
            md.append("\n")
    else:
        md.append("Nenhuma recomendação acionável pendente.\n\n")

    # 5. Guia de Governança
    md.append("## 5. Guia de Governança e Referências aos Relatórios Especialistas\n")
    md.append(
        "1. Utilize a planilha **`controle_recursos_<conta>.xlsx`** (aba `Controle de Recursos`) nas agendas de alinhamento com cada squad.\n"
        "2. Preencha a coluna **`Validado com a Equipe?`** (`Sim`/`Não`) e registre a **`Decisão Final`** (`Manter`, `Remover / Desativar`, `Otimizar / Modernizar`) com responsável e data.\n"
        "3. Acompanhe o percentual de conclusão em tempo real na aba **`Dashboard Executivo`**.\n\n"
    )
    md.append("| Relatório Especialista | Finalidade de Aprofundamento |")
    md.append("| :--- | :--- |")
    md.append("| `relatorio_arquitetura_aplicacoes_<conta>` | Topologia detalhada, diagramas Mermaid e matriz de ownership |")
    md.append("| `relatorio_recursos_orfaos_<conta>` | Playbooks executáveis de inspeção e descarte seguro |")
    md.append("| `relatorio_oportunidades_finops_<conta>` & `plano_acao_finops_<conta>.xlsx` | Pilares FinOps, rightsizing, scheduling e ROI |")
    md.append("| `relatorio_modernizacao_<conta>` | Versões LTS/homologadas, datas de EOL e caminhos de upgrade |")
    md.append("| `relatorio_vulnerabilidades_<conta>.xlsx` | Detalhamento completo de CVEs, SLA e correlação PLA |")
    md.append("\n")

    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_consolidated_exporters.py -v`
Expected: PASS (1 passed)

- [ ] **Step 5: Commit**

```bash
git add src/exporters/consolidated_report.py tests/test_consolidated_exporters.py
git commit -m "feat(exporters): add consolidated discovery Markdown report exporter"
```

---

### Task 4: Consolidated Control Excel Workbook Exporter

**Files:**
- Create: `src/exporters/consolidated_excel.py`
- Modify: `tests/test_consolidated_exporters.py`

**Interfaces:**
- Consumes:
  - `src.consolidated_models`: `ConsolidatedReportResult`, `DECISION_OPTIONS`, `PRIORITY_ORDER`, `PRIORITY_P1`, `PRIORITY_P2`, `PRIORITY_P3`, `PRIORITY_P4`, `RISK_CRITICAL`, `RISK_HIGH`, `RISK_LOW`, `RISK_MEDIUM`, `USAGE_ACTIVE_ACTION`, `USAGE_ACTIVE_HEALTHY`, `USAGE_REMOVE_CANDIDATE`, `USAGE_REMOVE_CONFIRMED`, `USAGE_STATUS_ORDER`, `VALIDATION_OPTIONS`
  - `src.exporters.excel`: `BORDER_THIN`, `HEADER_FILL`, `HEADER_FONT`, `KPI_CARD_FILL`, `KPI_SUB_FONT`, `KPI_TITLE_FONT`, `KPI_VALUE_FONT`, `TITLE_FONT`, `ZEBRA_FILL`, `_autofit_columns`
- Produces:
  - `generate_consolidated_workbook(result: ConsolidatedReportResult, output_path: str) -> None`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_consolidated_exporters.py`:

```python
import openpyxl
from src.consolidated_models import ConsolidatedReportResult
from src.exporters.consolidated_excel import generate_consolidated_workbook


def test_generate_consolidated_workbook_sheets_formulas_and_dropdowns(tmp_path: Path):
    report_data, topo, finops, orphan, action_plan, mod, vuln = _make_base_inputs()
    res = build_consolidated_report(
        report_data, topo, finops, orphan, action_plan, mod, vuln_report=vuln
    )
    xlsx_path = tmp_path / "controle_recursos_dev.xlsx"
    generate_consolidated_workbook(res, str(xlsx_path))

    wb = openpyxl.load_workbook(xlsx_path)
    assert wb.sheetnames == [
        "Dashboard Executivo",
        "Controle de Recursos",
        "Recomendações Priorizadas",
        "Governança Corporativa",
    ]

    ws_dash = wb["Dashboard Executivo"]
    assert "COUNTIF('Controle de Recursos'!S2:S5" in str(ws_dash["E4"].value)
    assert ws_dash["A1"].value.startswith("Controle Consolidado de Discovery")

    ws_ctrl = wb["Controle de Recursos"]
    headers = [ws_ctrl.cell(row=1, column=c).value for c in range(1, 25)]
    assert headers[0] == "ID / Recurso"
    assert headers[18] == "Validado com a Equipe?"   # Column S (19)
    assert headers[19] == "Decisão Final"            # Column T (20)
    assert headers[23] == "ARN"                      # Column X (24)
    assert ws_ctrl.cell(row=2, column=19).value == "Não"
    assert ws_ctrl.cell(row=2, column=20).value == "Pendente"
    assert ws_ctrl.freeze_panes == "A2"

    dvs = list(ws_ctrl.data_validations.dataValidation)
    formulas = {dv.formula1 for dv in dvs}
    assert '"Sim,Não"' in formulas
    assert '"Pendente,Manter,Remover / Desativar,Otimizar / Modernizar"' in formulas

    ws_gov = wb["Governança Corporativa"]
    assert ws_gov.cell(row=2, column=1).value == "AWSControlTowerRole"


def test_generate_consolidated_workbook_empty_control_resources(tmp_path: Path):
    empty_res = ConsolidatedReportResult(
        account_id="123456789012",
        account_name="empty-acct",
        account_display="Conta empty-acct (123456789012)",
        generated_at="2026-11-23 16:00",
        pla_included=False,
        total_canonical_resources=0,
        governance_resources_count=0,
        actionable_control_count=0,
    )
    xlsx_path = tmp_path / "controle_empty.xlsx"
    generate_consolidated_workbook(empty_res, str(xlsx_path))

    wb = openpyxl.load_workbook(xlsx_path)
    ws_ctrl = wb["Controle de Recursos"]
    assert len(list(ws_ctrl.data_validations.dataValidation)) == 0
    ws_dash = wb["Dashboard Executivo"]
    assert ws_dash["E4"].value == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_consolidated_exporters.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.exporters.consolidated_excel'`

- [ ] **Step 3: Write implementation in `src/exporters/consolidated_excel.py`**

```python
# src/exporters/consolidated_excel.py
"""Exportador da planilha de controle consolidado por recurso (.xlsx) com dropdowns de validação."""

from pathlib import Path
from typing import Dict, List
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from src.consolidated_models import (
    DECISION_OPTIONS,
    PRIORITY_ORDER,
    PRIORITY_P1,
    PRIORITY_P2,
    PRIORITY_P3,
    PRIORITY_P4,
    RISK_CRITICAL,
    RISK_HIGH,
    RISK_LOW,
    RISK_MEDIUM,
    USAGE_ACTIVE_ACTION,
    USAGE_ACTIVE_HEALTHY,
    USAGE_GOVERNANCE,
    USAGE_REMOVE_CANDIDATE,
    USAGE_REMOVE_CONFIRMED,
    VALIDATION_OPTIONS,
    ConsolidatedReportResult,
)
from src.exporters.excel import (
    BORDER_THIN,
    HEADER_FILL,
    HEADER_FONT,
    KPI_CARD_FILL,
    KPI_SUB_FONT,
    KPI_TITLE_FONT,
    KPI_VALUE_FONT,
    TITLE_FONT,
    ZEBRA_FILL,
    _autofit_columns,
)

EDITABLE_HEADER_FILL = PatternFill(start_color="1E6B52", end_color="1E6B52", fill_type="solid")

PRIORITY_FILLS: Dict[str, PatternFill] = {
    PRIORITY_P1: PatternFill(start_color="FADBD8", end_color="FADBD8", fill_type="solid"),
    PRIORITY_P2: PatternFill(start_color="FDEBD0", end_color="FDEBD0", fill_type="solid"),
    PRIORITY_P3: PatternFill(start_color="FCF3CF", end_color="FCF3CF", fill_type="solid"),
    PRIORITY_P4: PatternFill(start_color="D5F5E3", end_color="D5F5E3", fill_type="solid"),
}

RISK_FILLS: Dict[str, PatternFill] = {
    RISK_CRITICAL: PatternFill(start_color="FADBD8", end_color="FADBD8", fill_type="solid"),
    RISK_HIGH: PatternFill(start_color="FDEBD0", end_color="FDEBD0", fill_type="solid"),
    RISK_MEDIUM: PatternFill(start_color="FCF3CF", end_color="FCF3CF", fill_type="solid"),
    RISK_LOW: PatternFill(start_color="D5F5E3", end_color="D5F5E3", fill_type="solid"),
}

USAGE_FILLS: Dict[str, PatternFill] = {
    USAGE_REMOVE_CONFIRMED: PatternFill(start_color="FADBD8", end_color="FADBD8", fill_type="solid"),
    USAGE_REMOVE_CANDIDATE: PatternFill(start_color="FDEBD0", end_color="FDEBD0", fill_type="solid"),
    USAGE_ACTIVE_ACTION: PatternFill(start_color="FCF3CF", end_color="FCF3CF", fill_type="solid"),
    USAGE_ACTIVE_HEALTHY: PatternFill(start_color="D5F5E3", end_color="D5F5E3", fill_type="solid"),
}


def _render_kpi_card(ws, col_idx: int, title: str, value: object, subtitle: str, num_format: str = "") -> None:
    for r in (3, 4, 5):
        cell = ws.cell(row=r, column=col_idx)
        cell.fill = KPI_CARD_FILL
        cell.border = BORDER_THIN
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.cell(row=3, column=col_idx, value=title).font = KPI_TITLE_FONT
    val_cell = ws.cell(row=4, column=col_idx, value=value)
    val_cell.font = KPI_VALUE_FONT
    if num_format:
        val_cell.number_format = num_format
    ws.cell(row=5, column=col_idx, value=subtitle).font = KPI_SUB_FONT


def _populate_dashboard_sheet(ws, result: ConsolidatedReportResult) -> None:
    ws["A1"] = f"Controle Consolidado de Discovery & Governança — {result.display_title}"
    ws["A1"].font = TITLE_FONT
    pla_txt = "PLA Incluído" if result.pla_included else "PLA Não Informado"
    ws["A2"] = (
        f"Gerado em: {result.generated_at} | {pla_txt} | "
        f"Total Canônico: {result.total_canonical_resources} | Governança Baseline: {result.governance_resources_count}"
    )
    ws["A2"].font = KPI_SUB_FONT

    n_ctrl = len(result.control_resources)
    last_row = n_ctrl + 1
    rem_total = (
        result.usage_breakdown.get(USAGE_REMOVE_CONFIRMED, 0)
        + result.usage_breakdown.get(USAGE_REMOVE_CANDIDATE, 0)
    )

    _render_kpi_card(ws, 1, "Recursos Gerenciáveis", n_ctrl, "Aba Controle de Recursos")
    _render_kpi_card(ws, 2, "Candidatos / Órfãos", rem_total, "Elegíveis à remoção")
    _render_kpi_card(
        ws, 3, "Economia Est. (USD/mês)", result.total_monthly_savings_usd,
        f"US$ {result.total_annual_savings_usd:,.2f}/ano", "$#,##0.00"
    )
    _render_kpi_card(ws, 4, "Prioridade P1 (Imediata)", result.priority_breakdown.get(PRIORITY_P1, 0), "Ação urgente")

    pct_formula = (
        f'=COUNTIF(\'Controle de Recursos\'!S2:S{last_row},"Sim")/MAX(1,COUNTA(\'Controle de Recursos\'!A2:A{last_row}))'
        if n_ctrl > 0
        else 0
    )
    _render_kpi_card(ws, 5, "% Validado com Equipes", pct_formula, "Atualiza via combobox Sim/Não", "0.0%")

    # Tabela 1: Progresso dinâmico da validação
    ws.cell(row=7, column=1, value="Progresso da Validação (Fórmulas Dinâmicas)").font = HEADER_FONT
    ws.cell(row=7, column=2, value="Qtd. Recursos").font = HEADER_FONT
    for col in (1, 2):
        ws.cell(row=7, column=col).fill = HEADER_FILL

    row_idx = 8
    val_items: List[tuple] = [
        ("Validado = Sim", f'=COUNTIF(\'Controle de Recursos\'!S2:S{last_row},"Sim")' if n_ctrl > 0 else 0),
        ("Validado = Não", f'=COUNTIF(\'Controle de Recursos\'!S2:S{last_row},"Não")' if n_ctrl > 0 else 0),
    ]
    for opt in DECISION_OPTIONS:
        val_items.append(
            (f"Decisão: {opt}", f'=COUNTIF(\'Controle de Recursos\'!T2:T{last_row},"{opt}")' if n_ctrl > 0 else 0)
        )
    for label, formula in val_items:
        c1 = ws.cell(row=row_idx, column=1, value=label)
        c2 = ws.cell(row=row_idx, column=2, value=formula)
        c1.border = BORDER_THIN
        c2.border = BORDER_THIN
        row_idx += 1

    # Tabela 2: Status de Uso
    row_idx += 1
    ws.cell(row=row_idx, column=1, value="Classificação de Uso vs. Remoção").font = HEADER_FONT
    ws.cell(row=row_idx, column=2, value="Quantidade").font = HEADER_FONT
    for col in (1, 2):
        ws.cell(row=row_idx, column=col).fill = HEADER_FILL
    row_idx += 1
    for st in (USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE, USAGE_ACTIVE_ACTION, USAGE_ACTIVE_HEALTHY, USAGE_GOVERNANCE):
        c1 = ws.cell(row=row_idx, column=1, value=st)
        c2 = ws.cell(row=row_idx, column=2, value=result.usage_breakdown.get(st, 0))
        if st in USAGE_FILLS:
            c1.fill = USAGE_FILLS[st]
        c1.border = BORDER_THIN
        c2.border = BORDER_THIN
        row_idx += 1

    # Tabela 3: Prioridade
    row_idx += 1
    ws.cell(row=row_idx, column=1, value="Distribuição por Prioridade").font = HEADER_FONT
    ws.cell(row=row_idx, column=2, value="Quantidade").font = HEADER_FONT
    for col in (1, 2):
        ws.cell(row=row_idx, column=col).fill = HEADER_FILL
    row_idx += 1
    for prio in PRIORITY_ORDER:
        c1 = ws.cell(row=row_idx, column=1, value=prio)
        c2 = ws.cell(row=row_idx, column=2, value=result.priority_breakdown.get(prio, 0))
        c1.fill = PRIORITY_FILLS.get(prio, PatternFill(fill_type=None))
        c1.border = BORDER_THIN
        c2.border = BORDER_THIN
        row_idx += 1

    # Tabela 4: Resumo por Aplicação / Squad
    if result.app_summaries:
        row_idx += 1
        app_headers = ["Aplicação", "Squad", "Total", "Em Uso", "Candidatos Remoção", "Risco Máx.", "Economia (USD/mês)"]
        for c_idx, h in enumerate(app_headers, start=1):
            cell = ws.cell(row=row_idx, column=c_idx, value=h)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
        row_idx += 1
        for app in result.app_summaries:
            vals = [
                app["app_name"],
                app["squad"],
                app["total_count"],
                app["in_use_count"],
                app["remove_candidate_count"],
                app["max_risk"],
                app["monthly_savings_usd"],
            ]
            for c_idx, val in enumerate(vals, start=1):
                c = ws.cell(row=row_idx, column=c_idx, value=val)
                c.border = BORDER_THIN
                if c_idx == 7:
                    c.number_format = "$#,##0.00"
            row_idx += 1

    ws.views.sheetView[0].showGridLines = True
    _autofit_columns(ws)
    for col_idx in range(1, 6):
        ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = max(
            ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width or 20, 26
        )


def _populate_control_sheet(ws, result: ConsolidatedReportResult) -> None:
    headers = [
        "ID / Recurso",                 # A
        "Nome do Recurso",              # B
        "Serviço AWS",                  # C
        "Tipo",                         # D
        "Região",                       # E
        "Aplicação",                    # F
        "Squad",                        # G
        "Owner",                        # H
        "Criticidade App",              # I
        "Status de Uso",                # J
        "Prioridade",                   # K
        "Risco",                        # L
        "Impacto",                      # M
        "Ação Recomendada",             # N
        "Economia Mensal Est. (USD)",   # O
        "Status EOL / Tecnologia",      # P
        "Vuln. PLA (Qtd / Máx. Sev.)",  # Q
        "Evidências Consolidadas",      # R
        "Validado com a Equipe?",       # S (dropdown Sim/Não)
        "Decisão Final",                # T (dropdown Pendente/Manter/Remover/Otimizar)
        "Responsável Validação",        # U
        "Data Validação",               # V
        "Observações da Equipe",        # W
        "ARN",                          # X
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = EDITABLE_HEADER_FILL if 19 <= col_idx <= 23 else HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for row_idx, rec in enumerate(result.control_resources, start=2):
        eol_txt = rec.eol_status if rec.eol_status == "-" else f"{rec.eol_status} ({rec.detected_technologies})"
        pla_txt = f"{rec.vuln_count} ({rec.vuln_max_severity})" if rec.vuln_count > 0 else "-"
        ws.append([
            rec.resource_id,
            rec.resource_name,
            rec.service,
            rec.resource_type,
            rec.region,
            rec.inferred_app,
            rec.squad,
            rec.owner,
            rec.app_criticality,
            rec.usage_status,
            rec.priority,
            rec.risk_level,
            rec.impact_level,
            rec.recommended_action,
            rec.monthly_savings_usd,
            eol_txt,
            pla_txt,
            rec.evidence_summary,
            rec.default_validated,
            rec.default_decision,
            "",
            "",
            "",
            rec.arn,
        ])
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=row_idx, column=col_idx)
            c.border = BORDER_THIN
            if row_idx % 2 == 1 and col_idx not in (10, 11, 12):
                c.fill = ZEBRA_FILL
        ws.cell(row=row_idx, column=15).number_format = "$#,##0.00"
        if rec.usage_status in USAGE_FILLS:
            ws.cell(row=row_idx, column=10).fill = USAGE_FILLS[rec.usage_status]
        if rec.priority in PRIORITY_FILLS:
            ws.cell(row=row_idx, column=11).fill = PRIORITY_FILLS[rec.priority]
        if rec.risk_level in RISK_FILLS:
            ws.cell(row=row_idx, column=12).fill = RISK_FILLS[rec.risk_level]

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:X{max(len(result.control_resources) + 1, 1)}"

    if result.control_resources:
        last_row = len(result.control_resources) + 1
        dv_val = DataValidation(
            type="list",
            formula1=f'"{",".join(VALIDATION_OPTIONS)}"',
            allow_blank=False,
        )
        dv_val.promptTitle = "Validação com Equipe"
        dv_val.prompt = "Selecione Sim após validar com a squad responsável."
        ws.add_data_validation(dv_val)
        dv_val.add(f"S2:S{last_row}")

        dv_dec = DataValidation(
            type="list",
            formula1=f'"{",".join(DECISION_OPTIONS)}"',
            allow_blank=False,
        )
        dv_dec.promptTitle = "Decisão Final"
        dv_dec.prompt = "Defina o destino do recurso após validação."
        ws.add_data_validation(dv_dec)
        dv_dec.add(f"T2:T{last_row}")

    _autofit_columns(ws)


def _populate_recommendations_sheet(ws, result: ConsolidatedReportResult) -> None:
    headers = [
        "ID", "Prioridade", "Tema", "Iniciativa", "Risco", "Impacto",
        "Recursos Afetados", "Economia Mensal (USD)", "Economia Anual (USD)",
        "Apps / Squads", "Ação Recomendada", "Referência", "Amostra de Recursos",
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for row_idx, rec in enumerate(result.recommendations, start=2):
        ws.append([
            rec.rec_id,
            rec.priority,
            rec.theme,
            rec.title,
            rec.risk_level,
            rec.impact_level,
            rec.affected_count,
            rec.estimated_monthly_savings_usd,
            rec.estimated_annual_savings_usd,
            ", ".join(rec.apps_and_squads),
            rec.recommended_action,
            rec.reference_report,
            ", ".join(rec.sample_resources),
        ])
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=row_idx, column=col_idx)
            c.border = BORDER_THIN
            if row_idx % 2 == 1 and col_idx not in (2, 5):
                c.fill = ZEBRA_FILL
        ws.cell(row=row_idx, column=8).number_format = "$#,##0.00"
        ws.cell(row=row_idx, column=9).number_format = "$#,##0.00"
        if rec.priority in PRIORITY_FILLS:
            ws.cell(row=row_idx, column=2).fill = PRIORITY_FILLS[rec.priority]
        if rec.risk_level in RISK_FILLS:
            ws.cell(row=row_idx, column=5).fill = RISK_FILLS[rec.risk_level]

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:M{max(len(result.recommendations) + 1, 1)}"
    _autofit_columns(ws)


def _populate_governance_sheet(ws, result: ConsolidatedReportResult) -> None:
    headers = ["ID / Recurso", "Nome", "Serviço AWS", "Tipo", "Região", "Status de Uso", "Ação", "ARN"]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for row_idx, rec in enumerate(result.governance_resources, start=2):
        ws.append([
            rec.resource_id,
            rec.resource_name,
            rec.service,
            rec.resource_type,
            rec.region,
            rec.usage_status,
            rec.recommended_action,
            rec.arn,
        ])
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=row_idx, column=col_idx)
            c.border = BORDER_THIN
            if row_idx % 2 == 1:
                c.fill = ZEBRA_FILL

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:H{max(len(result.governance_resources) + 1, 1)}"
    _autofit_columns(ws)


def generate_consolidated_workbook(result: ConsolidatedReportResult, output_path: str) -> None:
    """Gera a pasta de trabalho Excel consolidada de controle por recurso."""
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()

    ws_dash = wb.active
    ws_dash.title = "Dashboard Executivo"
    _populate_dashboard_sheet(ws_dash, result)

    ws_ctrl = wb.create_sheet(title="Controle de Recursos")
    _populate_control_sheet(ws_ctrl, result)

    ws_recs = wb.create_sheet(title="Recomendações Priorizadas")
    _populate_recommendations_sheet(ws_recs, result)

    ws_gov = wb.create_sheet(title="Governança Corporativa")
    _populate_governance_sheet(ws_gov, result)

    wb.save(output_path)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_consolidated_exporters.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add src/exporters/consolidated_excel.py tests/test_consolidated_exporters.py
git commit -m "feat(exporters): add consolidated resource control Excel workbook with dropdowns"
```

---

### Task 5: Pipeline Integration (`src/main.py`), E2E Tests & Documentation

**Files:**
- Modify: `src/main.py:1-35,50-62,200-251`
- Modify: `tests/test_e2e.py:16-30,197-205,515-526`
- Modify: `README.md`

**Interfaces:**
- Consumes:
  - `src.consolidated_analyzer.build_consolidated_report`
  - `src.exporters.consolidated_report.export_consolidated_report_markdown`
  - `src.exporters.consolidated_excel.generate_consolidated_workbook`
- Produces:
  - `run_pipeline(...) -> Tuple[str, str, str, str, str, str, Optional[str], str, str, str, str]`
  - Generated outputs per account:
    - `output/markdowns/<conta>/relatorio_consolidado_<conta>.md`
    - `output/docs/<conta>/relatorio_consolidado_<conta>.docx`
    - `output/spreadsheets/<conta>/controle_recursos_<conta>.xlsx`

- [ ] **Step 1: Update `tests/test_e2e.py` to expect 11-item return tuple and consolidated artifacts (failing test first)**

Update the 3 `run_pipeline` unpacking/length sites in `tests/test_e2e.py`:
1. In `test_run_pipeline_end_to_end` (around line 16):
```python
    (
        excel_path,
        md_path,
        finops_path,
        orphan_path,
        topology_path,
        action_plan_path,
        vuln_excel_path,
        mod_md_path,
        mod_excel_path,
        cons_md_path,
        cons_excel_path,
    ) = run_pipeline(
        input_dir=str(tmp_path),
        output_dir=str(out_dir),
        account="testaccount",
        offline_eol=True,
    )
```
And assert consolidated deliverables in `test_run_pipeline_end_to_end`:
```python
    assert Path(cons_md_path).exists()
    assert Path(cons_md_path).name == "relatorio_consolidado_testaccount.md"
    assert Path(cons_excel_path).exists()
    assert Path(cons_excel_path).name == "controle_recursos_testaccount.xlsx"
    assert (docs_dir / "relatorio_consolidado_testaccount.docx").exists()
    cons_wb = openpyxl.load_workbook(cons_excel_path)
    assert "Controle de Recursos" in cons_wb.sheetnames
    assert len(list(cons_wb["Controle de Recursos"].data_validations.dataValidation)) == 2
```
2. In `test_pipeline_e2e_includes_topology` (around line 198):
```python
    assert len(res) == 11
    excel_path, md_path, finops_path, orphan_path, topology_path, action_plan_path, vuln_excel_path, mod_md_path, mod_excel_path, cons_md_path, cons_excel_path = res
    assert Path(cons_md_path).exists()
    assert Path(cons_excel_path).exists()
```
3. In `test_run_pipeline_online_eol_fallback_warning` (around line 521):
```python
    assert len(res) == 11
```

- [ ] **Step 2: Run E2E test to verify it fails before `src/main.py` integration**

Run: `python -m pytest tests/test_e2e.py::test_run_pipeline_end_to_end -v`
Expected: FAIL with `ValueError: not enough values to unpack (expected 11, got 9)`

- [ ] **Step 3: Integrate consolidated report & workbook into `src/main.py`**

In `src/main.py`:
1. Add imports:
```python
from src.consolidated_analyzer import build_consolidated_report
from src.exporters.consolidated_report import export_consolidated_report_markdown
from src.exporters.consolidated_excel import generate_consolidated_workbook
```
2. Update `run_pipeline` return annotation to `Tuple[str, str, str, str, str, str, Optional[str], str, str, str, str]`.
3. After `generate_markdown_report(report_data, md_file)` and before DOCX conversion, build & export consolidated artifacts:
```python
    # 10. Relatório Consolidado de Discovery e Planilha de Controle
    print("[*] Consolidando achados de discovery e planilha de controle por recurso...")
    consolidated_report = build_consolidated_report(
        report_data=report_data,
        topology_analysis=topology_analysis,
        finops_analysis=finops_analysis,
        orphan_analysis=orphan_analysis,
        action_plan=action_plan,
        modernization_analysis=modernization_analysis,
        vuln_report=vuln_report_obj,
    )
    consolidated_md_path = str(markdowns_dir / f"relatorio_consolidado_{clean_account_name}.md")
    consolidated_excel_file = str(spreadsheets_dir / f"controle_recursos_{clean_account_name}.xlsx")
    consolidated_docx = str(docs_dir / f"relatorio_consolidado_{clean_account_name}.docx")
    export_consolidated_report_markdown(consolidated_report, consolidated_md_path)
    print(f"[OK] Relatório executivo consolidado gerado: {consolidated_md_path}")
    generate_consolidated_workbook(consolidated_report, consolidated_excel_file)
    print(f"[OK] Planilha de controle consolidado gerada: {consolidated_excel_file}")
```
4. Convert `consolidated_md_path` to `consolidated_docx` alongside the other `convert_markdown_to_docx` calls:
```python
    convert_markdown_to_docx(
        consolidated_md_path,
        consolidated_docx,
        diagrams_dir=str(diagrams_dir),
        allow_web_diagrams=not no_diagram_images,
    )
```
5. Append `consolidated_md_path, consolidated_excel_file` to the `return (...)` tuple.

- [ ] **Step 4: Run full test suite to verify everything passes**

Run: `python -m pytest -v`
Expected: PASS (all existing + new tests green, 0 failures)

- [ ] **Step 5: Update `README.md` with consolidated deliverables and architecture flow**

Add a concise section in `README.md` documenting:
- `src/consolidated_analyzer.py` / `src/consolidated_models.py`
- `src/exporters/consolidated_report.py` & `src/exporters/consolidated_excel.py`
- Output artifacts: `output/markdowns/<conta>/relatorio_consolidado_<conta>.md`, `output/docs/<conta>/relatorio_consolidado_<conta>.docx`, `output/spreadsheets/<conta>/controle_recursos_<conta>.xlsx`
- Update the Mermaid diagram in `README.md` to show the consolidation step feeding `relatorio_consolidado_<conta>.md/.docx` and `controle_recursos_<conta>.xlsx`.

- [ ] **Step 6: Run full test suite again and commit**

Run: `python -m pytest -v`
Expected: PASS

```bash
git add src/main.py tests/test_e2e.py README.md
git commit -m "feat(main): integrate consolidated discovery report and control spreadsheet"
```
