import json
from pathlib import Path

from src.models import OrphanAnalysisResult, OrphanCandidate, ResourceRecord
from src.modernization_models import TechPolicyConfig
from src.version_extractors import extract_version_signals, normalize_os_string
from src.vulnerability_models import (
    AssetCorrelationSummary,
    CorrelatedVulnerability,
    VulnerabilityAccountReport,
    VulnerabilityRecord,
    VulnerabilitySummaryMetrics,
)


def test_normalize_os_string_variants():
    policy = TechPolicyConfig(product_aliases={"ubuntu linux": "ubuntu", "debian": "debian"})
    assert normalize_os_string("Ubuntu 20.04.6 LTS", policy) == ("ubuntu", "20.04")
    assert normalize_os_string("Amazon Linux 2", policy) == ("amazon-linux", "2")
    assert normalize_os_string("Amazon Linux 2023.5", policy) == ("amazon-linux", "2023")
    assert normalize_os_string("Red Hat Enterprise Linux 8.9", policy) == ("rhel", "8")
    assert normalize_os_string("Microsoft Windows Server 2016 Standard", policy) == ("windows-server", "2016")
    assert normalize_os_string("Windows Server 2012 R2", policy) == ("windows-server", "2012-r2")
    assert normalize_os_string("Debian 12", policy) == ("debian", "12")
    assert normalize_os_string("-", policy) is None
    assert normalize_os_string("", policy) is None


def test_extract_from_aws_cli_json_snapshots(tmp_path: Path):
    snap_dir = tmp_path / "snapshots"
    snap_dir.mkdir()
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
    (snap_dir / "lambda.json").write_text(
        json.dumps({
            "Functions": [
                {
                    "FunctionName": "Inventario-AWS",
                    "FunctionArn": "arn:aws:lambda:us-east-1:807445251352:function:Inventario-AWS",
                    "Runtime": "python3.8",
                }
            ]
        }),
        encoding="utf-8",
    )

    resources = [
        ResourceRecord(
            identifier="canaisdb-02",
            arn="arn:aws:rds:ca-central-1:807445251352:db:canaisdb-02",
            resource_type="rds:db",
            region="ca-central-1",
            aws_account="807445251352",
            service="rds",
            inferred_app="Canais Digitais",
        ),
        ResourceRecord(
            identifier="Inventario-AWS",
            arn="arn:aws:lambda:us-east-1:807445251352:function:Inventario-AWS",
            resource_type="lambda:function",
            region="us-east-1",
            aws_account="807445251352",
            service="lambda",
            inferred_app="Governança",
        ),
        ResourceRecord(
            identifier="i-no-version",
            arn="arn:aws:ec2:ca-central-1:807445251352:instance/i-no-version",
            resource_type="ec2:instance",
            region="ca-central-1",
            aws_account="807445251352",
            service="ec2",
            inferred_app="Canais Digitais",
        ),
    ]

    extracted = extract_version_signals(str(tmp_path), resources)
    assert len(extracted.signals) == 2
    products = {(s.resource_identifier, s.product_id, s.current_version) for s in extracted.signals}
    assert ("canaisdb-02", "amazon-rds-postgresql", "13.14") in products
    assert ("Inventario-AWS", "aws-lambda", "python3.8") in products

    # EC2 without snapshot or PLA goes to manual investigation
    assert len(extracted.manual_items) == 1
    assert extracted.manual_items[0].resource_identifier == "i-no-version"
    assert extracted.manual_items[0].playbook_id == "PLAY-MOD-EC2-SSM"


