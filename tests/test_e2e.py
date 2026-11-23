import sys
import pytest
from pathlib import Path
import openpyxl
from src.main import run_pipeline, main
from tests.fixtures.pla_synthetic import create_synthetic_pla_xlsx

def test_run_pipeline_end_to_end(tmp_path: Path):
    csv_file = tmp_path / "resources.csv"
    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    row = "alb-test,arn:aws:elasticloadbalancing:ca-central-1:807445251352:loadbalancer/app/alb-test/1,elasticloadbalancing:loadbalancer,ca-central-1,807445251352,-,AWS::ElasticLoadBalancingV2::LoadBalancer,2026-10-10,elasticloadbalancing,0\n"
    csv_file.write_text(header + row, encoding="utf-8")
    
    out_dir = tmp_path / "output"
    
    (
        excel_path,
        md_path,
        finops_path,
        orphan_path,
        topology_path,
        action_plan_path,
        vuln_excel_path,
        mod_md_path,
        mod_excel_path,
        cons_md_path,
        cons_excel_path,
    ) = run_pipeline(
        input_dir=str(tmp_path),
        output_dir=str(out_dir),
        account="testaccount",
        offline_eol=True,
    )
    
    assert vuln_excel_path is None
    assert Path(mod_md_path).exists()
    assert Path(mod_md_path).name == "relatorio_modernizacao_testaccount.md"
    assert Path(mod_md_path).parent == out_dir / "markdowns" / "testaccount"
    assert Path(mod_excel_path).exists()
    assert Path(mod_excel_path).name == "relatorio_modernizacao_testaccount.xlsx"
    assert Path(mod_excel_path).parent == out_dir / "spreadsheets" / "testaccount"
    assert Path(excel_path).exists()
    assert Path(excel_path).parent == out_dir / "spreadsheets" / "testaccount"
    assert Path(md_path).exists()
    assert Path(md_path).parent == out_dir / "markdowns" / "testaccount"
    assert Path(finops_path).exists()
    assert Path(finops_path).name == "relatorio_oportunidades_finops_testaccount.md"
    assert Path(finops_path).parent == out_dir / "markdowns" / "testaccount"
    opp_content = Path(finops_path).read_text(encoding="utf-8")
    assert "Relatório Executivo de Oportunidades FinOps" in opp_content
    assert "Scorecard Executivo & Impacto Financeiro" in opp_content
    assert "Playbooks Práticos de Investigação" in opp_content

    assert Path(orphan_path).exists()
    assert Path(orphan_path).name == "relatorio_recursos_orfaos_testaccount.md"
    assert Path(orphan_path).parent == out_dir / "markdowns" / "testaccount"
    orphan_content = Path(orphan_path).read_text(encoding="utf-8")
    assert "Relatório Executivo de Identificação de Recursos Órfãos" in orphan_content
    assert "Scorecard Executivo de Recursos Órfãos" in orphan_content
    assert "Playbooks Práticos" in orphan_content

    assert Path(topology_path).exists()
    assert Path(topology_path).name == "relatorio_arquitetura_aplicacoes_testaccount.md"
    assert Path(topology_path).parent == out_dir / "markdowns" / "testaccount"
    topo_content = Path(topology_path).read_text(encoding="utf-8")
    assert "Relatório de Arquitetura de Aplicações, Topologia e Governança" in topo_content

    # Action Plan standalone spreadsheet verification
    assert Path(action_plan_path).exists()
    assert Path(action_plan_path).name == "plano_acao_finops_testaccount.xlsx"
    assert Path(action_plan_path).parent == out_dir / "spreadsheets" / "testaccount"

    # Action Plan sheet in consolidated inventory spreadsheet
    wb = openpyxl.load_workbook(excel_path)
    assert "Plano de Ação FinOps" in wb.sheetnames
    assert wb.sheetnames[1] == "Plano de Ação FinOps"

    # DOCX reports verification in output/docs/testaccount/
    docs_dir = out_dir / "docs" / "testaccount"
    assert (docs_dir / "relatorio_testaccount.docx").exists()
    assert (docs_dir / "relatorio_oportunidades_finops_testaccount.docx").exists()
    assert (docs_dir / "relatorio_recursos_orfaos_testaccount.docx").exists()
    assert (docs_dir / "relatorio_arquitetura_aplicacoes_testaccount.docx").exists()
    assert (docs_dir / "relatorio_modernizacao_testaccount.docx").exists()
    assert (out_dir / "diagrams" / "testaccount").exists()

    assert Path(cons_md_path).exists()
    assert Path(cons_md_path).name == "relatorio_consolidado_testaccount.md"
    assert Path(cons_excel_path).exists()
    assert Path(cons_excel_path).name == "controle_recursos_testaccount.xlsx"
    assert (docs_dir / "relatorio_consolidado_testaccount.docx").exists()
    cons_wb = openpyxl.load_workbook(cons_excel_path)
    assert "Controle de Recursos" in cons_wb.sheetnames
    assert len(list(cons_wb["Controle de Recursos"].data_validations.dataValidation)) == 2

