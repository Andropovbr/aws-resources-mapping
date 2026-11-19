from src.models import InventoryReportData, OrphanAnalysisResult, OrphanCandidate
from src.modernization_analyzer import _build_upgrade_path, _match_cycle, analyze_modernization
from src.modernization_models import (
    STATUS_EOL,
    STATUS_EOL_SOON,
    STATUS_INVESTIGATE,
    STATUS_UP_TO_DATE,
    STATUS_UPGRADE_RECOMMENDED,
    CatalogLoadMetadata,
    EolCatalog,
    ExtractedVersionSignal,
    ManualInvestigationItem,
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
                    discrepancy_detected=True,
                    discrepancy_note="AWS extended support overrides community EOL",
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
            "aws-lambda": [
                ReleaseCycle(product="aws-lambda", cycle="nodejs22.x", eol_date="2029-04-30", lts=True),
                ReleaseCycle(product="aws-lambda", cycle="java18", eol_date="2027-06-30", lts=False),
                ReleaseCycle(product="aws-lambda", cycle="python3.12", eol_date="2028-10-31", lts=True),
                ReleaseCycle(product="aws-lambda", cycle="python3.8", eol_date="2024-10-14", lts=False),
            ],
            "amazon-eks": [
                ReleaseCycle(product="amazon-eks", cycle="1.32", eol_date="2026-06-30", lts=False),
                ReleaseCycle(product="amazon-eks", cycle="1.31", eol_date="2025-11-26", lts=True),
                ReleaseCycle(product="amazon-eks", cycle="1.29", eol_date="2025-03-23", lts=False),
            ],
        },
        metadata=CatalogLoadMetadata(source_mode="baseline"),
        policy=policy or TechPolicyConfig(approaching_eol_days=180),
    )


def _signal(
    resource_identifier: str,
    product_id: str,
    current_version: str,
    *,
    product_display: str = "",
    aws_service: str = "ec2",
    resource_type: str = "ec2:instance",
    layer: str = "Runtime / Middleware",
) -> ExtractedVersionSignal:
    return ExtractedVersionSignal(
        resource_identifier=resource_identifier,
        resource_arn="-",
        resource_name=resource_identifier,
        aws_service=aws_service,
        resource_type=resource_type,
        region="ca-central-1",
        inferred_app="Canais Digitais",
        layer=layer,
        product_id=product_id,
        product_display=product_display or product_id,
        current_version=current_version,
        raw_version_text=current_version,
        version_source="PLA",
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
    assert "Extended Support AWS até 2029-02-28" in rds_finding.modernization_notes
    assert rds_finding.discrepancy_detected is True
    assert rds_finding.discrepancy_note == "AWS extended support overrides community EOL"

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
            _signal(
                "i-al2",
                "amazon-linux",
                "2",
                product_display="Amazon Linux",
                layer="Sistema Operacional",
            )
        ]
    )
    result = analyze_modernization(_make_report(), extraction, _make_catalog(), reference_date="2026-11-19")
    assert "AMI" in result.findings[0].upgrade_path or "imutável" in result.findings[0].upgrade_path.lower()
    assert len(result.playbooks) >= 6


