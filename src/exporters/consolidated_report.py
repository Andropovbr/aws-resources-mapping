"""Exportador do Relatório Executivo Consolidado de Discovery em Markdown."""

import os
from collections import Counter
from typing import List

from src.consolidated_models import (
    PRIORITY_P1,
    PRIORITY_P2,
    USAGE_ACTIVE_ACTION,
    USAGE_ACTIVE_HEALTHY,
    USAGE_REMOVE_CANDIDATE,
    USAGE_REMOVE_CONFIRMED,
    ConsolidatedReportResult,
)


def _escape_md_cell(value: object) -> str:
    """Escapa quebras de linha e pipes para uso seguro em células de tabela Markdown."""
    text = str(value if value is not None else "-")
    text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    return text.replace("|", "\\|")


def _safe_text(value: object, default: str = "-") -> str:
    """Converte valores opcionais para texto sem vazar literais 'None'."""
    if value is None:
        return default
    text = str(value).strip()
    return text if text else default


def _build_scope_and_scorecard_lines(result: ConsolidatedReportResult) -> List[str]:
    """Monta as seções 1 (Escopo) e 2 (Scorecard Executivo Consolidado)."""
    pla_label = (
        f"PLA incluída ({result.unmatched_pla_assets_count} ativo(s) PLA sem match no inventário)"
        if result.pla_included
        else "PLA não informado nesta execução"
    )

    lines = [
        f"# Relatório Executivo Consolidado de Discovery & Governança — {_safe_text(result.display_title)}\n",
        (
            "> **Objetivo:** Documentar os achados consolidados do *discovery* AWS, separar recursos **em uso** "
            "daqueles **elegíveis para remoção/desativação**, e priorizar ações por **Prioridade, Risco e Impacto** "
            "com apoio da planilha de controle por recurso.\n"
        ),
        "## 1. Escopo e Fontes Consolidadas\n",
        "| Dimensão | Detalhe |",
        "| :--- | :--- |",
        f"| **Conta Analisada** | `{_escape_md_cell(result.display_title)}` |",
        f"| **Data/Hora de Geração** | `{_escape_md_cell(result.generated_at)}` |",
        f"| **Total de Recursos Canônicos** | `{result.total_canonical_resources}` |",
        f"| **Fila Gerenciável (Controle das Equipes)** | `{result.actionable_control_count}` |",
        f"| **Governança Corporativa (Baseline)** | `{result.governance_resources_count}` |",
        (
            "| **Frentes Consolidadas** | Inventário CSV, Topologia & Ownership, FinOps, Órfãos, Modernização/EOL; "
            f"{_escape_md_cell(pla_label)} |"
        ),
        "\n",
        "## 2. Scorecard Executivo Consolidado\n",
        "| Indicador | Quantidade / Valor | Observações |",
        "| :--- | :--- | :--- |",
        (
            f"| **Em Uso (Saudável)** | `{result.usage_breakdown.get(USAGE_ACTIVE_HEALTHY, 0)}` "
            "| Sem pendências críticas identificadas |"
        ),
        (
            f"| **Em Uso - Requer Ação** | `{result.usage_breakdown.get(USAGE_ACTIVE_ACTION, 0)}` "
            "| Otimização FinOps, EOL ou Vulnerabilidade |"
        ),
        (
            f"| **Candidato a Remoção / Desativação** | `{result.usage_breakdown.get(USAGE_REMOVE_CANDIDATE, 0)}` "
            "| Suspeita de ociosidade ou recurso temporário/teste |"
        ),
        (
            f"| **Pode Ser Removido (Confirmado Órfão)** | `{result.usage_breakdown.get(USAGE_REMOVE_CONFIRMED, 0)}` "
            "| Comprovação direta de ausência de vínculo |"
        ),
        (
            f"| **Sobreposição Órfão + Risco (Quick Win Duplo)** | `{result.orphan_risk_overlap_count}` "
            "| Remoção elimina custo e risco simultaneamente |"
        ),
        (
            f"| **Economia Potencial Estimada** | "
            f"`US$ {result.total_monthly_savings_usd:,.2f}/mês` (`US$ {result.total_annual_savings_usd:,.2f}/ano`) "
            "| Base: Órfãos + Plano de Ação FinOps |"
        ),
        (
            f"| **Prioridade P1 - Imediata** | `{result.priority_breakdown.get(PRIORITY_P1, 0)}` recurso(s) "
            "| Risco Crítico ou remoção imediata de alto/médio impacto |"
        ),
        (
            f"| **Prioridade P2 - Alta** | `{result.priority_breakdown.get(PRIORITY_P2, 0)}` recurso(s) "
            "| Risco Alto ou impacto operacional/financeiro Alto |"
        ),
        "\n",
    ]
    return lines


