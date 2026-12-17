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


import re

_PLACEHOLDER_RE = re.compile(r"<[a-z0-9-]+>")

# Cabeçalhos de bloco usados nos playbooks multi-serviço ("# Para MemoryDB:", "# Para Snapshots RDS:" ...)
_BLOCK_SERVICE_TOKENS = {
    "ec2": ("ec2", "ebs"),
    "rds": ("rds",),
    "memorydb": ("memorydb",),
    "elasticache": ("elasticache",),
}

ORPHAN_CANDIDATE_ACTION = "Validar Ociosidade / Remover se não utilizado"


def _resource_key(arn: Optional[str], identifier: Optional[str], region: Optional[str]) -> str:
    """Chave única de recurso: ARN quando existir; senão identificador + região."""
    arn = (arn or "").strip()
    if arn and arn != "-":
        return arn.lower()
    return f"{(identifier or '').strip().lower()}|{(region or '').strip().lower()}"


def _placeholders_for(resource_type: str, identifier: str, arn: str) -> Dict[str, str]:
    """Mapeia os placeholders de playbook válidos para o tipo do recurso."""
    rtype = (resource_type or "").lower()
    kind = rtype.split(":", 1)[-1]
    values: Dict[str, str] = {}
    if not identifier:
        return values
    if "volume" in kind:
        values["<vol-id>"] = identifier
        values["<volume-id>"] = identifier
    elif "snapshot" in kind:
        values["<snapshot-id>"] = identifier
    elif "elastic-ip" in kind or kind == "eip":
        values["<alloc-id>"] = identifier
    elif "network-interface" in kind or kind == "eni":
        values["<eni-id>"] = identifier
    elif "security-group" in kind:
        values["<sg-id>"] = identifier
    elif "loadbalancer" in kind:
        if arn:
            values["<alb-arn>"] = arn
    elif "targetgroup" in kind:
        if arn:
            values["<tg-arn>"] = arn
    elif rtype == "memorydb:user":
        values["<user-name>"] = identifier
    elif rtype == "memorydb:acl":
        values["<acl-name>"] = identifier
    elif rtype == "elasticache:user":
        values["<user-id>"] = identifier
    elif rtype.startswith("acm:"):
        if arn:
            values["<cert-arn>"] = arn
    elif "log-group" in kind:
        values["<log-group-name>"] = identifier
    return values


def _filter_service_blocks(cmd: str, service: str) -> str:
    """Em playbooks com blocos '# Para <Serviço>:', mantém apenas o bloco do serviço do recurso."""
    blocks = [b for b in cmd.split("\n\n") if b.strip()]
    if len(blocks) < 2 or not all(b.lstrip().startswith("# Para") for b in blocks):
        return cmd
    tokens = _BLOCK_SERVICE_TOKENS.get((service or "").lower())
    if not tokens:
        return cmd
    kept = [b for b in blocks if any(t in b.splitlines()[0].lower() for t in tokens)]
    return "\n\n".join(kept) if kept else cmd


