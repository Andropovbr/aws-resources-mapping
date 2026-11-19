from pathlib import Path
import openpyxl
from src.exporters.docx_report import convert_markdown_to_docx
from src.exporters.modernization_excel import generate_modernization_workbook
from src.exporters.modernization_report import export_modernization_report_markdown
from src.modernization_models import (
    STATUS_EOL,
    CatalogDiscrepancy,
    CatalogLoadMetadata,
    ManualInvestigationItem,
    ModernizationAnalysisResult,
    ModernizationFinding,
    ModernizationPlaybookGuide,
    OsPackageFinding,
)


def _sample_analysis() -> ModernizationAnalysisResult:
    return ModernizationAnalysisResult(
        account_id="807445251352",
        account_name="multicanais-dev",
        account_display="Conta multicanais-dev (807445251352)",
        reference_date="2026-11-19",
        catalog_metadata=CatalogLoadMetadata(
            source_mode="online+partial",
            warnings=["Falha na coleta AWS Docs (aws-lambda): timeout"],
            discrepancies=[
                CatalogDiscrepancy(
                    product="amazon-rds-postgresql",
                    cycle="13",
                    endoflife_value="2026-03-31",
                    aws_docs_value="2026-02-28",
                    resolution="Adotada referência oficial AWS Docs",
                )
            ],
        ),
        findings=[
            ModernizationFinding(
                resource_identifier="canaisdb-02",
                resource_arn="arn:aws:rds:ca-central-1:807445251352:db:canaisdb-02",
                resource_name="canaisdb-02",
                aws_service="rds",
                resource_type="rds:db",
                region="ca-central-1",
                inferred_app="Canais Digitais",
                layer="Serviço Gerenciado AWS",
                product_id="amazon-rds-postgresql",
                product_display="Amazon RDS PostgreSQL",
                current_version="13.14",
                version_source="Snapshot AWS",
                eol_status=STATUS_EOL,
                eol_date="2026-02-28",
                days_to_eol=-264,
                recommended_version="16",
                recommendation_basis="LTS / Standard Support",
                latest_stable_version="17 (estável mais recente disponível)",
                upgrade_path="Upgrade em etapas ou Blue/Green para PostgreSQL 16",
                modernization_notes="Em Extended Support pago",
                discrepancy_detected=True,
                discrepancy_note="endoflife.date: 2026-03-31 vs AWS Docs: 2026-02-28",
            )
        ],
        manual_items=[
            ManualInvestigationItem(
                resource_identifier="i-0123",
                resource_arn="arn:aws:ec2:ca-central-1:807445251352:instance/i-0123",
                resource_name="web-01",
                aws_service="ec2",
                resource_type="ec2:instance",
                region="ca-central-1",
                inferred_app="Canais Digitais",
                reason="Instância EC2 sem SO/AMI identificado via SSM ou PLA",
                playbook_id="PLAY-MOD-EC2-SSM",
            )
        ],
        playbooks=[
            ModernizationPlaybookGuide(
                playbook_id="PLAY-MOD-EC2-SSM",
                title="Playbook EC2 / SSM",
                target_scope="Instâncias EC2 sem SO",
                console_path="AWS Systems Manager > Fleet Manager",
                aws_cli_command="aws ssm describe-instance-information",
                os_inspection_commands="cat /etc/os-release",
                snapshot_filename_hint="snapshots/ssm_instances.json",
                decision_criteria="Comparar versão do SO com ciclo LTS",
            )
        ],
        status_counts={STATUS_EOL: 1},
    )


def test_export_modernization_markdown_and_docx(tmp_path: Path):
    md_path = tmp_path / "relatorio_modernizacao_multicanais-dev.md"
    docx_path = tmp_path / "relatorio_modernizacao_multicanais-dev.docx"
    analysis = _sample_analysis()

    export_modernization_report_markdown(analysis, str(md_path))
    assert md_path.is_file()
    content = md_path.read_text(encoding="utf-8")
    assert "Relatório de Defasagem Tecnológica (EOL) e Modernização" in content
    assert "canaisdb-02" in content
    assert "17 (estável mais recente disponível)" in content
    assert "Falha na coleta AWS Docs" in content
    assert "PLAY-MOD-EC2-SSM" in content
    assert "cat /etc/os-release" in content

    convert_markdown_to_docx(str(md_path), str(docx_path), allow_web_diagrams=False)
    assert docx_path.is_file()
    assert docx_path.stat().st_size > 0


