from dataclasses import dataclass, field
from typing import Dict, List, Optional

STATUS_EOL = "EOL / Sem Suporte"
STATUS_EOL_SOON = "EOL Próximo"
STATUS_UPGRADE_RECOMMENDED = "Suportado (Upgrade Recomendado)"
STATUS_UP_TO_DATE = "Atualizado (LTS / Standard)"
STATUS_INVESTIGATE = "Investigar Manualmente"

STATUS_PRIORITY_RANK: Dict[str, int] = {
    STATUS_EOL: 5,
    STATUS_EOL_SOON: 4,
    STATUS_UPGRADE_RECOMMENDED: 3,
    STATUS_INVESTIGATE: 2,
    STATUS_UP_TO_DATE: 1,
}


@dataclass
class ReleaseCycle:
    product: str
    cycle: str
    release_date: Optional[str] = None
    eol_date: Optional[str] = None
    is_eol: Optional[bool] = None
    extended_support_date: Optional[str] = None
    lts: bool = False
    latest_patch: Optional[str] = None
    source: str = "baseline"
    discrepancy_detected: bool = False
    discrepancy_note: str = ""


@dataclass
class CatalogDiscrepancy:
    product: str
    cycle: str
    endoflife_value: str
    aws_docs_value: str
    resolution: str


@dataclass
class CatalogLoadMetadata:
    source_mode: str = "online+reconciled"  # online+reconciled, online+partial, cache, baseline
    loaded_at: str = ""
    warnings: List[str] = field(default_factory=list)
    discrepancies: List[CatalogDiscrepancy] = field(default_factory=list)
    products_from_endoflife: int = 0
    products_from_aws_docs: int = 0
    products_from_fallback: int = 0


@dataclass
class TechPolicyConfig:
    approaching_eol_days: int = 180
    approved_versions: Dict[str, Dict[str, str]] = field(default_factory=dict)
    product_aliases: Dict[str, str] = field(default_factory=dict)


@dataclass
class EolCatalog:
    products: Dict[str, List[ReleaseCycle]] = field(default_factory=dict)
    metadata: CatalogLoadMetadata = field(default_factory=CatalogLoadMetadata)
    policy: TechPolicyConfig = field(default_factory=TechPolicyConfig)

    def get_cycles(self, product: str) -> List[ReleaseCycle]:
        return self.products.get(product, [])


@dataclass
class ExtractedVersionSignal:
    resource_identifier: str
    resource_arn: str
    resource_name: str
    aws_service: str
    resource_type: str
    region: str
    inferred_app: str
    layer: str  # "Serviço Gerenciado AWS", "Sistema Operacional", "Runtime / Middleware"
    product_id: str
    product_display: str
    current_version: str
    raw_version_text: str
    version_source: str  # "Snapshot AWS (RDS)", "PLA (Sistema Operacional)", etc.
    matched_to_inventory: bool = True
    cve_count: int = 0
    max_severity: str = "-"


@dataclass
class OsPackageFinding:
    asset_key: str
    asset_display_name: str
    operating_system: str
    package_name: str
    detected_version: str
    cve_count: int
    cves: List[str] = field(default_factory=list)
    max_severity: str = "-"
    pla_solution: str = "-"


@dataclass
class ManualInvestigationItem:
    resource_identifier: str
    resource_arn: str
    resource_name: str
    aws_service: str
    resource_type: str
    region: str
    inferred_app: str
    reason: str
    playbook_id: str
    is_orphan_candidate: bool = False
    orphan_status: str = "-"


@dataclass
class VersionExtractionResult:
    signals: List[ExtractedVersionSignal] = field(default_factory=list)
    os_package_findings: List[OsPackageFinding] = field(default_factory=list)
    manual_items: List[ManualInvestigationItem] = field(default_factory=list)
    snapshots_detected: List[str] = field(default_factory=list)


@dataclass
class ModernizationPlaybookGuide:
    playbook_id: str
    title: str
    target_scope: str
    console_path: str
    aws_cli_command: str
    os_inspection_commands: str
    snapshot_filename_hint: str
    decision_criteria: str


@dataclass
class ModernizationFinding:
    resource_identifier: str
    resource_arn: str
    resource_name: str
    aws_service: str
    resource_type: str
    region: str
    inferred_app: str
    layer: str
    product_id: str
    product_display: str
    current_version: str
    version_source: str
    eol_status: str
    eol_date: str
    days_to_eol: Optional[int]
    recommended_version: str
    recommendation_basis: str  # "Política Corporativa", "LTS / Standard Support", "Manual"
    latest_stable_version: str
    upgrade_path: str
    modernization_notes: str
    is_orphan_candidate: bool = False
    orphan_status: str = "-"
    discrepancy_detected: bool = False
    discrepancy_note: str = ""
    playbook_id: Optional[str] = None


@dataclass
class ModernizationAnalysisResult:
    account_id: str
    reference_date: str
    catalog_metadata: CatalogLoadMetadata
    account_name: Optional[str] = None
    account_display: Optional[str] = None
    findings: List[ModernizationFinding] = field(default_factory=list)
    manual_items: List[ManualInvestigationItem] = field(default_factory=list)
    os_package_findings: List[OsPackageFinding] = field(default_factory=list)
    playbooks: List[ModernizationPlaybookGuide] = field(default_factory=list)
    snapshots_detected: List[str] = field(default_factory=list)
    status_counts: Dict[str, int] = field(default_factory=dict)
    orphan_overlap_count: int = 0

    @property
    def display_title(self) -> str:
        if self.account_display:
            return self.account_display
        if self.account_name and self.account_name != self.account_id:
            return f"Conta {self.account_name} ({self.account_id})"
        return f"Conta {self.account_id}"