def test_run_pipeline_empty_dir_raises_error(tmp_path: Path):
    out_dir = tmp_path / "output"
    with pytest.raises(ValueError, match="Nenhum recurso encontrado"):
        run_pipeline(
            input_dir=str(tmp_path),
            output_dir=str(out_dir),
            account="multicanais-dev"
        )

def test_main_cli(tmp_path: Path, monkeypatch):
    csv_file = tmp_path / "resources.csv"
    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    row = "alb-test,arn:aws:elasticloadbalancing:ca-central-1:807445251352:loadbalancer/app/alb-test/1,elasticloadbalancing:loadbalancer,ca-central-1,807445251352,-,AWS::ElasticLoadBalancingV2::LoadBalancer,2026-10-10,elasticloadbalancing,0\n"
    csv_file.write_text(header + row, encoding="utf-8")
    
    out_dir = tmp_path / "output"
    test_args = [
        "src/main.py",
        "--input-dir", str(tmp_path),
        "--output-dir", str(out_dir),
        "--account", "test-account",
        "--offline-eol",
    ]
    monkeypatch.setattr(sys, "argv", test_args)
    main()
    
    assert (out_dir / "spreadsheets" / "test-account" / "inventario_test-account.xlsx").exists()
    assert (out_dir / "spreadsheets" / "test-account" / "plano_acao_finops_test-account.xlsx").exists()
    assert (out_dir / "markdowns" / "test-account" / "relatorio_test-account.md").exists()
    assert (out_dir / "markdowns" / "test-account" / "relatorio_oportunidades_finops_test-account.md").exists()
    assert (out_dir / "markdowns" / "test-account" / "relatorio_recursos_orfaos_test-account.md").exists()
    assert (out_dir / "markdowns" / "test-account" / "relatorio_arquitetura_aplicacoes_test-account.md").exists()
    assert (out_dir / "docs" / "test-account" / "relatorio_test-account.docx").exists()
    assert (out_dir / "docs" / "test-account" / "relatorio_oportunidades_finops_test-account.docx").exists()
    assert (out_dir / "docs" / "test-account" / "relatorio_recursos_orfaos_test-account.docx").exists()
    assert (out_dir / "docs" / "test-account" / "relatorio_arquitetura_aplicacoes_test-account.docx").exists()
    assert (out_dir / "diagrams" / "test-account").exists()

