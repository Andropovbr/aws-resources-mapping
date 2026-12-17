"""Consolidador multi-fonte de discovery, uso vs. remoção e priorização por risco e impacto."""

from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple

from src.consolidated_models import (
    IMPACT_HIGH,
    IMPACT_LOW,
    IMPACT_MEDIUM,
    IMPACT_RANK,
    PRIORITY_P1,
    PRIORITY_P2,
    PRIORITY_P3,
    PRIORITY_P4,
    PRIORITY_RANK,
    RISK_CRITICAL,
    RISK_HIGH,
    RISK_LOW,
    RISK_MEDIUM,
    RISK_RANK,
    USAGE_ACTIVE_ACTION,
    USAGE_ACTIVE_HEALTHY,
    USAGE_GOVERNANCE,
    USAGE_REMOVE_CANDIDATE,
    USAGE_REMOVE_CONFIRMED,
    ConsolidatedRecommendation,
    ConsolidatedReportResult,
    ConsolidatedResourceRecord,
)
from src.models import (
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
    STATUS_EOL,
    STATUS_EOL_SOON,
    STATUS_INVESTIGATE,
    STATUS_PRIORITY_RANK,
    STATUS_UPGRADE_RECOMMENDED,
    ModernizationAnalysisResult,
    ModernizationFinding,
)
from src.vulnerability_models import (
    AssetCorrelationSummary,
    VulnerabilityAccountReport,
    severity_rank,
)

NETWORK_SURFACE_SERVICES = {"elasticloadbalancing", "elasticache", "memorydb", "iam"}
_CRITICAL_APP_TOKENS = ("alta", "crítica", "critica", "tier 1")


def _is_valid_key(value: Optional[str]) -> bool:
    """Retorna True se a chave de correlação não for vazia nem '-'."""
    return bool(value and value.strip() and value.strip() != "-")


def _is_critical_app(app_criticality: str) -> bool:
    """Identifica se a criticidade da aplicação corresponde a tier crítico/alto."""
    crit_lower = (app_criticality or "").lower()
    return any(tok in crit_lower for tok in _CRITICAL_APP_TOKENS)


def _index_topology(
    topology_analysis: TopologyAnalysisResult,
) -> Dict[str, TopologyComponent]:
    """Indexa componentes de topologia por ARN e ID."""
    index: Dict[str, TopologyComponent] = {}
    all_comps: List[TopologyComponent] = []
    for app in topology_analysis.applications:
        all_comps.extend(app.components)
    all_comps.extend(topology_analysis.shared_infrastructure)
    all_comps.extend(topology_analysis.unassigned_components)

    for comp in all_comps:
        if _is_valid_key(comp.arn):
            index[comp.arn] = comp
        if _is_valid_key(comp.id):
            index.setdefault(comp.id, comp)
    return index


def _resource_keys(arn: Optional[str], identifier: Optional[str], region: Optional[str]) -> List[str]:
    """Chaves de correlação de um recurso: ARN (preferencial) e identificador + região."""
    keys: List[str] = []
    if _is_valid_key(arn):
        keys.append(f"arn:{arn.strip().lower()}")
    if _is_valid_key(identifier):
        keys.append(f"id:{identifier.strip().lower()}|{(region or '').strip().lower()}")
    return keys


def _index_orphans(
    orphan_analysis: OrphanAnalysisResult,
) -> Dict[str, OrphanCandidate]:
    """Indexa candidatos a recursos órfãos por ARN e por identificador + região."""
    index: Dict[str, OrphanCandidate] = {}
    for candidates in orphan_analysis.categories_breakdown.values():
        for cand in candidates:
            for key in _resource_keys(getattr(cand, "resource_arn", ""), cand.resource_identifier, cand.region):
                index[key] = cand
    return index


def _index_action_plan(
    action_plan: List[FinOpsActionItem],
) -> Dict[str, List[FinOpsActionItem]]:
    """Agrupa itens do plano de ação FinOps por ARN e por identificador + região."""
    index: Dict[str, List[FinOpsActionItem]] = defaultdict(list)
    for item in action_plan:
        for key in _resource_keys(getattr(item, "resource_arn", ""), item.resource_id, item.region):
            index[key].append(item)
    return index


def _lookup_first(index: Dict, keys: List[str]):
    for key in keys:
        if key in index:
            return index[key]
    return None


