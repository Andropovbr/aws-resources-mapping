import json
from pathlib import Path
import re
from typing import Dict, List, Optional, Set, Tuple

from src.models import OrphanAnalysisResult, ResourceRecord
from src.modernization_models import (
    ExtractedVersionSignal,
    ManualInvestigationItem,
    OsPackageFinding,
    TechPolicyConfig,
    VersionExtractionResult,
)
from src.vulnerability_models import VulnerabilityAccountReport, severity_rank

PRODUCT_DISPLAY_NAMES: Dict[str, str] = {
    "amazon-rds-postgresql": "Amazon RDS PostgreSQL",
    "amazon-rds-mysql": "Amazon RDS MySQL",
    "amazon-rds-mariadb": "Amazon RDS MariaDB",
    "aws-lambda": "AWS Lambda Runtime",
    "amazon-eks": "Amazon EKS (Kubernetes)",
    "redis": "Redis (ElastiCache / MemoryDB)",
    "ubuntu": "Ubuntu Linux",
    "amazon-linux": "Amazon Linux",
    "rhel": "Red Hat Enterprise Linux",
    "windows-server": "Microsoft Windows Server",
    "python": "Python",
    "nodejs": "Node.js",
    "java": "Java (JDK/JRE)",
    "dotnet": ".NET",
    "php": "PHP",
    "nginx": "NGINX",
    "openssl": "OpenSSL",
    "postgresql": "PostgreSQL",
    "mysql": "MySQL",
}

SENSITIVE_RESOURCE_PLAYBOOK: Dict[str, Tuple[str, str]] = {
    "rds:db": ("PLAY-MOD-RDS", "Instância RDS sem Engine/Versão no CSV"),
    "rds:cluster": ("PLAY-MOD-RDS", "Cluster RDS/Aurora sem Engine/Versão no CSV"),
    "lambda:function": ("PLAY-MOD-LAMBDA", "Função Lambda sem Runtime no CSV"),
    "ec2:instance": ("PLAY-MOD-EC2-SSM", "Instância EC2 sem SO/AMI identificado via SSM ou PLA"),
    "elasticache:cluster": ("PLAY-MOD-CACHE", "Cluster ElastiCache sem versão de Engine no CSV"),
    "elasticache:replicationgroup": ("PLAY-MOD-CACHE", "Replication Group ElastiCache sem versão no CSV"),
    "memorydb:cluster": ("PLAY-MOD-CACHE", "Cluster MemoryDB sem versão de Engine no CSV"),
    "eks:cluster": ("PLAY-MOD-EKS", "Cluster EKS sem versão Kubernetes no CSV"),
    "es:domain": ("PLAY-MOD-OPENSEARCH", "Domínio OpenSearch/Elasticsearch sem EngineVersion no CSV"),
    "opensearch:domain": ("PLAY-MOD-OPENSEARCH", "Domínio OpenSearch sem EngineVersion no CSV"),
    "ecs:cluster": ("PLAY-MOD-OS-INTERNO", "Cluster ECS sem versão de plataforma/imagens no CSV"),
}

_CORE_PACKAGE_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("openssl", re.compile(r"\bopenssl\b", re.IGNORECASE)),
    ("python", re.compile(r"\bpython3?(?:\.\d+)?\b", re.IGNORECASE)),
    ("nodejs", re.compile(r"\bnode(?:\.?js)?\b", re.IGNORECASE)),
    ("java", re.compile(r"\b(?:openjdk|java|jdk|jre)\b", re.IGNORECASE)),
    ("dotnet", re.compile(r"\b(?:dotnet|\.net)\b", re.IGNORECASE)),
    ("php", re.compile(r"\bphp\d*(?:\.\d+)?\b", re.IGNORECASE)),
    ("nginx", re.compile(r"\bnginx\b", re.IGNORECASE)),
    ("postgresql", re.compile(r"\bpostgres(?:ql)?\b", re.IGNORECASE)),
    ("mysql", re.compile(r"\bmysql\b", re.IGNORECASE)),
    ("redis", re.compile(r"\bredis\b", re.IGNORECASE)),
]