def test_main_cli_default_account_autodetect(tmp_path: Path, monkeypatch):
    csv_file = tmp_path / "resources.csv"
    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    row = "alb-test,arn:aws:elasticloadbalancing:ca-central-1:807445251352:loadbalancer/app/alb-test/1,elasticloadbalancing:loadbalancer,ca-central-1,807445251352,-,AWS::ElasticLoadBalancingV2::LoadBalancer,2026-10-10,elasticloadbalancing,0\n"
    csv_file.write_text(header + row, encoding="utf-8")
    
    out_dir = tmp_path / "output"
    test_args = [
        "src/main.py",
        "--input-dir", str(tmp_path),
        "--output-dir", str(out_dir),
        "--offline-eol",
    ]
    monkeypatch.setattr(sys, "argv", test_args)
    main()
    
    # 807445251352 is resolved to multicanais-dev via accounts.json
    assert (out_dir / "spreadsheets" / "multicanais-dev" / "inventario_multicanais-dev.xlsx").exists()
    assert (out_dir / "markdowns" / "multicanais-dev" / "relatorio_multicanais-dev.md").exists()
    assert (out_dir / "markdowns" / "multicanais-dev" / "relatorio_oportunidades_finops_multicanais-dev.md").exists()
    assert (out_dir / "markdowns" / "multicanais-dev" / "relatorio_recursos_orfaos_multicanais-dev.md").exists()
    assert (out_dir / "markdowns" / "multicanais-dev" / "relatorio_arquitetura_aplicacoes_multicanais-dev.md").exists()
    assert (out_dir / "docs" / "multicanais-dev" / "relatorio_multicanais-dev.docx").exists()
    assert (out_dir / "docs" / "multicanais-dev" / "relatorio_arquitetura_aplicacoes_multicanais-dev.docx").exists()
    assert (out_dir / "diagrams" / "multicanais-dev").exists()

def test_main_cli_unmapped_account_id_fallback(tmp_path: Path, monkeypatch):
    csv_file = tmp_path / "resources.csv"
    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    row = "alb-test,arn:aws:elasticloadbalancing:ca-central-1:999888777666:loadbalancer/app/alb-test/1,elasticloadbalancing:loadbalancer,ca-central-1,999888777666,-,AWS::ElasticLoadBalancingV2::LoadBalancer,2026-10-10,elasticloadbalancing,0\n"
    csv_file.write_text(header + row, encoding="utf-8")
    
    out_dir = tmp_path / "output"
    test_args = [
        "src/main.py",
        "--input-dir", str(tmp_path),
        "--output-dir", str(out_dir),
        "--offline-eol",
    ]
    monkeypatch.setattr(sys, "argv", test_args)
    main()
    
    # Unmapped ID keeps numeric ID in filename
    assert (out_dir / "spreadsheets" / "999888777666" / "inventario_999888777666.xlsx").exists()
    assert (out_dir / "markdowns" / "999888777666" / "relatorio_999888777666.md").exists()
    assert (out_dir / "markdowns" / "999888777666" / "relatorio_oportunidades_finops_999888777666.md").exists()
    assert (out_dir / "markdowns" / "999888777666" / "relatorio_recursos_orfaos_999888777666.md").exists()
    assert (out_dir / "markdowns" / "999888777666" / "relatorio_arquitetura_aplicacoes_999888777666.md").exists()
    assert (out_dir / "docs" / "999888777666" / "relatorio_999888777666.docx").exists()
    assert (out_dir / "docs" / "999888777666" / "relatorio_arquitetura_aplicacoes_999888777666.docx").exists()
    assert (out_dir / "diagrams" / "999888777666").exists()

def test_main_cli_account_sanitization(tmp_path: Path, monkeypatch):
    csv_file = tmp_path / "resources.csv"
    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    row = "alb-test,arn:aws:elasticloadbalancing:ca-central-1:12345:loadbalancer/app/alb-test/1,elasticloadbalancing:loadbalancer,ca-central-1,12345,-,AWS::ElasticLoadBalancingV2::LoadBalancer,2026-10-10,elasticloadbalancing,0\n"
    csv_file.write_text(header + row, encoding="utf-8")
    
    out_dir = tmp_path / "output"
    test_args = [
        "src/main.py",
        "--input-dir", str(tmp_path),
        "--output-dir", str(out_dir),
        "--account", "acct/prod:team*1",
        "--offline-eol",
    ]
    monkeypatch.setattr(sys, "argv", test_args)
    main()
    
    assert (out_dir / "spreadsheets" / "acct_prod_team_1" / "inventario_acct_prod_team_1.xlsx").exists()
    assert (out_dir / "markdowns" / "acct_prod_team_1" / "relatorio_acct_prod_team_1.md").exists()
    assert (out_dir / "markdowns" / "acct_prod_team_1" / "relatorio_oportunidades_finops_acct_prod_team_1.md").exists()
    assert (out_dir / "markdowns" / "acct_prod_team_1" / "relatorio_recursos_orfaos_acct_prod_team_1.md").exists()
    assert (out_dir / "markdowns" / "acct_prod_team_1" / "relatorio_arquitetura_aplicacoes_acct_prod_team_1.md").exists()
    assert (out_dir / "docs" / "acct_prod_team_1" / "relatorio_arquitetura_aplicacoes_acct_prod_team_1.docx").exists()
    assert (out_dir / "diagrams" / "acct_prod_team_1").exists()