def _index_modernization(
    modernization_analysis: ModernizationAnalysisResult,
) -> Tuple[Dict[str, List[ModernizationFinding]], Set[str]]:
    """Indexa achados de modernização/EOL e itens de investigação manual por ARN e ID."""
    findings_idx: Dict[str, List[ModernizationFinding]] = defaultdict(list)
    for finding in modernization_analysis.findings:
        keys: List[str] = []
        if _is_valid_key(finding.resource_arn):
            keys.append(finding.resource_arn)
        if _is_valid_key(finding.resource_identifier) and finding.resource_identifier not in keys:
            keys.append(finding.resource_identifier)
        for key in keys:
            findings_idx[key].append(finding)

    manual_idx: Set[str] = set()
    for item in modernization_analysis.manual_items:
        if _is_valid_key(item.resource_arn):
            manual_idx.add(item.resource_arn)
        if _is_valid_key(item.resource_identifier):
            manual_idx.add(item.resource_identifier)
    return findings_idx, manual_idx


def _index_vulnerabilities(
    vuln_report: Optional[VulnerabilityAccountReport],
) -> Tuple[Dict[str, List[AssetCorrelationSummary]], int]:
    """Indexa resumos de vulnerabilidades PLA correlacionados e conta ativos não pareados."""
    if vuln_report is None:
        return {}, 0
    matched_idx: Dict[str, List[AssetCorrelationSummary]] = defaultdict(list)
    unmatched_count = 0
    for asset in vuln_report.asset_summaries:
        if (
            asset.match_status in {"Unmatched", "Não Localizado no Inventário"}
            or not _is_valid_key(asset.matched_resource_id)
        ):
            unmatched_count += 1
        else:
            matched_idx[asset.matched_resource_id].append(asset)
    return matched_idx, unmatched_count


def _is_network_surface_resource(rec: ResourceRecord) -> bool:
    """Verifica se o recurso expõe superfície de rede ou identidade."""
    svc = (rec.service or "").lower()
    rtype = (rec.resource_type or "").lower()
    if svc in NETWORK_SURFACE_SERVICES:
        return True
    return rtype in {"ec2:elastic-ip", "ec2:security-group", "ec2:network-interface"}


def _classify_usage_status(
    rec: ResourceRecord,
    orphan_cand: Optional[OrphanCandidate],
    action_items: List[FinOpsActionItem],
    eol_status: str,
    vuln_count: int,
    vuln_max_sev: str,
) -> str:
    """Classifica o status de uso vs. remoção aplicando a hierarquia de precedência."""
    if rec.macro_domain == "Governança":
        return USAGE_GOVERNANCE

    if orphan_cand is not None:
        status_upper = orphan_cand.status.upper()
        if "CONFIRMADO" in status_upper:
            return USAGE_REMOVE_CONFIRMED
        return USAGE_REMOVE_CANDIDATE

    sugg_lower = (rec.finops_suggestion or "").lower()
    if any(tok in sugg_lower for tok in ("órfão", "orfao", "teste", "temporário", "temporario")):
        return USAGE_REMOVE_CANDIDATE

    actionable_eol = eol_status in {
        STATUS_EOL,
        STATUS_EOL_SOON,
        STATUS_UPGRADE_RECOMMENDED,
        STATUS_INVESTIGATE,
    }
    actionable_vuln = vuln_count > 0 and severity_rank(vuln_max_sev) >= severity_rank("Média")
    if action_items or actionable_eol or actionable_vuln:
        return USAGE_ACTIVE_ACTION

    return USAGE_ACTIVE_HEALTHY


def _compute_risk_level(
    rec: ResourceRecord,
    usage_status: str,
    app_criticality: str,
    eol_status: str,
    vuln_critical: int,
    vuln_high: int,
    vuln_max_sev: str,
) -> str:
    """Calcula o nível de risco técnico/segurança do recurso."""
    if usage_status == USAGE_GOVERNANCE:
        return RISK_LOW

    crit_app = _is_critical_app(app_criticality)

    if vuln_critical > 0 or (eol_status == STATUS_EOL and crit_app):
        return RISK_CRITICAL

    is_orphan_group = usage_status in {USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE}
    if (
        vuln_high > 0
        or eol_status == STATUS_EOL
        or (eol_status == STATUS_EOL_SOON and crit_app)
        or (is_orphan_group and _is_network_surface_resource(rec))
    ):
        return RISK_HIGH

    if (
        severity_rank(vuln_max_sev) >= severity_rank("Média")
        or eol_status in {STATUS_EOL_SOON, STATUS_UPGRADE_RECOMMENDED, STATUS_INVESTIGATE}
        or is_orphan_group
    ):
        return RISK_MEDIUM

    return RISK_LOW


