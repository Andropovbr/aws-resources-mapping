# src/exporters/consolidated_excel.py
"""Exportador da planilha de controle consolidado por recurso (.xlsx) com dropdowns de validação."""

from pathlib import Path
from typing import Dict, Iterable, List, Sequence
import openpyxl
from openpyxl.styles import Alignment, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from src.consolidated_models import (
    DECISION_OPTIONS,
    PRIORITY_ORDER,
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
    USAGE_STATUS_ORDER,
    VALIDATION_OPTIONS,
    ConsolidatedReportResult,
)
from src.exporters.excel import (
    BORDER_THIN,
    HEADER_FILL,
    HEADER_FONT,
    KPI_CARD_FILL,
    KPI_SUB_FONT,
    KPI_TITLE_FONT,
    KPI_VALUE_FONT,
    TITLE_FONT,
    ZEBRA_FILL,
    _autofit_columns,
)

EDITABLE_HEADER_FILL = PatternFill(start_color="1E6B52", end_color="1E6B52", fill_type="solid")

PRIORITY_FILLS: Dict[str, PatternFill] = {
    PRIORITY_P1: PatternFill(start_color="FADBD8", end_color="FADBD8", fill_type="solid"),
    PRIORITY_P2: PatternFill(start_color="FDEBD0", end_color="FDEBD0", fill_type="solid"),
    PRIORITY_P3: PatternFill(start_color="FCF3CF", end_color="FCF3CF", fill_type="solid"),
    PRIORITY_P4: PatternFill(start_color="D5F5E3", end_color="D5F5E3", fill_type="solid"),
}

RISK_FILLS: Dict[str, PatternFill] = {
    RISK_CRITICAL: PatternFill(start_color="FADBD8", end_color="FADBD8", fill_type="solid"),
    RISK_HIGH: PatternFill(start_color="FDEBD0", end_color="FDEBD0", fill_type="solid"),
    RISK_MEDIUM: PatternFill(start_color="FCF3CF", end_color="FCF3CF", fill_type="solid"),
    RISK_LOW: PatternFill(start_color="D5F5E3", end_color="D5F5E3", fill_type="solid"),
}

USAGE_FILLS: Dict[str, PatternFill] = {
    USAGE_REMOVE_CONFIRMED: PatternFill(start_color="FADBD8", end_color="FADBD8", fill_type="solid"),
    USAGE_REMOVE_CANDIDATE: PatternFill(start_color="FDEBD0", end_color="FDEBD0", fill_type="solid"),
    USAGE_ACTIVE_ACTION: PatternFill(start_color="FCF3CF", end_color="FCF3CF", fill_type="solid"),
    USAGE_ACTIVE_HEALTHY: PatternFill(start_color="D5F5E3", end_color="D5F5E3", fill_type="solid"),
}


def _apply_header_row(ws, headers: Sequence[str], editable_cols: Iterable[int] = ()) -> None:
    """Adiciona e estiliza a linha de cabeçalho de uma aba tabular."""
    editable_set = set(editable_cols)
    ws.append(list(headers))
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = EDITABLE_HEADER_FILL if col_idx in editable_set else HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _render_kpi_card(ws, col_idx: int, title: str, value: object, subtitle: str, num_format: str = "") -> None:
    """Renderiza um cartão KPI nas linhas 3 a 5 da coluna especificada."""
    for r in (3, 4, 5):
        cell = ws.cell(row=r, column=col_idx)
        cell.fill = KPI_CARD_FILL
        cell.border = BORDER_THIN
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.cell(row=3, column=col_idx, value=title).font = KPI_TITLE_FONT
    val_cell = ws.cell(row=4, column=col_idx, value=value)
    val_cell.font = KPI_VALUE_FONT
    if num_format:
        val_cell.number_format = num_format
    ws.cell(row=5, column=col_idx, value=subtitle).font = KPI_SUB_FONT


