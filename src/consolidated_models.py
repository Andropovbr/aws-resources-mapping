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
        """Retorna o título formatado da conta AWS com fallback para nome e ID."""
        if self.account_display:
            return self.account_display
        if self.account_name and self.account_name != self.account_id:
            return f"Conta {self.account_name} ({self.account_id})"
        return f"Conta {self.account_id}"
