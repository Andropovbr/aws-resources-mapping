from datetime import datetime
from pathlib import Path
from typing import Dict, List
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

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
from src.modernization_models import (
    STATUS_EOL,
    STATUS_EOL_SOON,
    STATUS_INVESTIGATE,
    STATUS_UP_TO_DATE,
    STATUS_UPGRADE_RECOMMENDED,
    ModernizationAnalysisResult,
)

STATUS_FILLS: Dict[str, PatternFill] = {
    STATUS_EOL: PatternFill(start_color="FADBD8", end_color="FADBD8", fill_type="solid"),
    STATUS_EOL_SOON: PatternFill(start_color="FDEBD0", end_color="FDEBD0", fill_type="solid"),
    STATUS_UPGRADE_RECOMMENDED: PatternFill(start_color="FCF3CF", end_color="FCF3CF", fill_type="solid"),
    STATUS_UP_TO_DATE: PatternFill(start_color="D5F5E3", end_color="D5F5E3", fill_type="solid"),
    STATUS_INVESTIGATE: PatternFill(start_color="D6EAF8", end_color="D6EAF8", fill_type="solid"),
}


def _render_kpi_card(ws, col_idx: int, title: str, value: object, subtitle: str) -> None:
    for r in (3, 4, 5):
        cell = ws.cell(row=r, column=col_idx)
        cell.fill = KPI_CARD_FILL
        cell.border = BORDER_THIN
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.cell(row=3, column=col_idx, value=title).font = KPI_TITLE_FONT
    ws.cell(row=4, column=col_idx, value=value).font = KPI_VALUE_FONT
    ws.cell(row=5, column=col_idx, value=subtitle).font = KPI_SUB_FONT


def _append_styled_header(ws, headers: List[str]) -> None:
    ws.append(headers)
    for col in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT


def _populate_summary_sheet(ws, analysis: ModernizationAnalysisResult) -> None:
    meta = analysis.catalog_metadata
    ws["A1"] = f"Modernização Tecnológica & EOL — {analysis.display_title}"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = f"Gerado em: {datetime.now().strftime('%Y-%m-%d %H:%M')} | Modo EOL: {meta.source_mode} | Ref: {analysis.reference_date}"
    ws["A2"].font = KPI_SUB_FONT

    _render_kpi_card(ws, 1, "Componentes Avaliados", len(analysis.findings), f"Snapshots: {len(analysis.snapshots_detected)}")
    _render_kpi_card(ws, 2, "EOL / Sem Suporte", analysis.status_counts.get(STATUS_EOL, 0), "Ação imediata")
    _render_kpi_card(ws, 3, "EOL Próximo", analysis.status_counts.get(STATUS_EOL_SOON, 0), "Janela <= 180d")
    _render_kpi_card(ws, 4, "Investigação Manual", analysis.status_counts.get(STATUS_INVESTIGATE, 0), "Sem versão inferida")
    _render_kpi_card(ws, 5, "Órfãos Sobrepostos", analysis.orphan_overlap_count, "Descomissionar antes")

    ws.cell(row=7, column=1, value="Status EOL").font = HEADER_FONT
    ws.cell(row=7, column=2, value="Quantidade").font = HEADER_FONT
    for col in (1, 2):
        ws.cell(row=7, column=col).fill = HEADER_FILL

    row_idx = 8
    for st in (STATUS_EOL, STATUS_EOL_SOON, STATUS_UPGRADE_RECOMMENDED, STATUS_UP_TO_DATE, STATUS_INVESTIGATE):
        c1 = ws.cell(row=row_idx, column=1, value=st)
        c1.fill = STATUS_FILLS.get(st, PatternFill(fill_type=None))
        c1.border = BORDER_THIN
        c2 = ws.cell(row=row_idx, column=2, value=analysis.status_counts.get(st, 0))
        c2.border = BORDER_THIN
        row_idx += 1

    if meta.warnings:
        row_idx += 1
        ws.cell(row=row_idx, column=1, value="Warnings de Coleta Online / Fallback").font = HEADER_FONT
        ws.cell(row=row_idx, column=1).fill = HEADER_FILL
        row_idx += 1
        for w in meta.warnings:
            ws.cell(row=row_idx, column=1, value=w).border = BORDER_THIN
            row_idx += 1

    if meta.discrepancies:
        row_idx += 1
        for col, h in enumerate(["Produto", "Ciclo", "endoflife.date", "AWS Docs", "Resolução"], start=1):
            c = ws.cell(row=row_idx, column=col, value=h)
            c.font = HEADER_FONT
            c.fill = HEADER_FILL
        row_idx += 1
        for d in meta.discrepancies:
            for col, val in enumerate([d.product, d.cycle, d.endoflife_value, d.aws_docs_value, d.resolution], start=1):
                ws.cell(row=row_idx, column=col, value=val).border = BORDER_THIN
            row_idx += 1

    _autofit_columns(ws)


