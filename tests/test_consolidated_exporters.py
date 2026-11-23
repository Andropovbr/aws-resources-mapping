# tests/test_consolidated_exporters.py
from pathlib import Path

from src.consolidated_analyzer import build_consolidated_report
from src.exporters.consolidated_report import export_consolidated_report_markdown
from tests.test_consolidated_analyzer import _make_base_inputs


def test_export_consolidated_report_markdown_with_and_without_pla(tmp_path: Path):
    report_data, topo, finops, orphan, action_plan, mod, vuln = _make_base_inputs()
    res_pla = build_consolidated_report(
        report_data, topo, finops, orphan, action_plan, mod, vuln_report=vuln
    )
    out_pla = tmp_path / "relatorio_consolidado_dev.md"
    export_consolidated_report_markdown(res_pla, str(out_pla))
    text = out_pla.read_text(encoding="utf-8")

    assert "Relatório Executivo Consolidado de Discovery" in text
    assert "Scorecard Executivo Consolidado" in text
    assert "Separação: O Que Está em Uso vs. O Que Pode Ser Removido" in text
    assert "Recomendações Consolidadas por Prioridade, Risco e Impacto" in text
    assert "Guia de Governança e Referências aos Relatórios Especialistas" in text
    assert "i-orphan-vuln" in text
    assert "canais-db" in text
    assert "REC-001" in text
    assert "PLA incluída" in text
    assert "AWSControlTowerRole" not in text.split("### 3.2")[1].split("### 3.3")[0]

    res_no_pla = build_consolidated_report(
        report_data, topo, finops, orphan, action_plan, mod, vuln_report=None
    )
    out_no_pla = tmp_path / "relatorio_consolidado_no_pla.md"
    export_consolidated_report_markdown(res_no_pla, str(out_no_pla))
    text_no_pla = out_no_pla.read_text(encoding="utf-8")
    assert "PLA não informado nesta execução" in text_no_pla
    assert "None" not in text_no_pla


def test_export_consolidated_report_markdown_empty_and_escaping(tmp_path: Path):
    from src.consolidated_models import (
        ConsolidatedRecommendation,
        ConsolidatedReportResult,
        ConsolidatedResourceRecord,
        PRIORITY_P1,
        RISK_HIGH,
        USAGE_REMOVE_CONFIRMED,
    )

    empty_res = ConsolidatedReportResult(
        account_id="999999999999",
        account_name=None,
        account_display=None,
        generated_at="2026-11-23 12:00:00",
        pla_included=False,
        total_canonical_resources=0,
        governance_resources_count=0,
        actionable_control_count=0,
    )
    out_empty = tmp_path / "empty.md"
    export_consolidated_report_markdown(empty_res, str(out_empty))
    empty_text = out_empty.read_text(encoding="utf-8")
    assert "Conta 999999999999" in empty_text
    assert "Nenhum recurso gerenciável identificado." in empty_text
    assert "Nenhum recurso candidato a remoção identificado nesta execução." in empty_text
    assert "Nenhum recurso de governança corporativa segregado." in empty_text
    assert "Nenhuma recomendação acionável pendente." in empty_text
    assert "None" not in empty_text

    escaped_res = ConsolidatedReportResult(
        account_id="123456789012",
        account_name="sandbox",
        account_display=None,
        generated_at="2026-11-23 12:00:00",
        pla_included=True,
        total_canonical_resources=1,
        governance_resources_count=0,
        actionable_control_count=1,
        control_resources=[
            ConsolidatedResourceRecord(
                resource_id="res|1",
                resource_name="res|1",
                arn="arn:aws:ec2:us-east-1:123456789012:instance/res|1",
                service="ec2",
                resource_type="ec2:instance",
                region="us-east-1",
                macro_domain="Aplicação",
                inferred_app="App | A",
                squad="Squad\n1",
                owner="Owner",
                app_criticality="Média",
                architecture_layer="Compute",
                usage_status=USAGE_REMOVE_CONFIRMED,
                priority=PRIORITY_P1,
                risk_level=RISK_HIGH,
                impact_level="Alto",
                recommended_action="Desativar\ninstância | antiga",
                evidence_summary="Sem uso",
                playbook_ref="-",
                monthly_savings_usd=10.0,
            )
        ],
        recommendations=[
            ConsolidatedRecommendation(
                rec_id="REC-001",
                title="Remover | Órfãos",
                theme="Órfãos",
                priority=PRIORITY_P1,
                risk_level=RISK_HIGH,
                impact_level="Alto",
                affected_count=1,
                estimated_monthly_savings_usd=10.0,
                estimated_annual_savings_usd=120.0,
                apps_and_squads=["App1", "App2", "App3", "App4"],
                recommended_action="Remover recurso",
                rationale="Sem vínculo",
                reference_report="relatorio_orfaos.md",
                sample_resources=["res|1"],
            )
        ],
    )
    out_escaped = tmp_path / "escaped.md"
    export_consolidated_report_markdown(escaped_res, str(out_escaped))
    escaped_text = out_escaped.read_text(encoding="utf-8")
    assert "res\\|1" in escaped_text
    assert "App \\| A" in escaped_text
    assert "Desativar instância \\| antiga" in escaped_text
    assert "App1, App2, App3 (+1)" in escaped_text
    assert "None" not in escaped_text