def _compute_impact_level(
    usage_status: str,
    monthly_savings_usd: float,
    finops_cost_impact: str,
    app_criticality: str,
) -> str:
    """Calcula o impacto financeiro e operacional de negócio do recurso."""
    if usage_status == USAGE_GOVERNANCE:
        return IMPACT_LOW

    crit_app = _is_critical_app(app_criticality)
    cost_lower = (finops_cost_impact or "").lower()

    if monthly_savings_usd >= 50.0 or cost_lower == "alto" or (crit_app and usage_status != USAGE_ACTIVE_HEALTHY):
        return IMPACT_HIGH
    if (
        monthly_savings_usd >= 10.0
        or cost_lower in {"médio", "medio"}
        or usage_status in {USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE, USAGE_ACTIVE_ACTION}
    ):
        return IMPACT_MEDIUM
    return IMPACT_LOW


def _compute_priority(
    usage_status: str,
    risk_level: str,
    impact_level: str,
    has_orphan_risk_overlap: bool,
) -> str:
    """Define prioridade executiva P1..P4 combinando risco, impacto e sobreposição."""
    if usage_status in {USAGE_GOVERNANCE, USAGE_ACTIVE_HEALTHY}:
        return PRIORITY_P4
    if (
        risk_level == RISK_CRITICAL
        or has_orphan_risk_overlap
        or (usage_status == USAGE_REMOVE_CONFIRMED and impact_level in {IMPACT_HIGH, IMPACT_MEDIUM})
    ):
        return PRIORITY_P1
    if risk_level == RISK_HIGH or impact_level == IMPACT_HIGH:
        return PRIORITY_P2
    if risk_level == RISK_MEDIUM or impact_level == IMPACT_MEDIUM:
        return PRIORITY_P3
    return PRIORITY_P4


def _build_action_and_evidence(
    usage_status: str,
    has_orphan_risk_overlap: bool,
    orphan_cand: Optional[OrphanCandidate],
    action_items: List[FinOpsActionItem],
    eol_status: str,
    recommended_upgrade: str,
    vuln_count: int,
    vuln_max_sev: str,
    finops_rationale: str,
) -> Tuple[str, str, str]:
    """Compõe ação recomendada não-contraditória, resumo de evidências e referência de playbook."""
    evidences: List[str] = []
    playbooks: List[str] = []

    if orphan_cand is not None:
        evidences.append(f"{orphan_cand.status} ({orphan_cand.category})")
        if orphan_cand.playbook_id:
            playbooks.append(orphan_cand.playbook_id)
    if action_items:
        evidences.append("; ".join(dict.fromkeys(i.recommended_action for i in action_items)))
    if eol_status != "-":
        evidences.append(f"EOL: {eol_status}" + (f" -> {recommended_upgrade}" if recommended_upgrade != "-" else ""))
    if vuln_count > 0:
        evidences.append(f"PLA: {vuln_count} vuln(s) (máx: {vuln_max_sev})")

    if not evidences and finops_rationale:
        evidences.append(finops_rationale)

    if usage_status == USAGE_GOVERNANCE:
        return "Manter (Controle Mandatório de Governança)", "; ".join(evidences), "-"

    if usage_status in {USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE}:
        if has_orphan_risk_overlap:
            action = "Validar Descomissionamento Imediato (Elimina Custo + Risco antes de patch/upgrade)"
        elif usage_status == USAGE_REMOVE_CONFIRMED:
            action = action_items[0].recommended_action if action_items else "Excluir / Liberar Recurso Órfão"
        else:
            action = "Validar Ociosidade com Equipe / Remover se não utilizado"
        return action, "; ".join(evidences), ", ".join(playbooks) if playbooks else "-"

    if usage_status == USAGE_ACTIVE_ACTION:
        actions: List[str] = []
        if vuln_count > 0 and severity_rank(vuln_max_sev) >= severity_rank("Média"):
            actions.append(f"Remediar Vuln. PLA ({vuln_max_sev})")
        if eol_status in {STATUS_EOL, STATUS_EOL_SOON, STATUS_UPGRADE_RECOMMENDED}:
            target = f" para {recommended_upgrade}" if recommended_upgrade != "-" else ""
            actions.append(f"Atualizar/Modernizar{target}")
        elif eol_status == STATUS_INVESTIGATE:
            actions.append("Inventariar versão (SO/Runtime)")
        if action_items:
            actions.append(action_items[0].recommended_action)
        return " + ".join(dict.fromkeys(actions)), "; ".join(evidences), ", ".join(playbooks) if playbooks else "-"

    return "Manter em Operação (Monitoramento Contínuo)", "; ".join(evidences) or "Em operação regular", "-"