def _render_command(cmd: str, service: str, region: str, values: Dict[str, str]) -> str:
    """Substitui placeholders e descarta comandos que ainda dependam de valores desconhecidos.

    Retorna string vazia se nenhum comando executável restar (o chamador usa então outro playbook).
    """
    if not cmd:
        return ""
    cmd = _filter_service_blocks(cmd, service)
    for ph, val in values.items():
        cmd = cmd.replace(ph, val)
    if region and region != "-":
        cmd = cmd.replace("<region>", region)

    kept_lines: List[str] = []
    for line in cmd.split("\n"):
        if line.lstrip().startswith("#") or not line.strip():
            kept_lines.append(line)
            continue
        parts = [p for p in line.split(" && ") if not _PLACEHOLDER_RE.search(p)]
        if parts:
            kept_lines.append(" && ".join(parts))
    if not any(l.strip() and not l.lstrip().startswith("#") for l in kept_lines):
        return ""
    # Remove comentários que ficaram sem comando logo abaixo
    result: List[str] = []
    for idx, line in enumerate(kept_lines):
        if line.lstrip().startswith("#"):
            nxt = next((l for l in kept_lines[idx + 1:] if l.strip()), "")
            if not nxt or nxt.lstrip().startswith("#"):
                continue
        result.append(line)
    return "\n".join(result).strip()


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

    # 1. Indexação do inventário: por ARN (inequívoco) e por identificador apenas quando único
    inv_by_arn: Dict[str, ResourceRecord] = {}
    inv_by_id_all: Dict[str, List[ResourceRecord]] = {}
    if inventory and inventory.all_resources:
        for res in inventory.all_resources:
            if res.arn:
                inv_by_arn[res.arn] = res
            if res.identifier:
                inv_by_id_all.setdefault(res.identifier, []).append(res)

    def _lookup(arn: Optional[str], identifier: Optional[str], region: Optional[str] = None) -> Optional[ResourceRecord]:
        if arn and arn in inv_by_arn:
            return inv_by_arn[arn]
        matches = inv_by_id_all.get(identifier or "", [])
        if region and region != "-":
            regional = [m for m in matches if m.region == region]
            if len(regional) == 1:
                return regional[0]
        return matches[0] if len(matches) == 1 else None

    # 2. Mapeamento de Playbooks de Órfãos
    orphan_pb_map = {}
    if orphan_analysis and orphan_analysis.playbooks:
        for pb in orphan_analysis.playbooks:
            orphan_pb_map[pb.playbook_id] = pb

    # 3. Processamento de Recursos Órfãos
    if orphan_analysis and orphan_analysis.categories_breakdown:
        for category, candidates in orphan_analysis.categories_breakdown.items():
            for cand in candidates:
                rec = _lookup(getattr(cand, "resource_arn", ""), cand.resource_identifier, cand.region)
                cand_arn = getattr(cand, "resource_arn", "") or (rec.arn if rec else "")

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

                # Candidatos (não confirmados) recebem o comando de INSPEÇÃO e ação de validação;
                # o comando destrutivo só é sugerido para órfãos confirmados.
                is_candidate = "CANDIDATO" in (cand.status or "").upper()
                inspection_cmd = ""
                cleanup_cmd = ""
                pb = orphan_pb_map.get(cand.playbook_id)
                if pb:
                    inspection_cmd = pb.inspection_cli_command or ""
                    cleanup_cmd = pb.safe_cleanup_cli_command or ""
                elif cand.playbook_id in PLAYBOOK_DEFINITIONS:
                    pb_def = PLAYBOOK_DEFINITIONS[cand.playbook_id]
                    inspection_cmd = pb_def.get("inspection_cli_command") or ""
                    cleanup_cmd = pb_def.get("safe_cleanup_cli_command") or ""

                values = _placeholders_for(cand.resource_type, cand.resource_identifier, cand_arn)
                # Candidato nunca recebe comando destrutivo, nem como fallback
                ordered = [inspection_cmd] if is_candidate else [cleanup_cmd, inspection_cmd]
                cmd = ""
                for template in ordered:
                    cmd = _render_command(template, service, region, values)
                    if cmd:
                        break
                if not cmd:
                    cmd = next((t for t in ordered if t), "")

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
                        recommended_action=ORPHAN_CANDIDATE_ACTION if is_candidate else "Excluir / Decomissionar",
                        priority="Médio" if is_candidate else "Quick Win (Baixo Esforço)",
                        monthly_savings_usd=waste_monthly,
                        annual_savings_usd=waste_annual,
                        rationale=cand.confidence_rationale,
                        playbook_command=cmd,
                        resource_arn=cand_arn,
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

                arn_by_id: Dict[str, str] = {}
                for idx, rid in enumerate(opp.resource_identifiers):
                    if idx < len(opp.resource_arns or []) and opp.resource_arns[idx]:
                        arn_by_id.setdefault(rid, opp.resource_arns[idx])

                for res_id in unique_res_ids:
                    rec = _lookup(arn_by_id.get(res_id), res_id)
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
                            resource_arn=(rec.arn if rec else arn_by_id.get(res_id, "")),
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

    # 5. Deduplicação (recurso + ação recomendada) mantendo a maior economia.
    #    O recurso é identificado por ARN (ou identificador + região), nunca só pelo nome.
    deduped: Dict[tuple, FinOpsActionItem] = {}
    for item in raw_items:
        key = (
            _resource_key(item.resource_arn, item.resource_id, item.region),
            (item.recommended_action or "").strip().lower(),
        )
        if key in deduped:
            if item.monthly_savings_usd > deduped[key].monthly_savings_usd:
                deduped[key] = item
        else:
            deduped[key] = item

    plan = list(deduped.values())

    # 5b. Um mesmo recurso pode ter várias ações (ex.: ALB órfão + consolidação de ALBs).
    #     A economia é contabilizada uma única vez: fica na ação de maior valor e as demais zeram.
    by_resource: Dict[str, List[FinOpsActionItem]] = {}
    for item in plan:
        by_resource.setdefault(_resource_key(item.resource_arn, item.resource_id, item.region), []).append(item)
    for items in by_resource.values():
        if len(items) < 2:
            continue
        items.sort(key=lambda i: i.monthly_savings_usd, reverse=True)
        winner = items[0]
        for other in items[1:]:
            if other.monthly_savings_usd > 0:
                other.monthly_savings_usd = 0.0
                other.annual_savings_usd = 0.0
                other.rationale = (
                    f"{other.rationale} (Economia já contabilizada na ação '{winner.recommended_action}'.)"
                )

    # 6. Ordenação: ROI Decrescente (monthly_savings_usd decrescente) com Quick Wins prioritários no desempate
    def _sort_key(item: FinOpsActionItem):
        prio_score = 2 if "Quick Win" in item.priority else (1 if "Médio" in item.priority else 0)
        return (item.monthly_savings_usd, prio_score)

    plan.sort(key=_sort_key, reverse=True)
    return plan
