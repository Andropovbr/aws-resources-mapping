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
