from src.consolidated_models import (
    DECISION_OPTIONS,
    IMPACT_HIGH,
    IMPACT_LOW,
    IMPACT_MEDIUM,
    IMPACT_RANK,
    PRIORITY_ORDER,
    PRIORITY_P1,
    PRIORITY_P2,
    PRIORITY_P3,
    PRIORITY_P4,
    PRIORITY_RANK,
    RISK_CRITICAL,
    RISK_HIGH,
    RISK_LOW,
    RISK_MEDIUM,
    RISK_ORDER,
    RISK_RANK,
    USAGE_ACTIVE_ACTION,
    USAGE_ACTIVE_HEALTHY,
    USAGE_GOVERNANCE,
    USAGE_REMOVE_CANDIDATE,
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
    assert PRIORITY_ORDER == (PRIORITY_P1, PRIORITY_P2, PRIORITY_P3, PRIORITY_P4)
    assert PRIORITY_RANK[PRIORITY_P1] > PRIORITY_RANK[PRIORITY_P2] > PRIORITY_RANK[PRIORITY_P3] > PRIORITY_RANK[PRIORITY_P4]
    assert RISK_ORDER == (RISK_CRITICAL, RISK_HIGH, RISK_MEDIUM, RISK_LOW)
    assert RISK_RANK[RISK_CRITICAL] > RISK_RANK[RISK_HIGH] > RISK_RANK[RISK_MEDIUM] > RISK_RANK[RISK_LOW]
    assert IMPACT_RANK[IMPACT_HIGH] == 3
    assert IMPACT_RANK[IMPACT_MEDIUM] == 2
    assert IMPACT_RANK[IMPACT_LOW] == 1
    assert USAGE_STATUS_ORDER == (
        USAGE_REMOVE_CONFIRMED,
        USAGE_REMOVE_CANDIDATE,
        USAGE_ACTIVE_ACTION,
        USAGE_ACTIVE_HEALTHY,
        USAGE_GOVERNANCE,
    )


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

    report_id_only = ConsolidatedReportResult(
        account_id="123456789012",
        account_name=None,
        account_display=None,
        generated_at="2026-11-23 16:00",
        pla_included=False,
        total_canonical_resources=0,
        governance_resources_count=0,
        actionable_control_count=0,
    )
    assert report_id_only.display_title == "Conta 123456789012"

    report_same_name = ConsolidatedReportResult(
        account_id="123456789012",
        account_name="123456789012",
        account_display=None,
        generated_at="2026-11-23 16:00",
        pla_included=False,
        total_canonical_resources=0,
        governance_resources_count=0,
        actionable_control_count=0,
    )
    assert report_same_name.display_title == "Conta 123456789012"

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