def normalize_os_string(
    raw_os: str,
    policy: Optional[TechPolicyConfig] = None,
) -> Optional[Tuple[str, str]]:
    """Normalize a raw operating system string into (product_id, cycle)."""
    text = (raw_os or "").strip()
    if not text or text == "-":
        return None
    low = text.lower()

    if "ubuntu" in low:
        m = re.search(r"(\d{2}\.\d{2})", low)
        if m:
            return ("ubuntu", m.group(1))
    if "amazon linux" in low or "amzn" in low:
        if "2023" in low:
            return ("amazon-linux", "2023")
        if re.search(r"\b2\b|amzn2", low):
            return ("amazon-linux", "2")
        if "2018" in low or re.search(r"\b1\b", low):
            return ("amazon-linux", "1")
    if "red hat" in low or "rhel" in low:
        m = re.search(r"\b(7|8|9)(?:\.\d+)?\b", low)
        if m:
            return ("rhel", m.group(1))
    if "windows server" in low:
        if "2012 r2" in low or "2012-r2" in low:
            return ("windows-server", "2012-r2")
        m = re.search(r"(2025|2022|2019|2016|2012)", low)
        if m:
            return ("windows-server", m.group(1))

    if policy and policy.product_aliases:
        for alias, pid in policy.product_aliases.items():
            if alias.lower() in low:
                m = re.search(r"(\d+(?:\.\d+)?)", low)
                if m:
                    return (pid, m.group(1))
    return None


def _extract_version_number(text: str) -> str:
    m = re.search(r"(\d+(?:\.\d+)+[a-z]?|\d+)", text or "", re.IGNORECASE)
    return m.group(1) if m else ""


def _detect_core_software_from_pla(
    pkg: str,
    app_ver: str,
    vuln_name: str,
    evidence: str,
) -> Optional[Tuple[str, str]]:
    haystack = " ".join(p for p in (pkg, vuln_name) if p and p != "-")
    for product_id, pat in _CORE_PACKAGE_PATTERNS:
        if pat.search(haystack):
            ver = (
                _extract_version_number(app_ver)
                or _extract_version_number(vuln_name)
                or _extract_version_number(evidence)
            )
            if ver:
                return (product_id, ver)
    return None


def _build_resource_lookup(resources: List[ResourceRecord]) -> Dict[str, ResourceRecord]:
    lookup: Dict[str, ResourceRecord] = {}
    for r in resources:
        if r.arn:
            lookup[r.arn.lower()] = r
            if "/" in r.arn:
                lookup[r.arn.split("/")[-1].lower()] = r
        if r.identifier:
            lookup[r.identifier.lower()] = r
        if r.resource_name and r.resource_name != "-":
            lookup[r.resource_name.lower()] = r
    return lookup


def _match_resource(lookup: Dict[str, ResourceRecord], *keys: str) -> Optional[ResourceRecord]:
    for key in keys:
        if key and key != "-" and key.lower() in lookup:
            return lookup[key.lower()]
    return None


def _discover_snapshot_files(input_dir: str) -> List[Path]:
    root = Path(input_dir)
    files: List[Path] = []
    snap_dir = root / "snapshots"
    if snap_dir.is_dir():
        files.extend(sorted(snap_dir.glob("*.json")))
    files.extend(sorted(root.glob("*.json")))
    return files


def _map_rds_engine(engine: str) -> str:
    low = (engine or "").lower()
    if "postgres" in low:
        return "amazon-rds-postgresql"
    if "mariadb" in low:
        return "amazon-rds-mariadb"
    if "mysql" in low:
        return "amazon-rds-mysql"
    return f"rds-{low}" if low else "rds"


