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
    ApplicationTopology,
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
    CatalogLoadMetadata,
    ManualInvestigationItem,
    ModernizationAnalysisResult,
    ModernizationFinding,
    STATUS_EOL,
    STATUS_EOL_SOON,
    STATUS_INVESTIGATE,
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
        manual_items=[],
    )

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


def test_build_consolidated_report_handles_manual_investigation_status():
    report_data, topo, finops, orphan, action_plan, mod, vuln = _make_base_inputs()
    s3_record = next(r for r in report_data.all_resources if r.identifier == "bucket-ok")
    mod.manual_items.append(
        ManualInvestigationItem(
            resource_identifier=s3_record.identifier,
            resource_arn=s3_record.arn,
            resource_name="bucket-ok",
            aws_service="s3",
            resource_type="s3:bucket",
            region="us-east-1",
            inferred_app="Canais Digitais",
            reason="Runtime não inferido automaticamente",
            playbook_id="PB-M",
        )
    )

    res = build_consolidated_report(
        report_data=report_data,
        topology_analysis=topo,
        finops_analysis=finops,
        orphan_analysis=orphan,
        action_plan=action_plan,
        modernization_analysis=mod,
        vuln_report=vuln,
    )

    by_id = {r.resource_id: r for r in res.control_resources}
    s3 = by_id["bucket-ok"]
    assert s3.eol_status == STATUS_INVESTIGATE
    assert s3.detected_technologies == "Não inferida"
    assert s3.recommended_upgrade == "Inventariar"
    assert s3.usage_status == USAGE_ACTIVE_ACTION
    assert s3.risk_level == RISK_MEDIUM
    assert s3.impact_level == IMPACT_HIGH
    assert s3.priority == PRIORITY_P2
    assert "Inventariar versão (SO/Runtime)" in s3.recommended_action


def test_build_consolidated_report_medium_pla_vulnerability_routes_to_security_theme():
    report_data, topo, finops, orphan, action_plan, mod, vuln = _make_base_inputs()
    r_med = ResourceRecord(
        identifier="i-active-med-vuln",
        arn="arn:aws:ec2:us-east-1:123456789012:instance/i-active-med-vuln",
        resource_type="ec2:instance",
        region="us-east-1",
        aws_account="123456789012",
        service="ec2",
        resource_name="app-worker-med",
        macro_domain="Aplicação",
        inferred_app="Backoffice",
        finops_suggestion="Manter (Em Operação)",
        finops_cost_impact="Baixo/Zero",
    )
    report_data.all_resources.append(r_med)
    report_data.total_resources = len(report_data.all_resources)
    vuln.asset_summaries.append(
        AssetCorrelationSummary(
            asset_key="i-active-med-vuln",
            asset_display_name="app-worker-med",
            asset_id_pla="i-active-med-vuln",
            match_status="Matched (ID)",
            matched_resource_id="i-active-med-vuln",
            matched_service="ec2",
            matched_resource_type="ec2:instance",
            matched_region="us-east-1",
            matched_app="Backoffice",
            is_orphan_candidate=False,
            exposed_asset=False,
            ports=[],
            total_vulnerabilities=2,
            max_severity="Média",
            critical_count=0,
            high_count=0,
            sla_breached_count=0,
            top_cves=["CVE-2024-9999"],
            support_owner="AppOps",
        )
    )

    res = build_consolidated_report(
        report_data=report_data,
        topology_analysis=topo,
        finops_analysis=finops,
        orphan_analysis=orphan,
        action_plan=action_plan,
        modernization_analysis=mod,
        vuln_report=vuln,
    )

    by_id = {r.resource_id: r for r in res.control_resources}
    med_rec = by_id["i-active-med-vuln"]
    assert med_rec.usage_status == USAGE_ACTIVE_ACTION
    assert med_rec.risk_level == RISK_MEDIUM
    assert med_rec.impact_level == IMPACT_MEDIUM
    assert med_rec.priority == PRIORITY_P3
    assert "Remediar Vuln. PLA (Média)" in med_rec.recommended_action

    sec_recs = [
        rec
        for rec in res.recommendations
        if "i-active-med-vuln" in rec.sample_resources
    ]
    assert len(sec_recs) == 1
    assert sec_recs[0].theme == "Segurança & Vulnerabilidades"
    assert sec_recs[0].reference_report == "relatorio_vulnerabilidades"
    assert sec_recs[0].priority == PRIORITY_P3


def test_build_consolidated_report_merges_mixed_arn_and_identifier_modernization_findings():
    report_data, topo, finops, orphan, action_plan, mod, vuln = _make_base_inputs()
    db_rec = next(r for r in report_data.all_resources if r.identifier == "canais-db")

    arn_only_finding = ModernizationFinding(
        resource_identifier="",
        resource_arn=db_rec.arn,
        resource_name="canais-db",
        aws_service="rds",
        resource_type="rds:db",
        region="us-east-1",
        inferred_app="Canais Digitais",
        layer="Banco de Dados & Cache",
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
        modernization_notes="OS EOL próximo",
    )
    id_only_finding = ModernizationFinding(
        resource_identifier=db_rec.identifier,
        resource_arn="-",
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
        modernization_notes="Engine expirada",
    )
    both_keys_finding = ModernizationFinding(
        resource_identifier=db_rec.identifier,
        resource_arn=db_rec.arn,
        resource_name="canais-db",
        aws_service="rds",
        resource_type="rds:db",
        region="us-east-1",
        inferred_app="Canais Digitais",
        layer="Banco de Dados & Cache",
        product_id="openssl",
        product_display="OpenSSL",
        current_version="1.1.1",
        version_source="PLA",
        eol_status=STATUS_EOL_SOON,
        eol_date="2026-06-30",
        days_to_eol=100,
        recommended_version="3.0",
        recommendation_basis="LTS",
        latest_stable_version="3.2",
        upgrade_path="1.1.1 -> 3.0",
        modernization_notes="Lib TLS",
    )
    mod.findings = [arn_only_finding, both_keys_finding, id_only_finding]

    # Also verify Portuguese unmatched status used by vulnerability_analyzer is counted as unmatched
    vuln.asset_summaries.append(
        AssetCorrelationSummary(
            asset_key="unmatched-pt",
            asset_display_name="host-sem-inventario",
            asset_id_pla="host-sem-inventario",
            match_status="Não Localizado no Inventário",
            matched_resource_id="i-nao-existe",
            matched_service="Não Localizado",
            matched_resource_type="-",
            matched_region="-",
            matched_app="-",
            is_orphan_candidate=False,
            exposed_asset=False,
            ports=[],
            total_vulnerabilities=1,
            max_severity="Média",
            critical_count=0,
            high_count=0,
            sla_breached_count=0,
            top_cves=[],
            support_owner="-",
        )
    )

    res = build_consolidated_report(
        report_data=report_data,
        topology_analysis=topo,
        finops_analysis=finops,
        orphan_analysis=orphan,
        action_plan=action_plan,
        modernization_analysis=mod,
        vuln_report=vuln,
    )

    by_id = {r.resource_id: r for r in res.control_resources}
    db = by_id["canais-db"]
    assert db.eol_status == STATUS_EOL
    assert db.recommended_upgrade == "16"
    assert db.detected_technologies == "Amazon Linux 2, OpenSSL 1.1.1, PostgreSQL 12.14"
    assert res.unmatched_pla_assets_count == 2