def _classify_recommendation_theme(rec: ConsolidatedResourceRecord) -> Tuple[str, str, str]:
    """Classifica um recurso acionável em tema, título de iniciativa e relatório de referência."""
    if rec.has_orphan_risk_overlap:
        return (
            "Higienização & Segurança (Sobreposição)",
            "Descomissionar ativos órfãos com exposição de vulnerabilidade/EOL",
            "relatorio_recursos_orfaos + relatorio_vulnerabilidades + relatorio_modernizacao",
        )
    if rec.usage_status == USAGE_REMOVE_CONFIRMED:
        return (
            "Higienização & Descarte",
            f"Remover órfãos confirmados ({rec.orphan_category})",
            "relatorio_recursos_orfaos + plano_acao_finops",
        )
    if rec.usage_status == USAGE_REMOVE_CANDIDATE:
        return (
            "Higienização & Descarte",
            "Validar e descomissionar candidatos a órfão / teste",
            "relatorio_recursos_orfaos + relatorio_oportunidades_finops",
        )
    if rec.vuln_critical_count > 0 or rec.vuln_high_count > 0:
        return (
            "Segurança & Vulnerabilidades",
            "Remediar vulnerabilidades Críticas/Altas (PLA) em ativos em uso",
            "relatorio_vulnerabilidades",
        )
    if rec.vuln_count > 0 and severity_rank(rec.vuln_max_severity) >= severity_rank("Média"):
        return (
            "Segurança & Vulnerabilidades",
            "Remediar vulnerabilidades Médias (PLA) em ativos em uso",
            "relatorio_vulnerabilidades",
        )
    if rec.eol_status in {STATUS_EOL, STATUS_EOL_SOON, STATUS_UPGRADE_RECOMMENDED, STATUS_INVESTIGATE}:
        return (
            "Modernização & EOL",
            f"Tratar defasagem tecnológica ({rec.eol_status})",
            "relatorio_modernizacao",
        )
    return (
        "Otimização FinOps",
        rec.recommended_action,
        "relatorio_oportunidades_finops + plano_acao_finops",
    )


def _build_recommendations(
    control_resources: List[ConsolidatedResourceRecord],
) -> List[ConsolidatedRecommendation]:
    """Agrupa recursos acionáveis em recomendações executivas ranqueadas por prioridade."""
    grouped: Dict[Tuple[str, str], List[ConsolidatedResourceRecord]] = defaultdict(list)
    ref_map: Dict[Tuple[str, str], str] = {}

    for rec in control_resources:
        if rec.usage_status in {USAGE_ACTIVE_HEALTHY, USAGE_GOVERNANCE}:
            continue
        theme, title, ref_report = _classify_recommendation_theme(rec)
        key = (theme, title)
        grouped[key].append(rec)
        ref_map[key] = ref_report

    unsorted: List[ConsolidatedRecommendation] = []
    for (theme, title), items in grouped.items():
        best_priority = max(items, key=lambda r: PRIORITY_RANK[r.priority]).priority
        best_risk = max(items, key=lambda r: RISK_RANK[r.risk_level]).risk_level
        best_impact = max(items, key=lambda r: IMPACT_RANK[r.impact_level]).impact_level
        monthly = round(sum(r.monthly_savings_usd for r in items), 2)
        annual = round(sum(r.annual_savings_usd for r in items), 2)
        apps_squads = sorted({f"{r.inferred_app} ({r.squad})" for r in items})
        samples = [r.resource_id for r in items[:5]]
        actions = list(dict.fromkeys(r.recommended_action for r in items))

        unsorted.append(
            ConsolidatedRecommendation(
                rec_id="REC-TMP",
                title=title,
                theme=theme,
                priority=best_priority,
                risk_level=best_risk,
                impact_level=best_impact,
                affected_count=len(items),
                estimated_monthly_savings_usd=monthly,
                estimated_annual_savings_usd=annual,
                apps_and_squads=apps_squads,
                recommended_action=actions[0] if len(actions) == 1 else " | ".join(actions[:3]),
                rationale=(
                    f"Consolida {len(items)} recurso(s) priorizados pela combinação de "
                    f"risco {best_risk} e impacto {best_impact}."
                ),
                reference_report=ref_map[(theme, title)],
                sample_resources=samples,
            )
        )

    unsorted.sort(
        key=lambda r: (
            -PRIORITY_RANK[r.priority],
            -RISK_RANK[r.risk_level],
            -r.estimated_monthly_savings_usd,
            -r.affected_count,
            r.title,
        )
    )
    for idx, rec in enumerate(unsorted, start=1):
        rec.rec_id = f"REC-{idx:03d}"
    return unsorted


