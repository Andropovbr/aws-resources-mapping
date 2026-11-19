# Tech Modernization & EOL Advisor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement an offline-resilient technology obsolescence (EOL) and modernization advisor subsystem that detects outdated AWS services, operating systems, and internal runtimes/software, recommends safe LTS/Standard versions alongside newer stable alternatives, flags cross-source discrepancies, and generates executable manual investigation playbooks in Markdown, DOCX, and Excel per AWS account.

**Architecture:** A three-stage modular pipeline integrated into `src/main.py`: (1) `src/eol_catalog.py` loads lifecycle data from `endoflife.date` JSON API + targeted AWS Docs HTML tables, reconciles discrepancies, and gracefully falls back with warnings to `catalog/eol_cache.json` / `catalog/eol_baseline.json` overlaid with `catalog/tech_policy.json`; (2) `src/version_extractors.py` extracts in-use versions from optional AWS CLI JSON snapshots, PLA vulnerability records, and Tag Editor CSV gaps; (3) `src/modernization_analyzer.py` evaluates EOL status, dual recommendations (recommended LTS/policy + latest stable), upgrade paths, orphan cross-references, and manual playbooks, exported by `src/exporters/modernization_report.py` and `src/exporters/modernization_excel.py`.

**Tech Stack:** Python 3.10+, Standard Library (`urllib.request`, `html.parser`, `json`, `re`, `datetime`, `pathlib`, `dataclasses`), `openpyxl`, `python-docx` (via existing `docx_report.py`), `pytest`.