def _populate_dashboard_sheet(ws, result: ConsolidatedReportResult) -> None:
    """Popula a aba Dashboard Executivo com KPIs e fórmulas dinâmicas."""
    ws["A1"] = f"Controle Consolidado de Discovery & Governança — {result.display_title}"
    ws["A1"].font = TITLE_FONT
    pla_txt = "PLA Incluído" if result.pla_included else "PLA Não Informado"
    ws["A2"] = (
        f"Gerado em: {result.generated_at or '-'} | {pla_txt} | "
        f"Total Canônico: {result.total_canonical_resources} | Governança Baseline: {result.governance_resources_count}"
    )
    ws["A2"].font = KPI_SUB_FONT

    n_ctrl = len(result.control_resources)
    last_row = n_ctrl + 1
    rem_total = (
        result.usage_breakdown.get(USAGE_REMOVE_CONFIRMED, 0)
        + result.usage_breakdown.get(USAGE_REMOVE_CANDIDATE, 0)
    )

    _render_kpi_card(ws, 1, "Recursos Gerenciáveis", n_ctrl, "Aba Controle de Recursos")
    _render_kpi_card(ws, 2, "Candidatos / Órfãos", rem_total, "Elegíveis à remoção")
    _render_kpi_card(
        ws, 3, "Economia Est. (USD/mês)", result.total_monthly_savings_usd,
        f"US$ {result.total_annual_savings_usd:,.2f}/ano", "$#,##0.00"
    )
    _render_kpi_card(ws, 4, "Prioridade P1 (Imediata)", result.priority_breakdown.get(PRIORITY_P1, 0), "Ação urgente")

    pct_formula = (
        f'=COUNTIF(\'Controle de Recursos\'!S2:S{last_row},"Sim")/MAX(1,COUNTA(\'Controle de Recursos\'!A2:A{last_row}))'
        if n_ctrl > 0
        else 0
    )
    _render_kpi_card(ws, 5, "% Validado com Equipes", pct_formula, "Atualiza via combobox Sim/Não", "0.0%")

    # Tabela 1: Progresso dinâmico da validação
    ws.cell(row=7, column=1, value="Progresso da Validação (Fórmulas Dinâmicas)").font = HEADER_FONT
    ws.cell(row=7, column=2, value="Qtd. Recursos").font = HEADER_FONT
    for col in (1, 2):
        ws.cell(row=7, column=col).fill = HEADER_FILL

    row_idx = 8
    val_items: List[tuple] = [
        ("Validado = Sim", f'=COUNTIF(\'Controle de Recursos\'!S2:S{last_row},"Sim")' if n_ctrl > 0 else 0),
        ("Validado = Não", f'=COUNTIF(\'Controle de Recursos\'!S2:S{last_row},"Não")' if n_ctrl > 0 else 0),
    ]
    for opt in DECISION_OPTIONS:
        val_items.append(
            (f"Decisão: {opt}", f'=COUNTIF(\'Controle de Recursos\'!T2:T{last_row},"{opt}")' if n_ctrl > 0 else 0)
        )
    for label, formula in val_items:
        c1 = ws.cell(row=row_idx, column=1, value=label)
        c2 = ws.cell(row=row_idx, column=2, value=formula)
        c1.border = BORDER_THIN
        c2.border = BORDER_THIN
        row_idx += 1

    # Tabela 2: Status de Uso
    row_idx += 1
    ws.cell(row=row_idx, column=1, value="Classificação de Uso vs. Remoção").font = HEADER_FONT
    ws.cell(row=row_idx, column=2, value="Quantidade").font = HEADER_FONT
    for col in (1, 2):
        ws.cell(row=row_idx, column=col).fill = HEADER_FILL
    row_idx += 1
    for st in USAGE_STATUS_ORDER:
        c1 = ws.cell(row=row_idx, column=1, value=st)
        c2 = ws.cell(row=row_idx, column=2, value=result.usage_breakdown.get(st, 0))
        if st in USAGE_FILLS:
            c1.fill = USAGE_FILLS[st]
        c1.border = BORDER_THIN
        c2.border = BORDER_THIN
        row_idx += 1

    # Tabela 3: Prioridade
    row_idx += 1
    ws.cell(row=row_idx, column=1, value="Distribuição por Prioridade").font = HEADER_FONT
    ws.cell(row=row_idx, column=2, value="Quantidade").font = HEADER_FONT
    for col in (1, 2):
        ws.cell(row=row_idx, column=col).fill = HEADER_FILL
    row_idx += 1
    for prio in PRIORITY_ORDER:
        c1 = ws.cell(row=row_idx, column=1, value=prio)
        c2 = ws.cell(row=row_idx, column=2, value=result.priority_breakdown.get(prio, 0))
        c1.fill = PRIORITY_FILLS.get(prio, PatternFill(fill_type=None))
        c1.border = BORDER_THIN
        c2.border = BORDER_THIN
        row_idx += 1

    # Tabela 4: Resumo por Aplicação / Squad
    if result.app_summaries:
        row_idx += 1
        app_headers = ["Aplicação", "Squad", "Total", "Em Uso", "Candidatos Remoção", "Risco Máx.", "Economia (USD/mês)"]
        for c_idx, h in enumerate(app_headers, start=1):
            cell = ws.cell(row=row_idx, column=c_idx, value=h)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
        row_idx += 1
        for app in result.app_summaries:
            vals = [
                app["app_name"],
                app["squad"],
                app["total_count"],
                app["in_use_count"],
                app["remove_candidate_count"],
                app["max_risk"],
                app["monthly_savings_usd"],
            ]
            for c_idx, val in enumerate(vals, start=1):
                c = ws.cell(row=row_idx, column=c_idx, value=val)
                c.border = BORDER_THIN
                if c_idx == 7:
                    c.number_format = "$#,##0.00"
            row_idx += 1

    ws.views.sheetView[0].showGridLines = True
    _autofit_columns(ws)
    for col_idx in range(1, 6):
        col_letter = openpyxl.utils.get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = max(
            ws.column_dimensions[col_letter].width or 20, 26
        )