def test_up_to_date_paths_and_al2023_not_misclassified_as_al2():
    al2023_sig = _signal(
        "i-al2023",
        "amazon-linux",
        "2023.4.20240401",
        product_display="Amazon Linux",
        layer="Sistema Operacional",
    )
    py312_sig = _signal("i-py312", "python", "3.12.5", product_display="Python")
    rds17_sig = _signal(
        "db-pg17",
        "amazon-rds-postgresql",
        "17.2",
        product_display="Amazon RDS PostgreSQL",
        aws_service="rds",
        resource_type="rds:db",
        layer="Serviço Gerenciado AWS",
    )

    result = analyze_modernization(
        _make_report(),
        VersionExtractionResult(signals=[al2023_sig, py312_sig, rds17_sig]),
        _make_catalog(),
        reference_date="2026-11-19",
    )
    by_id = {f.resource_identifier: f for f in result.findings}

    for rid in ("i-al2023", "i-py312", "db-pg17"):
        finding = by_id[rid]
        assert finding.eol_status == STATUS_UP_TO_DATE
        assert finding.upgrade_path == "Manter versão atual (em conformidade com o alvo recomendado)"
        assert "upgrade in-place" not in finding.upgrade_path.lower()
        assert "atualizar" not in finding.upgrade_path.lower()

    # Even if forced through _build_upgrade_path under a non-up-to-date status, AL2023 must not trigger AL2 warning.
    path, note = _build_upgrade_path(al2023_sig, "2023", STATUS_EOL_SOON, False, "-")
    assert "Amazon Linux 2 para AL2023" not in note
    assert "Golden AMI" in path


def test_upgrade_recommended_and_eks_minor_step_path():
    rds15 = _signal(
        "db-pg15",
        "amazon-rds-postgresql",
        "15.7",
        product_display="Amazon RDS PostgreSQL",
        aws_service="rds",
        resource_type="rds:db",
        layer="Serviço Gerenciado AWS",
    )
    eks129 = _signal(
        "eks-core",
        "amazon-eks",
        "1.29",
        product_display="Amazon EKS",
        aws_service="eks",
        resource_type="eks:cluster",
        layer="Serviço Gerenciado AWS",
    )

    result = analyze_modernization(
        _make_report(),
        VersionExtractionResult(signals=[rds15, eks129]),
        _make_catalog(),
        reference_date="2025-02-01",
    )
    by_id = {f.resource_identifier: f for f in result.findings}

    rds_finding = by_id["db-pg15"]
    assert rds_finding.eol_status == STATUS_UPGRADE_RECOMMENDED
    assert rds_finding.recommended_version == "16"
    assert "Upgrade" in rds_finding.upgrade_path

    eks_finding = by_id["eks-core"]
    assert eks_finding.eol_status == STATUS_EOL_SOON
    assert eks_finding.recommended_version == "1.31"
    assert "1 minor version por vez" in eks_finding.upgrade_path


def test_investigate_status_and_manual_items_counting():
    unknown_py = _signal("i-unknown-py", "python", "99.9", product_display="Python")
    uncatalogued = _signal("cache-1", "redis", "7.0", product_display="Redis")
    manual_orphan = ManualInvestigationItem(
        resource_identifier="i-manual-orphan",
        resource_arn="-",
        resource_name="i-manual-orphan",
        aws_service="ec2",
        resource_type="ec2:instance",
        region="ca-central-1",
        inferred_app="Legado",
        reason="Sem SSM/PLA",
        playbook_id="PLAY-MOD-EC2-SSM",
        is_orphan_candidate=True,
        orphan_status="[PROVÁVEL ÓRFÃO]",
    )

    result = analyze_modernization(
        _make_report(),
        VersionExtractionResult(signals=[unknown_py, uncatalogued], manual_items=[manual_orphan]),
        _make_catalog(),
        reference_date="2026-11-19",
    )
    by_id = {f.resource_identifier: f for f in result.findings}

    for rid in ("i-unknown-py", "cache-1"):
        f = by_id[rid]
        assert f.eol_status == STATUS_INVESTIGATE
        assert f.playbook_id == "PLAY-MOD-OS-INTERNO"
        assert f.recommended_version == "-"
        assert f.recommendation_basis == "Manual"
        assert f.latest_stable_version == "-"
        assert "Investigar manualmente" in f.upgrade_path

    assert result.status_counts[STATUS_INVESTIGATE] == 3
    assert result.orphan_overlap_count == 1