**Spec:** [2026-11-19-tech-modernization-and-eol-advisor-design.md](file:///C:/Users/andre.luiz/Documents/github/resources%20multicanais/docs/superpowers/specs/2026-11-19-tech-modernization-and-eol-advisor-design.md)

## Global Constraints

- **Graceful network fallback (Zero interruption):** Network timeouts (`<= 5s`), HTTP errors, DNS errors, or HTML layout changes MUST emit `[WARNING]` and fall back cleanly to the other online provider, `catalog/eol_cache.json`, or `catalog/eol_baseline.json`; the pipeline must NEVER abort due to EOL fetch failure.
- **No external heavy dependencies:** Use Python standard library (`urllib.request`, `html.parser`) for HTTP and HTML parsing.
- **Strict account isolation:** Snapshot and PLA version signals must stay strictly scoped to the target account.
- **Dual version transparency:** Every evaluated component with a catalog match must report both `recommended_version` (Corporate Policy / LTS / AWS Standard Support) and `latest_stable_version` (newer stable version if available).
- **Orphan-aware prioritization:** Components linked to `[CONFIRMADO ÓRFÃO]` or `[CANDIDATO A ÓRFÃO]` must prioritize decommissioning evaluation before modernization.
- **Test runner:** Execute tests using `python -m pytest` (no live network calls in tests; mock HTTP transport).

---

### Task 1: Domain Models, Baseline EOL Catalog & Corporate Policy Files

**Files:**
- Create: `src/modernization_models.py`
- Create: `catalog/eol_baseline.json`
- Create: `catalog/tech_policy.json`
- Test: `tests/test_modernization_models.py`

**Interfaces:**
- Produces:
  - `STATUS_EOL`, `STATUS_EOL_SOON`, `STATUS_UPGRADE_RECOMMENDED`, `STATUS_UP_TO_DATE`, `STATUS_INVESTIGATE`
  - `ReleaseCycle`, `CatalogDiscrepancy`, `CatalogLoadMetadata`, `EolCatalog`
  - `ExtractedVersionSignal`, `OsPackageFinding`, `ManualInvestigationItem`, `VersionExtractionResult`
  - `ModernizationFinding`, `ModernizationPlaybookGuide`, `ModernizationAnalysisResult`
  - `catalog/eol_baseline.json`, `catalog/tech_policy.json`

- [ ] **Step 1: Write the failing test**

Create `tests/test_modernization_models.py`:

```python
import json
from pathlib import Path
from src.modernization_models import (
    STATUS_EOL,
    STATUS_EOL_SOON,
    STATUS_UPGRADE_RECOMMENDED,
    STATUS_UP_TO_DATE,
    STATUS_INVESTIGATE,
    ReleaseCycle,
    CatalogLoadMetadata,
    EolCatalog,
    ModernizationAnalysisResult,
)


def test_status_constants_and_display_title():
    assert STATUS_EOL == "EOL / Sem Suporte"
    assert STATUS_EOL_SOON == "EOL Próximo"
    assert STATUS_UPGRADE_RECOMMENDED == "Suportado (Upgrade Recomendado)"
    assert STATUS_UP_TO_DATE == "Atualizado (LTS / Standard)"
    assert STATUS_INVESTIGATE == "Investigar Manualmente"

    result = ModernizationAnalysisResult(
        account_id="807445251352",
        account_name="multicanais-dev",
        account_display="Conta multicanais-dev (807445251352)",
        reference_date="2026-11-19",
        catalog_metadata=CatalogLoadMetadata(source_mode="baseline"),
    )
    assert result.display_title == "Conta multicanais-dev (807445251352)"

    fallback_result = ModernizationAnalysisResult(
        account_id="807445251352",
        account_name="multicanais-dev",
        reference_date="2026-11-19",
        catalog_metadata=CatalogLoadMetadata(source_mode="baseline"),
    )
    assert fallback_result.display_title == "Conta multicanais-dev (807445251352)"


def test_baseline_and_policy_json_files_valid():
    baseline_path = Path("catalog/eol_baseline.json")
    policy_path = Path("catalog/tech_policy.json")
    assert baseline_path.is_file()
    assert policy_path.is_file()

    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    assert "products" in baseline
    for required_product in (
        "amazon-rds-postgresql",
        "amazon-rds-mysql",
        "aws-lambda",
        "amazon-eks",
        "ubuntu",
        "amazon-linux",
        "windows-server",
        "python",
        "nodejs",
        "java",
        "dotnet",
        "openssl",
    ):
        assert required_product in baseline["products"]
        assert len(baseline["products"][required_product]) >= 2

    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    assert policy["approaching_eol_days"] == 180
    assert isinstance(policy.get("approved_versions"), dict)
    assert isinstance(policy.get("product_aliases"), dict)


def test_eol_catalog_container():
    c = ReleaseCycle(product="python", cycle="3.12", eol_date="2028-10-31", lts=False)
    cat = EolCatalog(products={"python": [c]}, metadata=CatalogLoadMetadata(source_mode="baseline"))
    assert cat.get_cycles("python")[0].cycle == "3.12"
    assert cat.get_cycles("unknown") == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_modernization_models.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.modernization_models'`

- [ ] **Step 3: Implement `src/modernization_models.py`, `catalog/eol_baseline.json`, and `catalog/tech_policy.json`**

Create `src/modernization_models.py`:

```python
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
```

Create `catalog/eol_baseline.json` with realistic baseline cycles for AWS managed services, OSes, and major runtimes/databases (marking `lts` and `eol_date` cleanly):

```json
{
  "generated_at": "2026-11-19",
  "products": {
    "amazon-rds-postgresql": [
      {"cycle": "17", "release_date": "2024-11-21", "eol_date": "2029-11-30", "lts": false, "latest_patch": "17.4"},
      {"cycle": "16", "release_date": "2023-11-16", "eol_date": "2029-02-28", "lts": true, "latest_patch": "16.8"},
      {"cycle": "15", "release_date": "2023-03-01", "eol_date": "2028-02-29", "lts": false, "latest_patch": "15.12"},
      {"cycle": "14", "release_date": "2022-03-08", "eol_date": "2027-02-28", "lts": false, "latest_patch": "14.17"},
      {"cycle": "13", "release_date": "2021-02-01", "eol_date": "2026-02-28", "extended_support_date": "2029-02-28", "lts": false, "latest_patch": "13.20"},
      {"cycle": "12", "release_date": "2020-03-31", "eol_date": "2025-02-28", "extended_support_date": "2028-02-29", "lts": false, "latest_patch": "12.22"},
      {"cycle": "11", "release_date": "2019-03-28", "eol_date": "2024-02-29", "extended_support_date": "2027-02-28", "lts": false, "latest_patch": "11.22"}
    ],
    "amazon-rds-mysql": [
      {"cycle": "8.4", "release_date": "2024-09-25", "eol_date": "2029-07-31", "lts": true, "latest_patch": "8.4.4"},
      {"cycle": "8.0", "release_date": "2018-10-17", "eol_date": "2026-07-31", "extended_support_date": "2029-07-31", "lts": false, "latest_patch": "8.0.41"},
      {"cycle": "5.7", "release_date": "2016-02-22", "eol_date": "2024-02-29", "extended_support_date": "2027-02-28", "lts": false, "latest_patch": "5.7.44"}
    ],
    "amazon-rds-mariadb": [
      {"cycle": "11.4", "release_date": "2024-11-18", "eol_date": "2029-05-29", "lts": true, "latest_patch": "11.4.5"},
      {"cycle": "10.11", "release_date": "2023-08-29", "eol_date": "2028-02-16", "lts": true, "latest_patch": "10.11.11"},
      {"cycle": "10.6", "release_date": "2022-02-09", "eol_date": "2026-07-06", "lts": true, "latest_patch": "10.6.21"},
      {"cycle": "10.5", "release_date": "2020-12-03", "eol_date": "2025-06-24", "lts": false, "latest_patch": "10.5.28"},
      {"cycle": "10.4", "release_date": "2019-10-21", "eol_date": "2024-06-18", "lts": false, "latest_patch": "10.4.34"}
    ],
    "aws-lambda": [
      {"cycle": "python3.13", "release_date": "2024-11-15", "eol_date": "2029-06-30", "lts": false},
      {"cycle": "python3.12", "release_date": "2023-12-12", "eol_date": "2028-10-31", "lts": true},
      {"cycle": "python3.11", "release_date": "2023-07-27", "eol_date": "2027-06-30", "lts": false},
      {"cycle": "python3.10", "release_date": "2023-04-18", "eol_date": "2026-10-31", "lts": false},
      {"cycle": "python3.9", "release_date": "2021-08-16", "eol_date": "2025-10-31", "lts": false},
      {"cycle": "python3.8", "release_date": "2019-11-18", "eol_date": "2024-10-14", "lts": false},
      {"cycle": "nodejs22.x", "release_date": "2024-11-20", "eol_date": "2027-04-30", "lts": true},
      {"cycle": "nodejs20.x", "release_date": "2023-11-15", "eol_date": "2026-04-30", "lts": true},
      {"cycle": "nodejs18.x", "release_date": "2022-11-18", "eol_date": "2025-09-01", "lts": false},
      {"cycle": "nodejs16.x", "release_date": "2022-05-12", "eol_date": "2024-06-12", "lts": false},
      {"cycle": "java21", "release_date": "2023-11-16", "eol_date": "2029-09-30", "lts": true},
      {"cycle": "java17", "release_date": "2023-04-13", "eol_date": "2027-10-31", "lts": true},
      {"cycle": "java11", "release_date": "2019-11-18", "eol_date": "2026-06-30", "lts": true},
      {"cycle": "java8.al2", "release_date": "2020-07-30", "eol_date": "2026-01-31", "lts": false},
      {"cycle": "dotnet8", "release_date": "2024-02-22", "eol_date": "2026-11-10", "lts": true},
      {"cycle": "dotnet6", "release_date": "2022-02-24", "eol_date": "2024-11-12", "lts": false}
    ],
    "amazon-eks": [
      {"cycle": "1.33", "release_date": "2025-05-01", "eol_date": "2026-07-31", "lts": false},
      {"cycle": "1.32", "release_date": "2025-01-23", "eol_date": "2026-03-23", "extended_support_date": "2027-03-23", "lts": false},
      {"cycle": "1.31", "release_date": "2024-09-26", "eol_date": "2025-11-26", "extended_support_date": "2026-11-26", "lts": false},
      {"cycle": "1.30", "release_date": "2024-05-23", "eol_date": "2025-07-23", "extended_support_date": "2026-07-23", "lts": false},
      {"cycle": "1.29", "release_date": "2024-01-23", "eol_date": "2025-03-23", "extended_support_date": "2026-03-23", "lts": false},
      {"cycle": "1.28", "release_date": "2023-09-26", "eol_date": "2024-11-26", "extended_support_date": "2025-11-26", "lts": false}
    ],
    "redis": [
      {"cycle": "7.2", "release_date": "2023-08-15", "eol_date": null, "lts": true, "latest_patch": "7.2.7"},
      {"cycle": "7.0", "release_date": "2022-04-27", "eol_date": "2024-08-31", "lts": false, "latest_patch": "7.0.15"},
      {"cycle": "6.2", "release_date": "2021-02-22", "eol_date": "2026-04-30", "lts": false, "latest_patch": "6.2.17"},
      {"cycle": "5.0", "release_date": "2018-10-17", "eol_date": "2022-04-27", "lts": false, "latest_patch": "5.0.14"}
    ],
    "ubuntu": [
      {"cycle": "24.04", "release_date": "2024-04-25", "eol_date": "2029-05-31", "lts": true, "latest_patch": "24.04.2"},
      {"cycle": "22.04", "release_date": "2022-04-21", "eol_date": "2027-06-01", "lts": true, "latest_patch": "22.04.5"},
      {"cycle": "20.04", "release_date": "2020-04-23", "eol_date": "2025-05-29", "lts": true, "latest_patch": "20.04.6"},
      {"cycle": "18.04", "release_date": "2018-04-26", "eol_date": "2023-05-31", "lts": true, "latest_patch": "18.04.6"}
    ],
    "amazon-linux": [
      {"cycle": "2023", "release_date": "2023-03-15", "eol_date": "2029-06-30", "lts": true, "latest_patch": "2023.7"},
      {"cycle": "2", "release_date": "2017-12-13", "eol_date": "2026-06-30", "lts": true, "latest_patch": "2.0"},
      {"cycle": "1", "release_date": "2011-09-26", "eol_date": "2023-12-31", "lts": false, "latest_patch": "2018.03"}
    ],
    "rhel": [
      {"cycle": "9", "release_date": "2022-05-18", "eol_date": "2032-05-31", "lts": true, "latest_patch": "9.5"},
      {"cycle": "8", "release_date": "2019-05-07", "eol_date": "2029-05-31", "lts": true, "latest_patch": "8.10"},
      {"cycle": "7", "release_date": "2014-06-10", "eol_date": "2024-06-30", "lts": true, "latest_patch": "7.9"}
    ],
    "windows-server": [
      {"cycle": "2025", "release_date": "2024-11-01", "eol_date": "2034-10-10", "lts": true},
      {"cycle": "2022", "release_date": "2021-08-18", "eol_date": "2031-10-14", "lts": true},
      {"cycle": "2019", "release_date": "2018-11-13", "eol_date": "2029-01-09", "lts": true},
      {"cycle": "2016", "release_date": "2016-10-12", "eol_date": "2027-01-12", "lts": true},
      {"cycle": "2012-r2", "release_date": "2013-11-25", "eol_date": "2023-10-10", "lts": false}
    ],
    "python": [
      {"cycle": "3.13", "release_date": "2024-10-07", "eol_date": "2029-10-31", "lts": false, "latest_patch": "3.13.3"},
      {"cycle": "3.12", "release_date": "2023-10-02", "eol_date": "2028-10-31", "lts": true, "latest_patch": "3.12.10"},
      {"cycle": "3.11", "release_date": "2022-10-24", "eol_date": "2027-10-31", "lts": false, "latest_patch": "3.11.12"},
      {"cycle": "3.10", "release_date": "2021-10-04", "eol_date": "2026-10-31", "lts": false, "latest_patch": "3.10.17"},
      {"cycle": "3.9", "release_date": "2020-10-05", "eol_date": "2025-10-31", "lts": false, "latest_patch": "3.9.22"},
      {"cycle": "3.8", "release_date": "2019-10-14", "eol_date": "2024-10-07", "lts": false, "latest_patch": "3.8.20"}
    ],
    "nodejs": [
      {"cycle": "23", "release_date": "2024-10-16", "eol_date": "2025-06-01", "lts": false, "latest_patch": "23.11.0"},
      {"cycle": "22", "release_date": "2024-04-24", "eol_date": "2027-04-30", "lts": true, "latest_patch": "22.14.0"},
      {"cycle": "20", "release_date": "2023-04-18", "eol_date": "2026-04-30", "lts": true, "latest_patch": "20.19.0"},
      {"cycle": "18", "release_date": "2022-04-19", "eol_date": "2025-04-30", "lts": true, "latest_patch": "18.20.8"},
      {"cycle": "16", "release_date": "2021-04-20", "eol_date": "2023-09-11", "lts": true, "latest_patch": "16.20.2"}
    ],
    "java": [
      {"cycle": "21", "release_date": "2023-09-19", "eol_date": "2031-09-30", "lts": true, "latest_patch": "21.0.6"},
      {"cycle": "17", "release_date": "2021-09-14", "eol_date": "2029-09-30", "lts": true, "latest_patch": "17.0.14"},
      {"cycle": "11", "release_date": "2018-09-25", "eol_date": "2027-10-31", "lts": true, "latest_patch": "11.0.26"},
      {"cycle": "8", "release_date": "2014-03-18", "eol_date": "2026-12-31", "lts": true, "latest_patch": "8u442"}
    ],
    "dotnet": [
      {"cycle": "9.0", "release_date": "2024-11-12", "eol_date": "2026-05-12", "lts": false, "latest_patch": "9.0.4"},
      {"cycle": "8.0", "release_date": "2023-11-14", "eol_date": "2026-11-10", "lts": true, "latest_patch": "8.0.15"},
      {"cycle": "6.0", "release_date": "2021-11-08", "eol_date": "2024-11-12", "lts": true, "latest_patch": "6.0.36"}
    ],
    "php": [
      {"cycle": "8.4", "release_date": "2024-11-21", "eol_date": "2028-12-31", "lts": false, "latest_patch": "8.4.5"},
      {"cycle": "8.3", "release_date": "2023-11-23", "eol_date": "2027-12-31", "lts": true, "latest_patch": "8.3.19"},
      {"cycle": "8.2", "release_date": "2022-12-08", "eol_date": "2026-12-31", "lts": false, "latest_patch": "8.2.28"},
      {"cycle": "8.1", "release_date": "2021-11-25", "eol_date": "2025-12-31", "lts": false, "latest_patch": "8.1.32"},
      {"cycle": "7.4", "release_date": "2019-11-28", "eol_date": "2022-11-28", "lts": false, "latest_patch": "7.4.33"}
    ],
    "nginx": [
      {"cycle": "1.26", "release_date": "2024-04-16", "eol_date": null, "lts": true, "latest_patch": "1.26.3"},
      {"cycle": "1.24", "release_date": "2023-04-11", "eol_date": "2024-05-29", "lts": false, "latest_patch": "1.24.0"},
      {"cycle": "1.22", "release_date": "2022-05-24", "eol_date": "2023-04-11", "lts": false, "latest_patch": "1.22.1"}
    ],
    "openssl": [
      {"cycle": "3.4", "release_date": "2024-10-22", "eol_date": "2026-10-22", "lts": false, "latest_patch": "3.4.1"},
      {"cycle": "3.0", "release_date": "2021-09-07", "eol_date": "2026-09-07", "lts": true, "latest_patch": "3.0.16"},
      {"cycle": "1.1.1", "release_date": "2018-09-11", "eol_date": "2023-09-11", "lts": true, "latest_patch": "1.1.1w"}
    ],
    "postgresql": [
      {"cycle": "17", "release_date": "2024-09-26", "eol_date": "2029-11-08", "lts": false, "latest_patch": "17.4"},
      {"cycle": "16", "release_date": "2023-09-14", "eol_date": "2028-11-09", "lts": true, "latest_patch": "16.8"},
      {"cycle": "15", "release_date": "2022-10-13", "eol_date": "2027-11-11", "lts": false, "latest_patch": "15.12"},
      {"cycle": "14", "release_date": "2021-09-30", "eol_date": "2026-11-12", "lts": false, "latest_patch": "14.17"},
      {"cycle": "13", "release_date": "2020-09-24", "eol_date": "2025-11-13", "lts": false, "latest_patch": "13.20"}
    ],
    "mysql": [
      {"cycle": "8.4", "release_date": "2024-04-30", "eol_date": "2032-04-30", "lts": true, "latest_patch": "8.4.4"},
      {"cycle": "8.0", "release_date": "2018-04-19", "eol_date": "2026-04-30", "lts": false, "latest_patch": "8.0.41"},
      {"cycle": "5.7", "release_date": "2015-10-21", "eol_date": "2023-10-31", "lts": false, "latest_patch": "5.7.44"}
    ]
  }
}
```

Create `catalog/tech_policy.json`:

```json
{
  "approaching_eol_days": 180,
  "approved_versions": {},
  "product_aliases": {
    "postgres": "postgresql",
    "postgresql": "postgresql",
    "rds-postgres": "amazon-rds-postgresql",
    "rds-postgresql": "amazon-rds-postgresql",
    "rds-mysql": "amazon-rds-mysql",
    "rds-mariadb": "amazon-rds-mariadb",
    "ubuntu linux": "ubuntu",
    "amazon linux 2": "amazon-linux",
    "amazon linux 2023": "amazon-linux",
    "red hat enterprise linux": "rhel",
    "microsoft windows server": "windows-server",
    "node": "nodejs",
    "node.js": "nodejs",
    "openjdk": "java",
    "jdk": "java",
    "jre": "java",
    ".net": "dotnet",
    "dotnet-core": "dotnet"
  }
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_modernization_models.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add src/modernization_models.py catalog/eol_baseline.json catalog/tech_policy.json tests/test_modernization_models.py
git commit -m "feat(modernization): add EOL models, baseline catalog, and tech policy config"
```

---

### Task 2: Hybrid Multi-Source EOL Catalog (`endoflife.date` + AWS Docs + Reconciliation + Graceful Fallback)

**Files:**
- Create: `src/eol_catalog.py`
- Test: `tests/test_eol_catalog.py`

**Interfaces:**
- Consumes: `src/modernization_models.*`, `catalog/eol_baseline.json`, `catalog/tech_policy.json`
- Produces:
  - `load_tech_policy(policy_path: str = "") -> TechPolicyConfig`
  - `parse_aws_docs_table_html(html: str, product: str) -> List[ReleaseCycle]`
  - `reconcile_product_cycles(product: str, eol_cycles: List[ReleaseCycle], aws_cycles: List[ReleaseCycle]) -> Tuple[List[ReleaseCycle], List[CatalogDiscrepancy]]`
  - `load_eol_catalog(offline: bool = False, policy_path: str = "", cache_path: str = "catalog/eol_cache.json", baseline_path: str = "catalog/eol_baseline.json", http_fetcher: Optional[Callable[[str, float], str]] = None) -> EolCatalog`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_eol_catalog.py`:

```python
import json
from pathlib import Path
from urllib.error import URLError

from src.eol_catalog import (
    load_eol_catalog,
    parse_aws_docs_table_html,
    reconcile_product_cycles,
)
from src.modernization_models import ReleaseCycle


def test_parse_aws_docs_table_html_extracts_lambda_runtimes():
    html = """
    <html><body>
      <table>
        <thead>
          <tr><th>Name</th><th>Identifier</th><th>Operating system</th><th>Deprecation date</th><th>Block function create</th></tr>
        </thead>
        <tbody>
          <tr><td>Python 3.12</td><td>python3.12</td><td>Amazon Linux 2023</td><td>Oct 31, 2028</td><td>Nov 30, 2028</td></tr>
          <tr><td>Python 3.8</td><td>python3.8</td><td>Amazon Linux 2</td><td>Oct 14, 2024</td><td>Feb 28, 2025</td></tr>
        </tbody>
      </table>
    </body></html>
    """
    cycles = parse_aws_docs_table_html(html, "aws-lambda")
    by_cycle = {c.cycle: c for c in cycles}
    assert "python3.12" in by_cycle
    assert by_cycle["python3.12"].eol_date == "2028-10-31"
    assert by_cycle["python3.8"].eol_date == "2024-10-14"


def test_reconcile_detects_discrepancy_and_prefers_aws_docs():
    eol_cycles = [
        ReleaseCycle(product="aws-lambda", cycle="python3.10", eol_date="2026-10-31", source="endoflife.date"),
        ReleaseCycle(product="aws-lambda", cycle="python3.12", eol_date="2028-10-31", lts=True, source="endoflife.date"),
    ]
    aws_cycles = [
        ReleaseCycle(product="aws-lambda", cycle="python3.10", eol_date="2026-08-31", source="aws-docs"),
        ReleaseCycle(product="aws-lambda", cycle="python3.12", eol_date="2028-10-31", source="aws-docs"),
    ]

    merged, discrepancies = reconcile_product_cycles("aws-lambda", eol_cycles, aws_cycles)
    by_cycle = {c.cycle: c for c in merged}

    assert len(discrepancies) == 1
    assert discrepancies[0].cycle == "python3.10"
    assert by_cycle["python3.10"].discrepancy_detected is True
    assert by_cycle["python3.10"].eol_date == "2026-08-31"  # AWS Docs wins
    assert by_cycle["python3.12"].discrepancy_detected is False
    assert by_cycle["python3.12"].lts is True  # Preserves LTS metadata from endoflife.date


def test_load_eol_catalog_falls_back_gracefully_with_warning(tmp_path: Path):
    cache_file = tmp_path / "eol_cache.json"
    baseline_file = Path("catalog/eol_baseline.json")

    def failing_fetcher(url: str, timeout: float) -> str:
        raise URLError("Network unreachable")

    catalog = load_eol_catalog(
        offline=False,
        cache_path=str(cache_file),
        baseline_path=str(baseline_file),
        http_fetcher=failing_fetcher,
    )
    assert catalog.metadata.source_mode == "baseline"
    assert len(catalog.metadata.warnings) >= 1
    assert len(catalog.get_cycles("python")) >= 2


def test_load_eol_catalog_writes_cache_on_online_success_and_uses_cache_next_failure(tmp_path: Path):
    cache_file = tmp_path / "eol_cache.json"
    baseline_file = Path("catalog/eol_baseline.json")

    def online_fetcher(url: str, timeout: float) -> str:
        if "endoflife.date/api/python.json" in url:
            return json.dumps([
                {"cycle": "3.13", "eol": "2029-10-31", "lts": False, "latest": "3.13.3"},
                {"cycle": "3.12", "eol": "2028-10-31", "lts": True, "latest": "3.12.10"},
            ])
        if "lambda-runtimes" in url:
            return "<table><tr><th>Identifier</th><th>Deprecation date</th></tr><tr><td>python3.12</td><td>Oct 31, 2028</td></tr></table>"
        raise URLError("not mocked")

    cat1 = load_eol_catalog(
        offline=False,
        cache_path=str(cache_file),
        baseline_path=str(baseline_file),
        http_fetcher=online_fetcher,
        products_subset=["python", "aws-lambda"],
    )
    assert cache_file.is_file()
    assert cat1.metadata.products_from_endoflife >= 1

    # Second run offline/failing should hit cache before baseline
    cat2 = load_eol_catalog(
        offline=False,
        cache_path=str(cache_file),
        baseline_path=str(baseline_file),
        http_fetcher=lambda url, t: (_ for _ in ()).throw(URLError("offline")),
        products_subset=["python", "aws-lambda"],
    )
    assert cat2.metadata.source_mode == "cache"
    assert any("python" in k for k in cat2.products)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_eol_catalog.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.eol_catalog'`

- [ ] **Step 3: Implement `src/eol_catalog.py`**

Create `src/eol_catalog.py` implementing:
- `ENDOFLIFE_PRODUCT_ENDPOINTS` mapping canonical products (`ubuntu`, `rhel`, `amazon-linux`, `windows-server`, `python`, `nodejs`, `java`, `dotnet`, `php`, `nginx`, `openssl`, `postgresql`, `mysql`, `redis`, `amazon-rds-postgresql`, `amazon-rds-mysql`, `amazon-eks`, `aws-lambda`) to `https://endoflife.date/api/<slug>.json`.
- `AWS_DOCS_LIFECYCLE_URLS` mapping `"aws-lambda"`, `"amazon-eks"`, `"amazon-rds-postgresql"`, `"amazon-rds-mysql"`, `"amazon-rds-mariadb"` to their official AWS documentation HTML pages.
- `_TableParser(HTMLParser)` extracting `<table>` rows safely without crashing on malformed tags.
- `_parse_flexible_date(raw: str) -> Optional[str]` normalizing `"Oct 31, 2028"`, `"October 2028"`, `"2028-10-31"`, `"Jul 2026"`, `"false"` (`None`), `"true"` (`is_eol=True`).
- `parse_aws_docs_table_html(html: str, product: str) -> List[ReleaseCycle]` matching columns heuristically (`Identifier`/`Version`/`Major version`/`Kubernetes version` + `Deprecation date`/`Standard support end`/`End of standard support` + optional `Extended support`).
- `reconcile_product_cycles(...)` reconciling `endoflife.date` and `aws-docs` with 7-day tolerance, preserving `lts`/`latest_patch`, and recording `CatalogDiscrepancy` items.
- `load_eol_catalog(...)` using a fast-fail network circuit breaker per provider (if DNS/connection fails on the first URL, skip remaining URLs for that provider in the same run so offline runs don't stall for 18 × 5s!), emitting `[!] Warning EOL: ...` to stdout and recording in `CatalogLoadMetadata.warnings`, merging baseline + cache + online results, writing `catalog/eol_cache.json` on online updates, and applying `catalog/tech_policy.json`.

```python
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from typing import Callable, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
import urllib.request

from src.modernization_models import (
    CatalogDiscrepancy,
    CatalogLoadMetadata,
    EolCatalog,
    ReleaseCycle,
    TechPolicyConfig,
)

DEFAULT_TIMEOUT_SECONDS = 5.0

ENDOFLIFE_API_SLUGS: Dict[str, str] = {
    "amazon-rds-postgresql": "amazon-rds-postgresql",
    "amazon-rds-mysql": "amazon-rds-mysql",
    "aws-lambda": "aws-lambda",
    "amazon-eks": "amazon-eks",
    "ubuntu": "ubuntu",
    "amazon-linux": "amazon-linux",
    "rhel": "rhel",
    "windows-server": "windows-server",
    "python": "python",
    "nodejs": "nodejs",
    "java": "oracle-jdk",
    "dotnet": "dotnet",
    "php": "php",
    "nginx": "nginx",
    "openssl": "openssl",
    "postgresql": "postgresql",
    "mysql": "mysql",
    "redis": "redis",
}

AWS_DOCS_LIFECYCLE_URLS: Dict[str, str] = {
    "aws-lambda": "https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtimes.html",
    "amazon-eks": "https://docs.aws.amazon.com/eks/latest/userguide/kubernetes-versions.html",
    "amazon-rds-postgresql": "https://docs.aws.amazon.com/AmazonRDS/latest/PostgreSQLReleaseNotes/postgresql-release-calendar.html",
    "amazon-rds-mysql": "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/MySQL.Concepts.VersionMgmt.html",
    "amazon-rds-mariadb": "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/MariaDB.Concepts.VersionMgmt.html",
}

_MONTH_FORMATS = (
    "%Y-%m-%d",
    "%b %d, %Y",
    "%B %d, %Y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %Y",
    "%B %Y",
)


class _HtmlTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tables: List[List[List[str]]] = []
        self._in_table = False
        self._in_row = False
        self._in_cell = False
        self._current_table: List[List[str]] = []
        self._current_row: List[str] = []
        self._current_cell: List[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        t = tag.lower()
        if t == "table":
            self._in_table = True
            self._current_table = []
        elif t == "tr" and self._in_table:
            self._in_row = True
            self._current_row = []
        elif t in ("th", "td") and self._in_row:
            self._in_cell = True
            self._current_cell = []

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._current_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("th", "td") and self._in_cell:
            text = re.sub(r"\s+", " ", "".join(self._current_cell)).strip()
            self._current_row.append(text)
            self._in_cell = False
        elif t == "tr" and self._in_row:
            if any(cell for cell in self._current_row):
                self._current_table.append(self._current_row)
            self._in_row = False
        elif t == "table" and self._in_table:
            if self._current_table:
                self.tables.append(self._current_table)
            self._in_table = False


def _default_http_fetcher(url: str, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "aws-resource-mapping-finops/1.0 (+offline-resilient)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _parse_flexible_date(raw: object) -> Tuple[Optional[str], Optional[bool]]:
    if isinstance(raw, bool):
        return (None, raw)
    text = str(raw or "").strip()
    if not text or text.lower() in ("false", "none", "n/a", "-", "tbd", "not announced"):
        return (None, False if text.lower() == "false" else None)
    if text.lower() == "true":
        return (None, True)
    cleaned = re.sub(r"\s*\(.*?\)", "", text).strip()
    for fmt in _MONTH_FORMATS:
        try:
            dt = datetime.strptime(cleaned, fmt)
            return (dt.strftime("%Y-%m-%d"), None)
        except ValueError:
            continue
    iso_match = re.search(r"(\d{4}-\d{2}-\d{2})", cleaned)
    if iso_match:
        return (iso_match.group(1), None)
    return (None, None)


def _normalize_cycle_id(product: str, raw_cycle: str) -> str:
    text = raw_cycle.strip().lower()
    if product == "aws-lambda":
        return text.replace(" ", "")
    m = re.search(r"(\d+(?:\.\d+)*)", text)
    return m.group(1) if m else text


def parse_aws_docs_table_html(html: str, product: str) -> List[ReleaseCycle]:
    parser = _HtmlTableParser()
    parser.feed(html)
    cycles: Dict[str, ReleaseCycle] = {}

    for table in parser.tables:
        if len(table) < 2:
            continue
        headers = [h.lower() for h in table[0]]
        id_col = next(
            (i for i, h in enumerate(headers) if any(k in h for k in ("identifier", "kubernetes version", "major version", "rds release", "version"))),
            None,
        )
        eol_col = next(
            (i for i, h in enumerate(headers) if any(k in h for k in ("deprecation", "standard support end", "end of standard support", "rds end of standard"))),
            None,
        )
        ext_col = next(
            (i for i, h in enumerate(headers) if "extended support" in h),
            None,
        )
        if id_col is None or eol_col is None:
            continue

        for row in table[1:]:
            if len(row) <= max(id_col, eol_col):
                continue
            raw_id = row[id_col].strip()
            if not raw_id:
                continue
            cycle_id = _normalize_cycle_id(product, raw_id)
            eol_date, is_eol = _parse_flexible_date(row[eol_col])
            ext_date = None
            if ext_col is not None and len(row) > ext_col:
                ext_date, _ = _parse_flexible_date(row[ext_col])
            if eol_date is None and is_eol is None:
                continue
            cycles[cycle_id] = ReleaseCycle(
                product=product,
                cycle=cycle_id,
                eol_date=eol_date,
                is_eol=is_eol,
                extended_support_date=ext_date,
                source="aws-docs",
            )

    return list(cycles.values())


def parse_endoflife_json(payload: str, product: str) -> List[ReleaseCycle]:
    raw_items = json.loads(payload)
    if not isinstance(raw_items, list):
        raise ValueError(f"Resposta inesperada de endoflife.date para {product}")
    cycles: List[ReleaseCycle] = []
    for item in raw_items:
        if not isinstance(item, dict) or "cycle" not in item:
            continue
        eol_date, is_eol = _parse_flexible_date(item.get("eol"))
        ext_date, _ = _parse_flexible_date(item.get("extendedSupport"))
        cycles.append(
            ReleaseCycle(
                product=product,
                cycle=str(item["cycle"]).strip().lower(),
                release_date=str(item.get("releaseDate") or "") or None,
                eol_date=eol_date,
                is_eol=is_eol,
                extended_support_date=ext_date,
                lts=bool(item.get("lts", False)),
                latest_patch=str(item.get("latest") or "") or None,
                source="endoflife.date",
            )
        )
    return cycles


def _date_diff_days(d1: Optional[str], d2: Optional[str]) -> Optional[int]:
    if not d1 or not d2:
        return None
    try:
        dt1 = datetime.strptime(d1, "%Y-%m-%d").date()
        dt2 = datetime.strptime(d2, "%Y-%m-%d").date()
        return abs((dt1 - dt2).days)
    except ValueError:
        return None


def reconcile_product_cycles(
    product: str,
    eol_cycles: List[ReleaseCycle],
    aws_cycles: List[ReleaseCycle],
) -> Tuple[List[ReleaseCycle], List[CatalogDiscrepancy]]:
    eol_map = {c.cycle.lower(): c for c in eol_cycles}
    aws_map = {c.cycle.lower(): c for c in aws_cycles}
    all_keys = list(dict.fromkeys(list(eol_map.keys()) + list(aws_map.keys())))

    merged: List[ReleaseCycle] = []
    discrepancies: List[CatalogDiscrepancy] = []

    for key in all_keys:
        ec = eol_map.get(key)
        ac = aws_map.get(key)
        if ec and not ac:
            merged.append(ec)
            continue
        if ac and not ec:
            merged.append(ac)
            continue
        assert ec is not None and ac is not None

        diff_days = _date_diff_days(ec.eol_date, ac.eol_date)
        status_mismatch = (ec.eol_date is None) != (ac.eol_date is None)
        has_discrepancy = (diff_days is not None and diff_days > 7) or status_mismatch

        note = ""
        if has_discrepancy:
            eol_val = ec.eol_date or ("EOL" if ec.is_eol else "Ativo")
            aws_val = ac.eol_date or ("EOL" if ac.is_eol else "Ativo")
            note = f"endoflife.date: {eol_val} vs AWS Docs: {aws_val}"
            discrepancies.append(
                CatalogDiscrepancy(
                    product=product,
                    cycle=ec.cycle,
                    endoflife_value=eol_val,
                    aws_docs_value=aws_val,
                    resolution="Adotada referência oficial AWS Docs",
                )
            )

        merged.append(
            ReleaseCycle(
                product=product,
                cycle=ec.cycle,
                release_date=ec.release_date or ac.release_date,
                eol_date=ac.eol_date or ec.eol_date,
                is_eol=ac.is_eol if ac.is_eol is not None else ec.is_eol,
                extended_support_date=ac.extended_support_date or ec.extended_support_date,
                lts=ec.lts or ac.lts,
                latest_patch=ec.latest_patch,
                source="reconciled",
                discrepancy_detected=has_discrepancy,
                discrepancy_note=note,
            )
        )

    return merged, discrepancies


def load_tech_policy(policy_path: str = "") -> TechPolicyConfig:
    target = Path(policy_path) if policy_path else Path("catalog/tech_policy.json")
    if not target.is_file():
        return TechPolicyConfig()
    data = json.loads(target.read_text(encoding="utf-8"))
    return TechPolicyConfig(
        approaching_eol_days=int(data.get("approaching_eol_days", 180)),
        approved_versions=dict(data.get("approved_versions", {})),
        product_aliases={k.lower(): v for k, v in data.get("product_aliases", {}).items()},
    )


def _cycles_from_json_dict(raw_products: Dict[str, List[dict]], source_label: str) -> Dict[str, List[ReleaseCycle]]:
    parsed: Dict[str, List[ReleaseCycle]] = {}
    for product, items in raw_products.items():
        parsed[product] = [
            ReleaseCycle(
                product=product,
                cycle=str(item["cycle"]).lower(),
                release_date=item.get("release_date"),
                eol_date=item.get("eol_date"),
                is_eol=item.get("is_eol"),
                extended_support_date=item.get("extended_support_date"),
                lts=bool(item.get("lts", False)),
                latest_patch=item.get("latest_patch"),
                source=item.get("source", source_label),
                discrepancy_detected=bool(item.get("discrepancy_detected", False)),
                discrepancy_note=str(item.get("discrepancy_note", "")),
            )
            for item in items
        ]
    return parsed


def _save_cache(cache_path: Path, products: Dict[str, List[ReleaseCycle]]) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    serializable = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "products": {
            product: [
                {
                    "cycle": c.cycle,
                    "release_date": c.release_date,
                    "eol_date": c.eol_date,
                    "is_eol": c.is_eol,
                    "extended_support_date": c.extended_support_date,
                    "lts": c.lts,
                    "latest_patch": c.latest_patch,
                    "source": c.source,
                    "discrepancy_detected": c.discrepancy_detected,
                    "discrepancy_note": c.discrepancy_note,
                }
                for c in cycles
            ]
            for product, cycles in products.items()
        },
    }
    cache_path.write_text(json.dumps(serializable, indent=2, ensure_ascii=False), encoding="utf-8")


def load_eol_catalog(
    offline: bool = False,
    policy_path: str = "",
    cache_path: str = "catalog/eol_cache.json",
    baseline_path: str = "catalog/eol_baseline.json",
    http_fetcher: Optional[Callable[[str, float], str]] = None,
    products_subset: Optional[List[str]] = None,
) -> EolCatalog:
    policy = load_tech_policy(policy_path)
    meta = CatalogLoadMetadata(
        loaded_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )

    baseline_file = Path(baseline_path)
    baseline_products: Dict[str, List[ReleaseCycle]] = {}
    if baseline_file.is_file():
        baseline_raw = json.loads(baseline_file.read_text(encoding="utf-8"))
        baseline_products = _cycles_from_json_dict(baseline_raw.get("products", {}), "baseline")

    cache_file = Path(cache_path)
    cache_products: Dict[str, List[ReleaseCycle]] = {}
    if cache_file.is_file():
        try:
            cache_raw = json.loads(cache_file.read_text(encoding="utf-8"))
            cache_products = _cycles_from_json_dict(cache_raw.get("products", {}), "cache")
        except Exception as exc:
            msg = f"Cache EOL corrompido ({cache_file}); ignorado: {exc}"
            print(f"[!] Warning EOL: {msg}")
            meta.warnings.append(msg)

    consolidated: Dict[str, List[ReleaseCycle]] = dict(baseline_products)
    consolidated.update(cache_products)

    target_products = products_subset or list(
        dict.fromkeys(list(baseline_products.keys()) + list(ENDOFLIFE_API_SLUGS.keys()) + list(AWS_DOCS_LIFECYCLE_URLS.keys()))
    )

    if offline:
        meta.source_mode = "cache" if cache_products else "baseline"
        meta.products_from_fallback = len(consolidated)
        return EolCatalog(products=consolidated, metadata=meta, policy=policy)

    fetcher = http_fetcher or _default_http_fetcher
    endoflife_circuit_open = False
    aws_circuit_open = False
    online_updated = False

    for product in target_products:
        eol_cycles: List[ReleaseCycle] = []
        aws_cycles: List[ReleaseCycle] = []

        if product in ENDOFLIFE_API_SLUGS and not endoflife_circuit_open:
            slug = ENDOFLIFE_API_SLUGS[product]
            url = f"https://endoflife.date/api/{slug}.json"
            try:
                payload = fetcher(url, DEFAULT_TIMEOUT_SECONDS)
                eol_cycles = parse_endoflife_json(payload, product)
                meta.products_from_endoflife += 1
            except (URLError, HTTPError, TimeoutError, OSError, ValueError) as exc:
                msg = f"Falha na coleta endoflife.date ({product}): {exc}"
                print(f"[!] Warning EOL: {msg}")
                meta.warnings.append(msg)
                if isinstance(exc, (URLError, TimeoutError, OSError)) and not isinstance(exc, HTTPError):
                    endoflife_circuit_open = True

        if product in AWS_DOCS_LIFECYCLE_URLS and not aws_circuit_open:
            url = AWS_DOCS_LIFECYCLE_URLS[product]
            try:
                html = fetcher(url, DEFAULT_TIMEOUT_SECONDS)
                aws_cycles = parse_aws_docs_table_html(html, product)
                if not aws_cycles:
                    raise ValueError("Nenhuma linha de ciclo encontrada na tabela HTML da AWS")
                meta.products_from_aws_docs += 1
            except (URLError, HTTPError, TimeoutError, OSError, ValueError) as exc:
                msg = f"Falha na coleta AWS Docs ({product}): {exc}"
                print(f"[!] Warning EOL: {msg}")
                meta.warnings.append(msg)
                if isinstance(exc, (URLError, TimeoutError, OSError)) and not isinstance(exc, HTTPError):
                    aws_circuit_open = True

        if eol_cycles or aws_cycles:
            online_updated = True
            merged, discrepancies = reconcile_product_cycles(product, eol_cycles, aws_cycles)
            # Preserve baseline LTS hints if online source omitted them
            if product in baseline_products:
                lts_map = {c.cycle: c.lts for c in baseline_products[product]}
                for c in merged:
                    if not c.lts and lts_map.get(c.cycle):
                        c.lts = True
            consolidated[product] = merged
            meta.discrepancies.extend(discrepancies)
        else:
            meta.products_from_fallback += 1

    if online_updated:
        try:
            _save_cache(cache_file, consolidated)
        except OSError as exc:
            msg = f"Não foi possível gravar cache EOL ({cache_file}): {exc}"
            print(f"[!] Warning EOL: {msg}")
            meta.warnings.append(msg)
        meta.source_mode = "online+reconciled" if not meta.warnings else "online+partial"
    else:
        meta.source_mode = "cache" if cache_products else "baseline"
        fallback_msg = f"Coleta online indisponível; utilizando fallback local ({meta.source_mode})."
        print(f"[!] Warning EOL: {fallback_msg}")
        meta.warnings.append(fallback_msg)

    return EolCatalog(products=consolidated, metadata=meta, policy=policy)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_eol_catalog.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add src/eol_catalog.py tests/test_eol_catalog.py
git commit -m "feat(modernization): implement multi-source EOL catalog with AWS reconciliation and fallback"
```

---

### Task 3: Multi-Source Version Extractors (AWS Snapshots + PLA Normalization + CSV Gaps)

**Files:**
- Create: `src/version_extractors.py`
- Test: `tests/test_version_extractors.py`

**Interfaces:**
- Consumes: `ResourceRecord`, `OrphanAnalysisResult`, `VulnerabilityAccountReport`, `TechPolicyConfig`, `src/modernization_models.*`
- Produces:
  - `normalize_os_string(raw_os: str, policy: Optional[TechPolicyConfig] = None) -> Optional[Tuple[str, str]]`
  - `extract_version_signals(input_dir: str, resources: List[ResourceRecord], vuln_report: Optional[VulnerabilityAccountReport] = None, orphan_analysis: Optional[OrphanAnalysisResult] = None, policy: Optional[TechPolicyConfig] = None) -> VersionExtractionResult`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_version_extractors.py`:

```python
import json
from pathlib import Path

from src.models import ResourceRecord
from src.modernization_models import TechPolicyConfig
from src.version_extractors import extract_version_signals, normalize_os_string
from src.vulnerability_models import (
    AssetCorrelationSummary,
    CorrelatedVulnerability,
    VulnerabilityAccountReport,
    VulnerabilityRecord,
    VulnerabilitySummaryMetrics,
)


def test_normalize_os_string_variants():
    policy = TechPolicyConfig(product_aliases={"ubuntu linux": "ubuntu"})
    assert normalize_os_string("Ubuntu 20.04.6 LTS", policy) == ("ubuntu", "20.04")
    assert normalize_os_string("Amazon Linux 2", policy) == ("amazon-linux", "2")
    assert normalize_os_string("Amazon Linux 2023.5", policy) == ("amazon-linux", "2023")
    assert normalize_os_string("Red Hat Enterprise Linux 8.9", policy) == ("rhel", "8")
    assert normalize_os_string("Microsoft Windows Server 2016 Standard", policy) == ("windows-server", "2016")
    assert normalize_os_string("Windows Server 2012 R2", policy) == ("windows-server", "2012-r2")


def test_extract_from_aws_cli_json_snapshots(tmp_path: Path):
    snap_dir = tmp_path / "snapshots"
    snap_dir.mkdir()
    (snap_dir / "rds.json").write_text(
        json.dumps({
            "DBInstances": [
                {
                    "DBInstanceIdentifier": "canaisdb-02",
                    "DBInstanceArn": "arn:aws:rds:ca-central-1:807445251352:db:canaisdb-02",
                    "Engine": "postgres",
                    "EngineVersion": "13.14",
                }
            ]
        }),
        encoding="utf-8",
    )
    (snap_dir / "lambda.json").write_text(
        json.dumps({
            "Functions": [
                {
                    "FunctionName": "Inventario-AWS",
                    "FunctionArn": "arn:aws:lambda:us-east-1:807445251352:function:Inventario-AWS",
                    "Runtime": "python3.8",
                }
            ]
        }),
        encoding="utf-8",
    )

    resources = [
        ResourceRecord(
            identifier="canaisdb-02",
            arn="arn:aws:rds:ca-central-1:807445251352:db:canaisdb-02",
            resource_type="rds:db",
            region="ca-central-1",
            aws_account="807445251352",
            service="rds",
            inferred_app="Canais Digitais",
        ),
        ResourceRecord(
            identifier="Inventario-AWS",
            arn="arn:aws:lambda:us-east-1:807445251352:function:Inventario-AWS",
            resource_type="lambda:function",
            region="us-east-1",
            aws_account="807445251352",
            service="lambda",
            inferred_app="Governança",
        ),
        ResourceRecord(
            identifier="i-no-version",
            arn="arn:aws:ec2:ca-central-1:807445251352:instance/i-no-version",
            resource_type="ec2:instance",
            region="ca-central-1",
            aws_account="807445251352",
            service="ec2",
            inferred_app="Canais Digitais",
        ),
    ]

    extracted = extract_version_signals(str(tmp_path), resources)
    assert len(extracted.signals) == 2
    products = {(s.resource_identifier, s.product_id, s.current_version) for s in extracted.signals}
    assert ("canaisdb-02", "amazon-rds-postgresql", "13.14") in products
    assert ("Inventario-AWS", "aws-lambda", "python3.8") in products

    # EC2 without snapshot or PLA goes to manual investigation
    assert len(extracted.manual_items) == 1
    assert extracted.manual_items[0].resource_identifier == "i-no-version"
    assert extracted.manual_items[0].playbook_id == "PLAY-MOD-EC2-SSM"


def test_extract_from_pla_os_core_runtime_and_secondary_packages(tmp_path: Path):
    resources = [
        ResourceRecord(
            identifier="i-012345",
            arn="arn:aws:ec2:us-east-1:807445251352:instance/i-012345",
            resource_type="ec2:instance",
            region="us-east-1",
            aws_account="807445251352",
            service="ec2",
            inferred_app="Canais Digitais",
        )
    ]
    rec_openssl = VulnerabilityRecord(
        vulnerability_id="V-1",
        status="Aberta",
        vulnerability_name="OpenSSL 1.1.1k Outdated",
        asset_name="web-01",
        cmdb_asset_name="-",
        hostname="web-01",
        asset_id="i-012345",
        ip="10.0.0.1",
        operating_system="Ubuntu 20.04.6 LTS",
        risk_factor="High",
        score_gv=8.0,
        severity_gv="Alta",
        account_id="807445251352",
        cloud_account="multicanais-dev",
        provider="AWS",
        port="443",
        exposed_asset=True,
        cve="CVE-2024-0001",
        discovered_at="-",
        last_seen_at="-",
        days_open="10",
        sla_associated="-",
        sla_breached=False,
        exploited_via_pentest=False,
        block_eligible=False,
        block_status="-",
        block_deadline="-",
        support_3="-",
        support_3_manager="-",
        tags="-",
        raw_fields={
            "Pacote": "openssl",
            "Versão da aplicacao": "1.1.1k",
            "Solução": "Atualizar OpenSSL para 3.0+",
        },
    )
    rec_curl = VulnerabilityRecord(
        vulnerability_id="V-2",
        status="Aberta",
        vulnerability_name="curl heap overflow",
        asset_name="web-01",
        cmdb_asset_name="-",
        hostname="web-01",
        asset_id="i-012345",
        ip="10.0.0.1",
        operating_system="Ubuntu 20.04.6 LTS",
        risk_factor="Medium",
        score_gv=5.5,
        severity_gv="Média",
        account_id="807445251352",
        cloud_account="multicanais-dev",
        provider="AWS",
        port="443",
        exposed_asset=True,
        cve="CVE-2024-0002",
        discovered_at="-",
        last_seen_at="-",
        days_open="5",
        sla_associated="-",
        sla_breached=False,
        exploited_via_pentest=False,
        block_eligible=False,
        block_status="-",
        block_deadline="-",
        support_3="-",
        support_3_manager="-",
        tags="-",
        raw_fields={
            "Pacote": "libcurl4",
            "Versão da aplicacao": "7.68.0",
            "Solução": "apt-get install --only-upgrade curl",
        },
    )

    vuln_report = VulnerabilityAccountReport(
        account_id="807445251352",
        account_name="multicanais-dev",
        account_display="Conta multicanais-dev (807445251352)",
        metrics=VulnerabilitySummaryMetrics(
            total_vulnerabilities=2,
            open_vulnerabilities=2,
            severity_breakdown={"Alta": 1, "Média": 1},
            sla_breached_count=0,
            exposed_vulnerabilities_count=2,
            pentest_exploited_count=0,
            block_eligible_count=0,
            unique_assets_total=1,
            unique_assets_matched=1,
            unique_assets_unmatched=0,
            unique_assets_orphan=0,
            top_vulnerabilities=[],
            top_services=[],
        ),
        asset_summaries=[],
        correlated_records=[
            CorrelatedVulnerability(
                record=rec_openssl,
                match_status="Ativo no Inventário",
                match_method="asset_id",
                matched_resource_id="i-012345",
                matched_resource_arn=resources[0].arn,
                matched_service="ec2",
                matched_resource_type="ec2:instance",
                matched_region="us-east-1",
                matched_app="Canais Digitais",
            ),
            CorrelatedVulnerability(
                record=rec_curl,
                match_status="Ativo no Inventário",
                match_method="asset_id",
                matched_resource_id="i-012345",
                matched_resource_arn=resources[0].arn,
                matched_service="ec2",
                matched_resource_type="ec2:instance",
                matched_region="us-east-1",
                matched_app="Canais Digitais",
            ),
        ],
        original_headers=[],
    )

    extracted = extract_version_signals(str(tmp_path), resources, vuln_report=vuln_report)
    products = {(s.product_id, s.current_version) for s in extracted.signals}
    assert ("ubuntu", "20.04") in products
    assert ("openssl", "1.1.1k") in products
    # EC2 now has OS confirmed via PLA so it shouldn't be in manual_items
    assert extracted.manual_items == []
    # Secondary OS package goes into os_package_findings
    assert len(extracted.os_package_findings) == 1
    assert extracted.os_package_findings[0].package_name == "libcurl4"
    assert "apt-get" in extracted.os_package_findings[0].pla_solution
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_version_extractors.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.version_extractors'`

- [ ] **Step 3: Implement `src/version_extractors.py`**

Create `src/version_extractors.py` covering:
- `normalize_os_string`: regex matching Ubuntu (`24.04`/`22.04`/`20.04`/`18.04`), Amazon Linux (`2023`, `2`, `1`), RHEL / Red Hat (`9`, `8`, `7`), Windows Server (`2025`, `2022`, `2019`, `2016`, `2012-r2`, `2012`).
- `_parse_core_package_from_pla`: detects `python`, `nodejs`, `java`, `dotnet`, `php`, `nginx`, `openssl`, `postgresql`, `mysql`, `redis` from `Pacote`, `Versão da aplicacao`, `vulnerability_name`, `Evidência`.
- `_load_snapshots`: reads `*.json` under `<input_dir>/snapshots/` (and `<input_dir>/*.json`) safely, classifying by JSON top-level keys (`DBInstances`, `Functions`, `CacheClusters`, `Clusters`, `cluster`, `InstanceInformationList`, `Reservations`, `DomainStatusList`).
- Maps RDS `Engine` (`postgres` -> `amazon-rds-postgresql`, `mysql`/`aurora-mysql` -> `amazon-rds-mysql`, `mariadb` -> `amazon-rds-mariadb`) and ElastiCache/MemoryDB `Engine` (`redis`/`valkey` -> `redis`).
- Maps version-sensitive CSV resource types without confirmed signal to `ManualInvestigationItem` with playbook IDs (`PLAY-MOD-RDS`, `PLAY-MOD-LAMBDA`, `PLAY-MOD-EC2-SSM`, `PLAY-MOD-CACHE`, `PLAY-MOD-EKS`, `PLAY-MOD-OPENSEARCH`, `PLAY-MOD-ECS`).
- Flags orphan status by indexing `orphan_analysis.candidates` if provided.

```python
import json
from pathlib import Path
import re
from typing import Dict, List, Optional, Set, Tuple

from src.models import OrphanAnalysisResult, ResourceRecord
from src.modernization_models import (
    ExtractedVersionSignal,
    ManualInvestigationItem,
    OsPackageFinding,
    TechPolicyConfig,
    VersionExtractionResult,
)
from src.vulnerability_models import VulnerabilityAccountReport, severity_rank

PRODUCT_DISPLAY_NAMES: Dict[str, str] = {
    "amazon-rds-postgresql": "Amazon RDS PostgreSQL",
    "amazon-rds-mysql": "Amazon RDS MySQL",
    "amazon-rds-mariadb": "Amazon RDS MariaDB",
    "aws-lambda": "AWS Lambda Runtime",
    "amazon-eks": "Amazon EKS (Kubernetes)",
    "redis": "Redis (ElastiCache / MemoryDB)",
    "ubuntu": "Ubuntu Linux",
    "amazon-linux": "Amazon Linux",
    "rhel": "Red Hat Enterprise Linux",
    "windows-server": "Microsoft Windows Server",
    "python": "Python",
    "nodejs": "Node.js",
    "java": "Java (JDK/JRE)",
    "dotnet": ".NET",
    "php": "PHP",
    "nginx": "NGINX",
    "openssl": "OpenSSL",
    "postgresql": "PostgreSQL",
    "mysql": "MySQL",
}

SENSITIVE_RESOURCE_PLAYBOOK: Dict[str, Tuple[str, str]] = {
    "rds:db": ("PLAY-MOD-RDS", "Instância RDS sem Engine/Versão no CSV"),
    "rds:cluster": ("PLAY-MOD-RDS", "Cluster RDS/Aurora sem Engine/Versão no CSV"),
    "lambda:function": ("PLAY-MOD-LAMBDA", "Função Lambda sem Runtime no CSV"),
    "ec2:instance": ("PLAY-MOD-EC2-SSM", "Instância EC2 sem SO/AMI identificado via SSM ou PLA"),
    "elasticache:cluster": ("PLAY-MOD-CACHE", "Cluster ElastiCache sem versão de Engine no CSV"),
    "elasticache:replicationgroup": ("PLAY-MOD-CACHE", "Replication Group ElastiCache sem versão no CSV"),
    "memorydb:cluster": ("PLAY-MOD-CACHE", "Cluster MemoryDB sem versão de Engine no CSV"),
    "eks:cluster": ("PLAY-MOD-EKS", "Cluster EKS sem versão Kubernetes no CSV"),
    "es:domain": ("PLAY-MOD-OPENSEARCH", "Domínio OpenSearch/Elasticsearch sem EngineVersion no CSV"),
    "opensearch:domain": ("PLAY-MOD-OPENSEARCH", "Domínio OpenSearch sem EngineVersion no CSV"),
    "ecs:cluster": ("PLAY-MOD-OS-INTERNO", "Cluster ECS sem versão de plataforma/imagens no CSV"),
}

_CORE_PACKAGE_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("openssl", re.compile(r"\bopenssl\b", re.IGNORECASE)),
    ("python", re.compile(r"\bpython3?(?:\.\d+)?\b", re.IGNORECASE)),
    ("nodejs", re.compile(r"\bnode(?:\.?js)?\b", re.IGNORECASE)),
    ("java", re.compile(r"\b(?:openjdk|java|jdk|jre)\b", re.IGNORECASE)),
    ("dotnet", re.compile(r"\b(?:dotnet|\.net)\b", re.IGNORECASE)),
    ("php", re.compile(r"\bphp\d*(?:\.\d+)?\b", re.IGNORECASE)),
    ("nginx", re.compile(r"\bnginx\b", re.IGNORECASE)),
    ("postgresql", re.compile(r"\bpostgres(?:ql)?\b", re.IGNORECASE)),
    ("mysql", re.compile(r"\bmysql\b", re.IGNORECASE)),
    ("redis", re.compile(r"\bredis\b", re.IGNORECASE)),
]


def normalize_os_string(
    raw_os: str,
    policy: Optional[TechPolicyConfig] = None,
) -> Optional[Tuple[str, str]]:
    text = (raw_os or "").strip()
    if not text or text == "-":
        return None
    low = text.lower()

    if "ubuntu" in low:
        m = re.search(r"(\d{2}\.\d{2})", low)
        if m:
            return ("ubuntu", m.group(1))
    if "amazon linux" in low or "amzn" in low:
        if "2023" in low:
            return ("amazon-linux", "2023")
        if re.search(r"\b2\b|amzn2", low):
            return ("amazon-linux", "2")
        if "2018" in low or re.search(r"\b1\b", low):
            return ("amazon-linux", "1")
    if "red hat" in low or "rhel" in low:
        m = re.search(r"\b(7|8|9)(?:\.\d+)?\b", low)
        if m:
            return ("rhel", m.group(1))
    if "windows server" in low:
        if "2012 r2" in low or "2012-r2" in low:
            return ("windows-server", "2012-r2")
        m = re.search(r"(2025|2022|2019|2016|2012)", low)
        if m:
            return ("windows-server", m.group(1))

    if policy and policy.product_aliases:
        for alias, pid in policy.product_aliases.items():
            if alias in low:
                m = re.search(r"(\d+(?:\.\d+)?)", low)
                if m:
                    return (pid, m.group(1))
    return None


def _extract_version_number(text: str) -> str:
    m = re.search(r"(\d+(?:\.\d+)+[a-z]?|\d+)", text or "", re.IGNORECASE)
    return m.group(1) if m else ""


def _detect_core_software_from_pla(
    pkg: str,
    app_ver: str,
    vuln_name: str,
    evidence: str,
) -> Optional[Tuple[str, str]]:
    haystack = " ".join(p for p in (pkg, vuln_name) if p and p != "-")
    for product_id, pat in _CORE_PACKAGE_PATTERNS:
        if pat.search(haystack):
            ver = _extract_version_number(app_ver) or _extract_version_number(vuln_name) or _extract_version_number(evidence)
            if ver:
                return (product_id, ver)
    return None


def _build_resource_lookup(resources: List[ResourceRecord]) -> Dict[str, ResourceRecord]:
    lookup: Dict[str, ResourceRecord] = {}
    for r in resources:
        if r.arn:
            lookup[r.arn.lower()] = r
            if "/" in r.arn:
                lookup[r.arn.split("/")[-1].lower()] = r
        if r.identifier:
            lookup[r.identifier.lower()] = r
        if r.resource_name and r.resource_name != "-":
            lookup[r.resource_name.lower()] = r
    return lookup


def _match_resource(lookup: Dict[str, ResourceRecord], *keys: str) -> Optional[ResourceRecord]:
    for key in keys:
        if key and key != "-" and key.lower() in lookup:
            return lookup[key.lower()]
    return None


def _discover_snapshot_files(input_dir: str) -> List[Path]:
    root = Path(input_dir)
    files: List[Path] = []
    snap_dir = root / "snapshots"
    if snap_dir.is_dir():
        files.extend(sorted(snap_dir.glob("*.json")))
    files.extend(sorted(root.glob("*.json")))
    return files


def _map_rds_engine(engine: str) -> str:
    low = (engine or "").lower()
    if "postgres" in low:
        return "amazon-rds-postgresql"
    if "mariadb" in low:
        return "amazon-rds-mariadb"
    if "mysql" in low:
        return "amazon-rds-mysql"
    return f"rds-{low}" if low else "rds"


def _parse_snapshot_file(
    file_path: Path,
    lookup: Dict[str, ResourceRecord],
    policy: Optional[TechPolicyConfig],
) -> List[ExtractedVersionSignal]:
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(data, dict):
        return []

    signals: List[ExtractedVersionSignal] = []

    if isinstance(data.get("DBInstances"), list):
        for db in data["DBInstances"]:
            ident = str(db.get("DBInstanceIdentifier") or "-")
            arn = str(db.get("DBInstanceArn") or "-")
            engine = str(db.get("Engine") or "")
            ver = str(db.get("EngineVersion") or "")
            if not ver:
                continue
            pid = _map_rds_engine(engine)
            res = _match_resource(lookup, arn, ident)
            signals.append(
                ExtractedVersionSignal(
                    resource_identifier=res.identifier if res else ident,
                    resource_arn=res.arn if res else arn,
                    resource_name=res.resource_name if res else ident,
                    aws_service="rds",
                    resource_type="rds:db",
                    region=res.region if res else "-",
                    inferred_app=res.inferred_app if res else "Não Identificado",
                    layer="Serviço Gerenciado AWS",
                    product_id=pid,
                    product_display=PRODUCT_DISPLAY_NAMES.get(pid, pid),
                    current_version=ver,
                    raw_version_text=f"{engine} {ver}".strip(),
                    version_source=f"Snapshot AWS ({file_path.name})",
                    matched_to_inventory=res is not None,
                )
            )

    if isinstance(data.get("Functions"), list):
        for fn in data["Functions"]:
            name = str(fn.get("FunctionName") or "-")
            arn = str(fn.get("FunctionArn") or "-")
            runtime = str(fn.get("Runtime") or "")
            if not runtime:
                continue
            res = _match_resource(lookup, arn, name)
            signals.append(
                ExtractedVersionSignal(
                    resource_identifier=res.identifier if res else name,
                    resource_arn=res.arn if res else arn,
                    resource_name=res.resource_name if res else name,
                    aws_service="lambda",
                    resource_type="lambda:function",
                    region=res.region if res else "-",
                    inferred_app=res.inferred_app if res else "Não Identificado",
                    layer="Serviço Gerenciado AWS",
                    product_id="aws-lambda",
                    product_display=PRODUCT_DISPLAY_NAMES["aws-lambda"],
                    current_version=runtime.lower(),
                    raw_version_text=runtime,
                    version_source=f"Snapshot AWS ({file_path.name})",
                    matched_to_inventory=res is not None,
                )
            )

    if isinstance(data.get("CacheClusters"), list):
        for cc in data["CacheClusters"]:
            ident = str(cc.get("CacheClusterId") or "-")
            arn = str(cc.get("ARN") or "-")
            engine = str(cc.get("Engine") or "redis").lower()
            ver = str(cc.get("EngineVersion") or "")
            if not ver:
                continue
            pid = "redis" if "redis" in engine or "valkey" in engine else engine
            res = _match_resource(lookup, arn, ident)
            signals.append(
                ExtractedVersionSignal(
                    resource_identifier=res.identifier if res else ident,
                    resource_arn=res.arn if res else arn,
                    resource_name=res.resource_name if res else ident,
                    aws_service="elasticache",
                    resource_type="elasticache:cluster",
                    region=res.region if res else "-",
                    inferred_app=res.inferred_app if res else "Não Identificado",
                    layer="Serviço Gerenciado AWS",
                    product_id=pid,
                    product_display=PRODUCT_DISPLAY_NAMES.get(pid, pid),
                    current_version=ver,
                    raw_version_text=f"{engine} {ver}",
                    version_source=f"Snapshot AWS ({file_path.name})",
                    matched_to_inventory=res is not None,
                )
            )

    if isinstance(data.get("Clusters"), list):
        for cl in data["Clusters"]:
            ident = str(cl.get("Name") or "-")
            arn = str(cl.get("ARN") or "-")
            ver = str(cl.get("EngineVersion") or "")
            if not ver:
                continue
            res = _match_resource(lookup, arn, ident)
            signals.append(
                ExtractedVersionSignal(
                    resource_identifier=res.identifier if res else ident,
                    resource_arn=res.arn if res else arn,
                    resource_name=res.resource_name if res else ident,
                    aws_service="memorydb",
                    resource_type="memorydb:cluster",
                    region=res.region if res else "-",
                    inferred_app=res.inferred_app if res else "Não Identificado",
                    layer="Serviço Gerenciado AWS",
                    product_id="redis",
                    product_display=PRODUCT_DISPLAY_NAMES["redis"],
                    current_version=ver,
                    raw_version_text=f"MemoryDB Redis {ver}",
                    version_source=f"Snapshot AWS ({file_path.name})",
                    matched_to_inventory=res is not None,
                )
            )

    if isinstance(data.get("cluster"), dict) and "version" in data["cluster"]:
        cl = data["cluster"]
        name = str(cl.get("name") or "-")
        arn = str(cl.get("arn") or "-")
        ver = str(cl.get("version") or "")
        res = _match_resource(lookup, arn, name)
        signals.append(
            ExtractedVersionSignal(
                resource_identifier=res.identifier if res else name,
                resource_arn=res.arn if res else arn,
                resource_name=res.resource_name if res else name,
                aws_service="eks",
                resource_type="eks:cluster",
                region=res.region if res else "-",
                inferred_app=res.inferred_app if res else "Não Identificado",
                layer="Serviço Gerenciado AWS",
                product_id="amazon-eks",
                product_display=PRODUCT_DISPLAY_NAMES["amazon-eks"],
                current_version=ver,
                raw_version_text=f"EKS {ver}",
                version_source=f"Snapshot AWS ({file_path.name})",
                matched_to_inventory=res is not None,
            )
        )

    if isinstance(data.get("InstanceInformationList"), list):
        for inst in data["InstanceInformationList"]:
            iid = str(inst.get("InstanceId") or "-")
            pname = str(inst.get("PlatformName") or "")
            pver = str(inst.get("PlatformVersion") or "")
            raw_os = f"{pname} {pver}".strip()
            norm = normalize_os_string(raw_os, policy)
            if not norm:
                continue
            pid, cycle = norm
            res = _match_resource(lookup, iid)
            signals.append(
                ExtractedVersionSignal(
                    resource_identifier=res.identifier if res else iid,
                    resource_arn=res.arn if res else "-",
                    resource_name=res.resource_name if res else str(inst.get("ComputerName") or iid),
                    aws_service="ec2",
                    resource_type="ec2:instance",
                    region=res.region if res else "-",
                    inferred_app=res.inferred_app if res else "Não Identificado",
                    layer="Sistema Operacional",
                    product_id=pid,
                    product_display=PRODUCT_DISPLAY_NAMES.get(pid, pid),
                    current_version=pver or cycle,
                    raw_version_text=raw_os,
                    version_source=f"Snapshot SSM ({file_path.name})",
                    matched_to_inventory=res is not None,
                )
            )

    if isinstance(data.get("DomainStatusList"), list):
        for dom in data["DomainStatusList"]:
            name = str(dom.get("DomainName") or "-")
            arn = str(dom.get("ARN") or "-")
            ver = str(dom.get("EngineVersion") or "")
            if not ver:
                continue
            res = _match_resource(lookup, arn, name)
            signals.append(
                ExtractedVersionSignal(
                    resource_identifier=res.identifier if res else name,
                    resource_arn=res.arn if res else arn,
                    resource_name=res.resource_name if res else name,
                    aws_service="opensearch",
                    resource_type="opensearch:domain",
                    region=res.region if res else "-",
                    inferred_app=res.inferred_app if res else "Não Identificado",
                    layer="Serviço Gerenciado AWS",
                    product_id="opensearch",
                    product_display="Amazon OpenSearch / Elasticsearch",
                    current_version=ver,
                    raw_version_text=ver,
                    version_source=f"Snapshot AWS ({file_path.name})",
                    matched_to_inventory=res is not None,
                )
            )

    return signals


def extract_version_signals(
    input_dir: str,
    resources: List[ResourceRecord],
    vuln_report: Optional[VulnerabilityAccountReport] = None,
    orphan_analysis: Optional[OrphanAnalysisResult] = None,
    policy: Optional[TechPolicyConfig] = None,
) -> VersionExtractionResult:
    lookup = _build_resource_lookup(resources)
    orphan_status_map: Dict[str, str] = {}
    if orphan_analysis:
        for cand in orphan_analysis.candidates:
            orphan_status_map[cand.resource_identifier.lower()] = cand.status

    signals: List[ExtractedVersionSignal] = []
    covered_identifiers: Set[str] = set()
    snapshots_detected: List[str] = []

    for snap_path in _discover_snapshot_files(input_dir):
        snap_signals = _parse_snapshot_file(snap_path, lookup, policy)
        if snap_signals:
            snapshots_detected.append(snap_path.name)
            for sig in snap_signals:
                signals.append(sig)
                covered_identifiers.add(sig.resource_identifier.lower())

    # PLA extraction
    seen_signal_keys: Set[Tuple[str, str, str]] = {
        (s.resource_identifier.lower(), s.product_id, s.current_version) for s in signals
    }
    pkg_groups: Dict[Tuple[str, str], OsPackageFinding] = {}

    if vuln_report:
        for cv in vuln_report.correlated_records:
            rec = cv.record
            res_id = cv.matched_resource_id if cv.matched_resource_id != "-" else (rec.asset_id if rec.asset_id != "-" else rec.asset_name)
            res_arn = cv.matched_resource_arn if cv.matched_resource_arn != "-" else "-"
            res_svc = cv.matched_service if cv.matched_service != "-" else "ec2"
            res_type = cv.matched_resource_type if cv.matched_resource_type != "-" else "ec2:instance"
            res_reg = cv.matched_region if cv.matched_region != "-" else "-"
            res_app = cv.matched_app if cv.matched_app != "-" else "Não Identificado"

            norm_os = normalize_os_string(rec.operating_system, policy)
            if norm_os:
                pid, os_ver = norm_os
                key = (res_id.lower(), pid, os_ver)
                if key not in seen_signal_keys:
                    seen_signal_keys.add(key)
                    signals.append(
                        ExtractedVersionSignal(
                            resource_identifier=res_id,
                            resource_arn=res_arn,
                            resource_name=rec.asset_name,
                            aws_service=res_svc,
                            resource_type=res_type,
                            region=res_reg,
                            inferred_app=res_app,
                            layer="Sistema Operacional",
                            product_id=pid,
                            product_display=PRODUCT_DISPLAY_NAMES.get(pid, pid),
                            current_version=os_ver,
                            raw_version_text=rec.operating_system,
                            version_source="PLA (Sistema Operacional)",
                            matched_to_inventory=cv.match_status == "Ativo no Inventário",
                            cve_count=1 if rec.cve != "-" else 0,
                            max_severity=rec.severity_gv,
                        )
                    )
                covered_identifiers.add(res_id.lower())

            pkg = rec.raw_fields.get("Pacote", "").strip()
            app_ver = rec.raw_fields.get("Versão da aplicacao", "").strip()
            evidence = rec.raw_fields.get("Evidência", "").strip()
            solution = rec.raw_fields.get("Solução", "").strip() or "-"

            core_match = _detect_core_software_from_pla(pkg, app_ver, rec.vulnerability_name, evidence)
            if core_match:
                pid, sw_ver = core_match
                key = (res_id.lower(), pid, sw_ver)
                if key not in seen_signal_keys:
                    seen_signal_keys.add(key)
                    signals.append(
                        ExtractedVersionSignal(
                            resource_identifier=res_id,
                            resource_arn=res_arn,
                            resource_name=rec.asset_name,
                            aws_service=res_svc,
                            resource_type=res_type,
                            region=res_reg,
                            inferred_app=res_app,
                            layer="Runtime / Middleware",
                            product_id=pid,
                            product_display=PRODUCT_DISPLAY_NAMES.get(pid, pid),
                            current_version=sw_ver,
                            raw_version_text=f"{pkg or rec.vulnerability_name} {sw_ver}".strip(),
                            version_source="PLA (Pacote / Aplicação)",
                            matched_to_inventory=cv.match_status == "Ativo no Inventário",
                            cve_count=1 if rec.cve != "-" else 0,
                            max_severity=rec.severity_gv,
                        )
                    )
                covered_identifiers.add(res_id.lower())
            elif pkg and pkg != "-":
                gkey = (res_id.lower(), pkg.lower())
                if gkey not in pkg_groups:
                    pkg_groups[gkey] = OsPackageFinding(
                        asset_key=res_id,
                        asset_display_name=rec.asset_name if rec.asset_name != "-" else res_id,
                        operating_system=rec.operating_system,
                        package_name=pkg,
                        detected_version=app_ver or "-",
                        cve_count=0,
                        cves=[],
                        max_severity=rec.severity_gv,
                        pla_solution=solution,
                    )
                grp = pkg_groups[gkey]
                if rec.cve and rec.cve != "-" and rec.cve not in grp.cves:
                    grp.cves.append(rec.cve)
                grp.cve_count += 1
                if severity_rank(rec.severity_gv) > severity_rank(grp.max_severity):
                    grp.max_severity = rec.severity_gv

    manual_items: List[ManualInvestigationItem] = []
    for res in resources:
        rtype = res.resource_type.lower()
        if rtype in SENSITIVE_RESOURCE_PLAYBOOK and res.identifier.lower() not in covered_identifiers:
            pb_id, reason = SENSITIVE_RESOURCE_PLAYBOOK[rtype]
            ostatus = orphan_status_map.get(res.identifier.lower(), "-")
            manual_items.append(
                ManualInvestigationItem(
                    resource_identifier=res.identifier,
                    resource_arn=res.arn,
                    resource_name=res.resource_name,
                    aws_service=res.service,
                    resource_type=res.resource_type,
                    region=res.region,
                    inferred_app=res.inferred_app,
                    reason=reason,
                    playbook_id=pb_id,
                    is_orphan_candidate=ostatus != "-",
                    orphan_status=ostatus,
                )
            )

    return VersionExtractionResult(
        signals=signals,
        os_package_findings=list(pkg_groups.values()),
        manual_items=manual_items,
        snapshots_detected=snapshots_detected,
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_version_extractors.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add src/version_extractors.py tests/test_version_extractors.py
git commit -m "feat(modernization): add version extractors for AWS snapshots, PLA, and CSV gaps"
```

---

### Task 4: Modernization Decision Engine, Dual Recommendation & Manual Playbooks

**Files:**
- Create: `src/modernization_analyzer.py`
- Test: `tests/test_modernization_analyzer.py`

**Interfaces:**
- Consumes: `EolCatalog`, `VersionExtractionResult`, `OrphanAnalysisResult`, `InventoryReportData`
- Produces:
  - `analyze_modernization(report_data: InventoryReportData, extraction: VersionExtractionResult, catalog: EolCatalog, orphan_analysis: Optional[OrphanAnalysisResult] = None, reference_date: Optional[str] = None) -> ModernizationAnalysisResult`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_modernization_analyzer.py`:

```python
from src.models import InventoryReportData, OrphanAnalysisResult, OrphanCandidate, ResourceRecord
from src.modernization_analyzer import analyze_modernization
from src.modernization_models import (
    STATUS_EOL,
    STATUS_EOL_SOON,
    STATUS_UPGRADE_RECOMMENDED,
    STATUS_UP_TO_DATE,
    STATUS_INVESTIGATE,
    CatalogLoadMetadata,
    EolCatalog,
    ExtractedVersionSignal,
    ReleaseCycle,
    TechPolicyConfig,
    VersionExtractionResult,
)


def _make_report() -> InventoryReportData:
    return InventoryReportData(
        account_id="807445251352",
        account_name="multicanais-dev",
        account_display="Conta multicanais-dev (807445251352)",
        total_resources=1,
        unique_arns=1,
        regions={"ca-central-1": 1},
        services={"rds": 1},
        macro_domains={"Aplicação": 1},
        finops_summary={"Manter": 1},
        clusters=[],
        all_resources=[],
    )


def _make_catalog(policy: TechPolicyConfig = None) -> EolCatalog:
    return EolCatalog(
        products={
            "amazon-rds-postgresql": [
                ReleaseCycle(product="amazon-rds-postgresql", cycle="17", eol_date="2029-11-30", lts=False),
                ReleaseCycle(product="amazon-rds-postgresql", cycle="16", eol_date="2029-02-28", lts=True),
                ReleaseCycle(product="amazon-rds-postgresql", cycle="15", eol_date="2028-02-29", lts=False),
                ReleaseCycle(product="amazon-rds-postgresql", cycle="13", eol_date="2026-02-28", extended_support_date="2029-02-28", lts=False),
            ],
            "python": [
                ReleaseCycle(product="python", cycle="3.13", eol_date="2029-10-31", lts=False),
                ReleaseCycle(product="python", cycle="3.12", eol_date="2028-10-31", lts=True),
                ReleaseCycle(product="python", cycle="3.10", eol_date="2026-12-31", lts=False),
            ],
            "amazon-linux": [
                ReleaseCycle(product="amazon-linux", cycle="2023", eol_date="2029-06-30", lts=True),
                ReleaseCycle(product="amazon-linux", cycle="2", eol_date="2026-06-30", lts=True),
            ],
        },
        metadata=CatalogLoadMetadata(source_mode="baseline"),
        policy=policy or TechPolicyConfig(approaching_eol_days=180),
    )


def test_dual_recommendation_lts_plus_newer_stable_and_multi_major_path():
    extraction = VersionExtractionResult(
        signals=[
            ExtractedVersionSignal(
                resource_identifier="canaisdb-02",
                resource_arn="arn:aws:rds:ca-central-1:807445251352:db:canaisdb-02",
                resource_name="canaisdb-02",
                aws_service="rds",
                resource_type="rds:db",
                region="ca-central-1",
                inferred_app="Canais Digitais",
                layer="Serviço Gerenciado AWS",
                product_id="amazon-rds-postgresql",
                product_display="Amazon RDS PostgreSQL",
                current_version="13.14",
                raw_version_text="postgres 13.14",
                version_source="Snapshot AWS",
            ),
            ExtractedVersionSignal(
                resource_identifier="i-app1",
                resource_arn="arn:aws:ec2:ca-central-1:807445251352:instance/i-app1",
                resource_name="app1",
                aws_service="ec2",
                resource_type="ec2:instance",
                region="ca-central-1",
                inferred_app="Canais Digitais",
                layer="Runtime / Middleware",
                product_id="python",
                product_display="Python",
                current_version="3.10.12",
                raw_version_text="python 3.10.12",
                version_source="PLA",
            ),
        ]
    )

    result = analyze_modernization(_make_report(), extraction, _make_catalog(), reference_date="2026-11-19")
    by_id = {(f.resource_identifier, f.product_id): f for f in result.findings}

    rds_finding = by_id[("canaisdb-02", "amazon-rds-postgresql")]
    assert rds_finding.eol_status == STATUS_EOL
    assert rds_finding.recommended_version == "16"
    assert "17" in rds_finding.latest_stable_version
    assert "Blue/Green" in rds_finding.upgrade_path or "etapas" in rds_finding.upgrade_path

    py_finding = by_id[("i-app1", "python")]
    assert py_finding.eol_status == STATUS_EOL_SOON
    assert py_finding.recommended_version == "3.12"
    assert "3.13" in py_finding.latest_stable_version


def test_policy_override_and_orphan_prioritization():
    policy = TechPolicyConfig(
        approaching_eol_days=180,
        approved_versions={"amazon-rds-postgresql": {"recommended_cycle": "15", "reason": "Homologada ERP"}},
    )
    extraction = VersionExtractionResult(
        signals=[
            ExtractedVersionSignal(
                resource_identifier="db-old",
                resource_arn="-",
                resource_name="db-old",
                aws_service="rds",
                resource_type="rds:db",
                region="ca-central-1",
                inferred_app="Legado",
                layer="Serviço Gerenciado AWS",
                product_id="amazon-rds-postgresql",
                product_display="Amazon RDS PostgreSQL",
                current_version="13.1",
                raw_version_text="13.1",
                version_source="Snapshot AWS",
            )
        ]
    )
    orphans = OrphanAnalysisResult(
        account_id="807445251352",
        total_candidates=1,
        confirmed_orphans_count=1,
        potential_orphans_count=0,
        total_estimated_monthly_waste_usd=50.0,
        categories_breakdown={},
        candidates=[
            OrphanCandidate(
                category="Banco",
                resource_type="rds:db",
                resource_identifier="db-old",
                resource_name="db-old",
                region="ca-central-1",
                status="[CONFIRMADO ÓRFÃO]",
                confidence_rationale="Sem uso",
                estimated_monthly_waste_usd=50.0,
            )
        ],
        playbooks=[],
    )

    result = analyze_modernization(_make_report(), extraction, _make_catalog(policy), orphan_analysis=orphans, reference_date="2026-11-19")
    f = result.findings[0]
    assert f.recommended_version == "15"
    assert f.recommendation_basis == "Política Corporativa"
    assert "17" in f.latest_stable_version
    assert f.is_orphan_candidate is True
    assert "Descomissionamento" in f.upgrade_path


def test_immutable_os_note_and_playbooks_present():
    extraction = VersionExtractionResult(
        signals=[
            ExtractedVersionSignal(
                resource_identifier="i-al2",
                resource_arn="-",
                resource_name="al2",
                aws_service="ec2",
                resource_type="ec2:instance",
                region="ca-central-1",
                inferred_app="Canais Digitais",
                layer="Sistema Operacional",
                product_id="amazon-linux",
                product_display="Amazon Linux",
                current_version="2",
                raw_version_text="Amazon Linux 2",
                version_source="PLA",
            )
        ]
    )
    result = analyze_modernization(_make_report(), extraction, _make_catalog(), reference_date="2026-11-19")
    assert "AMI" in result.findings[0].upgrade_path or "imutável" in result.findings[0].upgrade_path.lower()
    assert len(result.playbooks) >= 6
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_modernization_analyzer.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.modernization_analyzer'`

- [ ] **Step 3: Implement `src/modernization_analyzer.py`**

Create `src/modernization_analyzer.py`:

```python
from collections import Counter
from datetime import date, datetime
import re
from typing import Dict, List, Optional, Tuple

from src.models import InventoryReportData, OrphanAnalysisResult
from src.modernization_models import (
    STATUS_EOL,
    STATUS_EOL_SOON,
    STATUS_INVESTIGATE,
    STATUS_PRIORITY_RANK,
    STATUS_UP_TO_DATE,
    STATUS_UPGRADE_RECOMMENDED,
    EolCatalog,
    ExtractedVersionSignal,
    ModernizationAnalysisResult,
    ModernizationFinding,
    ModernizationPlaybookGuide,
    ReleaseCycle,
    TechPolicyConfig,
    VersionExtractionResult,
)


def _version_tuple(raw: str) -> Tuple[int, ...]:
    nums = re.findall(r"\d+", raw or "")
    return tuple(int(n) for n in nums) if nums else (0,)


def _parse_iso_date(raw: Optional[str]) -> Optional[date]:
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return None


def _match_cycle(cycles: List[ReleaseCycle], current_version: str) -> Optional[ReleaseCycle]:
    low = (current_version or "").strip().lower()
    if not low or not cycles:
        return None
    for c in cycles:
        if c.cycle.lower() == low:
            return c
    # Prefix match on dotted/major version (e.g. "13.14" -> "13", "3.10.12" -> "3.10")
    sorted_cycles = sorted(cycles, key=lambda c: len(c.cycle), reverse=True)
    for c in sorted_cycles:
        clow = c.cycle.lower()
        if low.startswith(clow + ".") or low.startswith(clow + "-"):
            return c
    cur_t = _version_tuple(low)
    for c in sorted_cycles:
        ct = _version_tuple(c.cycle)
        if cur_t[: len(ct)] == ct:
            return c
    return None


def _is_cycle_expired(c: ReleaseCycle, ref_date: date) -> bool:
    if c.is_eol is True:
        return True
    eol_dt = _parse_iso_date(c.eol_date)
    return eol_dt is not None and eol_dt < ref_date


def _pick_latest_stable_cycle(cycles: List[ReleaseCycle], ref_date: date) -> Optional[ReleaseCycle]:
    active = [c for c in cycles if not _is_cycle_expired(c, ref_date)]
    pool = active or cycles
    if not pool:
        return None
    return max(pool, key=lambda c: _version_tuple(c.cycle))


def _pick_recommended_cycle(
    cycles: List[ReleaseCycle],
    product_id: str,
    policy: TechPolicyConfig,
    ref_date: date,
    current_cycle: Optional[ReleaseCycle] = None,
) -> Tuple[Optional[ReleaseCycle], str]:
    approved = policy.approved_versions.get(product_id)
    if approved and approved.get("recommended_cycle"):
        target_id = str(approved["recommended_cycle"]).lower()
        matched = next((c for c in cycles if c.cycle.lower() == target_id), None)
        if matched:
            return matched, "Política Corporativa"

    # For multi-runtime products (aws-lambda), filter by runtime family prefix if available
    candidate_pool = cycles
    if product_id == "aws-lambda" and current_cycle:
        family = re.match(r"^[a-z]+", current_cycle.cycle.lower())
        if family:
            fam_cycles = [c for c in cycles if c.cycle.lower().startswith(family.group(0))]
            if fam_cycles:
                candidate_pool = fam_cycles

    active = [c for c in candidate_pool if not _is_cycle_expired(c, ref_date)]
    if not active:
        return (max(candidate_pool, key=lambda c: _version_tuple(c.cycle)), "LTS / Standard Support") if candidate_pool else (None, "Manual")

    lts_active = [c for c in active if c.lts]
    if lts_active:
        return max(lts_active, key=lambda c: _version_tuple(c.cycle)), "LTS / Standard Support"

    return max(active, key=lambda c: _version_tuple(c.cycle)), "LTS / Standard Support"


def _build_upgrade_path(
    sig: ExtractedVersionSignal,
    rec_version: str,
    is_orphan: bool,
    orphan_status: str,
) -> Tuple[str, str]:
    if is_orphan:
        return (
            f"Avaliar Descomissionamento ({orphan_status}) antes de investir em atualização para {rec_version}",
            "Recurso sinalizado como potencial órfão; confirmar uso real via playbook antes de modernizar.",
        )

    if rec_version in ("-", "N/A"):
        return (
            "Investigar manualmente versão alvo compatível com a aplicação",
            "Tecnologia sem ciclo mapeado no catálogo EOL.",
        )

    if sig.product_id in ("amazon-linux", "ubuntu", "rhel", "windows-server"):
        if sig.product_id == "amazon-linux" and sig.current_version.startswith("2") and rec_version == "2023":
            return (
                "Migração imutável: provisionar nova instância/AMI Amazon Linux 2023 (sem upgrade in-place)",
                "AWS não suporta upgrade in-place de Amazon Linux 2 para AL2023; utilizar Golden AMI / IaC.",
            )
        return (
            f"Planejar rebuild via Golden AMI / IaC para {sig.product_display} {rec_version}",
            "Preferir substituição imutável (Blue/Green) com validação de pacotes e agentes.",
        )

    if sig.product_id.startswith("amazon-rds-"):
        cur_major = _version_tuple(sig.current_version)[0]
        rec_major = _version_tuple(rec_version)[0]
        if rec_major - cur_major > 1:
            return (
                f"Upgrade em etapas ou AWS Blue/Green Deployment até {sig.product_display} {rec_version}",
                "Salto de múltiplas major versions: validar extensões, parameter groups e queries em homologação.",
            )
        return (
            f"Aplicar Minor/Major Engine Upgrade via janela de manutenção ou Blue/Green para {rec_version}",
            "Validar compatibilidade de drivers e backup snapshot prévio.",
        )

    if sig.product_id == "amazon-eks":
        return (
            f"Atualizar Control Plane e Node Groups 1 minor version por vez até EKS {rec_version}",
            "Validar APIs depreciadas do Kubernetes e compatibilidade de add-ons (VPC CNI, CoreDNS, kube-proxy).",
        )

    if sig.product_id == "aws-lambda":
        return (
            f"Atualizar Runtime da função para {rec_version} e validar dependências/Lambda Layers",
            "Testar compatibilidade do código e AWS SDK embarcado antes de promover o alias.",
        )

    return (
        f"Atualizar {sig.product_display} de {sig.current_version} para {rec_version}",
        "Executar testes regressivos da aplicação em ambiente de staging antes da produção.",
    )


def build_modernization_playbooks() -> List[ModernizationPlaybookGuide]:
    return [
        ModernizationPlaybookGuide(
            playbook_id="PLAY-MOD-RDS",
            title="Playbook 1: Inspeção de Engine e Versão Amazon RDS / Aurora",
            target_scope="Instâncias e Clusters RDS sem EngineVersion no CSV",
            console_path="AWS Console > RDS > Databases > aba Configuration > Engine version",
            aws_cli_command='aws rds describe-db-instances --query "DBInstances[*].{DBInstanceIdentifier:DBInstanceIdentifier,DBInstanceArn:DBInstanceArn,Engine:Engine,EngineVersion:EngineVersion}" --output json > snapshots/rds.json',
            os_inspection_commands="N/A (serviço gerenciado AWS)",
            snapshot_filename_hint="snapshots/rds.json",
            decision_criteria="Identificar se EngineVersion está em Standard Support, Extended Support pago ou EOL.",
        ),
        ModernizationPlaybookGuide(
            playbook_id="PLAY-MOD-LAMBDA",
            title="Playbook 2: Inspeção de Runtimes AWS Lambda",
            target_scope="Funções Lambda sem Runtime identificado",
            console_path="AWS Console > Lambda > Functions > Runtime settings",
            aws_cli_command='aws lambda list-functions --query "Functions[*].{FunctionName:FunctionName,FunctionArn:FunctionArn,Runtime:Runtime}" --output json > snapshots/lambda.json',
            os_inspection_commands="N/A (serviço gerenciado AWS)",
            snapshot_filename_hint="snapshots/lambda.json",
            decision_criteria="Verificar data de deprecation/block-create do runtime na tabela oficial AWS Lambda.",
        ),
        ModernizationPlaybookGuide(
            playbook_id="PLAY-MOD-EC2-SSM",
            title="Playbook 3: Inspeção de SO e AMI em Instâncias EC2 (SSM / Describe Instances)",
            target_scope="Instâncias EC2 sem cobertura SSM ou PLA",
            console_path="AWS Console > Systems Manager > Fleet Manager (ou EC2 > Instances > Details > AMI ID)",
            aws_cli_command='aws ssm describe-instance-information --output json > snapshots/ssm_instances.json',
            os_inspection_commands="Linux: cat /etc/os-release && uname -r | Windows: systeminfo | findstr /B /C:\"OS Name\" /C:\"OS Version\"",
            snapshot_filename_hint="snapshots/ssm_instances.json",
            decision_criteria="Confirmar SO base e planejar migração imutável caso esteja próximo do EOL.",
        ),
        ModernizationPlaybookGuide(
            playbook_id="PLAY-MOD-CACHE",
            title="Playbook 4: Inspeção de Engine ElastiCache / MemoryDB",
            target_scope="Clusters Redis / Memcached / Valkey sem EngineVersion",
            console_path="AWS Console > ElastiCache (ou MemoryDB) > Clusters > Engine version",
            aws_cli_command='aws elasticache describe-cache-clusters --output json > snapshots/elasticache.json',
            os_inspection_commands="N/A (serviço gerenciado AWS)",
            snapshot_filename_hint="snapshots/elasticache.json",
            decision_criteria="Avaliar upgrade para Redis 7.2 / Valkey gerenciado.",
        ),
        ModernizationPlaybookGuide(
            playbook_id="PLAY-MOD-EKS",
            title="Playbook 5: Inspeção de Versão Kubernetes no Amazon EKS",
            target_scope="Clusters EKS sem versão Kubernetes no CSV",
            console_path="AWS Console > EKS > Clusters > Overview > Kubernetes version",
            aws_cli_command='aws eks describe-cluster --name <CLUSTER_NAME> --output json > snapshots/eks_<CLUSTER_NAME>.json',
            os_inspection_commands="kubectl version --short",
            snapshot_filename_hint="snapshots/eks_<cluster>.json",
            decision_criteria="Confirmar se o cluster entrou em Extended Support pago no EKS.",
        ),
        ModernizationPlaybookGuide(
            playbook_id="PLAY-MOD-OPENSEARCH",
            title="Playbook 6: Inspeção de Versão Amazon OpenSearch / Elasticsearch",
            target_scope="Domínios OpenSearch/ES sem EngineVersion",
            console_path="AWS Console > OpenSearch Service > Domains > General information > Version",
            aws_cli_command='aws opensearch describe-domains --domain-names <DOMAIN_1> --output json > snapshots/opensearch.json',
            os_inspection_commands="N/A (serviço gerenciado AWS)",
            snapshot_filename_hint="snapshots/opensearch.json",
            decision_criteria="Planejar upgrade para versão OpenSearch 2.x suportada.",
        ),
        ModernizationPlaybookGuide(
            playbook_id="PLAY-MOD-OS-INTERNO",
            title="Playbook 7: Inspeção Manual de Serviços e Runtimes Dentro do SO",
            target_scope="Serviços internos, containers ECS ou hosts sem agente detalhado",
            console_path="AWS Console > Systems Manager > Session Manager (ou acesso SSH/Bastion autorizado)",
            aws_cli_command='aws ecs list-task-definitions --status ACTIVE --output json',
            os_inspection_commands="Linux: java -version; python3 --version; node -v; nginx -v; openssl version; systemctl list-units --type=service --state=running | Windows: dotnet --list-runtimes; Get-Service",
            snapshot_filename_hint="N/A (inspeção direta no host / repositório de imagens)",
            decision_criteria="Comparar versões em execução com políticas LTS e vulnerabilidades da PLA.",
        ),
    ]


def analyze_modernization(
    report_data: InventoryReportData,
    extraction: VersionExtractionResult,
    catalog: EolCatalog,
    orphan_analysis: Optional[OrphanAnalysisResult] = None,
    reference_date: Optional[str] = None,
) -> ModernizationAnalysisResult:
    ref_dt = _parse_iso_date(reference_date) or date.today()
    ref_str = ref_dt.strftime("%Y-%m-%d")

    orphan_map: Dict[str, str] = {}
    if orphan_analysis:
        for cand in orphan_analysis.candidates:
            orphan_map[cand.resource_identifier.lower()] = cand.status

    findings: List[ModernizationFinding] = []
    for sig in extraction.signals:
        ostatus = orphan_map.get(sig.resource_identifier.lower(), "-")
        is_orphan = ostatus != "-"

        cycles = catalog.get_cycles(sig.product_id)
        cur_cycle = _match_cycle(cycles, sig.current_version)
        rec_cycle, rec_basis = _pick_recommended_cycle(
            cycles, sig.product_id, catalog.policy, ref_dt, current_cycle=cur_cycle
        )

        # Scope latest stable for aws-lambda within same runtime language family if possible
        latest_pool = cycles
        if sig.product_id == "aws-lambda" and cur_cycle:
            fam = re.match(r"^[a-z]+", cur_cycle.cycle.lower())
            if fam:
                fam_cycles = [c for c in cycles if c.cycle.lower().startswith(fam.group(0))]
                if fam_cycles:
                    latest_pool = fam_cycles
        latest_cycle = _pick_latest_stable_cycle(latest_pool, ref_dt)

        rec_ver = rec_cycle.cycle if rec_cycle else "-"
        if latest_cycle and rec_cycle and latest_cycle.cycle != rec_cycle.cycle and _version_tuple(latest_cycle.cycle) > _version_tuple(rec_cycle.cycle):
            latest_str = f"{latest_cycle.cycle} (estável mais recente disponível)"
        elif latest_cycle and rec_cycle:
            latest_str = f"{latest_cycle.cycle} (já é a mais recente)"
        else:
            latest_str = "-"

        eol_date_str = "-"
        days_to_eol: Optional[int] = None
        if cur_cycle is None:
            eol_status = STATUS_INVESTIGATE
            rec_basis = "Manual"
        else:
            eol_dt = _parse_iso_date(cur_cycle.eol_date)
            if eol_dt is not None:
                eol_date_str = cur_cycle.eol_date or "-"
                days_to_eol = (eol_dt - ref_dt).days
            if cur_cycle.is_eol is True or (days_to_eol is not None and days_to_eol < 0):
                eol_status = STATUS_EOL
            elif days_to_eol is not None and days_to_eol <= catalog.policy.approaching_eol_days:
                eol_status = STATUS_EOL_SOON
            elif rec_cycle and _version_tuple(cur_cycle.cycle) < _version_tuple(rec_cycle.cycle):
                eol_status = STATUS_UPGRADE_RECOMMENDED
            else:
                eol_status = STATUS_UP_TO_DATE

        upgrade_path, mod_notes = _build_upgrade_path(sig, rec_ver, is_orphan, ostatus)
        if cur_cycle and cur_cycle.extended_support_date and eol_status == STATUS_EOL:
            mod_notes += f" Extended Support AWS até {cur_cycle.extended_support_date} (custo adicional)."

        findings.append(
            ModernizationFinding(
                resource_identifier=sig.resource_identifier,
                resource_arn=sig.resource_arn,
                resource_name=sig.resource_name,
                aws_service=sig.aws_service,
                resource_type=sig.resource_type,
                region=sig.region,
                inferred_app=sig.inferred_app,
                layer=sig.layer,
                product_id=sig.product_id,
                product_display=sig.product_display,
                current_version=sig.current_version,
                version_source=sig.version_source,
                eol_status=eol_status,
                eol_date=eol_date_str,
                days_to_eol=days_to_eol,
                recommended_version=rec_ver,
                recommendation_basis=rec_basis,
                latest_stable_version=latest_str,
                upgrade_path=upgrade_path,
                modernization_notes=mod_notes,
                is_orphan_candidate=is_orphan,
                orphan_status=ostatus,
                discrepancy_detected=bool(cur_cycle and cur_cycle.discrepancy_detected),
                discrepancy_note=cur_cycle.discrepancy_note if cur_cycle else "",
                playbook_id="PLAY-MOD-OS-INTERNO" if eol_status == STATUS_INVESTIGATE else None,
            )
        )

    findings.sort(key=lambda f: (-STATUS_PRIORITY_RANK.get(f.eol_status, 0), f.inferred_app, f.resource_identifier))
    status_counts = dict(Counter(f.eol_status for f in findings))
    if extraction.manual_items:
        status_counts[STATUS_INVESTIGATE] = status_counts.get(STATUS_INVESTIGATE, 0) + len(extraction.manual_items)

    orphan_overlap = sum(1 for f in findings if f.is_orphan_candidate) + sum(
        1 for m in extraction.manual_items if m.is_orphan_candidate
    )

    return ModernizationAnalysisResult(
        account_id=report_data.account_id,
        account_name=report_data.account_name,
        account_display=report_data.display_title,
        reference_date=ref_str,
        catalog_metadata=catalog.metadata,
        findings=findings,
        manual_items=extraction.manual_items,
        os_package_findings=extraction.os_package_findings,
        playbooks=build_modernization_playbooks(),
        snapshots_detected=extraction.snapshots_detected,
        status_counts=status_counts,
        orphan_overlap_count=orphan_overlap,
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_modernization_analyzer.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add src/modernization_analyzer.py tests/test_modernization_analyzer.py
git commit -m "feat(modernization): implement EOL decision engine, dual recommendation, and playbooks"
```

---

### Task 5: Markdown & Word Exporter (`src/exporters/modernization_report.py`)

**Files:**
- Create: `src/exporters/modernization_report.py`
- Test: `tests/test_modernization_exporters.py`

**Interfaces:**
- Consumes: `ModernizationAnalysisResult`, `src/exporters/docx_report.convert_markdown_to_docx`
- Produces: `export_modernization_report_markdown(analysis: ModernizationAnalysisResult, output_path: str) -> None`

- [ ] **Step 1: Write the failing test**

Create `tests/test_modernization_exporters.py`:

```python
from pathlib import Path
from src.exporters.docx_report import convert_markdown_to_docx
from src.exporters.modernization_report import export_modernization_report_markdown
from src.modernization_models import (
    STATUS_EOL,
    CatalogDiscrepancy,
    CatalogLoadMetadata,
    ManualInvestigationItem,
    ModernizationAnalysisResult,
    ModernizationFinding,
    ModernizationPlaybookGuide,
)


def _sample_analysis() -> ModernizationAnalysisResult:
    return ModernizationAnalysisResult(
        account_id="807445251352",
        account_name="multicanais-dev",
        account_display="Conta multicanais-dev (807445251352)",
        reference_date="2026-11-19",
        catalog_metadata=CatalogLoadMetadata(
            source_mode="online+partial",
            warnings=["Falha na coleta AWS Docs (aws-lambda): timeout"],
            discrepancies=[
                CatalogDiscrepancy(
                    product="amazon-rds-postgresql",
                    cycle="13",
                    endoflife_value="2026-03-31",
                    aws_docs_value="2026-02-28",
                    resolution="Adotada referência oficial AWS Docs",
                )
            ],
        ),
        findings=[
            ModernizationFinding(
                resource_identifier="canaisdb-02",
                resource_arn="arn:aws:rds:ca-central-1:807445251352:db:canaisdb-02",
                resource_name="canaisdb-02",
                aws_service="rds",
                resource_type="rds:db",
                region="ca-central-1",
                inferred_app="Canais Digitais",
                layer="Serviço Gerenciado AWS",
                product_id="amazon-rds-postgresql",
                product_display="Amazon RDS PostgreSQL",
                current_version="13.14",
                version_source="Snapshot AWS",
                eol_status=STATUS_EOL,
                eol_date="2026-02-28",
                days_to_eol=-264,
                recommended_version="16",
                recommendation_basis="LTS / Standard Support",
                latest_stable_version="17 (estável mais recente disponível)",
                upgrade_path="Upgrade em etapas ou Blue/Green para PostgreSQL 16",
                modernization_notes="Em Extended Support pago",
                discrepancy_detected=True,
                discrepancy_note="endoflife.date: 2026-03-31 vs AWS Docs: 2026-02-28",
            )
        ],
        manual_items=[
            ManualInvestigationItem(
                resource_identifier="i-0123",
                resource_arn="arn:aws:ec2:ca-central-1:807445251352:instance/i-0123",
                resource_name="web-01",
                aws_service="ec2",
                resource_type="ec2:instance",
                region="ca-central-1",
                inferred_app="Canais Digitais",
                reason="Instância EC2 sem SO/AMI identificado via SSM ou PLA",
                playbook_id="PLAY-MOD-EC2-SSM",
            )
        ],
        playbooks=[
            ModernizationPlaybookGuide(
                playbook_id="PLAY-MOD-EC2-SSM",
                title="Playbook EC2 / SSM",
                target_scope="Instâncias EC2 sem SO",
                console_path="AWS Systems Manager > Fleet Manager",
                aws_cli_command="aws ssm describe-instance-information",
                os_inspection_commands="cat /etc/os-release",
                snapshot_filename_hint="snapshots/ssm_instances.json",
                decision_criteria="Comparar versão do SO com ciclo LTS",
            )
        ],
        status_counts={STATUS_EOL: 1},
    )


def test_export_modernization_markdown_and_docx(tmp_path: Path):
    md_path = tmp_path / "relatorio_modernizacao_multicanais-dev.md"
    docx_path = tmp_path / "relatorio_modernizacao_multicanais-dev.docx"
    analysis = _sample_analysis()

    export_modernization_report_markdown(analysis, str(md_path))
    assert md_path.is_file()
    content = md_path.read_text(encoding="utf-8")
    assert "Relatório de Defasagem Tecnológica (EOL) e Modernização" in content
    assert "canaisdb-02" in content
    assert "17 (estável mais recente disponível)" in content
    assert "Falha na coleta AWS Docs" in content
    assert "PLAY-MOD-EC2-SSM" in content
    assert "cat /etc/os-release" in content

    convert_markdown_to_docx(str(md_path), str(docx_path), allow_web_diagrams=False)
    assert docx_path.is_file()
    assert docx_path.stat().st_size > 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_modernization_exporters.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.exporters.modernization_report'`

- [ ] **Step 3: Implement `src/exporters/modernization_report.py`**

Create `src/exporters/modernization_report.py`:

```python
import os
from src.modernization_models import (
    STATUS_EOL,
    STATUS_EOL_SOON,
    STATUS_INVESTIGATE,
    STATUS_UP_TO_DATE,
    STATUS_UPGRADE_RECOMMENDED,
    ModernizationAnalysisResult,
)


def export_modernization_report_markdown(analysis: ModernizationAnalysisResult, output_path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    meta = analysis.catalog_metadata

    md = []
    md.append(f"# Relatório de Defasagem Tecnológica (EOL) e Modernização — {analysis.display_title}\n")
    md.append(
        "> **Aviso Consultivo:** As versões recomendadas priorizam ciclos LTS / *Standard Support* ou política "
        "corporativa homologada (`catalog/tech_policy.json`), mantendo visibilidade explícita da versão estável "
        "posterior quando disponível. Sempre valide compatibilidade de aplicação antes de executar upgrades em produção.\n"
    )

    md.append("## 1. Resumo Executivo & Status da Coleta\n")
    md.append("| Indicador | Valor | Observações |")
    md.append("| :--- | :--- | :--- |")
    md.append(f"| **Data de Referência** | `{analysis.reference_date}` | Base para cálculo de expiração EOL |")
    md.append(f"| **Modo do Catálogo EOL** | `{meta.source_mode}` | Primária: `endoflife.date` + Secundária: `AWS Docs` |")
    md.append(f"| **Snapshots Locais Detectados** | `{len(analysis.snapshots_detected)}` | {', '.join(analysis.snapshots_detected) if analysis.snapshots_detected else 'Nenhum (usando PLA + CSVs)'} |")
    md.append(f"| **Componentes em EOL / Sem Suporte** | `{analysis.status_counts.get(STATUS_EOL, 0)}` | Ação prioritária / Extended Support pago |")
    md.append(f"| **Componentes com EOL Próximo** | `{analysis.status_counts.get(STATUS_EOL_SOON, 0)}` | Expiram dentro da janela configurada |")
    md.append(f"| **Suportado (Upgrade Recomendado)** | `{analysis.status_counts.get(STATUS_UPGRADE_RECOMMENDED, 0)}` | Abaixo da versão LTS/política recomendada |")
    md.append(f"| **Atualizado (LTS / Standard)** | `{analysis.status_counts.get(STATUS_UP_TO_DATE, 0)}` | Em conformidade com o alvo recomendado |")
    md.append(f"| **Ativos para Investigação Manual** | `{analysis.status_counts.get(STATUS_INVESTIGATE, 0)}` | Sem versão inferida nos insumos disponíveis |")
    md.append(f"| **Sobreposição com Recursos Órfãos** | `{analysis.orphan_overlap_count}` | Avaliar descomissionamento antes de modernizar |")
    md.append("\n")

    if meta.warnings:
        md.append("### Avisos de Coleta (Fallback Gracioso)\n")
        for w in meta.warnings:
            md.append(f"- **[WARNING]** {w}")
        md.append("\n")

    md.append("## 2. Matriz de Componentes, Versões e Caminhos de Modernização\n")
    if not analysis.findings:
        md.append("_Nenhum componente com versão identificada automaticamente a partir de snapshots ou PLA nesta execução._\n\n")
    else:
        md.append(
            "| Status EOL | Recurso / Ativo | Aplicação | Tecnologia | Versão Atual | "
            "Data EOL | Versão Recomendada (Alvo) | Versão Estável Posterior | Caminho de Atualização / Modernização |"
        )
        md.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for f in analysis.findings:
            orphan_tag = f" *(Órfão: {f.orphan_status})*" if f.is_orphan_candidate else ""
            disc_tag = " `[DIVERGÊNCIA]`" if f.discrepancy_detected else ""
            md.append(
                f"| **{f.eol_status}**{disc_tag} | `{f.resource_identifier}`{orphan_tag} | {f.inferred_app} | "
                f"{f.product_display} | `{f.current_version}` | {f.eol_date} | `{f.recommended_version}` ({f.recommendation_basis}) | "
                f"{f.latest_stable_version} | {f.upgrade_path} |"
            )
        md.append("\n")

    if meta.discrepancies:
        md.append("## 3. Divergências Detectadas Entre Fontes (`endoflife.date` vs `AWS Docs`)\n")
        md.append("| Produto | Ciclo | `endoflife.date` | `AWS Docs` | Resolução Adotada |")
        md.append("| :--- | :--- | :--- | :--- | :--- |")
        for d in meta.discrepancies:
            md.append(f"| {d.product} | `{d.cycle}` | {d.endoflife_value} | {d.aws_docs_value} | {d.resolution} |")
        md.append("\n")

    md.append("## 4. Ativos Pendentes de Investigação Manual\n")
    if not analysis.manual_items:
        md.append("_Todos os serviços sensíveis a versão possuíam metadados em snapshots ou PLA._\n\n")
    else:
        md.append("| Recurso | Tipo | Aplicação | Região | Motivo | Playbook |")
        md.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for m in analysis.manual_items:
            orphan_note = f" (Órfão: {m.orphan_status})" if m.is_orphan_candidate else ""
            md.append(
                f"| `{m.resource_identifier}`{orphan_note} | {m.resource_type} | {m.inferred_app} | "
                f"{m.region} | {m.reason} | [`{m.playbook_id}`](#{m.playbook_id}) |"
            )
        md.append("\n")

    md.append("## 5. Playbooks Práticos de Investigação Manual\n")
    md.append(
        "Execute os comandos abaixo para descobrir versões de serviços sem snapshot ou softwares internos do SO. "
        "Ao salvar os JSONs na subpasta `snapshots/` da conta, a próxima execução do pipeline fará a leitura automática.\n\n"
    )
    for pb in analysis.playbooks:
        md.append(f"<a id=\"{pb.playbook_id}\"></a>")
        md.append(f"### {pb.title} (`{pb.playbook_id}`)\n")
        md.append(f"- **Escopo:** {pb.target_scope}")
        md.append(f"- **Caminho no Console AWS:** {pb.console_path}")
        md.append(f"- **Arquivo Snapshot Esperado:** `{pb.snapshot_filename_hint}`")
        md.append(f"- **Critério de Decisão:** {pb.decision_criteria}\n")
        md.append("```bash")
        md.append(f"# AWS CLI\n{pb.aws_cli_command}")
        if pb.os_inspection_commands and pb.os_inspection_commands != "N/A (serviço gerenciado AWS)":
            md.append(f"\n# Inspeção dentro do SO\n{pb.os_inspection_commands}")
        md.append("```\n")

    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md))
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_modernization_exporters.py -v`
Expected: PASS (1 passed)

- [ ] **Step 5: Commit**

```bash
git add src/exporters/modernization_report.py tests/test_modernization_exporters.py
git commit -m "feat(modernization): add Markdown and DOCX modernization report exporter"
```

---

### Task 6: Excel Workbook Exporter (`src/exporters/modernization_excel.py`)

**Files:**
- Create: `src/exporters/modernization_excel.py`
- Modify: `tests/test_modernization_exporters.py`

**Interfaces:**
- Consumes: `ModernizationAnalysisResult`, shared styles from `src/exporters/excel.py` (`HEADER_FILL`, `HEADER_FONT`, `TITLE_FONT`, `KPI_CARD_FILL`, `KPI_TITLE_FONT`, `KPI_VALUE_FONT`, `KPI_SUB_FONT`, `ZEBRA_FILL`, `BORDER_THIN`, `_autofit_columns`)
- Produces: `generate_modernization_workbook(analysis: ModernizationAnalysisResult, output_path: str) -> None`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_modernization_exporters.py`:

```python
import openpyxl
from src.exporters.modernization_excel import generate_modernization_workbook
from src.modernization_models import OsPackageFinding


def test_generate_modernization_workbook_sheets_and_content(tmp_path: Path):
    xlsx_path = tmp_path / "relatorio_modernizacao_multicanais-dev.xlsx"
    analysis = _sample_analysis()
    analysis.os_package_findings = [
        OsPackageFinding(
            asset_key="i-0123",
            asset_display_name="web-01",
            operating_system="Ubuntu 20.04.6 LTS",
            package_name="libcurl4",
            detected_version="7.68.0",
            cve_count=2,
            cves=["CVE-2024-0001", "CVE-2024-0002"],
            max_severity="Alta",
            pla_solution="apt-get upgrade libcurl4",
        )
    ]

    generate_modernization_workbook(analysis, str(xlsx_path))
    assert xlsx_path.is_file()

    wb = openpyxl.load_workbook(xlsx_path)
    assert wb.sheetnames == [
        "Resumo Executivo",
        "Componentes e Versões",
        "Investigação Manual",
        "Pacotes SO (PLA)",
    ]

    comp_ws = wb["Componentes e Versões"]
    headers = [comp_ws.cell(row=1, column=c).value for c in range(1, 14)]
    assert "Versão Recomendada (Alvo)" in headers
    assert "Versão Estável Posterior" in headers
    assert comp_ws.cell(row=2, column=1).value == "canaisdb-02"

    man_ws = wb["Investigação Manual"]
    assert man_ws.cell(row=2, column=1).value == "i-0123"
    assert man_ws.cell(row=2, column=6).value == "PLAY-MOD-EC2-SSM"

    pkg_ws = wb["Pacotes SO (PLA)"]
    assert pkg_ws.cell(row=2, column=4).value == "libcurl4"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_modernization_exporters.py::test_generate_modernization_workbook_sheets_and_content -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'src.exporters.modernization_excel'`

