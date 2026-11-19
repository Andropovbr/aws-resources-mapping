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

_ARN_ACCOUNT_RE = re.compile(r"arn:aws[^:]*:[^:]+:[^:]*:(\d{12}):")
_ACCOUNT_ID_RE = re.compile(r"^\d{12}$")
_CVE_TOKEN_RE = re.compile(r"\bCVE-\d{4}-\d+\b", re.IGNORECASE)

_CORE_PACKAGE_EXACT_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("openssl", re.compile(r"^openssl(?:\d+(?:\.\d+)*)?$", re.IGNORECASE)),
    ("python", re.compile(r"^python(?:\d+(?:\.\d+)*)?(?:-(?:minimal|full))?$", re.IGNORECASE)),
    ("nodejs", re.compile(r"^node(?:\.?js)?(?:\d+)?$", re.IGNORECASE)),
    (
        "java",
        re.compile(
            r"^(?:openjdk(?:-\d+(?:-(?:jdk|jre)(?:-headless)?)?)?|java(?:-\d+(?:\.\d+)*-openjdk(?:-headless)?)?|jdk(?:-\d+)?|jre(?:-\d+)?)$",
            re.IGNORECASE,
        ),
    ),
    (
        "dotnet",
        re.compile(
            r"^(?:dotnet|\.net)(?:-(?:runtime|sdk|aspnetcore-runtime|host)(?:-\d+(?:\.\d+)*)?)?$",
            re.IGNORECASE,
        ),
    ),
    ("php", re.compile(r"^php(?:\d+(?:\.\d+)*)?(?:-(?:cli|fpm|cgi|common))?$", re.IGNORECASE)),
    ("nginx", re.compile(r"^nginx(?:-(?:core|full|light|extras))?$", re.IGNORECASE)),
    (
        "postgresql",
        re.compile(r"^postgres(?:ql)?(?:-?\d+(?:\.\d+)?)?(?:-(?:server|client|contrib))?$", re.IGNORECASE),
    ),
    (
        "mysql",
        re.compile(r"^mysql(?:\d+)?(?:-(?:community-)?(?:server|client))?(?:-\d+(?:\.\d+)?)?$", re.IGNORECASE),
    ),
    ("redis", re.compile(r"^redis(?:\d+)?(?:-(?:server|tools))?$", re.IGNORECASE)),
]

_CORE_VULN_PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("openssl", re.compile(r"\bopenssl\b(?![-_][a-z])", re.IGNORECASE)),
    ("python", re.compile(r"\bpython3?(?:\.\d+)?\b(?![-_](?!minimal\b|full\b)[a-z])", re.IGNORECASE)),
    ("nodejs", re.compile(r"\bnode(?:\.?js)?\b(?![-_][a-z])", re.IGNORECASE)),
    ("java", re.compile(r"\b(?:openjdk|java|jdk|jre)\b", re.IGNORECASE)),
    ("dotnet", re.compile(r"\b(?:dotnet|\.net)\b", re.IGNORECASE)),
    ("php", re.compile(r"\bphp\d*(?:\.\d+)?\b(?![-_](?!cli\b|fpm\b|cgi\b|common\b)[a-z])", re.IGNORECASE)),
    ("nginx", re.compile(r"\bnginx\b(?![-_](?!core\b|full\b|light\b|extras\b)[a-z])", re.IGNORECASE)),
    ("postgresql", re.compile(r"\bpostgres(?:ql)?\b(?![-_](?!server\b|client\b|contrib\b)[a-z])", re.IGNORECASE)),
    ("mysql", re.compile(r"\bmysql\b(?![-_](?!server\b|client\b|community\b)[a-z])", re.IGNORECASE)),
    ("redis", re.compile(r"\bredis\b(?![-_](?!server\b|tools\b)[a-z])", re.IGNORECASE)),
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


def _extract_version_number(text: str, prefer_dotted_only: bool = False) -> str:
    cleaned = _CVE_TOKEN_RE.sub(" ", text or "")
    m_dotted = re.search(r"(\d+(?:\.\d+)+[a-z]?)", cleaned, re.IGNORECASE)
    if m_dotted:
        return m_dotted.group(1)
    if prefer_dotted_only:
        return ""
    m_single = re.search(r"(\d+)", cleaned)
    return m_single.group(1) if m_single else ""


def _detect_core_software_from_pla(
    pkg: str,
    app_ver: str,
    vuln_name: str,
    evidence: str,
) -> Optional[Tuple[str, str]]:
    pkg_clean = (pkg or "").strip()
    matched_product: Optional[str] = None

    if pkg_clean and pkg_clean != "-":
        # Classify strictly by package name so hyphenated OS subpackages
        # (e.g. python3-urllib3, php8.1-curl, nodejs-undici) go to OsPackageFinding.
        for product_id, pat in _CORE_PACKAGE_EXACT_PATTERNS:
            if pat.search(pkg_clean):
                matched_product = product_id
                break
    elif vuln_name and vuln_name != "-":
        for product_id, pat in _CORE_VULN_PATTERNS:
            if pat.search(vuln_name):
                matched_product = product_id
                break

    if not matched_product:
        return None

    ver = (
        _extract_version_number(app_ver)
        or _extract_version_number(vuln_name, prefer_dotted_only=True)
        or _extract_version_number(evidence, prefer_dotted_only=True)
    )
    if ver:
        return (matched_product, ver)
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


