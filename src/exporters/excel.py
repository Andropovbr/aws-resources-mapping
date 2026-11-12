from pathlib import Path
from typing import List, Optional
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from src.models import (
    InventoryReportData,
    ResourceRecord,
    TopologyAnalysisResult,
    FinOpsActionItem,
)

HEADER_FILL = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="1F4E79")
TOPOLOGY_HEADER_FILL = PatternFill(start_color="1F497D", end_color="1F497D", fill_type="solid")
TOPOLOGY_HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
ACTION_PLAN_TECH_HEADER_FILL = PatternFill(start_color="1B365D", end_color="1B365D", fill_type="solid")
ACTION_PLAN_GOV_HEADER_FILL = PatternFill(start_color="2C5E8A", end_color="2C5E8A", fill_type="solid")
ACTION_PLAN_HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
KPI_CARD_FILL = PatternFill(start_color="F2F5F9", end_color="F2F5F9", fill_type="solid")
KPI_TITLE_FONT = Font(name="Calibri", size=9, bold=True, color="1B365D")
KPI_VALUE_FONT = Font(name="Calibri", size=16, bold=True, color="1B365D")
KPI_SUB_FONT = Font(name="Calibri", size=8, italic=True, color="555555")
ZEBRA_FILL = PatternFill(start_color="F2F4F7", end_color="F2F4F7", fill_type="solid")
BORDER_THIN = Border(
    left=Side(style="thin", color="D9D9D9"),
    right=Side(style="thin", color="D9D9D9"),
    top=Side(style="thin", color="D9D9D9"),
    bottom=Side(style="thin", color="D9D9D9")
)

def _style_header(ws, row_idx: int, num_cols: int):
    for col in range(1, num_cols + 1):
        cell = ws.cell(row=row_idx, column=col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

def _autofit_columns(ws):
    for col in ws.columns:
        if not col:
            continue
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            val_str = str(cell.value or "")
            if len(val_str) > max_len:
                max_len = len(val_str)
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 60)

def _populate_topology_sheet(ws, topology_analysis: TopologyAnalysisResult):
    headers = [
        "Aplicação", "Squad Responsável", "Tech Lead / Owner", "Criticidade",
        "ID do Componente", "Nome Amigável", "Serviço AWS", "Camada Funcional",
        "Região", "Origem (Upstream)", "Destino (Downstream)", "ARN"
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = TOPOLOGY_HEADER_FONT
        cell.fill = TOPOLOGY_HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER_THIN

    for app in topology_analysis.applications:
        for c in app.components:
            up_str = ", ".join(c.upstream_ids) if c.upstream_ids else "-"
            down_str = ", ".join(c.downstream_ids) if c.downstream_ids else "-"
            ws.append([
                app.app_name,
                c.squad,
                c.owner or "-",
                c.criticality,
                c.id,
                c.name,
                c.service,
                c.layer,
                c.region,
                up_str,
                down_str,
                c.arn
            ])

    for c in topology_analysis.shared_infrastructure:
        ws.append([
            "Infraestrutura Compartilhada",
            c.squad,
            c.owner or "-",
            c.criticality,
            c.id,
            c.name,
            c.service,
            c.layer,
            c.region,
            "-",
            "-",
            c.arn
        ])

    for c in topology_analysis.unassigned_components:
        ws.append([
            "A Classificar",
            c.squad,
            "-",
            c.criticality,
            c.id,
            c.name,
            c.service,
            c.layer,
            c.region,
            "-",
            "-",
            c.arn
        ])

    # Zebra rows and thin borders
    for row_idx in range(2, ws.max_row + 1):
        is_even = (row_idx % 2 == 0)
        row_fill = ZEBRA_FILL if is_even else None
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.border = BORDER_THIN
            if row_fill:
                cell.fill = row_fill

    ws.auto_filter.ref = ws.dimensions

    # Auto ajuste de largura de colunas
    for col in ws.columns:
        if not col:
            continue
        max_len = max((len(str(cell.value or "")) for cell in col), default=0)
        col_letter = col[0].column_letter
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 50)