def test_extract_from_pla_os_core_runtime_and_secondary_packages(tmp_path: Path):
    resources = [
        ResourceRecord(
            identifier="i-012345",
            arn="arn:aws:ec2:us-east-1:807445251352:instance/i-012345",
            resource_type="ec2:instance",
            region="us-east-1",
            aws_account="807445251352",
            service="ec2",
            inferred_app="Canais Digitais",
        )
    ]
    rec_openssl = VulnerabilityRecord(
        vulnerability_id="V-1",
        status="Aberta",
        vulnerability_name="OpenSSL 1.1.1k Outdated",
        asset_name="web-01",
        cmdb_asset_name="-",
        hostname="web-01",
        asset_id="i-012345",
        ip="10.0.0.1",
        operating_system="Ubuntu 20.04.6 LTS",
        risk_factor="High",
        score_gv=8.0,
        severity_gv="Alta",
        account_id="807445251352",
        cloud_account="multicanais-dev",
        provider="AWS",
        port="443",
        exposed_asset=True,
        cve="CVE-2024-0001",
        discovered_at="-",
        last_seen_at="-",
        days_open="10",
        sla_associated="-",
        sla_breached=False,
        exploited_via_pentest=False,
        block_eligible=False,
        block_status="-",
        block_deadline="-",
        support_3="-",
        support_3_manager="-",
        tags="-",
        raw_fields={
            "Pacote": "openssl",
            "Versão da aplicacao": "1.1.1k",
            "Solução": "Atualizar OpenSSL para 3.0+",
        },
    )
    rec_curl = VulnerabilityRecord(
        vulnerability_id="V-2",
        status="Aberta",
        vulnerability_name="curl heap overflow",
        asset_name="web-01",
        cmdb_asset_name="-",
        hostname="web-01",
        asset_id="i-012345",
        ip="10.0.0.1",
        operating_system="Ubuntu 20.04.6 LTS",
        risk_factor="Medium",
        score_gv=5.5,
        severity_gv="Média",
        account_id="807445251352",
        cloud_account="multicanais-dev",
        provider="AWS",
        port="443",
        exposed_asset=True,
        cve="CVE-2024-0002",
        discovered_at="-",
        last_seen_at="-",
        days_open="5",
        sla_associated="-",
        sla_breached=False,
        exploited_via_pentest=False,
        block_eligible=False,
        block_status="-",
        block_deadline="-",
        support_3="-",
        support_3_manager="-",
        tags="-",
        raw_fields={
            "Pacote": "libcurl4",
            "Versão da aplicacao": "7.68.0",
            "Solução": "apt-get install --only-upgrade curl",
        },
    )

    vuln_report = VulnerabilityAccountReport(
        account_id="807445251352",
        account_name="multicanais-dev",
        account_display="Conta multicanais-dev (807445251352)",
        metrics=VulnerabilitySummaryMetrics(
            total_vulnerabilities=2,
            open_vulnerabilities=2,
            severity_breakdown={"Alta": 1, "Média": 1},
            sla_breached_count=0,
            exposed_vulnerabilities_count=2,
            pentest_exploited_count=0,
            block_eligible_count=0,
            unique_assets_total=1,
            unique_assets_matched=1,
            unique_assets_unmatched=0,
            unique_assets_orphan=0,
            top_vulnerabilities=[],
            top_services=[],
        ),
        asset_summaries=[],
        correlated_records=[
            CorrelatedVulnerability(
                record=rec_openssl,
                match_status="Ativo no Inventário",
                match_method="asset_id",
                matched_resource_id="i-012345",
                matched_resource_arn=resources[0].arn,
                matched_service="ec2",
                matched_resource_type="ec2:instance",
                matched_region="us-east-1",
                matched_app="Canais Digitais",
            ),
            CorrelatedVulnerability(
                record=rec_curl,
                match_status="Ativo no Inventário",
                match_method="asset_id",
                matched_resource_id="i-012345",
                matched_resource_arn=resources[0].arn,
                matched_service="ec2",
                matched_resource_type="ec2:instance",
                matched_region="us-east-1",
                matched_app="Canais Digitais",
            ),
        ],
        original_headers=[],
    )

    extracted = extract_version_signals(str(tmp_path), resources, vuln_report=vuln_report)
    products = {(s.product_id, s.current_version) for s in extracted.signals}
    assert ("ubuntu", "20.04") in products
    assert ("openssl", "1.1.1k") in products
    # EC2 now has OS confirmed via PLA so it shouldn't be in manual_items
    assert extracted.manual_items == []
    # Secondary OS package goes into os_package_findings
    assert len(extracted.os_package_findings) == 1
    assert extracted.os_package_findings[0].package_name == "libcurl4"
    assert "apt-get" in extracted.os_package_findings[0].pla_solution