def test_pipeline_e2e_includes_topology(tmp_path: Path):
    csv_file = tmp_path / "resources.csv"
    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    row = "alb-test,arn:aws:elasticloadbalancing:ca-central-1:807445251352:loadbalancer/app/alb-test/1,elasticloadbalancing:loadbalancer,ca-central-1,807445251352,-,AWS::ElasticLoadBalancingV2::LoadBalancer,2026-10-10,elasticloadbalancing,0\n"
    csv_file.write_text(header + row, encoding="utf-8")

    out_dir = tmp_path / "output"
    res = run_pipeline(input_dir=str(tmp_path), output_dir=str(out_dir), offline_eol=True)
    assert len(res) == 11
    excel_path, md_path, finops_path, orphan_path, topology_path, action_plan_path, vuln_excel_path, mod_md_path, mod_excel_path, cons_md_path, cons_excel_path = res
    assert vuln_excel_path is None
    assert Path(mod_md_path).exists()
    assert Path(mod_excel_path).exists()
    assert Path(cons_md_path).exists()
    assert Path(cons_excel_path).exists()

    assert Path(topology_path).exists()
    assert Path(action_plan_path).exists()
    topo_docx = out_dir / "docs" / "multicanais-dev" / Path(topology_path).name.replace(".md", ".docx")
    assert topo_docx.exists()

    wb = openpyxl.load_workbook(excel_path)
    assert "Topologia & Arquitetura" in wb.sheetnames
    assert "Plano de Ação FinOps" in wb.sheetnames

def test_main_cli_with_catalog_flag(tmp_path: Path, monkeypatch):
    csv_file = tmp_path / "resources.csv"
    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    row = "alb-vdo,arn:aws:elasticloadbalancing:us-east-1:123456789012:loadbalancer/app/alb-vdo/1,elasticloadbalancing:loadbalancer,us-east-1,123456789012,vdo,AWS::ElasticLoadBalancingV2::LoadBalancer,2026-10-10,elasticloadbalancing,0\n"
    csv_file.write_text(header + row, encoding="utf-8")

    catalog_file = tmp_path / "custom_catalog.json"
    catalog_content = '''{
        "applications": {
            "vdo": {
                "name": "VDO & Promoção Digital",
                "squad": "Squad Pagamentos Custom",
                "owner": "lead@empresa.com",
                "criticality": "Crítica Tier 1",
                "description": "Sistema de pagamentos da loja",
                "match_patterns": ["alb-vdo", "vdo"]
            }
        }
    }'''
    catalog_file.write_text(catalog_content, encoding="utf-8")

    out_dir = tmp_path / "output"
    test_args = [
        "src/main.py",
        "--input-dir", str(tmp_path),
        "--output-dir", str(out_dir),
        "--account", "vdo-account",
        "--catalog", str(catalog_file),
        "--offline-eol",
        "--no-diagram-images"
    ]
    monkeypatch.setattr(sys, "argv", test_args)
    main()

    topo_md = out_dir / "markdowns" / "vdo-account" / "relatorio_arquitetura_aplicacoes_vdo-account.md"
    assert topo_md.exists()
    topo_text = topo_md.read_text(encoding="utf-8")
    assert "Squad Pagamentos Custom" in topo_text
    assert "lead@empresa.com" in topo_text
    assert (out_dir / "docs" / "vdo-account" / "relatorio_arquitetura_aplicacoes_vdo-account.docx").exists()