- [ ] **Step 3: Implement `src/exporters/modernization_excel.py`**

Create `src/exporters/modernization_excel.py`:

```python
from datetime import datetime
from pathlib import Path
from typing import Dict
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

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
from src.modernization_models import (
    STATUS_EOL,
    STATUS_EOL_SOON,
    STATUS_INVESTIGATE,
    STATUS_UP_TO_DATE,
    STATUS_UPGRADE_RECOMMENDED,
    ModernizationAnalysisResult,
)

STATUS_FILLS: Dict[str, PatternFill] = {
    STATUS_EOL: PatternFill(start_color="FADBD8", end_color="FADBD8", fill_type="solid"),
    STATUS_EOL_SOON: PatternFill(start_color="FDEBD0", end_color="FDEBD0", fill_type="solid"),
    STATUS_UPGRADE_RECOMMENDED: PatternFill(start_color="FCF3CF", end_color="FCF3CF", fill_type="solid"),
    STATUS_UP_TO_DATE: PatternFill(start_color="D5F5E3", end_color="D5F5E3", fill_type="solid"),
    STATUS_INVESTIGATE: PatternFill(start_color="D6EAF8", end_color="D6EAF8", fill_type="solid"),
}


def _render_kpi_card(ws, col_idx: int, title: str, value: object, subtitle: str) -> None:
    for r in (3, 4, 5):
        cell = ws.cell(row=r, column=col_idx)
        cell.fill = KPI_CARD_FILL
        cell.border = BORDER_THIN
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.cell(row=3, column=col_idx, value=title).font = KPI_TITLE_FONT
    ws.cell(row=4, column=col_idx, value=value).font = KPI_VALUE_FONT
    ws.cell(row=5, column=col_idx, value=subtitle).font = KPI_SUB_FONT


def _populate_summary_sheet(ws, analysis: ModernizationAnalysisResult) -> None:
    meta = analysis.catalog_metadata
    ws["A1"] = f"Modernização Tecnológica & EOL — {analysis.display_title}"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = f"Gerado em: {datetime.now().strftime('%Y-%m-%d %H:%M')} | Modo EOL: {meta.source_mode} | Ref: {analysis.reference_date}"
    ws["A2"].font = KPI_SUB_FONT

    _render_kpi_card(ws, 1, "Componentes Avaliados", len(analysis.findings), f"Snapshots: {len(analysis.snapshots_detected)}")
    _render_kpi_card(ws, 2, "EOL / Sem Suporte", analysis.status_counts.get(STATUS_EOL, 0), "Ação imediata")
    _render_kpi_card(ws, 3, "EOL Próximo", analysis.status_counts.get(STATUS_EOL_SOON, 0), "Janela <= 180d")
    _render_kpi_card(ws, 4, "Investigação Manual", analysis.status_counts.get(STATUS_INVESTIGATE, 0), "Sem versão inferida")
    _render_kpi_card(ws, 5, "Órfãos Sobrepostos", analysis.orphan_overlap_count, "Descomissionar antes")

    ws.cell(row=7, column=1, value="Status EOL").font = HEADER_FONT
    ws.cell(row=7, column=2, value="Quantidade").font = HEADER_FONT
    for col in (1, 2):
        ws.cell(row=7, column=col).fill = HEADER_FILL

    row_idx = 8
    for st in (STATUS_EOL, STATUS_EOL_SOON, STATUS_UPGRADE_RECOMMENDED, STATUS_UP_TO_DATE, STATUS_INVESTIGATE):
        c1 = ws.cell(row=row_idx, column=1, value=st)
        c1.fill = STATUS_FILLS.get(st, PatternFill(fill_type=None))
        c1.border = BORDER_THIN
        c2 = ws.cell(row=row_idx, column=2, value=analysis.status_counts.get(st, 0))
        c2.border = BORDER_THIN
        row_idx += 1

    if meta.warnings:
        row_idx += 1
        ws.cell(row=row_idx, column=1, value="Warnings de Coleta Online / Fallback").font = HEADER_FONT
        ws.cell(row=row_idx, column=1).fill = HEADER_FILL
        row_idx += 1
        for w in meta.warnings:
            ws.cell(row=row_idx, column=1, value=w).border = BORDER_THIN
            row_idx += 1

    if meta.discrepancies:
        row_idx += 1
        for col, h in enumerate(["Produto", "Ciclo", "endoflife.date", "AWS Docs", "Resolução"], start=1):
            c = ws.cell(row=row_idx, column=col, value=h)
            c.font = HEADER_FONT
            c.fill = HEADER_FILL
        row_idx += 1
        for d in meta.discrepancies:
            for col, val in enumerate([d.product, d.cycle, d.endoflife_value, d.aws_docs_value, d.resolution], start=1):
                ws.cell(row=row_idx, column=col, value=val).border = BORDER_THIN
            row_idx += 1

    _autofit_columns(ws)


def _populate_components_sheet(ws, analysis: ModernizationAnalysisResult) -> None:
    headers = [
        "Recurso / Ativo",
        "Aplicação",
        "Camada",
        "Fonte da Versão",
        "Tecnologia",
        "Versão Atual",
        "Status EOL",
        "Data EOL",
        "Versão Recomendada (Alvo)",
        "Versão Estável Posterior",
        "Caminho de Modernização",
        "Candidato a Órfão?",
        "Divergência de Fonte",
    ]
    ws.append(headers)
    for col in range(1, len(headers) + 1):
        c = ws.cell(row=1, column=col)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT

    for r_idx, f in enumerate(analysis.findings, start=2):
        row_vals = [
            f.resource_identifier,
            f.inferred_app,
            f.layer,
            f.version_source,
            f.product_display,
            f.current_version,
            f.eol_status,
            f.eol_date,
            f.recommended_version,
            f.latest_stable_version,
            f.upgrade_path,
            f.orphan_status if f.is_orphan_candidate else "Não",
            f.discrepancy_note if f.discrepancy_detected else "-",
        ]
        ws.append(row_vals)
        for col in range(1, len(headers) + 1):
            cell = ws.cell(row=r_idx, column=col)
            cell.border = BORDER_THIN
            if col == 7:
                cell.fill = STATUS_FILLS.get(f.eol_status, PatternFill(fill_type=None))
                cell.font = Font(name="Calibri", size=10, bold=True)
            elif r_idx % 2 == 0:
                cell.fill = ZEBRA_FILL

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:M{max(len(analysis.findings) + 1, 1)}"
    _autofit_columns(ws)


def _populate_manual_sheet(ws, analysis: ModernizationAnalysisResult) -> None:
    pb_map = {pb.playbook_id: pb for pb in analysis.playbooks}
    headers = [
        "Recurso",
        "Tipo",
        "Aplicação",
        "Região",
        "Motivo",
        "Playbook ID",
        "Caminho Console AWS",
        "Comando AWS CLI / Inspeção SO",
        "Snapshot Esperado",
    ]
    ws.append(headers)
    for col in range(1, len(headers) + 1):
        c = ws.cell(row=1, column=col)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT

    for r_idx, item in enumerate(analysis.manual_items, start=2):
        pb = pb_map.get(item.playbook_id)
        cmd = pb.aws_cli_command if pb else "-"
        if pb and pb.os_inspection_commands and pb.os_inspection_commands != "N/A (serviço gerenciado AWS)":
            cmd = f"{cmd} | SO: {pb.os_inspection_commands}"
        row_vals = [
            item.resource_identifier,
            item.resource_type,
            item.inferred_app,
            item.region,
            item.reason,
            item.playbook_id,
            pb.console_path if pb else "-",
            cmd,
            pb.snapshot_filename_hint if pb else "-",
        ]
        ws.append(row_vals)
        for col in range(1, len(headers) + 1):
            cell = ws.cell(row=r_idx, column=col)
            cell.border = BORDER_THIN
            if r_idx % 2 == 0:
                cell.fill = ZEBRA_FILL

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:I{max(len(analysis.manual_items) + 1, 1)}"
    _autofit_columns(ws)


def _populate_os_packages_sheet(ws, analysis: ModernizationAnalysisResult) -> None:
    headers = [
        "Ativo",
        "Nome Exibição",
        "Sistema Operacional",
        "Pacote",
        "Versão Detectada",
        "Qtd CVEs",
        "Severidade Máxima",
        "CVEs",
        "Solução Recomendada (PLA)",
    ]
    ws.append(headers)
    for col in range(1, len(headers) + 1):
        c = ws.cell(row=1, column=col)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT

    for r_idx, pkg in enumerate(analysis.os_package_findings, start=2):
        ws.append([
            pkg.asset_key,
            pkg.asset_display_name,
            pkg.operating_system,
            pkg.package_name,
            pkg.detected_version,
            pkg.cve_count,
            pkg.max_severity,
            ", ".join(pkg.cves[:10]) if pkg.cves else "-",
            pkg.pla_solution,
        ])
        for col in range(1, len(headers) + 1):
            ws.cell(row=r_idx, column=col).border = BORDER_THIN

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:I{max(len(analysis.os_package_findings) + 1, 1)}"
    _autofit_columns(ws)


def generate_modernization_workbook(analysis: ModernizationAnalysisResult, output_path: str) -> None:
    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    ws_summary = wb.active
    ws_summary.title = "Resumo Executivo"
    _populate_summary_sheet(ws_summary, analysis)

    ws_comp = wb.create_sheet("Componentes e Versões")
    _populate_components_sheet(ws_comp, analysis)

    ws_manual = wb.create_sheet("Investigação Manual")
    _populate_manual_sheet(ws_manual, analysis)

    if analysis.os_package_findings:
        ws_pkg = wb.create_sheet("Pacotes SO (PLA)")
        _populate_os_packages_sheet(ws_pkg, analysis)

    wb.save(out_file)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_modernization_exporters.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add src/exporters/modernization_excel.py tests/test_modernization_exporters.py
git commit -m "feat(modernization): add multi-tab Excel workbook exporter"
```