def test_extract_additional_snapshots_and_orphan_manual_flags(tmp_path: Path):
    (tmp_path / "broken.json").write_text("{not valid json", encoding="utf-8")
    (tmp_path / "elasticache.json").write_text(
        json.dumps({
            "CacheClusters": [
                {
                    "CacheClusterId": "redis-01",
                    "ARN": "arn:aws:elasticache:us-east-1:123:cluster:redis-01",
                    "Engine": "redis",
                    "EngineVersion": "6.2.6",
                }
            ]
        }),
        encoding="utf-8",
    )
    (tmp_path / "memorydb.json").write_text(
        json.dumps({
            "Clusters": [
                {
                    "Name": "memdb-01",
                    "ARN": "arn:aws:memorydb:us-east-1:123:cluster/memdb-01",
                    "EngineVersion": "7.0",
                }
            ]
        }),
        encoding="utf-8",
    )
    (tmp_path / "eks.json").write_text(
        json.dumps({
            "cluster": {
                "name": "eks-core",
                "arn": "arn:aws:eks:us-east-1:123:cluster/eks-core",
                "version": "1.27",
            }
        }),
        encoding="utf-8",
    )
    (tmp_path / "ssm.json").write_text(
        json.dumps({
            "InstanceInformationList": [
                {
                    "InstanceId": "i-ssm-01",
                    "PlatformName": "Amazon Linux",
                    "PlatformVersion": "2",
                    "ComputerName": "app-01",
                }
            ]
        }),
        encoding="utf-8",
    )
    (tmp_path / "opensearch.json").write_text(
        json.dumps({
            "DomainStatusList": [
                {
                    "DomainName": "logs-os",
                    "ARN": "arn:aws:es:us-east-1:123:domain/logs-os",
                    "EngineVersion": "OpenSearch_2.11",
                }
            ]
        }),
        encoding="utf-8",
    )

    resources = [
        ResourceRecord(
            identifier="i-ssm-01",
            arn="arn:aws:ec2:us-east-1:123:instance/i-ssm-01",
            resource_type="ec2:instance",
            region="us-east-1",
            aws_account="123",
            service="ec2",
        ),
        ResourceRecord(
            identifier="db-orphan",
            arn="arn:aws:rds:us-east-1:123:db:db-orphan",
            resource_type="rds:db",
            region="us-east-1",
            aws_account="123",
            service="rds",
        ),
    ]
    orphan_analysis = OrphanAnalysisResult(
        account_id="123",
        total_candidates=1,
        confirmed_orphans_count=1,
        potential_orphans_count=0,
        total_estimated_monthly_waste_usd=100.0,
        categories_breakdown={
            "Bancos Ociosos": [
                OrphanCandidate(
                    category="Bancos Ociosos",
                    resource_type="rds:db",
                    resource_identifier="db-orphan",
                    resource_name="db-orphan",
                    region="us-east-1",
                    status="Órfão Confirmado",
                    confidence_rationale="0 conexões",
                    estimated_monthly_waste_usd=100.0,
                    playbook_id="PLAY-ORPHAN-RDS",
                )
            ]
        },
        playbooks=[],
    )

    extracted = extract_version_signals(str(tmp_path), resources, orphan_analysis=orphan_analysis)
    products = {(s.resource_identifier, s.product_id, s.current_version) for s in extracted.signals}
    assert ("redis-01", "redis", "6.2.6") in products
    assert ("memdb-01", "redis", "7.0") in products
    assert ("eks-core", "amazon-eks", "1.27") in products
    assert ("i-ssm-01", "amazon-linux", "2") in products
    assert ("logs-os", "opensearch", "OpenSearch_2.11") in products
    assert "broken.json" not in extracted.snapshots_detected

    assert len(extracted.manual_items) == 1
    manual = extracted.manual_items[0]
    assert manual.resource_identifier == "db-orphan"
    assert manual.playbook_id == "PLAY-MOD-RDS"
    assert manual.is_orphan_candidate is True
    assert manual.orphan_status == "Órfão Confirmado"


def _make_vuln_record(
    vuln_id: str,
    vuln_name: str,
    asset_id: str,
    operating_system: str,
    severity_gv: str,
    cve: str,
    raw_fields: dict,
) -> VulnerabilityRecord:
    return VulnerabilityRecord(
        vulnerability_id=vuln_id,
        status="Aberta",
        vulnerability_name=vuln_name,
        asset_name="web-01",
        cmdb_asset_name="-",
        hostname="web-01",
        asset_id=asset_id,
        ip="10.0.0.1",
        operating_system=operating_system,
        risk_factor="High",
        score_gv=7.5,
        severity_gv=severity_gv,
        account_id="807445251352",
        cloud_account="multicanais-dev",
        provider="AWS",
        port="443",
        exposed_asset=True,
        cve=cve,
        discovered_at="-",
        last_seen_at="-",
        days_open="10",
        sla_associated="-",
        sla_breached=False,
        exploited_via_pentest=False,
        block_eligible=False,
        block_status="-",
        block_deadline="-",
        support_3="-",
        support_3_manager="-",
        tags="-",
        raw_fields=raw_fields,
    )