def _make_snapshot_signal(
    res: Optional[ResourceRecord],
    ident: str,
    arn: str,
    fallback_name: str,
    aws_service: str,
    resource_type: str,
    layer: str,
    product_id: str,
    current_version: str,
    raw_version_text: str,
    version_source: str,
    product_display: Optional[str] = None,
) -> ExtractedVersionSignal:
    return ExtractedVersionSignal(
        resource_identifier=res.identifier if res else ident,
        resource_arn=res.arn if res else arn,
        resource_name=res.resource_name if res else fallback_name,
        aws_service=aws_service,
        resource_type=resource_type,
        region=res.region if res else "-",
        inferred_app=res.inferred_app if res else "Não Identificado",
        layer=layer,
        product_id=product_id,
        product_display=product_display or PRODUCT_DISPLAY_NAMES.get(product_id, product_id),
        current_version=current_version,
        raw_version_text=raw_version_text,
        version_source=version_source,
        matched_to_inventory=res is not None,
    )


def _parse_snapshot_file(
    file_path: Path,
    lookup: Dict[str, ResourceRecord],
    policy: Optional[TechPolicyConfig],
) -> List[ExtractedVersionSignal]:
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(data, dict):
        return []

    signals: List[ExtractedVersionSignal] = []
    aws_source = f"Snapshot AWS ({file_path.name})"

    if isinstance(data.get("DBInstances"), list):
        for db in data["DBInstances"]:
            ident = str(db.get("DBInstanceIdentifier") or "-")
            arn = str(db.get("DBInstanceArn") or "-")
            engine = str(db.get("Engine") or "")
            ver = str(db.get("EngineVersion") or "")
            if not ver:
                continue
            pid = _map_rds_engine(engine)
            res = _match_resource(lookup, arn, ident)
            signals.append(
                _make_snapshot_signal(
                    res, ident, arn, ident, "rds", "rds:db",
                    "Serviço Gerenciado AWS", pid, ver, f"{engine} {ver}".strip(), aws_source,
                )
            )

    if isinstance(data.get("Functions"), list):
        for fn in data["Functions"]:
            name = str(fn.get("FunctionName") or "-")
            arn = str(fn.get("FunctionArn") or "-")
            runtime = str(fn.get("Runtime") or "")
            if not runtime:
                continue
            res = _match_resource(lookup, arn, name)
            signals.append(
                _make_snapshot_signal(
                    res, name, arn, name, "lambda", "lambda:function",
                    "Serviço Gerenciado AWS", "aws-lambda", runtime.lower(), runtime, aws_source,
                )
            )

    if isinstance(data.get("CacheClusters"), list):
        for cc in data["CacheClusters"]:
            ident = str(cc.get("CacheClusterId") or "-")
            arn = str(cc.get("ARN") or "-")
            engine = str(cc.get("Engine") or "redis").lower()
            ver = str(cc.get("EngineVersion") or "")
            if not ver:
                continue
            pid = "redis" if "redis" in engine or "valkey" in engine else engine
            res = _match_resource(lookup, arn, ident)
            signals.append(
                _make_snapshot_signal(
                    res, ident, arn, ident, "elasticache", "elasticache:cluster",
                    "Serviço Gerenciado AWS", pid, ver, f"{engine} {ver}", aws_source,
                )
            )

    if isinstance(data.get("Clusters"), list):
        for cl in data["Clusters"]:
            ident = str(cl.get("Name") or "-")
            arn = str(cl.get("ARN") or "-")
            ver = str(cl.get("EngineVersion") or "")
            if not ver:
                continue
            res = _match_resource(lookup, arn, ident)
            signals.append(
                _make_snapshot_signal(
                    res, ident, arn, ident, "memorydb", "memorydb:cluster",
                    "Serviço Gerenciado AWS", "redis", ver, f"MemoryDB Redis {ver}", aws_source,
                )
            )

    if isinstance(data.get("cluster"), dict) and "version" in data["cluster"]:
        cl = data["cluster"]
        name = str(cl.get("name") or "-")
        arn = str(cl.get("arn") or "-")
        ver = str(cl.get("version") or "")
        if ver:
            res = _match_resource(lookup, arn, name)
            signals.append(
                _make_snapshot_signal(
                    res, name, arn, name, "eks", "eks:cluster",
                    "Serviço Gerenciado AWS", "amazon-eks", ver, f"EKS {ver}", aws_source,
                )
            )

    if isinstance(data.get("InstanceInformationList"), list):
        for inst in data["InstanceInformationList"]:
            iid = str(inst.get("InstanceId") or "-")
            pname = str(inst.get("PlatformName") or "")
            pver = str(inst.get("PlatformVersion") or "")
            raw_os = f"{pname} {pver}".strip()
            norm = normalize_os_string(raw_os, policy)
            if not norm:
                continue
            pid, cycle = norm
            res = _match_resource(lookup, iid)
            signals.append(
                _make_snapshot_signal(
                    res, iid, "-", str(inst.get("ComputerName") or iid), "ec2", "ec2:instance",
                    "Sistema Operacional", pid, pver or cycle, raw_os, f"Snapshot SSM ({file_path.name})",
                )
            )

    if isinstance(data.get("DomainStatusList"), list):
        for dom in data["DomainStatusList"]:
            name = str(dom.get("DomainName") or "-")
            arn = str(dom.get("ARN") or "-")
            ver = str(dom.get("EngineVersion") or "")
            if not ver:
                continue
            res = _match_resource(lookup, arn, name)
            signals.append(
                _make_snapshot_signal(
                    res, name, arn, name, "opensearch", "opensearch:domain",
                    "Serviço Gerenciado AWS", "opensearch", ver, ver, aws_source,
                    product_display="Amazon OpenSearch / Elasticsearch",
                )
            )

    return signals