---

### Task 7: Pipeline Integration (`src/main.py`, `tests/test_e2e.py`, `README.md`)

**Files:**
- Modify: `src/main.py`
- Modify: `tests/test_e2e.py`
- Modify: `README.md`

**Interfaces:**
- Consumes: `load_eol_catalog`, `extract_version_signals`, `analyze_modernization`, `export_modernization_report_markdown`, `generate_modernization_workbook`
- Produces:
  - Updated `run_pipeline(..., offline_eol: bool = False, eol_policy: str = "", preloaded_eol_catalog: Optional[EolCatalog] = None) -> Tuple[str, str, str, str, str, str, Optional[str], str, str]` (appends `modernization_md_path, modernization_excel_file`)
  - CLI flags `--offline-eol` and `--eol-policy`

- [ ] **Step 1: Write the failing E2E tests**

In `tests/test_e2e.py`, update `test_run_pipeline_end_to_end` (line 16) and `test_pipeline_e2e_includes_topology` (lines 185-187) to pass `offline_eol=True` and unpack the 9-tuple, update existing CLI tests to include `--offline-eol` so test suite never makes live HTTP calls, and add:

```python
def test_main_cli_modernization_with_snapshots_and_offline_fallback(tmp_path: Path, monkeypatch):
    import json

    in_dir = tmp_path / "contas" / "multicanais-dev"
    snap_dir = in_dir / "snapshots"
    snap_dir.mkdir(parents=True)

    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    row_rds = "canaisdb-02,arn:aws:rds:ca-central-1:807445251352:db:canaisdb-02,rds:db,ca-central-1,807445251352,-,AWS::RDS::DBInstance,2026-10-10,rds,0\n"
    row_ec2 = "i-090d9b01ccf2af5ae,arn:aws:ec2:ca-central-1:807445251352:instance/i-090d9b01ccf2af5ae,ec2:instance,ca-central-1,807445251352,-,AWS::EC2::Instance,2026-10-10,ec2,0\n"
    (in_dir / "resources.csv").write_text(header + row_rds + row_ec2, encoding="utf-8")

    (snap_dir / "rds.json").write_text(
        json.dumps({
            "DBInstances": [
                {
                    "DBInstanceIdentifier": "canaisdb-02",
                    "DBInstanceArn": "arn:aws:rds:ca-central-1:807445251352:db:canaisdb-02",
                    "Engine": "postgres",
                    "EngineVersion": "13.14",
                }
            ]
        }),
        encoding="utf-8",
    )

    out_dir = tmp_path / "output"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "src/main.py",
            "--input-dir", str(in_dir),
            "--output-dir", str(out_dir),
            "--offline-eol",
            "--no-diagram-images",
        ],
    )
    main()

    mod_md = out_dir / "markdowns" / "multicanais-dev" / "relatorio_modernizacao_multicanais-dev.md"
    mod_docx = out_dir / "docs" / "multicanais-dev" / "relatorio_modernizacao_multicanais-dev.docx"
    mod_xlsx = out_dir / "spreadsheets" / "multicanais-dev" / "relatorio_modernizacao_multicanais-dev.xlsx"
    assert mod_md.is_file()
    assert mod_docx.is_file()
    assert mod_xlsx.is_file()
    assert "canaisdb-02" in mod_md.read_text(encoding="utf-8")
    wb = openpyxl.load_workbook(mod_xlsx)
    assert "Componentes e Versões" in wb.sheetnames
    assert "Investigação Manual" in wb.sheetnames
```