def test_snapshot_cross_account_arn_rejected_even_when_ident_matches(tmp_path: Path):
    snap_dir = tmp_path / "snapshots"
    snap_dir.mkdir()
    (snap_dir / "rds.json").write_text(
        json.dumps({
            "DBInstances": [
                {
                    "DBInstanceIdentifier": "shared-db-name",
                    "DBInstanceArn": "arn:aws:rds:us-east-1:999999999999:db:shared-db-name",
                    "Engine": "postgres",
                    "EngineVersion": "14.9",
                },
                {
                    "DBInstanceIdentifier": "target-db",
                    "DBInstanceArn": "arn:aws:rds:us-east-1:111111111111:db:target-db",
                    "Engine": "mysql",
                    "EngineVersion": "8.0.35",
                },
            ]
        }),
        encoding="utf-8",
    )
    resources = [
        ResourceRecord(
            identifier="shared-db-name",
            arn="arn:aws:rds:us-east-1:111111111111:db:shared-db-name",
            resource_type="rds:db",
            region="us-east-1",
            aws_account="111111111111",
            service="rds",
        ),
        ResourceRecord(
            identifier="target-db",
            arn="arn:aws:rds:us-east-1:111111111111:db:target-db",
            resource_type="rds:db",
            region="us-east-1",
            aws_account="111111111111",
            service="rds",
        ),
    ]

    extracted = extract_version_signals(str(tmp_path), resources)
    assert [(s.resource_identifier, s.product_id, s.current_version) for s in extracted.signals] == [
        ("target-db", "amazon-rds-mysql", "8.0.35")
    ]
    # shared-db-name from target account had no valid same-account snapshot, so it falls to manual
    assert [m.resource_identifier for m in extracted.manual_items] == ["shared-db-name"]


def test_extract_ec2_reservations_snapshot_versioned_and_generic(tmp_path: Path):
    (tmp_path / "ec2_reservations.json").write_text(
        json.dumps({
            "Reservations": [
                {
                    "OwnerId": "111111111111",
                    "Instances": [
                        {
                            "InstanceId": "i-win2019",
                            "PlatformDetails": "Windows Server 2019",
                            "Platform": "windows",
                            "Tags": [{"Key": "Name", "Value": "win-app-01"}],
                        },
                        {
                            "InstanceId": "i-generic-linux",
                            "PlatformDetails": "Linux/UNIX",
                            "Tags": [{"Key": "Name", "Value": "linux-unknown"}],
                        },
                    ],
                },
                {
                    "OwnerId": "999999999999",
                    "Instances": [
                        {
                            "InstanceId": "i-other-account",
                            "PlatformDetails": "Ubuntu 22.04",
                        }
                    ],
                },
            ]
        }),
        encoding="utf-8",
    )
    resources = [
        ResourceRecord(
            identifier="i-win2019",
            arn="arn:aws:ec2:us-east-1:111111111111:instance/i-win2019",
            resource_type="ec2:instance",
            region="us-east-1",
            aws_account="111111111111",
            service="ec2",
        ),
        ResourceRecord(
            identifier="i-generic-linux",
            arn="arn:aws:ec2:us-east-1:111111111111:instance/i-generic-linux",
            resource_type="ec2:instance",
            region="us-east-1",
            aws_account="111111111111",
            service="ec2",
        ),
    ]

    extracted = extract_version_signals(str(tmp_path), resources)
    assert len(extracted.signals) == 1
    sig = extracted.signals[0]
    assert sig.resource_identifier == "i-win2019"
    assert sig.product_id == "windows-server"
    assert sig.current_version == "2019"
    assert sig.layer == "Sistema Operacional"
    # Generic Linux/UNIX falls through to manual investigation
    assert [m.resource_identifier for m in extracted.manual_items] == ["i-generic-linux"]


