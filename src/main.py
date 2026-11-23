import argparse
import sys
from pathlib import Path
from collections import Counter
from typing import List, Optional, Tuple

from src.ingestion import load_and_deduplicate_csvs
from src.correlator import correlate_and_classify_resources
from src.finops import evaluate_finops_rules
from src.finops_analyzer import analyze_finops_opportunities
from src.orphan_analyzer import analyze_orphaned_resources
from src.topology_analyzer import analyze_application_topology
from src.exporters.excel import generate_excel_workbook, generate_action_plan_workbook
from src.exporters.markdown import generate_markdown_report
from src.exporters.finops_report import export_finops_opportunities_markdown
from src.exporters.orphan_report import export_orphan_report_markdown
from src.exporters.topology_report import export_topology_report_markdown
from src.exporters.docx_report import convert_markdown_to_docx
from src.exporters.vulnerability_excel import generate_vulnerability_workbook
from src.exporters.modernization_report import export_modernization_report_markdown
from src.exporters.modernization_excel import generate_modernization_workbook
from src.exporters.consolidated_report import export_consolidated_report_markdown
from src.exporters.consolidated_excel import generate_consolidated_workbook
from src.models import InventoryReportData
from src.account_resolver import resolve_account_info
from src.finops_action_plan import build_finops_action_plan
from src.eol_catalog import load_eol_catalog
from src.modernization_analyzer import analyze_modernization
from src.modernization_models import EolCatalog
from src.consolidated_analyzer import build_consolidated_report
from src.version_extractors import extract_version_signals
from src.vulnerability_analyzer import (
    correlate_account_vulnerabilities,
    filter_vulnerabilities_for_account,
    load_pla_xlsx,
)
from src.vulnerability_models import VulnerabilityRecord


def discover_account_dirs(accounts_dir: str) -> List[Path]:
    root = Path(accounts_dir)
    if not root.is_dir():
        raise FileNotFoundError(f"Diretório de contas não encontrado: {accounts_dir}")
    dirs = sorted(
        d for d in root.iterdir()
        if d.is_dir() and any(d.glob("*.csv"))
    )
    if not dirs:
        raise ValueError(f"Nenhuma subpasta de conta com arquivos CSV encontrada em: {accounts_dir}")
    return dirs


