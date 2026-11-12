"""Compilador unificado do Plano de Ação FinOps.

Mescla recursos órfãos e oportunidades FinOps em uma lista priorizada
e acionável de itens com foco em retorno financeiro (ROI).
"""

from typing import List, Dict, Optional
from src.models import (
    InventoryReportData,
    ResourceRecord,
    FinOpsAnalysisResult,
    FinOpsOpportunity,
    OrphanAnalysisResult,
    OrphanCandidate,
    FinOpsActionItem,
)

try:
    from src.orphan_analyzer import PLAYBOOK_DEFINITIONS
except ImportError:
    PLAYBOOK_DEFINITIONS = {}


def _determine_finops_recommendation(opp: FinOpsOpportunity) -> str:
    """Determina a ação recomendada a partir dos dados da oportunidade FinOps."""
    title_lower = (opp.title or "").lower()
    desc_lower = (opp.description or "").lower()
    pillar_lower = (opp.pillar or "").lower()

    # 1. Regras específicas por título / escopo do recurso
    if "gp2" in title_lower or "gp2" in desc_lower:
        return "Modernizar (gp2 ➔ gp3)"
    elif "multi-az" in title_lower or "multiaz" in title_lower:
        return "Revisar Multi-AZ"
    elif "balanceador" in title_lower or "alb" in title_lower:
        return "Consolidar / Redimensionar ALBs"
    elif (
        "scheduling" in title_lower
        or "24x7" in title_lower
        or "horário útil" in title_lower
        or "horario util" in title_lower
    ):
        return "Implementar Instance Scheduling (Desligamento Noturno)"
    elif (
        "dispersão" in title_lower
        or "dispersao" in title_lower
        or "regiões secundárias" in title_lower
        or "regioes secundarias" in title_lower
    ):
        return "Investigar Ociosidade Regional"
    elif "elastic ip" in title_lower or "eip" in title_lower:
        return "Liberar Elastic IP Ocioso"
    elif "snapshot" in title_lower:
        return "Excluir Snapshots Obsoletos"
    elif "teste" in title_lower or "temporário" in title_lower or "temporario" in title_lower:
        return "Excluir / Decomissionar"
    elif (
        "moderniza" in title_lower
        or "graviton" in title_lower
        or ("t2" in title_lower and ("t3" in title_lower or "t4g" in title_lower))
    ):
        return "Modernizar / Rightsizing"
    elif "right-sizing" in title_lower or "rightsizing" in title_lower or "redimension" in title_lower:
        return "Redimensionar / Rightsizing"

    # 2. Heurística residual por pilar
    elif "superdimensionamento" in pillar_lower:
        return "Redimensionar / Rightsizing"
    elif "redução de custos" in pillar_lower or "reducao de custos" in pillar_lower:
        return "Excluir / Decomissionar"
    else:
        return "Investigar Ociosidade"


def _determine_priority(effort_level: Optional[str]) -> str:
    """Mapeia o nível de esforço para a escala de prioridade padrão."""
    effort = (effort_level or "").lower()
    if "baixo" in effort or "quick win" in effort:
        return "Quick Win (Baixo Esforço)"
    elif "alto" in effort or "estratégico" in effort or "estrategico" in effort:
        return "Estratégico"
    else:
        return "Médio"