def test_pla_aggregates_cve_count_and_max_severity_per_signal(tmp_path: Path):
    resources = [
        ResourceRecord(
            identifier="i-012345",
            arn="arn:aws:ec2:us-east-1:807445251352:instance/i-012345",
            resource_type="ec2:instance",
            region="us-east-1",
            aws_account="807445251352",
            service="ec2",
        )
    ]
    records = [
        _make_vuln_record(
            "V-1", "OpenSSL CVE-2024-1001", "i-012345", "Ubuntu 20.04.6 LTS", "Média", "CVE-2024-1001",
            {"Pacote": "openssl", "Versão da aplicacao": "1.1.1k", "Solução": "Atualizar"},
        ),
        _make_vuln_record(
            "V-2", "OpenSSL CVE-2024-1002", "i-012345", "Ubuntu 20.04.6 LTS", "Crítica", "CVE-2024-1002",
            {"Pacote": "openssl", "Versão da aplicacao": "1.1.1k", "Solução": "Atualizar"},
        ),
        _make_vuln_record(
            "V-3", "OpenSSL duplicate CVE", "i-012345", "Ubuntu 20.04.6 LTS", "Baixa", "CVE-2024-1002",
            {"Pacote": "openssl", "Versão da aplicacao": "1.1.1k", "Solução": "Atualizar"},
        ),
    ]
    vuln_report = VulnerabilityAccountReport(
        account_id="807445251352",
        account_name="multicanais-dev",
        account_display="Conta multicanais-dev (807445251352)",
        metrics=VulnerabilitySummaryMetrics(
            total_vulnerabilities=3, open_vulnerabilities=3, severity_breakdown={},
            sla_breached_count=0, exposed_vulnerabilities_count=3, pentest_exploited_count=0,
            block_eligible_count=0, unique_assets_total=1, unique_assets_matched=1,
            unique_assets_unmatched=0, unique_assets_orphan=0, top_vulnerabilities=[], top_services=[],
        ),
        asset_summaries=[],
        correlated_records=[
            CorrelatedVulnerability(
                record=r, match_status="Ativo no Inventário", match_method="asset_id",
                matched_resource_id="i-012345", matched_resource_arn=resources[0].arn,
                matched_service="ec2", matched_resource_type="ec2:instance",
                matched_region="us-east-1", matched_app="Canais Digitais",
            )
            for r in records
        ],
        original_headers=[],
    )

    extracted = extract_version_signals(str(tmp_path), resources, vuln_report=vuln_report)
    by_prod = {s.product_id: s for s in extracted.signals}
    assert by_prod["ubuntu"].cve_count == 2
    assert by_prod["ubuntu"].max_severity == "Crítica"
    assert by_prod["openssl"].cve_count == 2
    assert by_prod["openssl"].max_severity == "Crítica"