def _populate_components_sheet(ws, analysis: ModernizationAnalysisResult) -> None:
    headers = [
        "Recurso / Ativo",
        "Aplicação",
        "Camada",
        "Fonte da Versão",
        "Tecnologia",
        "Versão Atual",
        "Status EOL",
        "Data EOL",
        "Versão Recomendada (Alvo)",
        "Versão Estável Posterior",
        "Caminho de Modernização",
        "Candidato a Órfão?",
        "Divergência de Fonte",
    ]
    _append_styled_header(ws, headers)

    for r_idx, f in enumerate(analysis.findings, start=2):
        row_vals = [
            f.resource_identifier,
            f.inferred_app,
            f.layer,
            f.version_source,
            f.product_display,
            f.current_version,
            f.eol_status,
            f.eol_date,
            f.recommended_version,
            f.latest_stable_version,
            f.upgrade_path,
            f.orphan_status if f.is_orphan_candidate else "Não",
            f.discrepancy_note if f.discrepancy_detected else "-",
        ]
        ws.append(row_vals)
        for col in range(1, len(headers) + 1):
            cell = ws.cell(row=r_idx, column=col)
            cell.border = BORDER_THIN
            if col == 7:
                cell.fill = STATUS_FILLS.get(f.eol_status, PatternFill(fill_type=None))
                cell.font = Font(name="Calibri", size=10, bold=True)
            elif r_idx % 2 == 0:
                cell.fill = ZEBRA_FILL

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:M{max(len(analysis.findings) + 1, 1)}"
    _autofit_columns(ws)


def _populate_manual_sheet(ws, analysis: ModernizationAnalysisResult) -> None:
    pb_map = {pb.playbook_id: pb for pb in analysis.playbooks}
    headers = [
        "Recurso",
        "Tipo",
        "Aplicação",
        "Região",
        "Motivo",
        "Playbook ID",
        "Caminho Console AWS",
        "Comando AWS CLI / Inspeção SO",
        "Snapshot Esperado",
    ]
    _append_styled_header(ws, headers)

    for r_idx, item in enumerate(analysis.manual_items, start=2):
        pb = pb_map.get(item.playbook_id)
        cmd = pb.aws_cli_command if pb else "-"
        if pb and pb.os_inspection_commands and pb.os_inspection_commands != "N/A (serviço gerenciado AWS)":
            cmd = f"{cmd} | SO: {pb.os_inspection_commands}"
        row_vals = [
            item.resource_identifier,
            item.resource_type,
            item.inferred_app,
            item.region,
            item.reason,
            item.playbook_id,
            pb.console_path if pb else "-",
            cmd,
            pb.snapshot_filename_hint if pb else "-",
        ]
        ws.append(row_vals)
        for col in range(1, len(headers) + 1):
            cell = ws.cell(row=r_idx, column=col)
            cell.border = BORDER_THIN
            if r_idx % 2 == 0:
                cell.fill = ZEBRA_FILL

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:I{max(len(analysis.manual_items) + 1, 1)}"
    _autofit_columns(ws)


def _populate_os_packages_sheet(ws, analysis: ModernizationAnalysisResult) -> None:
    headers = [
        "Ativo",
        "Nome Exibição",
        "Sistema Operacional",
        "Pacote",
        "Versão Detectada",
        "Qtd CVEs",
        "Severidade Máxima",
        "CVEs",
        "Solução Recomendada (PLA)",
    ]
    _append_styled_header(ws, headers)

    for r_idx, pkg in enumerate(analysis.os_package_findings, start=2):
        ws.append([
            pkg.asset_key,
            pkg.asset_display_name,
            pkg.operating_system,
            pkg.package_name,
            pkg.detected_version,
            pkg.cve_count,
            pkg.max_severity,
            ", ".join(pkg.cves[:10]) if pkg.cves else "-",
            pkg.pla_solution,
        ])
        for col in range(1, len(headers) + 1):
            ws.cell(row=r_idx, column=col).border = BORDER_THIN

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:I{max(len(analysis.os_package_findings) + 1, 1)}"
    _autofit_columns(ws)


def generate_modernization_workbook(analysis: ModernizationAnalysisResult, output_path: str) -> None:
    """Export modernization and EOL analysis results to a multi-sheet Excel workbook."""
    out_file = Path(output_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    ws_summary = wb.active
    ws_summary.title = "Resumo Executivo"
    _populate_summary_sheet(ws_summary, analysis)

    ws_comp = wb.create_sheet("Componentes e Versões")
    _populate_components_sheet(ws_comp, analysis)

    ws_manual = wb.create_sheet("Investigação Manual")
    _populate_manual_sheet(ws_manual, analysis)

    if analysis.os_package_findings:
        ws_pkg = wb.create_sheet("Pacotes SO (PLA)")
        _populate_os_packages_sheet(ws_pkg, analysis)

    wb.save(out_file)