def test_main_cli_no_diagram_images(tmp_path: Path, monkeypatch):
    csv_file = tmp_path / "resources.csv"
    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    row = "alb-test,arn:aws:elasticloadbalancing:ca-central-1:807445251352:loadbalancer/app/alb-test/1,elasticloadbalancing:loadbalancer,ca-central-1,807445251352,-,AWS::ElasticLoadBalancingV2::LoadBalancer,2026-10-10,elasticloadbalancing,0\n"
    csv_file.write_text(header + row, encoding="utf-8")

    out_dir = tmp_path / "output"
    test_args = [
        "src/main.py",
        "--input-dir", str(tmp_path),
        "--output-dir", str(out_dir),
        "--account", "offline-account",
        "--offline-eol",
        "--no-diagram-images"
    ]
    monkeypatch.setattr("sys.argv", test_args)
    main()

    assert (out_dir / "diagrams" / "offline-account").exists()
    assert (out_dir / "docs" / "offline-account" / "relatorio_arquitetura_aplicacoes_offline-account.docx").exists()

def test_main_cli_error_exit(tmp_path: Path, monkeypatch):
    empty_in = tmp_path / "empty_dir"
    empty_in.mkdir()
    out_dir = tmp_path / "output"
    test_args = [
        "src/main.py",
        "--input-dir", str(empty_in),
        "--output-dir", str(out_dir),
        "--offline-eol",
    ]
    monkeypatch.setattr(sys, "argv", test_args)
    with pytest.raises(SystemExit) as excinfo:
        main()
    assert excinfo.value.code == 1


def test_main_cli_with_vulnerabilities_file_single_account(tmp_path: Path, monkeypatch):
    in_dir = tmp_path / "contas" / "multicanais-dev"
    in_dir.mkdir(parents=True)
    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    row = "i-012345,arn:aws:ec2:us-east-1:807445251352:instance/i-012345,ec2:instance,us-east-1,807445251352,canais,AWS::EC2::Instance,2026-10-10,ec2,0\n"
    (in_dir / "ec2.csv").write_text(header + row, encoding="utf-8")

    pla_xlsx = create_synthetic_pla_xlsx(
        tmp_path / "pla.xlsx",
        rows=[
            {
                "ID da Vulnerabilidade": "V-DEV-99",
                "Nome da Vulnerabilidade": "SSH Weak Algo",
                "Severidade GV": "Alta",
                "ID da Conta": "807445251352",
                "Conta Cloud": "multicanais-dev",
                "ID do Ativo": "i-012345",
                "Nome do Ativo": "web-dev",
                "Ativo Exposto": "Sim",
            },
            {
                "ID da Vulnerabilidade": "V-PRD-99",
                "Nome da Vulnerabilidade": "Other Account Vuln",
                "Severidade GV": "Crítica",
                "ID da Conta": "828668658288",
                "Conta Cloud": "multicanais-prd",
                "ID do Ativo": "i-prd999",
                "Nome do Ativo": "web-prd",
            },
        ],
    )

    out_dir = tmp_path / "output"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "src/main.py",
            "--input-dir", str(in_dir),
            "--output-dir", str(out_dir),
            "--vulnerabilities-file", str(pla_xlsx),
            "--offline-eol",
            "--no-diagram-images",
        ],
    )
    main()

    vuln_report = out_dir / "spreadsheets" / "multicanais-dev" / "relatorio_vulnerabilidades_multicanais-dev.xlsx"
    assert vuln_report.exists()
    wb = openpyxl.load_workbook(vuln_report)
    assert wb["Dashboard Executivo"]["A4"].value == 1  # Somente V-DEV-99

    cons_md = out_dir / "markdowns" / "multicanais-dev" / "relatorio_consolidado_multicanais-dev.md"
    cons_xlsx = out_dir / "spreadsheets" / "multicanais-dev" / "controle_recursos_multicanais-dev.xlsx"
    assert cons_md.exists()
    assert cons_xlsx.exists()
    assert "PLA incluída" in cons_md.read_text(encoding="utf-8")


