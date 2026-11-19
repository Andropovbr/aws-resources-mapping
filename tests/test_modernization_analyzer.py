from src.models import InventoryReportData, OrphanAnalysisResult, OrphanCandidate
from src.modernization_analyzer import analyze_modernization
from src.modernization_models import (
    STATUS_EOL,
    STATUS_EOL_SOON,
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
                ReleaseCycle(
                    product="amazon-rds-postgresql",
                    cycle="13",
                    eol_date="2026-02-28",
                    extended_support_date="2029-02-28",
                    lts=False,
                ),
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
        categories_breakdown={
            "Banco": [
                OrphanCandidate(
                    category="Banco",
                    resource_type="rds:db",
                    resource_identifier="db-old",
                    resource_name="db-old",
                    region="ca-central-1",
                    status="[CONFIRMADO ÓRFÃO]",
                    confidence_rationale="Sem uso",
                    estimated_monthly_waste_usd=50.0,
                    playbook_id="PLAY-ORPHAN-01",
                )
            ]
        },
        playbooks=[],
    )

    result = analyze_modernization(
        _make_report(),
        extraction,
        _make_catalog(policy),
        orphan_analysis=orphans,
        reference_date="2026-11-19",
    )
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