def _build_usage_separation_lines(result: ConsolidatedReportResult) -> List[str]:
    """Monta a seção 3 (Em Uso por App, Elegíveis a Remoção e Governança Baseline)."""
    lines = [
        "## 3. Separação: O Que Está em Uso vs. O Que Pode Ser Removido\n",
        "### 3.1 Recursos em Uso por Aplicação / Squad\n",
    ]

    if result.app_summaries:
        lines.append(
            "| Aplicação | Squad | Owner | Criticidade | Total | Em Uso | Requer Ação | Candidatos Remoção | Risco Máx. | Economia Est. (USD/mês) |"
        )
        lines.append("| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- | ---: |")
        for app in result.app_summaries:
            savings = float(app.get("monthly_savings_usd") or 0.0)
            lines.append(
                f"| {_escape_md_cell(app.get('app_name'))} | {_escape_md_cell(app.get('squad'))} | "
                f"{_escape_md_cell(app.get('owner'))} | {_escape_md_cell(app.get('criticality'))} | "
                f"{int(app.get('total_count') or 0)} | {int(app.get('in_use_count') or 0)} | "
                f"{int(app.get('action_required_count') or 0)} | "
                f"{int(app.get('remove_candidate_count') or 0)} | {_escape_md_cell(app.get('max_risk'))} | "
                f"{savings:,.2f} |"
            )
        lines.append("\n")
    else:
        lines.append("Nenhum recurso gerenciável identificado.\n\n")

    removal_items = [
        r
        for r in result.control_resources
        if r.usage_status in {USAGE_REMOVE_CONFIRMED, USAGE_REMOVE_CANDIDATE}
        and r.macro_domain != "Governança"
    ]
    lines.append("### 3.2 Recursos Elegíveis a Remoção / Desativação\n")
    if removal_items:
        lines.append(
            "| Recurso | Serviço | Aplicação | Status de Uso | Risco | Prioridade | Economia (USD/mês) | Ação Recomendada |"
        )
        lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | ---: | :--- |")
        for r in removal_items:
            lines.append(
                f"| `{_escape_md_cell(r.resource_id)}` | {_escape_md_cell(r.service)} | "
                f"{_escape_md_cell(r.inferred_app)} | {_escape_md_cell(r.usage_status)} | "
                f"{_escape_md_cell(r.risk_level)} | {_escape_md_cell(r.priority)} | "
                f"{r.monthly_savings_usd:,.2f} | {_escape_md_cell(r.recommended_action)} |"
            )
        lines.append("\n")
    else:
        lines.append("Nenhum recurso candidato a remoção identificado nesta execução.\n\n")

    lines.append("### 3.3 Governança Corporativa (Baseline Mantido)\n")
    if result.governance_resources:
        gov_by_service = Counter(_safe_text(r.service) for r in result.governance_resources)
        lines.append(
            f"Foram segregados **{result.governance_resources_count}** recursos mandatórios de baseline/segurança "
            "(não incluídos na fila de validação das squads, listados na aba `Governança Corporativa` da planilha):\n"
        )
        for svc, qty in gov_by_service.most_common():
            lines.append(f"- `{_escape_md_cell(svc)}`: {qty} recurso(s)")
        lines.append("\n")
    else:
        lines.append("Nenhum recurso de governança corporativa segregado.\n\n")

    return lines