def test_main_cli_multi_account_with_vulnerabilities(tmp_path: Path, monkeypatch):
    accounts_root = tmp_path / "contas"
    dev_dir = accounts_root / "multicanais-dev"
    hml_dir = accounts_root / "multicanais-hml"
    dev_dir.mkdir(parents=True)
    hml_dir.mkdir(parents=True)

    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    (dev_dir / "ec2.csv").write_text(
        header + "i-dev1,arn:aws:ec2:us-east-1:807445251352:instance/i-dev1,ec2:instance,us-east-1,807445251352,-,AWS::EC2::Instance,2026-10-10,ec2,0\n",
        encoding="utf-8",
    )
    (hml_dir / "ec2.csv").write_text(
        header + "i-hml1,arn:aws:ec2:us-east-1:014134389427:instance/i-hml1,ec2:instance,us-east-1,014134389427,-,AWS::EC2::Instance,2026-10-10,ec2,0\n",
        encoding="utf-8",
    )

    pla_xlsx = create_synthetic_pla_xlsx(
        tmp_path / "pla_multi.xlsx",
        rows=[
            {
                "ID da Vulnerabilidade": "V-DEV-1",
                "Nome da Vulnerabilidade": "Dev Vuln",
                "Severidade GV": "Crítica",
                "ID da Conta": "807445251352",
                "Conta Cloud": "multicanais-dev",
                "ID do Ativo": "i-dev1",
                "Nome do Ativo": "dev-app",
            },
            {
                "ID da Vulnerabilidade": "V-HML-1",
                "Nome da Vulnerabilidade": "Hml Vuln",
                "Severidade GV": "Média",
                "ID da Conta": "014134389427",
                "Conta Cloud": "multicanais-hml",
                "ID do Ativo": "i-hml1",
                "Nome do Ativo": "hml-app",
            },
        ],
    )

    out_dir = tmp_path / "output"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "src/main.py",
            "--accounts-dir", str(accounts_root),
            "--output-dir", str(out_dir),
            "--vulnerabilities-file", str(pla_xlsx),
            "--offline-eol",
            "--no-diagram-images",
        ],
    )
    main()

    dev_vuln = out_dir / "spreadsheets" / "multicanais-dev" / "relatorio_vulnerabilidades_multicanais-dev.xlsx"
    hml_vuln = out_dir / "spreadsheets" / "multicanais-hml" / "relatorio_vulnerabilidades_multicanais-hml.xlsx"
    assert dev_vuln.exists()
    assert hml_vuln.exists()
    assert openpyxl.load_workbook(dev_vuln)["Vulnerabilidades Detalhadas"].cell(row=2, column=6).value == "V-DEV-1"
    assert openpyxl.load_workbook(hml_vuln)["Vulnerabilidades Detalhadas"].cell(row=2, column=6).value == "V-HML-1"


def test_main_cli_accounts_dir_ignores_account_flag_override(tmp_path: Path, monkeypatch):
    accounts_root = tmp_path / "contas"
    dev_dir = accounts_root / "multicanais-dev"
    hml_dir = accounts_root / "multicanais-hml"
    dev_dir.mkdir(parents=True)
    hml_dir.mkdir(parents=True)

    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    (dev_dir / "ec2.csv").write_text(
        header + "i-dev1,arn:aws:ec2:us-east-1:807445251352:instance/i-dev1,ec2:instance,us-east-1,807445251352,-,AWS::EC2::Instance,2026-10-10,ec2,0\n",
        encoding="utf-8",
    )
    (hml_dir / "ec2.csv").write_text(
        header + "i-hml1,arn:aws:ec2:us-east-1:014134389427:instance/i-hml1,ec2:instance,us-east-1,014134389427,-,AWS::EC2::Instance,2026-10-10,ec2,0\n",
        encoding="utf-8",
    )

    out_dir = tmp_path / "output"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "src/main.py",
            "--accounts-dir", str(accounts_root),
            "--output-dir", str(out_dir),
            "--account", "override-slug",
            "--offline-eol",
            "--no-diagram-images",
        ],
    )
    main()

    assert (out_dir / "spreadsheets" / "multicanais-dev" / "inventario_multicanais-dev.xlsx").exists()
    assert (out_dir / "spreadsheets" / "multicanais-hml" / "inventario_multicanais-hml.xlsx").exists()
    assert not (out_dir / "spreadsheets" / "override-slug").exists()