def _build_app_summaries(
    control_resources: List[ConsolidatedResourceRecord],
) -> List[Dict[str, object]]:
    """Resume contagem de uso, risco máximo e economia mensal por aplicação inferida."""
    by_app: Dict[str, List[ConsolidatedResourceRecord]] = defaultdict(list)
    for rec in control_resources:
        by_app[rec.inferred_app or "Não Identificado"].append(rec)

    summaries: List[Dict[str, object]] = []
    for app_name, items in by_app.items():
        in_use_count = sum(1 for r in items if r.usage_status in {USAGE_ACTIVE_HEALTHY, USAGE_ACTIVE_ACTION})
        action_count = sum(1 for r in items if r.usage_status == USAGE_ACTIVE_ACTION)
        remove_count = sum(1 for r in items if r.usage_status in {USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE})
        max_risk = max(items, key=lambda r: RISK_RANK[r.risk_level]).risk_level
        savings = round(sum(r.monthly_savings_usd for r in items), 2)
        squads = sorted({r.squad for r in items if r.squad != "Não Atribuído"})
        owners = sorted({r.owner for r in items if r.owner and r.owner != "-"})
        criticalities = sorted({r.app_criticality for r in items if r.app_criticality != "Padrão"})

        summaries.append(
            {
                "app_name": app_name,
                "squad": ", ".join(squads) if squads else "Não Atribuído",
                "owner": ", ".join(owners) if owners else "-",
                "criticality": criticalities[0] if criticalities else "Padrão",
                "total_count": len(items),
                "in_use_count": in_use_count,
                "action_required_count": action_count,
                "remove_candidate_count": remove_count,
                "max_risk": max_risk,
                "monthly_savings_usd": savings,
            }
        )

    summaries.sort(
        key=lambda s: (
            -RISK_RANK[str(s["max_risk"])],
            -float(s["monthly_savings_usd"]),
            -int(s["total_count"]),
            str(s["app_name"]),
        )
    )
    return summaries