def _build_recommendations_lines(result: ConsolidatedReportResult) -> List[str]:
    """Monta a seção 4 (Recomendações Consolidadas por Prioridade, Risco e Impacto)."""
    lines = ["## 4. Recomendações Consolidadas por Prioridade, Risco e Impacto\n"]

    if not result.recommendations:
        lines.append("Nenhuma recomendação acionável pendente.\n\n")
        return lines

    lines.append(
        "| ID | Prioridade | Tema | Iniciativa | Risco | Impacto | Recursos | Economia (USD/mês) | Squads / Apps | Referência |"
    )
    lines.append("| :--- | :--- | :--- | :--- | :--- | :--- | ---: | ---: | :--- | :--- |")
    for rec in result.recommendations:
        valid_apps = [_safe_text(item) for item in rec.apps_and_squads if item is not None]
        apps_txt = ", ".join(valid_apps[:3]) or "-"
        if len(valid_apps) > 3:
            apps_txt += f" (+{len(valid_apps) - 3})"
        lines.append(
            f"| `{_escape_md_cell(rec.rec_id)}` | {_escape_md_cell(rec.priority)} | {_escape_md_cell(rec.theme)} | "
            f"{_escape_md_cell(rec.title)} | {_escape_md_cell(rec.risk_level)} | {_escape_md_cell(rec.impact_level)} | "
            f"{rec.affected_count} | {rec.estimated_monthly_savings_usd:,.2f} | "
            f"{_escape_md_cell(apps_txt)} | `{_escape_md_cell(rec.reference_report)}` |"
        )
    lines.append("\n")

    top_recs = [r for r in result.recommendations if r.priority in {PRIORITY_P1, PRIORITY_P2}]
    if top_recs:
        lines.append("### Detalhamento Prioritário (P1 e P2)\n")
        for rec in top_recs:
            samples = ", ".join(_safe_text(s) for s in rec.sample_resources if s is not None) or "-"
            lines.append(
                f"- **`{_safe_text(rec.rec_id)}` — {_safe_text(rec.title)}** ({_safe_text(rec.priority)} | "
                f"Risco: {_safe_text(rec.risk_level)} | Impacto: {_safe_text(rec.impact_level)} | "
                f"Economia: US$ {rec.estimated_monthly_savings_usd:,.2f}/mês): "
                f"{_safe_text(rec.recommended_action)}. Amostra: `{samples}`."
            )
        lines.append("\n")

    return lines


def _build_governance_guide_lines() -> List[str]:
    """Monta a seção 5 (Guia de Governança e Referências aos Relatórios Especialistas)."""
    return [
        "## 5. Guia de Governança e Referências aos Relatórios Especialistas\n",
        (
            "1. Utilize a planilha **`controle_recursos_<conta>.xlsx`** (aba `Controle de Recursos`) nas agendas de alinhamento com cada squad.\n"
            "2. Preencha a coluna **`Validado com a Equipe?`** (`Sim`/`Não`) e registre a **`Decisão Final`** (`Manter`, `Remover / Desativar`, `Otimizar / Modernizar`) com responsável e data.\n"
            "3. Acompanhe o percentual de conclusão em tempo real na aba **`Dashboard Executivo`**.\n\n"
        ),
        "| Relatório Especialista | Finalidade de Aprofundamento |",
        "| :--- | :--- |",
        "| `relatorio_arquitetura_aplicacoes_<conta>` | Topologia detalhada, diagramas Mermaid e matriz de ownership |",
        "| `relatorio_recursos_orfaos_<conta>` | Playbooks executáveis de inspeção e descarte seguro |",
        "| `relatorio_oportunidades_finops_<conta>` & `plano_acao_finops_<conta>.xlsx` | Pilares FinOps, rightsizing, scheduling e ROI |",
        "| `relatorio_modernizacao_<conta>` | Versões LTS/homologadas, datas de EOL e caminhos de upgrade |",
        "| `relatorio_vulnerabilidades_<conta>.xlsx` | Detalhamento completo de CVEs, SLA e correlação PLA |",
        "\n",
    ]


def export_consolidated_report_markdown(result: ConsolidatedReportResult, output_path: str) -> None:
    """Exporta o relatório executivo consolidado de discovery, uso vs. remoção e recomendações."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    md: List[str] = []
    md.extend(_build_scope_and_scorecard_lines(result))
    md.extend(_build_usage_separation_lines(result))
    md.extend(_build_recommendations_lines(result))
    md.extend(_build_governance_guide_lines())

    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md))