def test_pla_avoids_subpackage_and_cve_year_misclassification(tmp_path: Path):
    resources = [
        ResourceRecord(
            identifier="i-app-01",
            arn="arn:aws:ec2:us-east-1:807445251352:instance/i-app-01",
            resource_type="ec2:instance",
            region="us-east-1",
            aws_account="807445251352",
            service="ec2",
        )
    ]
    records = [
        _make_vuln_record(
            "V-1", "Python urllib3 CRLF injection", "i-app-01", "-", "Alta", "CVE-2024-37891",
            {"Pacote": "python3-urllib3", "Versão da aplicacao": "1.26.5", "Solução": "apt upgrade"},
        ),
        _make_vuln_record(
            "V-2", "PHP curl extension flaw", "i-app-01", "-", "Média", "CVE-2024-2756",
            {"Pacote": "php8.1-curl", "Versão da aplicacao": "8.1.2", "Solução": "apt upgrade"},
        ),
        _make_vuln_record(
            "V-3", "Node.js undici SSRF", "i-app-01", "-", "Média", "CVE-2024-30260",
            {"Pacote": "nodejs-undici", "Versão da aplicacao": "5.28.3", "Solução": "npm update"},
        ),
        _make_vuln_record(
            "V-4", "OpenSSL vulnerability CVE-2024-1234", "i-app-01", "-", "Alta", "CVE-2024-1234",
            {"Pacote": "openssl", "Versão da aplicacao": "-", "Evidência": "port 443", "Solução": "upgrade"},
        ),
        _make_vuln_record(
            "V-5", "Python 3.11 runtime", "i-app-01", "-", "Alta", "CVE-2024-9999",
            {"Pacote": "python3.11", "Versão da aplicacao": "3.11.4", "Solução": "upgrade"},
        ),
        _make_vuln_record(
            "V-6", "PHP 8.1 FPM", "i-app-01", "-", "Alta", "CVE-2024-8888",
            {"Pacote": "php8.1-fpm", "Versão da aplicacao": "8.1.27", "Solução": "upgrade"},
        ),
    ]
    vuln_report = VulnerabilityAccountReport(
        account_id="807445251352",
        account_name="multicanais-dev",
        account_display="Conta multicanais-dev (807445251352)",
        metrics=VulnerabilitySummaryMetrics(
            total_vulnerabilities=len(records), open_vulnerabilities=len(records), severity_breakdown={},
            sla_breached_count=0, exposed_vulnerabilities_count=len(records), pentest_exploited_count=0,
            block_eligible_count=0, unique_assets_total=1, unique_assets_matched=1,
            unique_assets_unmatched=0, unique_assets_orphan=0, top_vulnerabilities=[], top_services=[],
        ),
        asset_summaries=[],
        correlated_records=[
            CorrelatedVulnerability(
                record=r, match_status="Ativo no Inventário", match_method="asset_id",
                matched_resource_id="i-app-01", matched_resource_arn=resources[0].arn,
                matched_service="ec2", matched_resource_type="ec2:instance",
                matched_region="us-east-1", matched_app="Canais Digitais",
            )
            for r in records
        ],
        original_headers=[],
    )

    extracted = extract_version_signals(str(tmp_path), resources, vuln_report=vuln_report)
    products = {(s.product_id, s.current_version) for s in extracted.signals}
    assert ("python", "3.11.4") in products
    assert ("php", "8.1.27") in products
    # CVE-2024-1234 and port 443 must NOT become openssl version "2024" or "443"
    assert not any(s.product_id == "openssl" for s in extracted.signals)

    pkg_names = {p.package_name for p in extracted.os_package_findings}
    assert {"python3-urllib3", "php8.1-curl", "nodejs-undici", "openssl"} == pkg_names


def test_malformed_non_dict_snapshot_list_items_skipped_cleanly(tmp_path: Path):
    snap_dir = tmp_path / "snapshots"
    snap_dir.mkdir()
    (snap_dir / "rds.json").write_text(
        json.dumps({
            "DBInstances": [
                None,
                "bad",
                123,
                {
                    "DBInstanceIdentifier": "valid-db",
                    "DBInstanceArn": "arn:aws:rds:us-east-1:111111111111:db:valid-db",
                    "Engine": "postgres",
                    "EngineVersion": "16.3",
                },
            ]
        }),
        encoding="utf-8",
    )
    resources = [
        ResourceRecord(
            identifier="valid-db",
            arn="arn:aws:rds:us-east-1:111111111111:db:valid-db",
            resource_type="rds:db",
            region="us-east-1",
            aws_account="111111111111",
            service="rds",
        )
    ]

    extracted = extract_version_signals(str(tmp_path), resources)
    assert len(extracted.signals) == 1
    assert extracted.signals[0].resource_identifier == "valid-db"
    assert extracted.signals[0].product_id == "amazon-rds-postgresql"
    assert extracted.signals[0].current_version == "16.3"


def test_snapshot_target_accounts_strips_whitespace(tmp_path: Path):
    snap_dir = tmp_path / "snapshots"
    snap_dir.mkdir()
    (snap_dir / "rds.json").write_text(
        json.dumps({
            "DBInstances": [
                {
                    "DBInstanceIdentifier": "db-trimmed",
                    "DBInstanceArn": "arn:aws:rds:us-east-1:111111111111:db:db-trimmed",
                    "Engine": "postgres",
                    "EngineVersion": "16.3",
                }
            ]
        }),
        encoding="utf-8",
    )
    resources = [
        ResourceRecord(
            identifier="db-trimmed",
            arn="arn:aws:rds:us-east-1:111111111111:db:db-trimmed",
            resource_type="rds:db",
            region="us-east-1",
            aws_account=" 111111111111 ",
            service="rds",
        )
    ]

    extracted = extract_version_signals(str(tmp_path), resources)
    assert len(extracted.signals) == 1
    assert extracted.signals[0].resource_identifier == "db-trimmed"