def test_main_cli_modernization_with_snapshots_and_offline_fallback(tmp_path: Path, monkeypatch):
    import json

    in_dir = tmp_path / "contas" / "multicanais-dev"
    snap_dir = in_dir / "snapshots"
    snap_dir.mkdir(parents=True)

    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    row_rds = "canaisdb-02,arn:aws:rds:ca-central-1:807445251352:db:canaisdb-02,rds:db,ca-central-1,807445251352,-,AWS::RDS::DBInstance,2026-10-10,rds,0\n"
    row_ec2 = "i-090d9b01ccf2af5ae,arn:aws:ec2:ca-central-1:807445251352:instance/i-090d9b01ccf2af5ae,ec2:instance,ca-central-1,807445251352,-,AWS::EC2::Instance,2026-10-10,ec2,0\n"
    (in_dir / "resources.csv").write_text(header + row_rds + row_ec2, encoding="utf-8")

    (snap_dir / "rds.json").write_text(
        json.dumps({
            "DBInstances": [
                {
                    "DBInstanceIdentifier": "canaisdb-02",
                    "DBInstanceArn": "arn:aws:rds:ca-central-1:807445251352:db:canaisdb-02",
                    "Engine": "postgres",
                    "EngineVersion": "13.14",
                }
            ]
        }),
        encoding="utf-8",
    )

    out_dir = tmp_path / "output"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "src/main.py",
            "--input-dir", str(in_dir),
            "--output-dir", str(out_dir),
            "--offline-eol",
            "--no-diagram-images",
        ],
    )
    main()

    mod_md = out_dir / "markdowns" / "multicanais-dev" / "relatorio_modernizacao_multicanais-dev.md"
    mod_docx = out_dir / "docs" / "multicanais-dev" / "relatorio_modernizacao_multicanais-dev.docx"
    mod_xlsx = out_dir / "spreadsheets" / "multicanais-dev" / "relatorio_modernizacao_multicanais-dev.xlsx"
    assert mod_md.is_file()
    assert mod_docx.is_file()
    assert mod_xlsx.is_file()
    md_text = mod_md.read_text(encoding="utf-8")
    assert "canaisdb-02" in md_text
    assert "13.14" in md_text
    wb = openpyxl.load_workbook(mod_xlsx)
    assert "Componentes e Versões" in wb.sheetnames
    assert "Investigação Manual" in wb.sheetnames


def test_run_pipeline_online_eol_fallback_warning(tmp_path: Path, monkeypatch):
    from urllib.error import URLError
    import src.eol_catalog as eol_catalog_mod

    in_dir = tmp_path / "contas" / "multicanais-dev"
    in_dir.mkdir(parents=True)
    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    row_rds = "canaisdb-02,arn:aws:rds:ca-central-1:807445251352:db:canaisdb-02,rds:db,ca-central-1,807445251352,-,AWS::RDS::DBInstance,2026-10-10,rds,0\n"
    (in_dir / "resources.csv").write_text(header + row_rds, encoding="utf-8")

    def _failing_fetcher(url: str, timeout: float = 5.0) -> str:
        raise URLError("Simulated network outage")

    monkeypatch.setattr(eol_catalog_mod, "_default_http_fetcher", _failing_fetcher)

    out_dir = tmp_path / "output"
    res = run_pipeline(
        input_dir=str(in_dir),
        output_dir=str(out_dir),
        no_diagram_images=True,
        offline_eol=False,
    )
    assert len(res) == 11
    mod_md_path = Path(res[7])
    assert mod_md_path.is_file()
    md_text = mod_md_path.read_text(encoding="utf-8")
    assert "Avisos de Coleta (Fallback Gracioso)" in md_text
    assert "Coleta online indisponível; utilizando fallback local" in md_text