def _is_allowed_snapshot_account(
    arn: str,
    target_accounts: Set[str],
    owner_id: str = "",
) -> bool:
    if not target_accounts:
        return True
    if owner_id and _ACCOUNT_ID_RE.match(owner_id.strip()) and owner_id.strip() not in target_accounts:
        return False
    m = _ARN_ACCOUNT_RE.search(arn or "")
    if m and m.group(1) not in target_accounts:
        return False
    return True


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


def _extract_ec2_reservation_os(
    inst: Dict[str, object],
    policy: Optional[TechPolicyConfig],
) -> Optional[Tuple[str, str, str]]:
    candidates: List[str] = []
    for key in ("PlatformDetails", "Platform"):
        val = str(inst.get(key) or "").strip()
        if val:
            candidates.append(val)

    tags = inst.get("Tags")
    if isinstance(tags, list):
        for tag in tags:
            if not isinstance(tag, dict):
                continue
            tkey = str(tag.get("Key") or "").strip().lower()
            tval = str(tag.get("Value") or "").strip()
            if tkey in {"os", "operating_system", "operatingsystem", "sistema operacional", "platform"} and tval:
                candidates.append(tval)

    for raw_os in candidates:
        norm = normalize_os_string(raw_os, policy)
        if norm:
            return (norm[0], norm[1], raw_os)
    return None


def _extract_ec2_instance_name(inst: Dict[str, object], fallback: str) -> str:
    tags = inst.get("Tags")
    if isinstance(tags, list):
        for tag in tags:
            if isinstance(tag, dict) and str(tag.get("Key") or "") == "Name":
                val = str(tag.get("Value") or "").strip()
                if val:
                    return val
    return fallback


def _parse_snapshot_file(
    file_path: Path,
    lookup: Dict[str, ResourceRecord],
    policy: Optional[TechPolicyConfig],
    target_accounts: Optional[Set[str]] = None,
) -> List[ExtractedVersionSignal]:
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except Exception:
        return []
    if not isinstance(data, dict):
        return []

    accounts = target_accounts or set()
    signals: List[ExtractedVersionSignal] = []
    aws_source = f"Snapshot AWS ({file_path.name})"

    if isinstance(data.get("DBInstances"), list):
        for db in data["DBInstances"]:
            if not isinstance(db, dict):
                continue
            ident = str(db.get("DBInstanceIdentifier") or "-")
            arn = str(db.get("DBInstanceArn") or "-")
            if not _is_allowed_snapshot_account(arn, accounts):
                continue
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
            if not isinstance(fn, dict):
                continue
            name = str(fn.get("FunctionName") or "-")
            arn = str(fn.get("FunctionArn") or "-")
            if not _is_allowed_snapshot_account(arn, accounts):
                continue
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
            if not isinstance(cc, dict):
                continue
            ident = str(cc.get("CacheClusterId") or "-")
            arn = str(cc.get("ARN") or "-")
            if not _is_allowed_snapshot_account(arn, accounts):
                continue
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
            if not isinstance(cl, dict):
                continue
            ident = str(cl.get("Name") or "-")
            arn = str(cl.get("ARN") or "-")
            if not _is_allowed_snapshot_account(arn, accounts):
                continue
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
        if ver and _is_allowed_snapshot_account(arn, accounts):
            res = _match_resource(lookup, arn, name)
            signals.append(
                _make_snapshot_signal(
                    res, name, arn, name, "eks", "eks:cluster",
                    "Serviço Gerenciado AWS", "amazon-eks", ver, f"EKS {ver}", aws_source,
                )
            )

    if isinstance(data.get("InstanceInformationList"), list):
        for inst in data["InstanceInformationList"]:
            if not isinstance(inst, dict):
                continue
            iid = str(inst.get("InstanceId") or "-")
            arn = str(inst.get("ResourceArn") or inst.get("IamRole") or "-")
            if not _is_allowed_snapshot_account(arn, accounts):
                continue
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

    if isinstance(data.get("Reservations"), list):
        for resv in data["Reservations"]:
            if not isinstance(resv, dict):
                continue
            owner_id = str(resv.get("OwnerId") or "")
            if not _is_allowed_snapshot_account("-", accounts, owner_id=owner_id):
                continue
            instances = resv.get("Instances")
            if not isinstance(instances, list):
                continue
            for inst in instances:
                if not isinstance(inst, dict):
                    continue
                iid = str(inst.get("InstanceId") or "-")
                arn = str(inst.get("InstanceArn") or "-")
                if not _is_allowed_snapshot_account(arn, accounts, owner_id=owner_id):
                    continue
                os_match = _extract_ec2_reservation_os(inst, policy)
                if not os_match:
                    continue
                pid, cycle, raw_os = os_match
                res = _match_resource(lookup, arn, iid)
                fallback_name = _extract_ec2_instance_name(inst, iid)
                signals.append(
                    _make_snapshot_signal(
                        res, iid, arn, fallback_name, "ec2", "ec2:instance",
                        "Sistema Operacional", pid, cycle, raw_os, aws_source,
                    )
                )

    if isinstance(data.get("DomainStatusList"), list):
        for dom in data["DomainStatusList"]:
            if not isinstance(dom, dict):
                continue
            name = str(dom.get("DomainName") or "-")
            arn = str(dom.get("ARN") or "-")
            if not _is_allowed_snapshot_account(arn, accounts):
                continue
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