def _populate_control_sheet(ws, result: ConsolidatedReportResult) -> None:
    """Popula a aba Controle de Recursos com 24 colunas e dropdowns de validação."""
    headers = [
        "ID / Recurso",                 # A
        "Nome do Recurso",              # B
        "Serviço AWS",                  # C
        "Tipo",                         # D
        "Região",                       # E
        "Aplicação",                    # F
        "Squad",                        # G
        "Owner",                        # H
        "Criticidade App",              # I
        "Status de Uso",                # J
        "Prioridade",                   # K
        "Risco",                        # L
        "Impacto",                      # M
        "Ação Recomendada",             # N
        "Economia Mensal Est. (USD)",   # O
        "Status EOL / Tecnologia",      # P
        "Vuln. PLA (Qtd / Máx. Sev.)",  # Q
        "Evidências Consolidadas",      # R
        "Validado com a Equipe?",       # S (dropdown Sim/Não)
        "Decisão Final",                # T (dropdown Pendente/Manter/Remover/Otimizar)
        "Responsável Validação",        # U
        "Data Validação",               # V
        "Observações da Equipe",        # W
        "ARN",                          # X
    ]
    _apply_header_row(ws, headers, editable_cols=range(19, 24))

    for row_idx, rec in enumerate(result.control_resources, start=2):
        eol_txt = "-" if not rec.eol_status or rec.eol_status == "-" else f"{rec.eol_status} ({rec.detected_technologies or '-'})"
        pla_txt = f"{rec.vuln_count} ({rec.vuln_max_severity or '-'})" if rec.vuln_count > 0 else "-"
        ws.append([
            rec.resource_id,
            rec.resource_name,
            rec.service,
            rec.resource_type,
            rec.region,
            rec.inferred_app,
            rec.squad,
            rec.owner,
            rec.app_criticality,
            rec.usage_status,
            rec.priority,
            rec.risk_level,
            rec.impact_level,
            rec.recommended_action,
            rec.monthly_savings_usd,
            eol_txt,
            pla_txt,
            rec.evidence_summary,
            rec.default_validated,
            rec.default_decision,
            "",
            "",
            "",
            rec.arn,
        ])
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=row_idx, column=col_idx)
            c.border = BORDER_THIN
            if row_idx % 2 == 1 and col_idx not in (10, 11, 12):
                c.fill = ZEBRA_FILL
        ws.cell(row=row_idx, column=15).number_format = "$#,##0.00"
        if rec.usage_status in USAGE_FILLS:
            ws.cell(row=row_idx, column=10).fill = USAGE_FILLS[rec.usage_status]
        if rec.priority in PRIORITY_FILLS:
            ws.cell(row=row_idx, column=11).fill = PRIORITY_FILLS[rec.priority]
        if rec.risk_level in RISK_FILLS:
            ws.cell(row=row_idx, column=12).fill = RISK_FILLS[rec.risk_level]

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:X{max(len(result.control_resources) + 1, 1)}"

    # OpenPyXL falha ou gera XML inválido com ranges invertidos (ex.: S2:S1) quando não há linhas.
    if result.control_resources:
        last_row = len(result.control_resources) + 1
        dv_val = DataValidation(
            type="list",
            formula1=f'"{",".join(VALIDATION_OPTIONS)}"',
            allow_blank=False,
        )
        dv_val.promptTitle = "Validação com Equipe"
        dv_val.prompt = "Selecione Sim após validar com a squad responsável."
        ws.add_data_validation(dv_val)
        dv_val.add(f"S2:S{last_row}")

        dv_dec = DataValidation(
            type="list",
            formula1=f'"{",".join(DECISION_OPTIONS)}"',
            allow_blank=False,
        )
        dv_dec.promptTitle = "Decisão Final"
        dv_dec.prompt = "Defina o destino do recurso após validação."
        ws.add_data_validation(dv_dec)
        dv_dec.add(f"T2:T{last_row}")

    _autofit_columns(ws)