def test_generate_consolidated_workbook_sheets_formulas_and_dropdowns(tmp_path: Path):
    import openpyxl
    from src.exporters.consolidated_excel import EDITABLE_HEADER_FILL, generate_consolidated_workbook
    from src.exporters.excel import HEADER_FILL

    report_data, topo, finops, orphan, action_plan, mod, vuln = _make_base_inputs()
    res = build_consolidated_report(
        report_data, topo, finops, orphan, action_plan, mod, vuln_report=vuln
    )
    xlsx_path = tmp_path / "controle_recursos_dev.xlsx"
    generate_consolidated_workbook(res, str(xlsx_path))

    wb = openpyxl.load_workbook(xlsx_path)
    assert wb.sheetnames == [
        "Dashboard Executivo",
        "Controle de Recursos",
        "Recomendações Priorizadas",
        "Governança Corporativa",
    ]

    ws_dash = wb["Dashboard Executivo"]
    assert "COUNTIF('Controle de Recursos'!S2:S5" in str(ws_dash["E4"].value)
    assert ws_dash["A1"].value.startswith("Controle Consolidado de Discovery")

    ws_ctrl = wb["Controle de Recursos"]
    headers = [ws_ctrl.cell(row=1, column=c).value for c in range(1, 25)]
    assert headers[0] == "ID / Recurso"
    assert headers[18] == "Validado com a Equipe?"   # Column S (19)
    assert headers[19] == "Decisão Final"            # Column T (20)
    assert headers[23] == "ARN"                      # Column X (24)
    assert ws_ctrl.cell(row=2, column=19).value == "Não"
    assert ws_ctrl.cell(row=2, column=20).value == "Pendente"
    assert ws_ctrl.cell(row=1, column=19).fill.start_color.rgb == EDITABLE_HEADER_FILL.start_color.rgb
    assert ws_ctrl.cell(row=1, column=23).fill.start_color.rgb == EDITABLE_HEADER_FILL.start_color.rgb
    assert ws_ctrl.cell(row=1, column=24).fill.start_color.rgb == HEADER_FILL.start_color.rgb
    assert ws_ctrl.freeze_panes == "A2"

    dvs = list(ws_ctrl.data_validations.dataValidation)
    formulas = {dv.formula1 for dv in dvs}
    assert '"Sim,Não"' in formulas
    assert '"Pendente,Manter,Remover / Desativar,Otimizar / Modernizar"' in formulas

    ws_gov = wb["Governança Corporativa"]
    assert ws_gov.cell(row=2, column=1).value == "AWSControlTowerRole"


def test_generate_consolidated_workbook_empty_control_resources(tmp_path: Path):
    import openpyxl
    from src.consolidated_models import ConsolidatedReportResult
    from src.exporters.consolidated_excel import generate_consolidated_workbook

    empty_res = ConsolidatedReportResult(
        account_id="123456789012",
        account_name="empty-acct",
        account_display="Conta empty-acct (123456789012)",
        generated_at="2026-11-23 16:00",
        pla_included=False,
        total_canonical_resources=0,
        governance_resources_count=0,
        actionable_control_count=0,
    )
    xlsx_path = tmp_path / "controle_empty.xlsx"
    generate_consolidated_workbook(empty_res, str(xlsx_path))

    wb = openpyxl.load_workbook(xlsx_path)
    ws_ctrl = wb["Controle de Recursos"]
    assert len(list(ws_ctrl.data_validations.dataValidation)) == 0
    ws_dash = wb["Dashboard Executivo"]
    assert ws_dash["E4"].value == 0


def test_generate_consolidated_workbook_without_pla(tmp_path: Path):
    import openpyxl
    from src.exporters.consolidated_excel import generate_consolidated_workbook

    report_data, topo, finops, orphan, action_plan, mod, _ = _make_base_inputs()
    res_no_pla = build_consolidated_report(
        report_data, topo, finops, orphan, action_plan, mod, vuln_report=None
    )
    xlsx_path = tmp_path / "controle_no_pla.xlsx"
    generate_consolidated_workbook(res_no_pla, str(xlsx_path))

    wb = openpyxl.load_workbook(xlsx_path)
    ws_dash = wb["Dashboard Executivo"]
    assert "PLA Não Informado" in str(ws_dash["A2"].value)
    for sheetname in wb.sheetnames:
        ws = wb[sheetname]
        for row in ws.iter_rows(values_only=True):
            for val in row:
                if val is not None:
                    assert "None" not in str(val)