- [ ] **Step 2: Run E2E tests to verify failure**

Run: `python -m pytest tests/test_e2e.py -v`
Expected: FAIL because `run_pipeline` returns 7 elements instead of 9 and `--offline-eol` is unrecognized.

- [ ] **Step 3: Update `src/main.py` and `README.md`**

In `src/main.py`, add imports and integrate into `run_pipeline` and `main`:

```python
from src.eol_catalog import load_eol_catalog
from src.modernization_analyzer import analyze_modernization
from src.modernization_models import EolCatalog
from src.version_extractors import extract_version_signals
from src.exporters.modernization_report import export_modernization_report_markdown
from src.exporters.modernization_excel import generate_modernization_workbook
```

Extend `run_pipeline` signature and body:

```python
def run_pipeline(
    input_dir: str,
    output_dir: str,
    account: str = "",
    catalog: str = "",
    no_diagram_images: bool = False,
    vulnerabilities_file: str = "",
    preloaded_pla: Optional[Tuple[List[str], List[VulnerabilityRecord]]] = None,
    offline_eol: bool = False,
    eol_policy: str = "",
    preloaded_eol_catalog: Optional[EolCatalog] = None,
) -> Tuple[str, str, str, str, str, str, Optional[str], str, str]:
    ...
    # After vuln_report block and before final return:
    vuln_report_obj = None  # assign inside `if preloaded_pla is not None or vulnerabilities_file:` block
    eol_catalog = preloaded_eol_catalog or load_eol_catalog(offline=offline_eol, policy_path=eol_policy)
    version_extraction = extract_version_signals(
        input_dir=input_dir,
        resources=resources,
        vuln_report=vuln_report_obj,
        orphan_analysis=orphan_analysis,
        policy=eol_catalog.policy,
    )
    modernization_analysis = analyze_modernization(
        report_data=report_data,
        extraction=version_extraction,
        catalog=eol_catalog,
        orphan_analysis=orphan_analysis,
    )
    modernization_md_path = str(markdowns_dir / f"relatorio_modernizacao_{clean_account_name}.md")
    modernization_excel_file = str(spreadsheets_dir / f"relatorio_modernizacao_{clean_account_name}.xlsx")
    modernization_docx = str(docs_dir / f"relatorio_modernizacao_{clean_account_name}.docx")
    export_modernization_report_markdown(modernization_analysis, modernization_md_path)
    generate_modernization_workbook(modernization_analysis, modernization_excel_file)
    convert_markdown_to_docx(
        modernization_md_path,
        modernization_docx,
        diagrams_dir=str(diagrams_dir),
        allow_web_diagrams=not no_diagram_images,
    )
    ...
    return (
        excel_file,
        md_file,
        finops_opp_md_path,
        orphan_md_path,
        topology_md_path,
        action_plan_excel_file,
        vuln_excel_file,
        modernization_md_path,
        modernization_excel_file,
    )
```