def _populate_action_plan_sheet(
    ws,
    action_plan: List[FinOpsActionItem],
    account_display: str = ""
) -> None:
    # 1. Title at Row 1
    title = f"Plano de Ação FinOps — {account_display}" if account_display else "Plano de Ação FinOps"
    ws.cell(row=1, column=1, value=title).font = TITLE_FONT

    # 2. KPI cards at Rows 2-5: Total Recursos, Economia Mensal, Economia Anual, Quick Wins, Itens Exclusão
    total_resources = len(action_plan)
    total_monthly = round(sum(item.monthly_savings_usd for item in action_plan), 2)
    total_annual = round(sum(item.annual_savings_usd for item in action_plan), 2)
    quick_wins = sum(1 for item in action_plan if "quick win" in (item.priority or "").lower())
    delete_items = sum(
        1 for item in action_plan
        if "excluir" in (item.recommended_action or "").lower()
        or "decomissionar" in (item.recommended_action or "").lower()
    )

    cards = [
        {
            "title": "Total Recursos Elegíveis",
            "value": total_resources,
            "sub": "Oportunidades e órfãos mapeados",
            "start_col": 1,
            "end_col": 3,
            "is_currency": False,
        },
        {
            "title": "Economia Mensal Estimada",
            "value": total_monthly,
            "sub": "Potencial de redução mensal",
            "start_col": 4,
            "end_col": 6,
            "is_currency": True,
        },
        {
            "title": "Economia Anual Estimada",
            "value": total_annual,
            "sub": "Projeção de redução em 12 meses",
            "start_col": 7,
            "end_col": 9,
            "is_currency": True,
        },
        {
            "title": "Total Quick Wins",
            "value": quick_wins,
            "sub": "Retorno imediato / Baixo esforço",
            "start_col": 10,
            "end_col": 12,
            "is_currency": False,
        },
        {
            "title": "Itens para Exclusão",
            "value": delete_items,
            "sub": "Recursos órfãos / Descarte",
            "start_col": 13,
            "end_col": 16,
            "is_currency": False,
        },
    ]

    for card in cards:
        sc = card["start_col"]
        ec = card["end_col"]

        for r in range(2, 6):
            for c in range(sc, ec + 1):
                cell = ws.cell(row=r, column=c)
                cell.fill = KPI_CARD_FILL
                cell.border = BORDER_THIN
                cell.alignment = Alignment(horizontal="center", vertical="center")

        if ec > sc:
            ws.merge_cells(start_row=2, start_column=sc, end_row=2, end_column=ec)
            ws.merge_cells(start_row=3, start_column=sc, end_row=3, end_column=ec)
            ws.merge_cells(start_row=4, start_column=sc, end_row=4, end_column=ec)
            ws.merge_cells(start_row=5, start_column=sc, end_row=5, end_column=ec)

        title_cell = ws.cell(row=2, column=sc, value=card["title"])
        title_cell.font = KPI_TITLE_FONT

        val_cell = ws.cell(row=3, column=sc, value=card["value"])
        val_cell.font = KPI_VALUE_FONT
        if card["is_currency"]:
            val_cell.number_format = "$#,##0.00"

        sub_cell = ws.cell(row=4, column=sc, value=card["sub"])
        sub_cell.font = KPI_SUB_FONT

    # 3. Headers at Row 7
    tech_headers = [
        "Identificador do Recurso",
        "Nome do Recurso (Tag Name)",
        "Serviço AWS",
        "Região",
        "Aplicação / Squad",
        "Categoria da Oportunidade",
        "Ação Recomendada",
        "Complexidade / Prioridade",
        "Economia Estimada (USD/mês)",
        "Economia Estimada (USD/ano)",
        "Justificativa / Racional Técnico",
        "Comando CLI / Playbook Sugerido",
    ]

    gov_headers = [
        "Decisão do Time",
        "Responsável Técnico / Squad",
        "Status da Ação",
        "Observações & Justificativas",
    ]

    all_headers = tech_headers + gov_headers

    for col_idx, h_title in enumerate(all_headers, start=1):
        cell = ws.cell(row=7, column=col_idx, value=h_title)
        cell.font = ACTION_PLAN_HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = BORDER_THIN
        if col_idx <= len(tech_headers):
            cell.fill = ACTION_PLAN_TECH_HEADER_FILL
        else:
            cell.fill = ACTION_PLAN_GOV_HEADER_FILL

    # 4. Data rows from Row 8
    for idx, item in enumerate(action_plan):
        row_idx = 8 + idx
        is_even = (row_idx % 2 == 0)
        row_fill = ZEBRA_FILL if is_even else None

        row_data = [
            item.resource_id,
            item.resource_name,
            item.service,
            item.region,
            item.inferred_app,
            item.category,
            item.recommended_action,
            item.priority,
            float(item.monthly_savings_usd or 0.0),
            float(item.annual_savings_usd or 0.0),
            item.rationale,
            item.playbook_command,
            "",
            "",
            "",
            "",
        ]

        for col_idx, val in enumerate(row_data, start=1):
            cell = ws.cell(row=row_idx, column=col_idx, value=val)
            cell.border = BORDER_THIN
            if row_fill:
                cell.fill = row_fill
            if col_idx in (9, 10):
                cell.number_format = "$#,##0.00"

    # 5. Auto-filter (anchored at Row 7 headers so KPI cards in rows 1-5 remain protected)
    ws.auto_filter.ref = f"A7:P{max(7, ws.max_row)}"

    # 6. Freeze panes at Row 8
    ws.freeze_panes = "A8"

    # 7. Column auto-width
    for col in ws.columns:
        if not col:
            continue
        max_len = 0
        for cell in col:
            if cell.row >= 7:
                val_str = str(cell.value or "")
                if len(val_str) > max_len:
                    max_len = len(val_str)
        col_letter = col[0].column_letter
        ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 50)