def test_lambda_family_scoping_and_expired_cycles_only():
    py_lambda = _signal(
        "fn-py",
        "aws-lambda",
        "python3.8",
        product_display="AWS Lambda",
        aws_service="lambda",
        resource_type="lambda:function",
        layer="Serviço Gerenciado AWS",
    )
    node_lambda = _signal(
        "fn-node18",
        "aws-lambda",
        "nodejs18.x",
        product_display="AWS Lambda",
        aws_service="lambda",
        resource_type="lambda:function",
        layer="Serviço Gerenciado AWS",
    )

    # Confirm _match_cycle never matches nodejs18.x against java18
    assert _match_cycle(_make_catalog().get_cycles("aws-lambda"), "nodejs18.x") is None

    result = analyze_modernization(
        _make_report(),
        VersionExtractionResult(signals=[py_lambda, node_lambda]),
        _make_catalog(),
        reference_date="2026-11-19",
    )
    by_id = {f.resource_identifier: f for f in result.findings}

    py_f = by_id["fn-py"]
    assert py_f.eol_status == STATUS_EOL
    assert py_f.recommended_version == "python3.12"
    assert "nodejs" not in py_f.recommended_version
    assert "nodejs" not in py_f.latest_stable_version

    node_f = by_id["fn-node18"]
    assert node_f.eol_status == STATUS_INVESTIGATE
    assert node_f.recommended_version == "-"

    # When all cycles for a product are expired, latest_stable_version must not report an EOL cycle.
    expired_catalog = EolCatalog(
        products={
            "legacy-db": [
                ReleaseCycle(product="legacy-db", cycle="10", eol_date="2024-01-01", lts=True),
                ReleaseCycle(product="legacy-db", cycle="9", eol_date="2022-01-01", lts=False),
            ]
        },
        metadata=CatalogLoadMetadata(source_mode="baseline"),
        policy=TechPolicyConfig(approaching_eol_days=180),
    )
    expired_res = analyze_modernization(
        _make_report(),
        VersionExtractionResult(signals=[_signal("db-leg", "legacy-db", "9")]),
        expired_catalog,
        reference_date="2026-11-19",
    )
    assert expired_res.findings[0].eol_status == STATUS_EOL
    assert expired_res.findings[0].latest_stable_version == "-"


def test_newer_non_lts_version_notes_do_not_suggest_current_version_as_future():
    rds17 = _signal(
        "db-pg17",
        "amazon-rds-postgresql",
        "17.2",
        product_display="Amazon RDS PostgreSQL",
        aws_service="rds",
        resource_type="rds:db",
        layer="Serviço Gerenciado AWS",
    )
    result = analyze_modernization(
        _make_report(),
        VersionExtractionResult(signals=[rds17]),
        _make_catalog(),
        reference_date="2026-11-19",
    )
    finding = result.findings[0]
    assert finding.eol_status == STATUS_UP_TO_DATE
    assert finding.recommended_version == "16"
    assert "acima do alvo LTS padrão (16)" in finding.modernization_notes
    assert "17.2" in finding.modernization_notes
    assert "avaliação futura" not in finding.modernization_notes
    assert "já está na versão LTS/Standard recomendada" not in finding.modernization_notes

    # When an even newer cycle (18) exists beyond current cycle (17), future evaluation note is appropriate
    catalog_with_18 = _make_catalog()
    catalog_with_18.products["amazon-rds-postgresql"].insert(
        0, ReleaseCycle(product="amazon-rds-postgresql", cycle="18", eol_date="2030-11-30", lts=False)
    )
    result_18 = analyze_modernization(
        _make_report(),
        VersionExtractionResult(signals=[rds17]),
        catalog_with_18,
        reference_date="2026-11-19",
    )
    finding_18 = result_18.findings[0]
    assert finding_18.eol_status == STATUS_UP_TO_DATE
    assert "acima do alvo LTS padrão (16)" in finding_18.modernization_notes
    assert "Versão estável mais recente (18) disponível para avaliação futura." in finding_18.modernization_notes