def build_finops_action_plan(
    finops_analysis: FinOpsAnalysisResult,
    orphan_analysis: OrphanAnalysisResult,
    inventory: InventoryReportData,
) -> List[FinOpsActionItem]:
    """Compila e prioriza todos os recursos acionáveis da auditoria FinOps.

    Combina candidatos órfãos (desperdício direto) e oportunidades FinOps
    (modernização, redimensionamento, governança de consumo) em uma lista
    única ordenada por maior potencial de economia monetária (USD/mês decrescente).
    """
    raw_items: List[FinOpsActionItem] = []

    # 1. Indexação O(1) do inventário completo por identifier e ARN
    inv_by_id: Dict[str, ResourceRecord] = {}
    if inventory and inventory.all_resources:
        for res in inventory.all_resources:
            if res.identifier:
                inv_by_id[res.identifier] = res
            if res.arn:
                inv_by_id[res.arn] = res

    # 2. Mapeamento de Playbooks de Órfãos
    orphan_pb_map = {}
    if orphan_analysis and orphan_analysis.playbooks:
        for pb in orphan_analysis.playbooks:
            orphan_pb_map[pb.playbook_id] = pb

    # 3. Processamento de Recursos Órfãos
    if orphan_analysis and orphan_analysis.categories_breakdown:
        for category, candidates in orphan_analysis.categories_breakdown.items():
            for cand in candidates:
                rec = inv_by_id.get(cand.resource_identifier)

                # Resolução de metadados enriquecidos
                res_name = (
                    cand.resource_name
                    if cand.resource_name and cand.resource_name != "-"
                    else (rec.resource_name if rec and rec.resource_name != "-" else "-")
                )
                service = (
                    rec.service
                    if rec and rec.service and rec.service != "-"
                    else (
                        cand.resource_type.split(":")[0]
                        if ":" in cand.resource_type
                        else cand.resource_type
                    )
                )
                region = (
                    cand.region
                    if cand.region and cand.region != "-"
                    else (rec.region if rec and rec.region != "-" else "-")
                )
                inferred_app = (
                    rec.inferred_app
                    if rec and rec.inferred_app
                    else "Não Identificado"
                )

                # Resolução de comando do playbook
                cmd = ""
                pb = orphan_pb_map.get(cand.playbook_id)
                if pb:
                    cmd = pb.safe_cleanup_cli_command or pb.inspection_cli_command or ""
                elif cand.playbook_id in PLAYBOOK_DEFINITIONS:
                    pb_def = PLAYBOOK_DEFINITIONS[cand.playbook_id]
                    cmd = (
                        pb_def.get("safe_cleanup_cli_command")
                        or pb_def.get("inspection_cli_command")
                        or ""
                    )

                if cand.resource_identifier and cmd:
                    cmd = (
                        cmd.replace("<vol-id>", cand.resource_identifier)
                        .replace("<volume-id>", cand.resource_identifier)
                        .replace("<alloc-id>", cand.resource_identifier)
                        .replace("<eni-id>", cand.resource_identifier)
                        .replace("<sg-id>", cand.resource_identifier)
                        .replace("<snapshot-id>", cand.resource_identifier)
                        .replace("<alb-arn>", cand.resource_identifier)
                        .replace("<tg-arn>", cand.resource_identifier)
                        .replace("<user-name>", cand.resource_identifier)
                        .replace("<user-id>", cand.resource_identifier)
                    )
                if region and region != "-" and cmd:
                    cmd = cmd.replace("<region>", region)

                waste_monthly = round(float(cand.estimated_monthly_waste_usd or 0.0), 2)
                waste_annual = round(waste_monthly * 12.0, 2)

                raw_items.append(
                    FinOpsActionItem(
                        resource_id=cand.resource_identifier,
                        resource_name=res_name,
                        service=service,
                        region=region,
                        inferred_app=inferred_app,
                        category="Recurso Órfão / Desperdício",
                        recommended_action="Excluir / Decomissionar",
                        priority="Quick Win (Baixo Esforço)",
                        monthly_savings_usd=waste_monthly,
                        annual_savings_usd=waste_annual,
                        rationale=cand.confidence_rationale,
                        playbook_command=cmd,
                    )
                )

    # 4. Processamento de Oportunidades FinOps
    if finops_analysis:
        finops_pb_map = {}
        if finops_analysis.playbooks:
            for fpb in finops_analysis.playbooks:
                finops_pb_map[fpb.playbook_id] = fpb

        opps = (
            (finops_analysis.pillar_consumption_opportunities or [])
            + (finops_analysis.pillar_rightsizing_opportunities or [])
            + (finops_analysis.pillar_cost_reduction_opportunities or [])
        )

        for opp in opps:
            rec_action = _determine_finops_recommendation(opp)
            prio = _determine_priority(opp.effort_level)

            cmd = ""
            if opp.playbook_id and opp.playbook_id in finops_pb_map:
                cmd = finops_pb_map[opp.playbook_id].aws_cli_command or ""

            if opp.resource_identifiers:
                unique_res_ids = list(dict.fromkeys(opp.resource_identifiers))
                n_res = len(unique_res_ids)
                total_savings = opp.estimated_monthly_savings_usd or 0.0
                each_savings = round(total_savings / n_res, 2) if n_res > 0 else 0.0
                each_annual = round(each_savings * 12.0, 2)

                for res_id in unique_res_ids:
                    rec = inv_by_id.get(res_id)
                    if rec:
                        res_name = rec.resource_name
                        service = rec.service
                        region = rec.region
                        inferred_app = rec.inferred_app
                    else:
                        res_name = "-"
                        service = "-"
                        region = "-"
                        inferred_app = "Não Identificado"

                    item_cmd = cmd
                    if res_id and not res_id.startswith("Regiões:"):
                        item_cmd = (
                            item_cmd.replace("<instance-id>", res_id)
                            .replace("<resource-id>", res_id)
                        )
                    if region and region != "-":
                        item_cmd = item_cmd.replace("<region>", region)

                    raw_items.append(
                        FinOpsActionItem(
                            resource_id=res_id,
                            resource_name=res_name,
                            service=service,
                            region=region,
                            inferred_app=inferred_app,
                            category="Oportunidade FinOps",
                            recommended_action=rec_action,
                            priority=prio,
                            monthly_savings_usd=each_savings,
                            annual_savings_usd=each_annual,
                            rationale=opp.description or opp.title,
                            playbook_command=item_cmd,
                        )
                    )
            elif (opp.estimated_monthly_savings_usd or 0.0) > 0:
                monthly = round(opp.estimated_monthly_savings_usd or 0.0, 2)
                annual = round(monthly * 12.0, 2)
                raw_items.append(
                    FinOpsActionItem(
                        resource_id=opp.title,
                        resource_name="-",
                        service="-",
                        region="-",
                        inferred_app="Não Identificado",
                        category="Oportunidade FinOps",
                        recommended_action=rec_action,
                        priority=prio,
                        monthly_savings_usd=monthly,
                        annual_savings_usd=annual,
                        rationale=opp.description or opp.title,
                        playbook_command=cmd,
                    )
                )

    # 5. Deduplicação (recurso + ação recomendada) mantendo a maior economia
    deduped: Dict[tuple, FinOpsActionItem] = {}
    for item in raw_items:
        key = ((item.resource_id or "").strip().lower(), (item.recommended_action or "").strip().lower())
        if key in deduped:
            if item.monthly_savings_usd > deduped[key].monthly_savings_usd:
                deduped[key] = item
        else:
            deduped[key] = item

    plan = list(deduped.values())

    # 6. Ordenação: ROI Decrescente (monthly_savings_usd decrescente) com Quick Wins prioritários no desempate
    def _sort_key(item: FinOpsActionItem):
        prio_score = 2 if "Quick Win" in item.priority else (1 if "Médio" in item.priority else 0)
        return (item.monthly_savings_usd, prio_score)

    plan.sort(key=_sort_key, reverse=True)
    return plan
