import argparse
import re
import sys
from pathlib import Path
from collections import Counter
from typing import Tuple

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
from src.models import InventoryReportData
from src.account_resolver import resolve_account_info
from src.finops_action_plan import build_finops_action_plan

def run_pipeline(input_dir: str, output_dir: str, account: str = "", catalog: str = "", no_diagram_images: bool = False) -> Tuple[str, str, str, str, str, str]:
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    spreadsheets_dir = out_path / "spreadsheets"
    markdowns_dir = out_path / "markdowns"
    docs_dir = out_path / "docs"
    diagrams_dir = out_path / "diagrams"
    spreadsheets_dir.mkdir(parents=True, exist_ok=True)
    markdowns_dir.mkdir(parents=True, exist_ok=True)
    docs_dir.mkdir(parents=True, exist_ok=True)
    diagrams_dir.mkdir(parents=True, exist_ok=True)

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

    clean_account_name = account_info.file_slug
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

    print(f"[*] Gerando pasta de trabalho Excel: {excel_file}")
    generate_excel_workbook(report_data, excel_file, topology_analysis=topology_analysis, action_plan=action_plan)

    # Planilha dedicada de Plano de Ação FinOps
    action_plan_excel_file = str(spreadsheets_dir / f"plano_acao_finops_{clean_account_name}.xlsx")
    generate_action_plan_workbook(action_plan, action_plan_excel_file, account_display=account_info.display_title)
    print(f"[OK] Planilha dedicada de Plano de Ação FinOps gerada: {action_plan_excel_file}")

    print(f"[*] Gerando relatório executivo Markdown: {md_file}")
    generate_markdown_report(report_data, md_file)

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
    print(f"[OK] Documentos Word (.docx) gerados com sucesso na pasta: {docs_dir}")

    print("[✓] Processamento concluído com sucesso!")
    return excel_file, md_file, finops_opp_md_path, orphan_md_path, topology_md_path, action_plan_excel_file

def main():
    parser = argparse.ArgumentParser(description="Mapeador de Recursos AWS e FinOps Pipeline")
    parser.add_argument("--input-dir", default="./", help="Diretório contendo os arquivos CSV de exportação")
    parser.add_argument("--output-dir", default="./output", help="Diretório de saída para os relatórios gerados")
    parser.add_argument("--account", default="", help="Nome ou ID da conta AWS para titulação (se omitido, autodetecta da coluna 'Conta da AWS')")
    parser.add_argument("--catalog", default="", help="Caminho para arquivo de catálogo de aplicações (applications.json)")
    parser.add_argument(
        "--no-diagram-images",
        action="store_true",
        default=False,
        help="Desabilita renderização de imagens para diagramas de arquitetura (mantém código Mermaid em texto)"
    )
    args = parser.parse_args()

    try:
        run_pipeline(
            args.input_dir,
            args.output_dir,
            args.account,
            args.catalog,
            no_diagram_images=args.no_diagram_images
        )
    except PermissionError as pe:
        print(f"\n[!] Erro de Permissão: {pe}\n", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"[!] Erro durante execução do pipeline: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