def extract_version_signals(
    input_dir: str,
    resources: List[ResourceRecord],
    vuln_report: Optional[VulnerabilityAccountReport] = None,
    orphan_analysis: Optional[OrphanAnalysisResult] = None,
    policy: Optional[TechPolicyConfig] = None,
) -> VersionExtractionResult:
    """Extract version signals from AWS CLI snapshots, PLA vulnerability records, and CSV gaps."""
    lookup = _build_resource_lookup(resources)
    orphan_status_map: Dict[str, str] = {}
    if orphan_analysis:
        for cands in orphan_analysis.categories_breakdown.values():
            for cand in cands:
                orphan_status_map[cand.resource_identifier.lower()] = cand.status

    signals: List[ExtractedVersionSignal] = []
    covered_identifiers: Set[str] = set()
    snapshots_detected: List[str] = []

    for snap_path in _discover_snapshot_files(input_dir):
        snap_signals = _parse_snapshot_file(snap_path, lookup, policy)
        if snap_signals:
            snapshots_detected.append(snap_path.name)
            for sig in snap_signals:
                signals.append(sig)
                covered_identifiers.add(sig.resource_identifier.lower())

    # PLA extraction
    seen_signal_keys: Set[Tuple[str, str, str]] = {
        (s.resource_identifier.lower(), s.product_id, s.current_version) for s in signals
    }
    pkg_groups: Dict[Tuple[str, str], OsPackageFinding] = {}

    if vuln_report:
        for cv in vuln_report.correlated_records:
            rec = cv.record
            res_id = (
                cv.matched_resource_id
                if cv.matched_resource_id != "-"
                else (rec.asset_id if rec.asset_id != "-" else rec.asset_name)
            )
            res_arn = cv.matched_resource_arn if cv.matched_resource_arn != "-" else "-"
            res_svc = cv.matched_service if cv.matched_service != "-" else "ec2"
            res_type = cv.matched_resource_type if cv.matched_resource_type != "-" else "ec2:instance"
            res_reg = cv.matched_region if cv.matched_region != "-" else "-"
            res_app = cv.matched_app if cv.matched_app != "-" else "Não Identificado"
            matched = cv.match_status == "Ativo no Inventário"
            cve_inc = 1 if rec.cve != "-" else 0

            norm_os = normalize_os_string(rec.operating_system, policy)
            if norm_os:
                pid, os_ver = norm_os
                key = (res_id.lower(), pid, os_ver)
                if key not in seen_signal_keys:
                    seen_signal_keys.add(key)
                    signals.append(
                        ExtractedVersionSignal(
                            resource_identifier=res_id,
                            resource_arn=res_arn,
                            resource_name=rec.asset_name,
                            aws_service=res_svc,
                            resource_type=res_type,
                            region=res_reg,
                            inferred_app=res_app,
                            layer="Sistema Operacional",
                            product_id=pid,
                            product_display=PRODUCT_DISPLAY_NAMES.get(pid, pid),
                            current_version=os_ver,
                            raw_version_text=rec.operating_system,
                            version_source="PLA (Sistema Operacional)",
                            matched_to_inventory=matched,
                            cve_count=cve_inc,
                            max_severity=rec.severity_gv,
                        )
                    )
                covered_identifiers.add(res_id.lower())

            pkg = rec.raw_fields.get("Pacote", "").strip()
            app_ver = rec.raw_fields.get("Versão da aplicacao", "").strip()
            evidence = rec.raw_fields.get("Evidência", "").strip()
            solution = rec.raw_fields.get("Solução", "").strip() or "-"

            core_match = _detect_core_software_from_pla(pkg, app_ver, rec.vulnerability_name, evidence)
            if core_match:
                pid, sw_ver = core_match
                key = (res_id.lower(), pid, sw_ver)
                if key not in seen_signal_keys:
                    seen_signal_keys.add(key)
                    signals.append(
                        ExtractedVersionSignal(
                            resource_identifier=res_id,
                            resource_arn=res_arn,
                            resource_name=rec.asset_name,
                            aws_service=res_svc,
                            resource_type=res_type,
                            region=res_reg,
                            inferred_app=res_app,
                            layer="Runtime / Middleware",
                            product_id=pid,
                            product_display=PRODUCT_DISPLAY_NAMES.get(pid, pid),
                            current_version=sw_ver,
                            raw_version_text=f"{pkg or rec.vulnerability_name} {sw_ver}".strip(),
                            version_source="PLA (Pacote / Aplicação)",
                            matched_to_inventory=matched,
                            cve_count=cve_inc,
                            max_severity=rec.severity_gv,
                        )
                    )
                covered_identifiers.add(res_id.lower())
            elif pkg and pkg != "-":
                gkey = (res_id.lower(), pkg.lower())
                if gkey not in pkg_groups:
                    pkg_groups[gkey] = OsPackageFinding(
                        asset_key=res_id,
                        asset_display_name=rec.asset_name if rec.asset_name != "-" else res_id,
                        operating_system=rec.operating_system,
                        package_name=pkg,
                        detected_version=app_ver or "-",
                        cve_count=0,
                        cves=[],
                        max_severity=rec.severity_gv,
                        pla_solution=solution,
                    )
                grp = pkg_groups[gkey]
                if rec.cve and rec.cve != "-" and rec.cve not in grp.cves:
                    grp.cves.append(rec.cve)
                grp.cve_count += 1
                if severity_rank(rec.severity_gv) > severity_rank(grp.max_severity):
                    grp.max_severity = rec.severity_gv

    manual_items: List[ManualInvestigationItem] = []
    for res in resources:
        rtype = res.resource_type.lower()
        if rtype in SENSITIVE_RESOURCE_PLAYBOOK and res.identifier.lower() not in covered_identifiers:
            pb_id, reason = SENSITIVE_RESOURCE_PLAYBOOK[rtype]
            ostatus = orphan_status_map.get(res.identifier.lower(), "-")
            manual_items.append(
                ManualInvestigationItem(
                    resource_identifier=res.identifier,
                    resource_arn=res.arn,
                    resource_name=res.resource_name,
                    aws_service=res.service,
                    resource_type=res.resource_type,
                    region=res.region,
                    inferred_app=res.inferred_app,
                    reason=reason,
                    playbook_id=pb_id,
                    is_orphan_candidate=ostatus != "-",
                    orphan_status=ostatus,
                )
            )

    return VersionExtractionResult(
        signals=signals,
        os_package_findings=list(pkg_groups.values()),
        manual_items=manual_items,
        snapshots_detected=snapshots_detected,
    )