def run_pipeline(
    input_dir: str,
    output_dir: str,
    account: str = "",
    catalog: str = "",
    no_diagram_images: bool = False,
    vulnerabilities_file: str = "",
    preloaded_pla: Optional[Tuple[List[str], List[VulnerabilityRecord]]] = None,
    offline_eol: bool = False,
    eol_policy: str = "",
    preloaded_eol_catalog: Optional[EolCatalog] = None,
) -> Tuple[str, str, str, str, str, str, Optional[str], str, str, str, str]:
    print(f"[*] Lendo e desduplicando CSVs em: {input_dir}")
    resources = load_and_deduplicate_csvs(input_dir)
    print(f"[+] Total de recursos canônicos consolidados: {len(resources)}")

    if not resources:
        raise ValueError(f"Nenhum recurso encontrado no diretório: {input_dir}")

    raw_account_id = resources[0].aws_account if resources else ""
    account_info = resolve_account_info(
        account_arg=account,
        raw_account_id=raw_account_id,
        input_dir=input_dir
    )

    print(f"[*] Conta identificada: {account_info.display_title}")

    clean_account_name = account_info.file_slug
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    spreadsheets_dir = out_path / "spreadsheets" / clean_account_name
    markdowns_dir = out_path / "markdowns" / clean_account_name
    docs_dir = out_path / "docs" / clean_account_name
    diagrams_dir = out_path / "diagrams" / clean_account_name
    spreadsheets_dir.mkdir(parents=True, exist_ok=True)
    markdowns_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)
    diagrams_dir.mkdir(parents=True, exist_ok=True)

    print("[*] Correlacionando recursos e inferindo aplicações...")
    resources, clusters = correlate_and_classify_resources(resources)
    print(f"[+] Aplicações detectadas: {len(clusters)} clusters ({', '.join(c.name for c in clusters)})")

    print("[*] Avaliando matriz de regras FinOps...")
    resources = evaluate_finops_rules(resources)

    # Compute summaries
    regions = Counter(r.region for r in resources)
    services = Counter(r.service for r in resources)
    macro_domains = Counter(r.macro_domain for r in resources)
    finops_summary = Counter(r.finops_suggestion for r in resources)

    report_data = InventoryReportData(
        account_id=account_info.account_id,
        total_resources=len(resources),
        unique_arns=len(set(r.arn for r in resources if r.arn)),
        regions=dict(regions),
        services=dict(services),
        macro_domains=dict(macro_domains),
        finops_summary=dict(finops_summary),
        clusters=clusters,
        all_resources=resources,
        account_name=account_info.account_name,
        account_display=account_info.display_title
    )

    excel_file = str(spreadsheets_dir / f"inventario_{clean_account_name}.xlsx")
    md_file = str(markdowns_dir / f"relatorio_{clean_account_name}.md")
    finops_opp_md_filename = f"relatorio_oportunidades_finops_{clean_account_name}.md"
    finops_opp_md_path = str(markdowns_dir / finops_opp_md_filename)
    orphan_md_filename = f"relatorio_recursos_orfaos_{clean_account_name}.md"
    orphan_md_path = str(markdowns_dir / orphan_md_filename)
    topology_md_filename = f"relatorio_arquitetura_aplicacoes_{clean_account_name}.md"
    topology_md_path = str(markdowns_dir / topology_md_filename)

    # 8. Análise de Topologia, Dependências e Arquitetura de Aplicações
    print("[*] Mapeando arquitetura de aplicações, dependências e ownership...")
    topology_analysis = analyze_application_topology(report_data, catalog_path=catalog)
    export_topology_report_markdown(topology_analysis, topology_md_path)
    print(f"[OK] Relatório executivo de arquitetura e topologia gerado: {topology_md_path}")

    # 5. Análise Estratégica de Oportunidades FinOps
    finops_analysis = analyze_finops_opportunities(report_data)
    export_finops_opportunities_markdown(finops_analysis, finops_opp_md_path)
    print(f"[OK] Relatório executivo de oportunidades FinOps gerado: {finops_opp_md_path}")

    # 6. Análise de Recursos Órfãos
    orphan_analysis = analyze_orphaned_resources(report_data)
    export_orphan_report_markdown(orphan_analysis, orphan_md_path)
    print(f"[OK] Relatório executivo de recursos órfãos gerado: {orphan_md_path}")

    # Compilação do Plano de Ação FinOps integrado
    action_plan = build_finops_action_plan(finops_analysis, orphan_analysis, report_data)
    print(f"[+] Plano de Ação FinOps compilado: {len(action_plan)} recursos identificados com potencial de otimização/descarte")

    vuln_excel_file: Optional[str] = None
    vuln_report_obj = None
    if preloaded_pla is not None or vulnerabilities_file:
        pla_headers, pla_records = (
            preloaded_pla if preloaded_pla is not None else load_pla_xlsx(vulnerabilities_file)
        )
        account_vulns = filter_vulnerabilities_for_account(pla_records, account_info)
        print(f"[*] Correlacionando vulnerabilidades PLA ({len(account_vulns)} registros para {account_info.display_title})...")
        vuln_report_obj = correlate_account_vulnerabilities(
            account_info,
            resources,
            account_vulns,
            pla_headers,
            orphan_analysis=orphan_analysis,
        )
        vuln_excel_file = str(spreadsheets_dir / f"relatorio_vulnerabilidades_{clean_account_name}.xlsx")
        generate_vulnerability_workbook(vuln_report_obj, vuln_excel_file)
        print(f"[OK] Planilha de vulnerabilidades PLA gerada: {vuln_excel_file}")

    # 9. Auditoria de Defasagem Tecnológica (EOL) e Modernização
    print("[*] Analisando defasagem tecnológica (EOL) e oportunidades de modernização...")
    eol_catalog = preloaded_eol_catalog or load_eol_catalog(offline=offline_eol, policy_path=eol_policy)
    version_extraction = extract_version_signals(
        input_dir=input_dir,
        resources=resources,
        vuln_report=vuln_report_obj,
        orphan_analysis=orphan_analysis,
        policy=eol_catalog.policy,
    )
    modernization_analysis = analyze_modernization(
        report_data=report_data,
        extraction=version_extraction,
        catalog=eol_catalog,
        orphan_analysis=orphan_analysis,
    )
    modernization_md_path = str(markdowns_dir / f"relatorio_modernizacao_{clean_account_name}.md")
    modernization_excel_file = str(spreadsheets_dir / f"relatorio_modernizacao_{clean_account_name}.xlsx")
    modernization_docx = str(docs_dir / f"relatorio_modernizacao_{clean_account_name}.docx")
    export_modernization_report_markdown(modernization_analysis, modernization_md_path)
    print(f"[OK] Relatório executivo de modernização e EOL gerado: {modernization_md_path}")
    generate_modernization_workbook(modernization_analysis, modernization_excel_file)
    print(f"[OK] Planilha de modernização e EOL gerada: {modernization_excel_file}")

    print(f"[*] Gerando pasta de trabalho Excel: {excel_file}")
    generate_excel_workbook(report_data, excel_file, topology_analysis=topology_analysis, action_plan=action_plan)

    # Planilha dedicada de Plano de Ação FinOps
    action_plan_excel_file = str(spreadsheets_dir / f"plano_acao_finops_{clean_account_name}.xlsx")
    generate_action_plan_workbook(action_plan, action_plan_excel_file, account_display=account_info.display_title)
    print(f"[OK] Planilha dedicada de Plano de Ação FinOps gerada: {action_plan_excel_file}")

    print(f"[*] Gerando relatório executivo Markdown: {md_file}")
    generate_markdown_report(report_data, md_file)

    # 10. Relatório Consolidado de Discovery e Planilha de Controle
    print("[*] Consolidando achados de discovery e planilha de controle por recurso...")
    consolidated_report = build_consolidated_report(
        report_data=report_data,
        topology_analysis=topology_analysis,
        finops_analysis=finops_analysis,
        orphan_analysis=orphan_analysis,
        action_plan=action_plan,
        modernization_analysis=modernization_analysis,
        vuln_report=vuln_report_obj,
    )
    consolidated_md_path = str(markdowns_dir / f"relatorio_consolidado_{clean_account_name}.md")
    consolidated_excel_file = str(spreadsheets_dir / f"controle_recursos_{clean_account_name}.xlsx")
    consolidated_docx = str(docs_dir / f"relatorio_consolidado_{clean_account_name}.docx")
    export_consolidated_report_markdown(consolidated_report, consolidated_md_path)
    print(f"[OK] Relatório executivo consolidado gerado: {consolidated_md_path}")
    generate_consolidated_workbook(consolidated_report, consolidated_excel_file)
    print(f"[OK] Planilha de controle consolidado gerada: {consolidated_excel_file}")

    # 7. Exportação em Formato Word (.docx) na subpasta docs/
    tech_docx = str(docs_dir / f"relatorio_{clean_account_name}.docx")
    finops_docx = str(docs_dir / f"relatorio_oportunidades_finops_{clean_account_name}.docx")
    orphan_docx = str(docs_dir / f"relatorio_recursos_orfaos_{clean_account_name}.docx")
    topology_docx = str(docs_dir / f"relatorio_arquitetura_aplicacoes_{clean_account_name}.docx")

    print(f"[*] Exportando relatórios em formato Word (.docx) na pasta: {docs_dir}")
    convert_markdown_to_docx(
        md_file,
        tech_docx,
        diagrams_dir=str(diagrams_dir),
        allow_web_diagrams=not no_diagram_images
    )
    convert_markdown_to_docx(
        finops_opp_md_path,
        finops_docx,
        diagrams_dir=str(diagrams_dir),
        allow_web_diagrams=not no_diagram_images
    )
    convert_markdown_to_docx(
        orphan_md_path,
        orphan_docx,
        diagrams_dir=str(diagrams_dir),
        allow_web_diagrams=not no_diagram_images
    )
    convert_markdown_to_docx(
        topology_md_path,
        topology_docx,
        diagrams_dir=str(diagrams_dir),
        allow_web_diagrams=not no_diagram_images
    )
    convert_markdown_to_docx(
        modernization_md_path,
        modernization_docx,
        diagrams_dir=str(diagrams_dir),
        allow_web_diagrams=not no_diagram_images,
    )
    convert_markdown_to_docx(
        consolidated_md_path,
        consolidated_docx,
        diagrams_dir=str(diagrams_dir),
        allow_web_diagrams=not no_diagram_images,
    )
    print(f"[OK] Documentos Word (.docx) gerados com sucesso na pasta: {docs_dir}")

    print("[✓] Processamento concluído com sucesso!")
    return (
        excel_file,
        md_file,
        finops_opp_md_path,
        orphan_md_path,
        topology_md_path,
        action_plan_excel_file,
        vuln_excel_file,
        modernization_md_path,
        modernization_excel_file,
        consolidated_md_path,
        consolidated_excel_file,
    )