def generate_excel_workbook(
    data: InventoryReportData,
    output_file: str,
    topology_analysis: Optional[TopologyAnalysisResult] = None,
    action_plan: Optional[List[FinOpsActionItem]] = None,
) -> None:
    wb = openpyxl.Workbook()
    # Remove default sheet
    wb.remove(wb.active)

    # 1. Resumo Executivo
    ws_resumo = wb.create_sheet(title="Resumo Executivo")
    ws_resumo.cell(row=1, column=1, value=f"Inventário AWS & FinOps — {data.display_title}").font = TITLE_FONT
    ws_resumo.cell(row=3, column=1, value="Métrica").font = HEADER_FONT
    ws_resumo.cell(row=3, column=2, value="Valor").font = HEADER_FONT
    ws_resumo.cell(row=3, column=1).fill = HEADER_FILL
    ws_resumo.cell(row=3, column=2).fill = HEADER_FILL
    
    metrics = [
        ("Total de Recursos Canônicos", data.total_resources),
        ("Total de ARNs Únicos", data.unique_arns),
        ("Conta AWS Analisada", data.account_id)
    ]
    for idx, (m, v) in enumerate(metrics, start=4):
        ws_resumo.cell(row=idx, column=1, value=m)
        ws_resumo.cell(row=idx, column=2, value=v)

    # Sugestões FinOps table
    ws_resumo.cell(row=8, column=1, value="Sugestão FinOps").font = HEADER_FONT
    ws_resumo.cell(row=8, column=2, value="Quantidade").font = HEADER_FONT
    ws_resumo.cell(row=8, column=1).fill = HEADER_FILL
    ws_resumo.cell(row=8, column=2).fill = HEADER_FILL
    for idx, (sug, count) in enumerate(data.finops_summary.items(), start=9):
        ws_resumo.cell(row=idx, column=1, value=sug)
        ws_resumo.cell(row=idx, column=2, value=count)
    _autofit_columns(ws_resumo)

    # 2. Plano de Ação FinOps (quando fornecido)
    if action_plan is not None:
        ws_action = wb.create_sheet(title="Plano de Ação FinOps", index=1)
        _populate_action_plan_sheet(ws_action, action_plan, data.display_title)

    # Helper for tabular resource sheets
    def _create_resource_table(sheet_name: str, records: List[ResourceRecord], is_finops_action: bool = False):
        ws = wb.create_sheet(title=sheet_name)
        if is_finops_action:
            headers = [
                "Identificador", "Nome do Recurso", "Serviço", "Região", "Aplicação Inferida",
                "Sugestão FinOps", "Impacto de Custo", "Justificativa da Sugestão",
                "Decisão do Time (Manter/Deletar/Em Análise)", "Responsável", "Observações do Time"
            ]
        else:
            headers = [
                "Identificador", "Nome do Recurso", "ARN", "Tipo de Recurso", "Região", "Serviço",
                "Domínio", "Aplicação Inferida", "Sugestão FinOps", "Impacto", "Arquivos de Origem"
            ]
        
        ws.append(headers)
        _style_header(ws, 1, len(headers))
        
        for r in records:
            if is_finops_action:
                ws.append([
                    r.identifier, r.resource_name, r.service, r.region, r.inferred_app,
                    r.finops_suggestion, r.finops_cost_impact, r.finops_rationale,
                    "", "", ""
                ])
            else:
                ws.append([
                    r.identifier, r.resource_name, r.arn, r.cfn_resource_type or r.resource_type, r.region, r.service,
                    r.macro_domain, r.inferred_app, r.finops_suggestion, r.finops_cost_impact,
                    ", ".join(r.source_files)
                ])
        ws.auto_filter.ref = ws.dimensions
        _autofit_columns(ws)

    # 2. FinOps & Ações do Time
    finops_records = [r for r in data.all_resources if "Investigar" in r.finops_suggestion]
    _create_resource_table("FinOps & Ações do Time", finops_records, is_finops_action=True)

    # 3. Aplicações & Compute
    app_records = [r for r in data.all_resources if r.macro_domain == "Aplicação" or r.service in ("ec2", "elasticloadbalancing")]
    _create_resource_table("Aplicações & Compute", app_records)

    # 4. Bancos & Armazenamento
    storage_records = [r for r in data.all_resources if r.service in ("rds", "s3", "secretsmanager", "elasticache", "memorydb")]
    _create_resource_table("Bancos & Armazenamento", storage_records)

    # 5. Governança & Segurança
    gov_records = [r for r in data.all_resources if r.macro_domain == "Governança"]
    _create_resource_table("Governança & Segurança", gov_records)

    # 6. Inventário Geral
    _create_resource_table("Inventário Geral", data.all_resources)

    # 7. Topologia & Arquitetura (quando fornecido)
    if topology_analysis is not None:
        ws_topo = wb.create_sheet(title="Topologia & Arquitetura")
        _populate_topology_sheet(ws_topo, topology_analysis)

    out_path = Path(output_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        wb.save(output_file)
    except PermissionError:
        raise PermissionError(
            f"Não foi possível salvar '{output_file}' porque a planilha já está aberta no Microsoft Excel ou em outro programa. Feche o arquivo e tente novamente."
        ) from None


def generate_action_plan_workbook(
    action_plan: List[FinOpsActionItem],
    output_file: str,
    account_display: str = ""
) -> str:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Plano de Ação FinOps"
    _populate_action_plan_sheet(ws, action_plan, account_display)

    out_path = Path(output_file)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        wb.save(output_file)
    except PermissionError:
        raise PermissionError(
            f"Não foi possível salvar '{output_file}' porque a planilha já está aberta no Microsoft Excel ou em outro programa. Feche o arquivo e tente novamente."
        ) from None

    return str(output_file)

