from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from typing import Callable, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
import urllib.request

from src.modernization_models import (
    CatalogDiscrepancy,
    CatalogLoadMetadata,
    EolCatalog,
    ReleaseCycle,
    TechPolicyConfig,
)

DEFAULT_TIMEOUT_SECONDS = 5.0
_REPO_CATALOG_DIR = Path(__file__).resolve().parent.parent / "catalog"
_ID_HEADER_KEYWORDS = (
    "identifier",
    "kubernetes version",
    "major version",
    "rds release",
    "version",
)

ENDOFLIFE_API_SLUGS: Dict[str, str] = {
    "amazon-rds-postgresql": "amazon-rds-postgresql",
    "amazon-rds-mysql": "amazon-rds-mysql",
    "aws-lambda": "aws-lambda",
    "amazon-eks": "amazon-eks",
    "ubuntu": "ubuntu",
    "amazon-linux": "amazon-linux",
    "rhel": "rhel",
    "windows-server": "windows-server",
    "python": "python",
    "nodejs": "nodejs",
    "java": "oracle-jdk",
    "dotnet": "dotnet",
    "php": "php",
    "nginx": "nginx",
    "openssl": "openssl",
    "postgresql": "postgresql",
    "mysql": "mysql",
    "redis": "redis",
}

AWS_DOCS_LIFECYCLE_URLS: Dict[str, str] = {
    "aws-lambda": "https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtimes.html",
    "amazon-eks": "https://docs.aws.amazon.com/eks/latest/userguide/kubernetes-versions.html",
    "amazon-rds-postgresql": "https://docs.aws.amazon.com/AmazonRDS/latest/PostgreSQLReleaseNotes/postgresql-release-calendar.html",
    "amazon-rds-mysql": "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/MySQL.Concepts.VersionMgmt.html",
    "amazon-rds-mariadb": "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/MariaDB.Concepts.VersionMgmt.html",
}

_MONTH_FORMATS = (
    "%Y-%m-%d",
    "%b %d, %Y",
    "%B %d, %Y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %Y",
    "%B %Y",
)