def main():
    parser = argparse.ArgumentParser(description="Mapeador de Recursos AWS e FinOps Pipeline")
    parser.add_argument("--input-dir", default="./", help="Diretório contendo os arquivos CSV de exportação")
    parser.add_argument("--accounts-dir", default="", help="Diretório raiz contendo subpastas de contas AWS (cada uma com seus CSVs)")
    parser.add_argument("--output-dir", default="./output", help="Diretório de saída para os relatórios gerados")
    parser.add_argument("--account", default="", help="Nome ou ID da conta AWS para titulação (se omitido, autodetecta da coluna 'Conta da AWS')")
    parser.add_argument("--catalog", default="", help="Caminho para arquivo de catálogo de aplicações (applications.json)")
    parser.add_argument("--vulnerabilities-file", default="", help="Caminho para planilha XLSX de vulnerabilidades PLA")
    parser.add_argument(
        "--offline-eol",
        action="store_true",
        default=False,
        help="Executa análise de EOL em modo estritamente offline (usa apenas cache local e baseline)"
    )
    parser.add_argument(
        "--eol-policy",
        default="",
        help="Caminho para arquivo JSON de política de tecnologia e versões homologadas (tech_policy.json)"
    )
    parser.add_argument(
        "--no-diagram-images",
        action="store_true",
        default=False,
        help="Desabilita renderização de imagens para diagramas de arquitetura (mantém código Mermaid em texto)"
    )
    args = parser.parse_args()

    try:
        preloaded_pla = load_pla_xlsx(args.vulnerabilities_file) if args.vulnerabilities_file else None
        eol_catalog = load_eol_catalog(offline=args.offline_eol, policy_path=args.eol_policy)
        if args.accounts_dir:
            for account_dir in discover_account_dirs(args.accounts_dir):
                run_pipeline(
                    str(account_dir),
                    args.output_dir,
                    account="",
                    catalog=args.catalog,
                    no_diagram_images=args.no_diagram_images,
                    vulnerabilities_file=args.vulnerabilities_file,
                    preloaded_pla=preloaded_pla,
                    offline_eol=args.offline_eol,
                    eol_policy=args.eol_policy,
                    preloaded_eol_catalog=eol_catalog,
                )
        else:
            run_pipeline(
                args.input_dir,
                args.output_dir,
                account=args.account,
                catalog=args.catalog,
                no_diagram_images=args.no_diagram_images,
                vulnerabilities_file=args.vulnerabilities_file,
                preloaded_pla=preloaded_pla,
                offline_eol=args.offline_eol,
                eol_policy=args.eol_policy,
                preloaded_eol_catalog=eol_catalog,
            )
    except PermissionError as pe:
        print(f"\n[!] Erro de Permissão: {pe}\n", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"[!] Erro durante execução do pipeline: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