def _record_pla_signal(
    signals: List[ExtractedVersionSignal],
    pla_signals_by_key: Dict[Tuple[str, str, str], ExtractedVersionSignal],
    seen_cves_by_key: Dict[Tuple[str, str, str], Set[str]],
    key: Tuple[str, str, str],
    cve: str,
    severity: str,
    new_signal_kwargs: Dict[str, object],
) -> None:
    cve_clean = (cve or "").strip()
    has_cve = bool(cve_clean and cve_clean != "-")

    existing = pla_signals_by_key.get(key)
    if existing is None:
        cves: Set[str] = {cve_clean} if has_cve else set()
        seen_cves_by_key[key] = cves
        sig = ExtractedVersionSignal(
            **new_signal_kwargs,
            cve_count=len(cves),
            max_severity=severity,
        )
        pla_signals_by_key[key] = sig
        signals.append(sig)
        return

    cves = seen_cves_by_key.setdefault(key, set())
    if has_cve and cve_clean not in cves:
        cves.add(cve_clean)
        existing.cve_count += 1
    if severity_rank(severity) > severity_rank(existing.max_severity):
        existing.max_severity = severity


def extract_version_signals(
    input_dir: str,
    resources: List[ResourceRecord],
    vuln_report: Optional[VulnerabilityAccountReport] = None,
    orphan_analysis: Optional[OrphanAnalysisResult] = None,
    policy: Optional[TechPolicyConfig] = None,
) -> VersionExtractionResult:
    """Extract version signals from AWS CLI snapshots, PLA vulnerability records, and CSV gaps."""
    lookup = _build_resource_lookup(resources)
    target_accounts: Set[str] = {
        r.aws_account.strip() for r in resources if r.aws_account and r.aws_account.strip() not in ("", "-")
    }
    orphan_status_map: Dict[str, str] = {}
    if orphan_analysis:
        for cands in orphan_analysis.categories_breakdown.values():
            for cand in cands:
                orphan_status_map[cand.resource_identifier.lower()] = cand.status

    signals: List[ExtractedVersionSignal] = []
    covered_identifiers: Set[str] = set()
    snapshots_detected: List[str] = []

    for snap_path in _discover_snapshot_files(input_dir):
        snap_signals = _parse_snapshot_file(snap_path, lookup, policy, target_accounts=target_accounts)
        if snap_signals:
            snapshots_detected.append(snap_path.name)
            for sig in snap_signals:
                signals.append(sig)
                covered_identifiers.add(sig.resource_identifier.lower())

    # PLA extraction
    pla_signals_by_key: Dict[Tuple[str, str, str], ExtractedVersionSignal] = {
        (s.resource_identifier.lower(), s.product_id, s.current_version): s for s in signals
    }
    seen_cves_by_key: Dict[Tuple[str, str, str], Set[str]] = {}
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

            norm_os = normalize_os_string(rec.operating_system, policy)
            if norm_os:
                pid, os_ver = norm_os
                key = (res_id.lower(), pid, os_ver)
                _record_pla_signal(
                    signals,
                    pla_signals_by_key,
                    seen_cves_by_key,
                    key,
                    rec.cve,
                    rec.severity_gv,
                    {
                        "resource_identifier": res_id,
                        "resource_arn": res_arn,
                        "resource_name": rec.asset_name,
                        "aws_service": res_svc,
                        "resource_type": res_type,
                        "region": res_reg,
                        "inferred_app": res_app,
                        "layer": "Sistema Operacional",
                        "product_id": pid,
                        "product_display": PRODUCT_DISPLAY_NAMES.get(pid, pid),
                        "current_version": os_ver,
                        "raw_version_text": rec.operating_system,
                        "version_source": "PLA (Sistema Operacional)",
                        "matched_to_inventory": matched,
                    },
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
                _record_pla_signal(
                    signals,
                    pla_signals_by_key,
                    seen_cves_by_key,
                    key,
                    rec.cve,
                    rec.severity_gv,
                    {
                        "resource_identifier": res_id,
                        "resource_arn": res_arn,
                        "resource_name": rec.asset_name,
                        "aws_service": res_svc,
                        "resource_type": res_type,
                        "region": res_reg,
                        "inferred_app": res_app,
                        "layer": "Runtime / Middleware",
                        "product_id": pid,
                        "product_display": PRODUCT_DISPLAY_NAMES.get(pid, pid),
                        "current_version": sw_ver,
                        "raw_version_text": f"{pkg or rec.vulnerability_name} {sw_ver}".strip(),
                        "version_source": "PLA (Pacote / Aplicação)",
                        "matched_to_inventory": matched,
                    },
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