def _populate_recommendations_sheet(ws, result: ConsolidatedReportResult) -> None:
    """Popula a aba Recomendações Priorizadas."""
    headers = [
        "ID", "Prioridade", "Tema", "Iniciativa", "Risco", "Impacto",
        "Recursos Afetados", "Economia Mensal (USD)", "Economia Anual (USD)",
        "Apps / Squads", "Ação Recomendada", "Referência", "Amostra de Recursos",
    ]
    _apply_header_row(ws, headers)

    for row_idx, rec in enumerate(result.recommendations, start=2):
        ws.append([
            rec.rec_id,
            rec.priority,
            rec.theme,
            rec.title,
            rec.risk_level,
            rec.impact_level,
            rec.affected_count,
            rec.estimated_monthly_savings_usd,
            rec.estimated_annual_savings_usd,
            ", ".join(rec.apps_and_squads),
            rec.recommended_action,
            rec.reference_report,
            ", ".join(rec.sample_resources),
        ])
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=row_idx, column=col_idx)
            c.border = BORDER_THIN
            if row_idx % 2 == 1 and col_idx not in (2, 5):
                c.fill = ZEBRA_FILL
        ws.cell(row=row_idx, column=8).number_format = "$#,##0.00"
        ws.cell(row=row_idx, column=9).number_format = "$#,##0.00"
        if rec.priority in PRIORITY_FILLS:
            ws.cell(row=row_idx, column=2).fill = PRIORITY_FILLS[rec.priority]
        if rec.risk_level in RISK_FILLS:
            ws.cell(row=row_idx, column=5).fill = RISK_FILLS[rec.risk_level]

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:M{max(len(result.recommendations) + 1, 1)}"
    _autofit_columns(ws)


def _populate_governance_sheet(ws, result: ConsolidatedReportResult) -> None:
    """Popula a aba Governança Corporativa com recursos segregados de baseline."""
    headers = ["ID / Recurso", "Nome", "Serviço AWS", "Tipo", "Região", "Status de Uso", "Ação", "ARN"]
    _apply_header_row(ws, headers)

    for row_idx, rec in enumerate(result.governance_resources, start=2):
        ws.append([
            rec.resource_id,
            rec.resource_name,
            rec.service,
            rec.resource_type,
            rec.region,
            rec.usage_status,
            rec.recommended_action,
            rec.arn,
        ])
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=row_idx, column=col_idx)
            c.border = BORDER_THIN
            if row_idx % 2 == 1:
                c.fill = ZEBRA_FILL

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:H{max(len(result.governance_resources) + 1, 1)}"
    _autofit_columns(ws)


def generate_consolidated_workbook(result: ConsolidatedReportResult, output_path: str) -> None:
    """Gera a pasta de trabalho Excel consolidada de controle por recurso."""
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()

    ws_dash = wb.active
    ws_dash.title = "Dashboard Executivo"
    _populate_dashboard_sheet(ws_dash, result)

    ws_ctrl = wb.create_sheet(title="Controle de Recursos")
    _populate_control_sheet(ws_ctrl, result)

    ws_recs = wb.create_sheet(title="Recomendações Priorizadas")
    _populate_recommendations_sheet(ws_recs, result)

    ws_gov = wb.create_sheet(title="Governança Corporativa")
    _populate_governance_sheet(ws_gov, result)

    wb.save(output_path)