class _HtmlTableParser(HTMLParser):
    """Extracts HTML table rows and cell text tolerantly."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: List[List[List[str]]] = []
        self._in_table = False
        self._in_row = False
        self._in_cell = False
        self._current_table: List[List[str]] = []
        self._current_row: List[str] = []
        self._current_cell: List[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        t = tag.lower()
        if t == "table":
            self._in_table = True
            self._current_table = []
        elif t == "tr" and self._in_table:
            self._in_row = True
            self._current_row = []
        elif t in ("th", "td") and self._in_row:
            self._in_cell = True
            self._current_cell = []

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._current_cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("th", "td") and self._in_cell:
            text = re.sub(r"\s+", " ", "".join(self._current_cell)).strip()
            self._current_row.append(text)
            self._in_cell = False
        elif t == "tr" and self._in_row:
            if any(cell for cell in self._current_row):
                self._current_table.append(self._current_row)
            self._in_row = False
        elif t == "table" and self._in_table:
            if self._current_table:
                self.tables.append(self._current_table)
            self._in_table = False


def _default_http_fetcher(url: str, timeout: float = DEFAULT_TIMEOUT_SECONDS) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "aws-resource-mapping-finops/1.0 (+offline-resilient)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _parse_flexible_date(raw: object) -> Tuple[Optional[str], Optional[bool]]:
    if isinstance(raw, bool):
        return (None, raw)
    text = str(raw or "").strip()
    if not text or text.lower() in ("false", "none", "n/a", "-", "tbd", "not announced"):
        return (None, False if text.lower() == "false" else None)
    if text.lower() == "true":
        return (None, True)
    cleaned = re.sub(r"\s*\(.*?\)", "", text).strip()
    for fmt in _MONTH_FORMATS:
        try:
            dt = datetime.strptime(cleaned, fmt)
            return (dt.strftime("%Y-%m-%d"), None)
        except ValueError:
            continue
    iso_match = re.search(r"(\d{4}-\d{2}-\d{2})", cleaned)
    if iso_match:
        return (iso_match.group(1), None)
    return (None, None)


def _normalize_cycle_id(product: str, raw_cycle: str) -> str:
    text = raw_cycle.strip().lower()
    if product == "aws-lambda":
        return text.replace(" ", "")
    m = re.search(r"(\d+(?:\.\d+)*)", text)
    return m.group(1) if m else text


def parse_aws_docs_table_html(html: str, product: str) -> List[ReleaseCycle]:
    """Parse AWS documentation HTML tables into ReleaseCycle records."""
    parser = _HtmlTableParser()
    parser.feed(html)
    cycles: Dict[str, ReleaseCycle] = {}

    for table in parser.tables:
        if len(table) < 2:
            continue
        headers = [h.lower() for h in table[0]]
        id_col = None
        for kw in _ID_HEADER_KEYWORDS:
            id_col = next(
                (i for i, h in enumerate(headers) if "date" not in h and kw in h),
                None,
            )
            if id_col is not None:
                break
        eol_col = next(
            (i for i, h in enumerate(headers) if any(k in h for k in ("deprecation", "standard support end", "end of standard support", "rds end of standard"))),
            None,
        )
        ext_col = next(
            (i for i, h in enumerate(headers) if "extended support" in h),
            None,
        )
        if id_col is None or eol_col is None:
            continue

        for row in table[1:]:
            if len(row) <= max(id_col, eol_col):
                continue
            raw_id = row[id_col].strip()
            if not raw_id:
                continue
            cycle_id = _normalize_cycle_id(product, raw_id)
            eol_date, is_eol = _parse_flexible_date(row[eol_col])
            ext_date = None
            if ext_col is not None and len(row) > ext_col:
                ext_date, _ = _parse_flexible_date(row[ext_col])
            if eol_date is None and is_eol is None:
                continue
            cycles[cycle_id] = ReleaseCycle(
                product=product,
                cycle=cycle_id,
                eol_date=eol_date,
                is_eol=is_eol,
                extended_support_date=ext_date,
                source="aws-docs",
            )

    return list(cycles.values())


def parse_endoflife_json(payload: str, product: str) -> List[ReleaseCycle]:
    """Parse an endoflife.date API JSON payload into ReleaseCycle records."""
    raw_items = json.loads(payload)
    if not isinstance(raw_items, list):
        raise ValueError(f"Resposta inesperada de endoflife.date para {product}")
    cycles: List[ReleaseCycle] = []
    for item in raw_items:
        if not isinstance(item, dict) or "cycle" not in item:
            continue
        eol_date, is_eol = _parse_flexible_date(item.get("eol"))
        ext_date, _ = _parse_flexible_date(item.get("extendedSupport"))
        cycles.append(
            ReleaseCycle(
                product=product,
                cycle=str(item["cycle"]).strip().lower(),
                release_date=str(item.get("releaseDate") or "") or None,
                eol_date=eol_date,
                is_eol=is_eol,
                extended_support_date=ext_date,
                lts=bool(item.get("lts", False)),
                latest_patch=str(item.get("latest") or "") or None,
                source="endoflife.date",
            )
        )
    return cycles


def _date_diff_days(d1: Optional[str], d2: Optional[str]) -> Optional[int]:
    if not d1 or not d2:
        return None
    try:
        dt1 = datetime.strptime(d1, "%Y-%m-%d").date()
        dt2 = datetime.strptime(d2, "%Y-%m-%d").date()
        return abs((dt1 - dt2).days)
    except ValueError:
        return None


def reconcile_product_cycles(
    product: str,
    eol_cycles: List[ReleaseCycle],
    aws_cycles: List[ReleaseCycle],
) -> Tuple[List[ReleaseCycle], List[CatalogDiscrepancy]]:
    """Reconcile endoflife.date and AWS Docs cycles, preferring AWS Docs on discrepancies > 7 days."""
    eol_map = {c.cycle.lower(): c for c in eol_cycles}
    aws_map = {c.cycle.lower(): c for c in aws_cycles}
    all_keys = list(dict.fromkeys(list(eol_map.keys()) + list(aws_map.keys())))

    merged: List[ReleaseCycle] = []
    discrepancies: List[CatalogDiscrepancy] = []

    for key in all_keys:
        ec = eol_map.get(key)
        ac = aws_map.get(key)
        if ec and not ac:
            merged.append(ec)
            continue
        if ac and not ec:
            merged.append(ac)
            continue
        assert ec is not None and ac is not None

        diff_days = _date_diff_days(ec.eol_date, ac.eol_date)
        status_mismatch = (
            (ec.eol_date is None) != (ac.eol_date is None)
            or (ec.is_eol is not None and ac.is_eol is not None and ec.is_eol != ac.is_eol)
        )
        has_discrepancy = (diff_days is not None and diff_days > 7) or status_mismatch

        note = ""
        if has_discrepancy:
            eol_val = ec.eol_date or ("EOL" if ec.is_eol else "Ativo")
            aws_val = ac.eol_date or ("EOL" if ac.is_eol else "Ativo")
            note = f"endoflife.date: {eol_val} vs AWS Docs: {aws_val}"
            discrepancies.append(
                CatalogDiscrepancy(
                    product=product,
                    cycle=ec.cycle,
                    endoflife_value=eol_val,
                    aws_docs_value=aws_val,
                    resolution="Adotada referência oficial AWS Docs",
                )
            )

        resolved_eol_date = None if (ac.eol_date is None and ac.is_eol is False) else (ac.eol_date or ec.eol_date)
        merged.append(
            ReleaseCycle(
                product=product,
                cycle=ec.cycle,
                release_date=ec.release_date or ac.release_date,
                eol_date=resolved_eol_date,
                is_eol=ac.is_eol if ac.is_eol is not None else ec.is_eol,
                extended_support_date=ac.extended_support_date or ec.extended_support_date,
                lts=ec.lts or ac.lts,
                latest_patch=ec.latest_patch,
                source="reconciled",
                discrepancy_detected=has_discrepancy,
                discrepancy_note=note,
            )
        )

    return merged, discrepancies


def _resolve_catalog_path(
    raw_path: str,
    default_rel: str,
    default_filename: str,
) -> Tuple[Path, bool]:
    """Resolve a catalog file path, falling back to the repo catalog dir for defaults."""
    is_explicit = bool(raw_path) and raw_path != default_rel
    if is_explicit:
        return Path(raw_path), True
    cwd_candidate = Path(default_rel)
    if cwd_candidate.is_file():
        return cwd_candidate, False
    return _REPO_CATALOG_DIR / default_filename, False


def load_tech_policy(
    policy_path: str = "",
    warnings_out: Optional[List[str]] = None,
) -> TechPolicyConfig:
    """Load corporate tech policy thresholds, approved versions, and product aliases."""
    target, is_explicit = _resolve_catalog_path(
        policy_path, "catalog/tech_policy.json", "tech_policy.json"
    )
    if not target.is_file():
        if is_explicit:
            raise FileNotFoundError(f"Arquivo de política EOL não encontrado: {target}")
        return TechPolicyConfig()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Estrutura JSON inválida para política EOL (esperado objeto)")
        return TechPolicyConfig(
            approaching_eol_days=int(data.get("approaching_eol_days", 180)),
            approved_versions=dict(data.get("approved_versions") or {}),
            product_aliases={k.lower(): v for k, v in (data.get("product_aliases") or {}).items()},
        )
    except (OSError, json.JSONDecodeError, ValueError, TypeError, AttributeError) as exc:
        if is_explicit:
            raise ValueError(f"Política EOL inválida ({target}): {exc}") from exc
        msg = f"Política EOL padrão corrompida ({target}); usando configuração padrão: {exc}"
        print(f"[!] Warning EOL: {msg}")
        if warnings_out is not None:
            warnings_out.append(msg)
        return TechPolicyConfig()


def _cycles_from_json_dict(raw_products: Dict[str, List[dict]], source_label: str) -> Dict[str, List[ReleaseCycle]]:
    parsed: Dict[str, List[ReleaseCycle]] = {}
    for product, items in raw_products.items():
        parsed[product] = [
            ReleaseCycle(
                product=product,
                cycle=str(item["cycle"]).lower(),
                release_date=item.get("release_date"),
                eol_date=item.get("eol_date"),
                is_eol=item.get("is_eol"),
                extended_support_date=item.get("extended_support_date"),
                lts=bool(item.get("lts", False)),
                latest_patch=item.get("latest_patch"),
                source=item.get("source", source_label),
                discrepancy_detected=bool(item.get("discrepancy_detected", False)),
                discrepancy_note=str(item.get("discrepancy_note", "")),
            )
            for item in items
        ]
    return parsed


def _save_cache(cache_path: Path, products: Dict[str, List[ReleaseCycle]]) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    serializable = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "products": {
            product: [
                {
                    "cycle": c.cycle,
                    "release_date": c.release_date,
                    "eol_date": c.eol_date,
                    "is_eol": c.is_eol,
                    "extended_support_date": c.extended_support_date,
                    "lts": c.lts,
                    "latest_patch": c.latest_patch,
                    "source": c.source,
                    "discrepancy_detected": c.discrepancy_detected,
                    "discrepancy_note": c.discrepancy_note,
                }
                for c in cycles
            ]
            for product, cycles in products.items()
        },
    }
    cache_path.write_text(json.dumps(serializable, indent=2, ensure_ascii=False), encoding="utf-8")


def load_eol_catalog(
    offline: bool = False,
    policy_path: str = "",
    cache_path: str = "catalog/eol_cache.json",
    baseline_path: str = "catalog/eol_baseline.json",
    http_fetcher: Optional[Callable[[str, float], str]] = None,
    products_subset: Optional[List[str]] = None,
) -> EolCatalog:
    """Load the EOL catalog from online sources with local cache and baseline fallback."""
    meta = CatalogLoadMetadata(
        loaded_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    policy = load_tech_policy(policy_path, warnings_out=meta.warnings)

    baseline_file, _ = _resolve_catalog_path(
        baseline_path, "catalog/eol_baseline.json", "eol_baseline.json"
    )
    baseline_products: Dict[str, List[ReleaseCycle]] = {}
    if baseline_file.is_file():
        try:
            baseline_raw = json.loads(baseline_file.read_text(encoding="utf-8"))
            if not isinstance(baseline_raw, dict):
                raise ValueError("Estrutura JSON inválida para baseline EOL (esperado objeto)")
            baseline_products = _cycles_from_json_dict(baseline_raw.get("products", {}), "baseline")
        except (OSError, json.JSONDecodeError, ValueError, TypeError, AttributeError, KeyError) as exc:
            msg = f"Baseline EOL corrompido ({baseline_file}); ignorado: {exc}"
            print(f"[!] Warning EOL: {msg}")
            meta.warnings.append(msg)

    cache_file, _ = _resolve_catalog_path(
        cache_path, "catalog/eol_cache.json", "eol_cache.json"
    )
    cache_products: Dict[str, List[ReleaseCycle]] = {}
    if cache_file.is_file():
        try:
            cache_raw = json.loads(cache_file.read_text(encoding="utf-8"))
            cache_products = _cycles_from_json_dict(cache_raw.get("products", {}), "cache")
        except Exception as exc:
            msg = f"Cache EOL corrompido ({cache_file}); ignorado: {exc}"
            print(f"[!] Warning EOL: {msg}")
            meta.warnings.append(msg)

    consolidated: Dict[str, List[ReleaseCycle]] = dict(baseline_products)
    consolidated.update(cache_products)

    target_products = products_subset or list(
        dict.fromkeys(list(baseline_products.keys()) + list(ENDOFLIFE_API_SLUGS.keys()) + list(AWS_DOCS_LIFECYCLE_URLS.keys()))
    )

    if offline:
        meta.source_mode = "cache" if cache_products else "baseline"
        meta.products_from_fallback = len(consolidated)
        return EolCatalog(products=consolidated, metadata=meta, policy=policy)

    fetcher = http_fetcher or _default_http_fetcher
    endoflife_circuit_open = False
    aws_circuit_open = False
    online_updated = False

    for product in target_products:
        eol_cycles: List[ReleaseCycle] = []
        aws_cycles: List[ReleaseCycle] = []

        if product in ENDOFLIFE_API_SLUGS and not endoflife_circuit_open:
            slug = ENDOFLIFE_API_SLUGS[product]
            url = f"https://endoflife.date/api/{slug}.json"
            try:
                payload = fetcher(url, DEFAULT_TIMEOUT_SECONDS)
                eol_cycles = parse_endoflife_json(payload, product)
                meta.products_from_endoflife += 1
            except (URLError, HTTPError, TimeoutError, OSError, ValueError) as exc:
                msg = f"Falha na coleta endoflife.date ({product}): {exc}"
                print(f"[!] Warning EOL: {msg}")
                meta.warnings.append(msg)
                if isinstance(exc, (URLError, TimeoutError, OSError)) and not isinstance(exc, HTTPError):
                    endoflife_circuit_open = True

        if product in AWS_DOCS_LIFECYCLE_URLS and not aws_circuit_open:
            url = AWS_DOCS_LIFECYCLE_URLS[product]
            try:
                html = fetcher(url, DEFAULT_TIMEOUT_SECONDS)
                aws_cycles = parse_aws_docs_table_html(html, product)
                if not aws_cycles:
                    raise ValueError("Nenhuma linha de ciclo encontrada na tabela HTML da AWS")
                meta.products_from_aws_docs += 1
            except (URLError, HTTPError, TimeoutError, OSError, ValueError) as exc:
                msg = f"Falha na coleta AWS Docs ({product}): {exc}"
                print(f"[!] Warning EOL: {msg}")
                meta.warnings.append(msg)
                if isinstance(exc, (URLError, TimeoutError, OSError)) and not isinstance(exc, HTTPError):
                    aws_circuit_open = True

        if eol_cycles or aws_cycles:
            online_updated = True
            merged, discrepancies = reconcile_product_cycles(product, eol_cycles, aws_cycles)
            # Preserve baseline LTS hints if online source omitted them
            if product in baseline_products:
                lts_map = {c.cycle.lower(): c.lts for c in baseline_products[product]}
                for c in merged:
                    if not c.lts and lts_map.get(c.cycle.lower()):
                        c.lts = True
            # Merge onto existing baseline/cache cycles so partial online responses keep historical cycles
            existing_cycles = consolidated.get(product, [])
            merged_keys = {c.cycle.lower() for c in merged}
            preserved = [c for c in existing_cycles if c.cycle.lower() not in merged_keys]
            consolidated[product] = merged + preserved
            meta.discrepancies.extend(discrepancies)
        else:
            meta.products_from_fallback += 1

    if online_updated:
        try:
            _save_cache(cache_file, consolidated)
        except OSError as exc:
            msg = f"Não foi possível gravar cache EOL ({cache_file}): {exc}"
            print(f"[!] Warning EOL: {msg}")
            meta.warnings.append(msg)
        meta.source_mode = "online+reconciled" if not meta.warnings else "online+partial"
    else:
        meta.source_mode = "cache" if cache_products else "baseline"
        fallback_msg = f"Coleta online indisponível; utilizando fallback local ({meta.source_mode})."
        print(f"[!] Warning EOL: {fallback_msg}")
        meta.warnings.append(fallback_msg)

    return EolCatalog(products=consolidated, metadata=meta, policy=policy)