def build_consolidated_report(
    report_data: InventoryReportData,
    topology_analysis: TopologyAnalysisResult,
    finops_analysis: FinOpsAnalysisResult,
    orphan_analysis: OrphanAnalysisResult,
    action_plan: List[FinOpsActionItem],
    modernization_analysis: ModernizationAnalysisResult,
    vuln_report: Optional[VulnerabilityAccountReport] = None,
) -> ConsolidatedReportResult:
    """Consolida todas as frentes de análise em uma visão única por conta AWS."""
    del finops_analysis  # FinOps opportunities are consumed via deduplicated action_plan items
    topo_idx = _index_topology(topology_analysis)
    orphan_idx = _index_orphans(orphan_analysis)
    action_idx = _index_action_plan(action_plan)
    mod_findings_idx, mod_manual_idx = _index_modernization(modernization_analysis)
    vuln_idx, unmatched_pla = _index_vulnerabilities(vuln_report)

    control_resources: List[ConsolidatedResourceRecord] = []
    governance_resources: List[ConsolidatedResourceRecord] = []
    attributed_items: Set[int] = set()

    for rec in report_data.all_resources:
        comp = topo_idx.get(rec.arn) or topo_idx.get(rec.identifier)
        squad = comp.squad if comp and comp.squad else "Não Atribuído"
        owner = comp.owner if comp and comp.owner else "-"
        app_crit = comp.criticality if comp and comp.criticality else "Padrão"
        arch_layer = comp.layer if comp and comp.layer else "-"

        rec_keys = _resource_keys(rec.arn, rec.identifier, rec.region)
        orphan_cand = _lookup_first(orphan_idx, rec_keys)
        act_items = _lookup_first(action_idx, rec_keys) or []
        for item in act_items:
            attributed_items.add(id(item))

        # Deduplicated savings: ActionPlan already incorporates OrphanAnalysis items
        if act_items:
            monthly_sav = round(sum(i.monthly_savings_usd for i in act_items), 2)
            annual_sav = round(sum(i.annual_savings_usd for i in act_items), 2)
        elif orphan_cand is not None:
            monthly_sav = round(float(orphan_cand.estimated_monthly_waste_usd or 0.0), 2)
            annual_sav = round(monthly_sav * 12.0, 2)
        else:
            monthly_sav = 0.0
            annual_sav = 0.0

        mod_findings: List[ModernizationFinding] = []
        seen_finding_ids: Set[int] = set()
        for key in (rec.arn, rec.identifier):
            if not _is_valid_key(key):
                continue
            for finding in mod_findings_idx.get(key, ()):
                fid = id(finding)
                if fid not in seen_finding_ids:
                    seen_finding_ids.add(fid)
                    mod_findings.append(finding)

        if mod_findings:
            worst = max(mod_findings, key=lambda f: STATUS_PRIORITY_RANK.get(f.eol_status, 0))
            eol_status = worst.eol_status
            detected_tech = ", ".join(dict.fromkeys(f"{f.product_display} {f.current_version}".strip() for f in mod_findings))
            rec_upgrade = worst.recommended_version or "-"
        elif (_is_valid_key(rec.arn) and rec.arn in mod_manual_idx) or (
            _is_valid_key(rec.identifier) and rec.identifier in mod_manual_idx
        ):
            eol_status = STATUS_INVESTIGATE
            detected_tech = "Não inferida"
            rec_upgrade = "Inventariar"
        else:
            eol_status = "-"
            detected_tech = "-"
            rec_upgrade = "-"

        vuln_assets = vuln_idx.get(rec.identifier, [])
        if vuln_assets:
            vuln_count = sum(a.total_vulnerabilities for a in vuln_assets)
            vuln_crit = sum(a.critical_count for a in vuln_assets)
            vuln_high = sum(a.high_count for a in vuln_assets)
            vuln_sla = sum(a.sla_breached_count for a in vuln_assets)
            vuln_max = max(vuln_assets, key=lambda a: severity_rank(a.max_severity)).max_severity
        else:
            vuln_count = vuln_crit = vuln_high = vuln_sla = 0
            vuln_max = "-"

        usage_status = _classify_usage_status(
            rec=rec,
            orphan_cand=orphan_cand,
            action_items=act_items,
            eol_status=eol_status,
            vuln_count=vuln_count,
            vuln_max_sev=vuln_max,
        )

        is_orphan_group = usage_status in {USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE}
        has_overlap = is_orphan_group and (
            vuln_crit > 0 or vuln_high > 0 or eol_status in {STATUS_EOL, STATUS_EOL_SOON}
        )

        risk_level = _compute_risk_level(
            rec=rec,
            usage_status=usage_status,
            app_criticality=app_crit,
            eol_status=eol_status,
            vuln_critical=vuln_crit,
            vuln_high=vuln_high,
            vuln_max_sev=vuln_max,
        )
        impact_level = _compute_impact_level(
            usage_status=usage_status,
            monthly_savings_usd=monthly_sav,
            finops_cost_impact=rec.finops_cost_impact,
            app_criticality=app_crit,
        )
        priority = _compute_priority(
            usage_status=usage_status,
            risk_level=risk_level,
            impact_level=impact_level,
            has_orphan_risk_overlap=has_overlap,
        )

        action_txt, evidence_txt, pb_ref = _build_action_and_evidence(
            usage_status=usage_status,
            has_orphan_risk_overlap=has_overlap,
            orphan_cand=orphan_cand,
            action_items=act_items,
            eol_status=eol_status,
            recommended_upgrade=rec_upgrade,
            vuln_count=vuln_count,
            vuln_max_sev=vuln_max,
            finops_rationale=rec.finops_rationale,
        )

        cons_rec = ConsolidatedResourceRecord(
            resource_id=rec.identifier,
            resource_name=rec.resource_name or rec.identifier,
            arn=rec.arn,
            service=rec.service,
            resource_type=rec.resource_type,
            region=rec.region,
            macro_domain=rec.macro_domain,
            inferred_app=rec.inferred_app,
            squad=squad,
            owner=owner,
            app_criticality=app_crit,
            architecture_layer=arch_layer,
            usage_status=usage_status,
            priority=priority,
            risk_level=risk_level,
            impact_level=impact_level,
            recommended_action=action_txt,
            evidence_summary=evidence_txt,
            playbook_ref=pb_ref,
            monthly_savings_usd=monthly_sav,
            annual_savings_usd=annual_sav,
            finops_suggestion=rec.finops_suggestion,
            finops_cost_impact=rec.finops_cost_impact,
            is_orphan_confirmed=(usage_status == USAGE_REMOVE_CONFIRMED),
            is_orphan_candidate=(usage_status == USAGE_REMOVE_CANDIDATE),
            orphan_category=orphan_cand.category if orphan_cand else "-",
            eol_status=eol_status,
            detected_technologies=detected_tech,
            recommended_upgrade=rec_upgrade,
            vuln_count=vuln_count,
            vuln_critical_count=vuln_crit,
            vuln_high_count=vuln_high,
            vuln_max_severity=vuln_max,
            vuln_sla_breached_count=vuln_sla,
            has_orphan_risk_overlap=has_overlap,
        )

        if usage_status == USAGE_GOVERNANCE:
            governance_resources.append(cons_rec)
        else:
            control_resources.append(cons_rec)

    control_resources.sort(
        key=lambda r: (
            -PRIORITY_RANK[r.priority],
            -RISK_RANK[r.risk_level],
            -r.monthly_savings_usd,
            r.inferred_app,
            r.resource_id,
        )
    )
    governance_resources.sort(key=lambda r: (r.service, r.resource_id))

    usage_breakdown: Dict[str, int] = defaultdict(int)
    priority_breakdown: Dict[str, int] = defaultdict(int)
    risk_breakdown: Dict[str, int] = defaultdict(int)
    impact_breakdown: Dict[str, int] = defaultdict(int)

    for r in control_resources + governance_resources:
        usage_breakdown[r.usage_status] += 1
        priority_breakdown[r.priority] += 1
        risk_breakdown[r.risk_level] += 1
        impact_breakdown[r.impact_level] += 1

    recommendations = _build_recommendations(control_resources)
    app_summaries = _build_app_summaries(control_resources)

    # Itens do plano sem recurso individual (ex.: dispersão regional agregada) também compõem o total,
    # para que o consolidado bata com o Plano de Ação FinOps.
    unattributed = [i for i in action_plan if id(i) not in attributed_items]
    total_monthly = round(
        sum(r.monthly_savings_usd for r in control_resources) + sum(i.monthly_savings_usd for i in unattributed), 2
    )
    total_annual = round(
        sum(r.annual_savings_usd for r in control_resources) + sum(i.annual_savings_usd for i in unattributed), 2
    )
    overlap_count = sum(1 for r in control_resources if r.has_orphan_risk_overlap)

    return ConsolidatedReportResult(
        account_id=report_data.account_id,
        account_name=report_data.account_name,
        account_display=report_data.account_display,
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
        pla_included=(vuln_report is not None),
        total_canonical_resources=len(report_data.all_resources),
        governance_resources_count=len(governance_resources),
        actionable_control_count=len(control_resources),
        usage_breakdown=dict(usage_breakdown),
        priority_breakdown=dict(priority_breakdown),
        risk_breakdown=dict(risk_breakdown),
        impact_breakdown=dict(impact_breakdown),
        total_monthly_savings_usd=total_monthly,
        total_annual_savings_usd=total_annual,
        orphan_risk_overlap_count=overlap_count,
        control_resources=control_resources,
        governance_resources=governance_resources,
        recommendations=recommendations,
        app_summaries=app_summaries,
        unmatched_pla_assets_count=unmatched_pla,
    )