In `main()`, add `--offline-eol` and `--eol-policy` arguments, preload `eol_catalog = load_eol_catalog(offline=args.offline_eol, policy_path=args.eol_policy)` once, and pass `offline_eol`, `eol_policy`, and `preloaded_eol_catalog=eol_catalog` into `run_pipeline`.

Update `README.md` with a concise section documenting the new **Auditoria de Defasagem Tecnológica (EOL) e Modernização** capability, `snapshots/` folder convention, `--offline-eol` / `--eol-policy` flags, and generated deliverables.

- [ ] **Step 4: Run full test suite**

Run: `python -m pytest -v`
Expected: ALL tests pass (including all 135 existing tests + new unit & E2E modernization tests).

- [ ] **Step 5: Commit**

```bash
git add src/main.py tests/test_e2e.py README.md
git commit -m "feat(main): integrate EOL modernization pipeline, CLI flags, and documentation"
```

---

## Self-Review

1. **Spec Coverage:**
   - Dual online providers (`endoflife.date` + `AWS Docs`) + discrepancy reconciliation + graceful warning & fallback (`cache` -> `baseline`): **Task 1 & Task 2**.
   - Corporate policy overrides (`catalog/tech_policy.json`) + `approaching_eol_days`: **Task 1, Task 2, Task 4**.
   - Multi-source extraction (AWS CLI JSON snapshots, PLA OS/core software/secondary packages, Tag Editor CSV gaps): **Task 3**.
   - Orphan cross-referencing: **Task 3 & Task 4**.
   - Dual recommendation (`recommended_version` LTS/Policy + `latest_stable_version`), upgrade paths, and manual playbooks: **Task 4**.
   - Dedicated Markdown, DOCX, and Excel reports: **Task 5 & Task 6**.
   - Pipeline integration, `--accounts-dir` catalog reuse, CLI flags (`--offline-eol`, `--eol-policy`), E2E tests, README: **Task 7**.
2. **Placeholder Scan:** No "TBD", "TODO", or vague placeholders remain.
3. **Type & Interface Consistency:** `EolCatalog`, `VersionExtractionResult`, `ModernizationAnalysisResult`, and `run_pipeline` 9-tuple signature are consistent across all 7 tasks.
