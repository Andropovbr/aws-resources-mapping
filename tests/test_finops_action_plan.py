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
    FinOpsActionItem,
    PlaybookGuide,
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
        all_resources=[],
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
        playbooks=[],
    )
    orphan = OrphanAnalysisResult(
        account_id="111",
        total_candidates=0,
        confirmed_orphans_count=0,
        potential_orphans_count=0,
        total_estimated_monthly_waste_usd=0.0,
        categories_breakdown={},
        playbooks=[],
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
        inferred_app="Portal Vendas",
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
        inferred_app="API Vendas",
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
        all_resources=[r1, r2],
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
        playbook_id="PB-ORPHAN-EBS-01",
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
        safety_recommendation="Snapshot prévio obrigatório",
    )
    orphan = OrphanAnalysisResult(
        account_id="111",
        total_candidates=1,
        confirmed_orphans_count=1,
        potential_orphans_count=0,
        total_estimated_monthly_waste_usd=50.0,
        categories_breakdown={"Armazenamento EBS": [orphan_cand]},
        playbooks=[orphan_pb],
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
        playbook_id="PB-02",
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
        playbooks=[],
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


def test_build_finops_action_plan_deduplication_and_tie_breaking():
    # Duplo apontamento para o mesmo recurso e ação: deve manter o de maior valor
    orphan_cand1 = OrphanCandidate(
        category="Rede",
        resource_type="ec2:eip",
        resource_identifier="eipalloc-111",
        resource_name="eip-antigo",
        region="us-east-1",
        status="available",
        confidence_rationale="EIP sem associação",
        estimated_monthly_waste_usd=3.65,
        playbook_id="pb-eip",
    )
    orphan_cand2 = OrphanCandidate(
        category="Rede",
        resource_type="ec2:eip",
        resource_identifier="eipalloc-111",
        resource_name="eip-antigo",
        region="us-east-1",
        status="available",
        confidence_rationale="EIP sem associação duplicado",
        estimated_monthly_waste_usd=7.30,  # maior economia
        playbook_id="pb-eip",
    )
    orphan = OrphanAnalysisResult(
        account_id="111",
        total_candidates=2,
        confirmed_orphans_count=2,
        potential_orphans_count=0,
        total_estimated_monthly_waste_usd=10.95,
        categories_breakdown={"Rede": [orphan_cand1, orphan_cand2]},
        playbooks=[],
    )

    # Oportunidade com mesmo valor monetário ($7.30), mas esforço Médio
    opp = FinOpsOpportunity(
        pillar="Padrões de Consumo",
        title="Oportunidade de Regime de Horário Útil",
        description="Scheduling",
        evidence_status="[NECESSITA ANÁLISE]",
        effort_level="Médio",
        impact_level="Baixo",
        estimated_monthly_savings_usd=7.30,
        affected_resources_count=1,
        resource_identifiers=["i-sched-01"],
    )
    finops = FinOpsAnalysisResult(
        account_id="111",
        total_opportunities=1,
        immediate_actions_count=0,
        needs_analysis_count=1,
        total_estimated_monthly_savings_usd=7.30,
        pillar_consumption_opportunities=[opp],
        pillar_rightsizing_opportunities=[],
        pillar_cost_reduction_opportunities=[],
        playbooks=[],
    )
    inv = InventoryReportData(
        account_id="111",
        total_resources=0,
        unique_arns=0,
        regions={},
        services={},
        macro_domains={},
        finops_summary={},
        clusters=[],
        all_resources=[],
    )

    plan = build_finops_action_plan(finops, orphan, inv)
    assert len(plan) == 2

    # eipalloc-111 foi deduplicado e manteve 7.30
    assert plan[0].resource_id == "eipalloc-111"
    assert plan[0].monthly_savings_usd == 7.30
    # Quick Win (score 2) desempata na frente de Médio (score 1)
    assert plan[0].priority == "Quick Win (Baixo Esforço)"

    assert plan[1].resource_id == "i-sched-01"
    assert plan[1].monthly_savings_usd == 7.30
    assert plan[1].priority == "Médio"


def test_build_finops_action_plan_various_recommendations():
    finops_opp1 = FinOpsOpportunity(
        pillar="Redução de Custos",
        title="Migração de Volumes gp2 para gp3",
        description="Migrar volumes",
        evidence_status="[AÇÃO IMEDIATA]",
        effort_level="Baixo (Quick Win)",
        impact_level="Médio",
        estimated_monthly_savings_usd=40.0,
        affected_resources_count=2,
        resource_identifiers=["vol-a", "vol-b"],
    )
    finops_opp2 = FinOpsOpportunity(
        pillar="Superdimensionamento",
        title="Revisão de Redundância Multi-AZ em RDS Dev",
        description="Converter RDS Multi-AZ em Single-AZ",
        evidence_status="[AÇÃO IMEDIATA]",
        effort_level="Médio",
        impact_level="Alto",
        estimated_monthly_savings_usd=90.0,
        affected_resources_count=1,
        resource_identifiers=["db-dev-01"],
    )
    finops = FinOpsAnalysisResult(
        account_id="111",
        total_opportunities=2,
        immediate_actions_count=2,
        needs_analysis_count=0,
        total_estimated_monthly_savings_usd=130.0,
        pillar_consumption_opportunities=[],
        pillar_rightsizing_opportunities=[finops_opp2],
        pillar_cost_reduction_opportunities=[finops_opp1],
        playbooks=[],
    )
    orphan = OrphanAnalysisResult(
        account_id="111",
        total_candidates=0,
        confirmed_orphans_count=0,
        potential_orphans_count=0,
        total_estimated_monthly_waste_usd=0.0,
        categories_breakdown={},
        playbooks=[],
    )
    inv = InventoryReportData(
        account_id="111",
        total_resources=0,
        unique_arns=0,
        regions={},
        services={},
        macro_domains={},
        finops_summary={},
        clusters=[],
        all_resources=[],
    )

    plan = build_finops_action_plan(finops, orphan, inv)
    assert len(plan) == 3

    # db-dev-01: 90.0
    assert plan[0].resource_id == "db-dev-01"
    assert plan[0].monthly_savings_usd == 90.0
    assert plan[0].recommended_action == "Revisar Multi-AZ"

    # vol-a and vol-b: 40.0 / 2 = 20.0 each
    assert plan[1].monthly_savings_usd == 20.0
    assert plan[1].recommended_action == "Modernizar (gp2 ➔ gp3)"
    assert plan[2].monthly_savings_usd == 20.0
    assert plan[2].recommended_action == "Modernizar (gp2 ➔ gp3)"