def test_export_modernization_markdown_empty_sections_and_orphan_tags(tmp_path: Path):
    md_path = tmp_path / "relatorio_vazio.md"
    analysis = ModernizationAnalysisResult(
        account_id="123456789012",
        reference_date="2026-11-19",
        catalog_metadata=CatalogLoadMetadata(source_mode="baseline"),
        snapshots_detected=["rds_instances.json"],
        orphan_overlap_count=1,
        playbooks=[
            ModernizationPlaybookGuide(
                playbook_id="PLAY-MOD-RDS",
                title="Playbook RDS",
                target_scope="Instâncias RDS",
                console_path="AWS RDS > Databases",
                aws_cli_command="aws rds describe-db-instances",
                os_inspection_commands="N/A (serviço gerenciado AWS)",
                snapshot_filename_hint="snapshots/rds_instances.json",
                decision_criteria="Validar versão do engine",
            )
        ],
    )

    export_modernization_report_markdown(analysis, str(md_path))
    content = md_path.read_text(encoding="utf-8")
    assert "Conta 123456789012" in content
    assert "rds_instances.json" in content
    assert "Avisos de Coleta" not in content
    assert "Divergências Detectadas" not in content
    assert "Nenhum componente com versão identificada automaticamente" in content
    assert "Todos os serviços sensíveis a versão possuíam metadados" in content
    assert "# Inspeção dentro do SO" not in content


def test_generate_modernization_workbook_sheets_and_content(tmp_path: Path):
    xlsx_path = tmp_path / "relatorio_modernizacao_multicanais-dev.xlsx"
    analysis = _sample_analysis()
    analysis.os_package_findings = [
        OsPackageFinding(
            asset_key="i-0123",
            asset_display_name="web-01",
            operating_system="Ubuntu 20.04.6 LTS",
            package_name="libcurl4",
            detected_version="7.68.0",
            cve_count=2,
            cves=["CVE-2024-0001", "CVE-2024-0002"],
            max_severity="Alta",
            pla_solution="apt-get upgrade libcurl4",
        )
    ]

    generate_modernization_workbook(analysis, str(xlsx_path))
    assert xlsx_path.is_file()

    wb = openpyxl.load_workbook(xlsx_path)
    assert wb.sheetnames == [
        "Resumo Executivo",
        "Componentes e Versões",
        "Investigação Manual",
        "Pacotes SO (PLA)",
    ]

    comp_ws = wb["Componentes e Versões"]
    headers = [comp_ws.cell(row=1, column=c).value for c in range(1, 14)]
    assert "Versão Recomendada (Alvo)" in headers
    assert "Versão Estável Posterior" in headers
    assert comp_ws.cell(row=2, column=1).value == "canaisdb-02"

    man_ws = wb["Investigação Manual"]
    assert man_ws.cell(row=2, column=1).value == "i-0123"
    assert man_ws.cell(row=2, column=6).value == "PLAY-MOD-EC2-SSM"

    pkg_ws = wb["Pacotes SO (PLA)"]
    assert pkg_ws.cell(row=2, column=4).value == "libcurl4"


def test_export_modernization_markdown_escapes_pipes_and_newlines_in_tables(tmp_path: Path):
    md_path = tmp_path / "relatorio_escapado.md"
    analysis = _sample_analysis()
    analysis.findings[0].inferred_app = "Canais | Core\nSquad A"
    analysis.findings[0].upgrade_path = "Passo 1 | Backup\nPasso 2 | Blue/Green"
    analysis.manual_items[0].inferred_app = "App | Legado\r\nTime B"
    analysis.manual_items[0].reason = "Sem SSM | Sem PLA\nValidar manualmente"
    analysis.catalog_metadata.warnings = ["Aviso | Linha 1\nLinha 2"]
    analysis.catalog_metadata.discrepancies[0].resolution = "AWS Docs | Manual\nValidado"

    export_modernization_report_markdown(analysis, str(md_path))
    content = md_path.read_text(encoding="utf-8")

    # Verify pipe characters and newlines inside table rows do not break Markdown table structure
    assert "Canais \\| Core Squad A" in content
    assert "Passo 1 \\| Backup Passo 2 \\| Blue/Green" in content
    assert "App \\| Legado Time B" in content
    assert "Sem SSM \\| Sem PLA Validar manualmente" in content
    assert "AWS Docs \\| Manual Validado" in content
    assert "Aviso \\| Linha 1 Linha 2" in content

    table_lines = [line for line in content.splitlines() if line.startswith("|")]
    # Every table data line (findings, discrepancies, manual_items, summary) must end with '|'
    for line in table_lines:
        assert line.endswith("|")
