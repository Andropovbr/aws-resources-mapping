from email.message import Message
import json
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

from src.eol_catalog import (
    load_eol_catalog,
    load_tech_policy,
    parse_aws_docs_table_html,
    reconcile_product_cycles,
)
from src.modernization_models import ReleaseCycle


def test_parse_aws_docs_table_html_extracts_lambda_runtimes():
    html = """
    <html><body>
      <table>
        <thead>
          <tr><th>Name</th><th>Identifier</th><th>Operating system</th><th>Deprecation date</th><th>Block function create</th></tr>
        </thead>
        <tbody>
          <tr><td>Python 3.12</td><td>python3.12</td><td>Amazon Linux 2023</td><td>Oct 31, 2028</td><td>Nov 30, 2028</td></tr>
          <tr><td>Python 3.8</td><td>python3.8</td><td>Amazon Linux 2</td><td>Oct 14, 2024</td><td>Feb 28, 2025</td></tr>
        </tbody>
      </table>
    </body></html>
    """
    cycles = parse_aws_docs_table_html(html, "aws-lambda")
    by_cycle = {c.cycle: c for c in cycles}
    assert "python3.12" in by_cycle
    assert by_cycle["python3.12"].eol_date == "2028-10-31"
    assert by_cycle["python3.8"].eol_date == "2024-10-14"


def test_parse_aws_docs_table_html_extracts_rds_with_extended_support():
    html = """
    <table>
      <tr><th>Major version</th><th>RDS release date</th><th>RDS end of standard support</th><th>RDS end of extended support</th></tr>
      <tr><td>PostgreSQL 13</td><td>Feb 2021</td><td>Feb 28, 2026</td><td>Feb 28, 2029</td></tr>
      <tr><td>PostgreSQL 16</td><td>Nov 2023</td><td>February 2029</td><td>-</td></tr>
    </table>
    """
    cycles = parse_aws_docs_table_html(html, "amazon-rds-postgresql")
    by_cycle = {c.cycle: c for c in cycles}
    assert by_cycle["13"].eol_date == "2026-02-28"
    assert by_cycle["13"].extended_support_date == "2029-02-28"
    assert by_cycle["16"].eol_date == "2029-02-01"
    assert by_cycle["16"].extended_support_date is None


def test_reconcile_detects_discrepancy_and_prefers_aws_docs():
    eol_cycles = [
        ReleaseCycle(product="aws-lambda", cycle="python3.10", eol_date="2026-10-31", source="endoflife.date"),
        ReleaseCycle(product="aws-lambda", cycle="python3.12", eol_date="2028-10-31", lts=True, source="endoflife.date"),
    ]
    aws_cycles = [
        ReleaseCycle(product="aws-lambda", cycle="python3.10", eol_date="2026-08-31", source="aws-docs"),
        ReleaseCycle(product="aws-lambda", cycle="python3.12", eol_date="2028-10-31", source="aws-docs"),
    ]

    merged, discrepancies = reconcile_product_cycles("aws-lambda", eol_cycles, aws_cycles)
    by_cycle = {c.cycle: c for c in merged}

    assert len(discrepancies) == 1
    assert discrepancies[0].cycle == "python3.10"
    assert by_cycle["python3.10"].discrepancy_detected is True
    assert by_cycle["python3.10"].eol_date == "2026-08-31"  # AWS Docs wins
    assert by_cycle["python3.12"].discrepancy_detected is False
    assert by_cycle["python3.12"].lts is True  # Preserves LTS metadata from endoflife.date


def test_reconcile_ignores_differences_within_7_day_tolerance():
    eol_cycles = [
        ReleaseCycle(product="amazon-eks", cycle="1.32", eol_date="2026-03-25", source="endoflife.date"),
    ]
    aws_cycles = [
        ReleaseCycle(product="amazon-eks", cycle="1.32", eol_date="2026-03-23", source="aws-docs"),
    ]
    merged, discrepancies = reconcile_product_cycles("amazon-eks", eol_cycles, aws_cycles)
    assert len(discrepancies) == 0
    assert merged[0].discrepancy_detected is False
    assert merged[0].eol_date == "2026-03-23"


def test_load_eol_catalog_falls_back_gracefully_with_warning(tmp_path: Path):
    cache_file = tmp_path / "eol_cache.json"
    baseline_file = Path("catalog/eol_baseline.json")

    def failing_fetcher(url: str, timeout: float) -> str:
        raise URLError("Network unreachable")

    catalog = load_eol_catalog(
        offline=False,
        cache_path=str(cache_file),
        baseline_path=str(baseline_file),
        http_fetcher=failing_fetcher,
    )
    assert catalog.metadata.source_mode == "baseline"
    assert len(catalog.metadata.warnings) >= 1
    assert len(catalog.get_cycles("python")) >= 2


def test_load_eol_catalog_writes_cache_on_online_success_and_uses_cache_next_failure(tmp_path: Path):
    cache_file = tmp_path / "eol_cache.json"
    baseline_file = Path("catalog/eol_baseline.json")

    def online_fetcher(url: str, timeout: float) -> str:
        if "endoflife.date/api/python.json" in url:
            return json.dumps([
                {"cycle": "3.13", "eol": "2029-10-31", "lts": False, "latest": "3.13.3"},
                {"cycle": "3.12", "eol": "2028-10-31", "lts": True, "latest": "3.12.10"},
            ])
        if "lambda-runtimes" in url:
            return "<table><tr><th>Identifier</th><th>Deprecation date</th></tr><tr><td>python3.12</td><td>Oct 31, 2028</td></tr></table>"
        raise URLError("not mocked")

    cat1 = load_eol_catalog(
        offline=False,
        cache_path=str(cache_file),
        baseline_path=str(baseline_file),
        http_fetcher=online_fetcher,
        products_subset=["python", "aws-lambda"],
    )
    assert cache_file.is_file()
    assert cat1.metadata.products_from_endoflife >= 1

    # Second run offline/failing should hit cache before baseline
    cat2 = load_eol_catalog(
        offline=False,
        cache_path=str(cache_file),
        baseline_path=str(baseline_file),
        http_fetcher=lambda url, t: (_ for _ in ()).throw(URLError("offline")),
        products_subset=["python", "aws-lambda"],
    )
    assert cat2.metadata.source_mode == "cache"
    assert any("python" in k for k in cat2.products)


def test_load_eol_catalog_offline_mode_and_policy(tmp_path: Path):
    cache_file = tmp_path / "eol_cache.json"
    policy_file = tmp_path / "policy.json"
    policy_file.write_text(
        json.dumps({
            "approaching_eol_days": 90,
            "approved_versions": {"python": {"target_cycle": "3.12"}},
            "product_aliases": {"Py": "python"},
        }),
        encoding="utf-8",
    )

    called = False

    def should_not_be_called(url: str, timeout: float) -> str:
        nonlocal called
        called = True
        return ""

    policy = load_tech_policy(str(policy_file))
    assert policy.approaching_eol_days == 90
    assert policy.product_aliases == {"py": "python"}

    catalog = load_eol_catalog(
        offline=True,
        policy_path=str(policy_file),
        cache_path=str(cache_file),
        baseline_path="catalog/eol_baseline.json",
        http_fetcher=should_not_be_called,
    )
    assert called is False
    assert catalog.metadata.source_mode == "baseline"
    assert catalog.policy.approaching_eol_days == 90


def test_reconcile_keeps_aws_active_without_eol_date_and_flags_is_eol_mismatch():
    eol_cycles = [
        ReleaseCycle(product="redis", cycle="7.2", eol_date="2026-10-31", source="endoflife.date"),
        ReleaseCycle(product="redis", cycle="7.0", eol_date=None, is_eol=False, source="endoflife.date"),
    ]
    aws_cycles = [
        ReleaseCycle(product="redis", cycle="7.2", eol_date=None, is_eol=False, source="aws-docs"),
        ReleaseCycle(product="redis", cycle="7.0", eol_date=None, is_eol=True, source="aws-docs"),
    ]

    merged, discrepancies = reconcile_product_cycles("redis", eol_cycles, aws_cycles)
    by_cycle = {c.cycle: c for c in merged}

    assert len(discrepancies) == 2
    assert by_cycle["7.2"].discrepancy_detected is True
    assert by_cycle["7.2"].eol_date is None
    assert by_cycle["7.2"].is_eol is False

    assert by_cycle["7.0"].discrepancy_detected is True
    assert by_cycle["7.0"].eol_date is None
    assert by_cycle["7.0"].is_eol is True


def test_circuit_breaker_opens_on_urlerror_and_stays_closed_on_httperror_or_html_valueerror(tmp_path: Path):
    # 1. Non-HTTP URLError opens per-provider circuit breaker
    requested_urls_1 = []

    def urlerror_fetcher(url: str, timeout: float) -> str:
        requested_urls_1.append(url)
        raise URLError("DNS failure")

    load_eol_catalog(
        offline=False,
        cache_path=str(tmp_path / "cache1.json"),
        baseline_path="catalog/eol_baseline.json",
        http_fetcher=urlerror_fetcher,
        products_subset=["aws-lambda", "amazon-eks"],
    )
    assert len(requested_urls_1) == 2
    assert any("aws-lambda.json" in u for u in requested_urls_1)
    assert any("lambda-runtimes" in u for u in requested_urls_1)
    assert not any("amazon-eks" in u or "kubernetes-versions" in u for u in requested_urls_1)

    # 2. HTTPError and HTML parse ValueError keep per-provider circuit breakers closed
    requested_urls_2 = []

    def http_and_html_error_fetcher(url: str, timeout: float) -> str:
        requested_urls_2.append(url)
        if "aws-lambda.json" in url:
            raise HTTPError(url, 404, "Not Found", Message(), None)
        if "lambda-runtimes" in url:
            return "<html><body><p>No tables here</p></body></html>"
        if "amazon-eks.json" in url:
            return json.dumps([{"cycle": "1.32", "eol": "2026-03-23"}])
        if "kubernetes-versions" in url:
            return "<table><tr><th>Kubernetes version</th><th>End of standard support</th></tr><tr><td>1.32</td><td>Mar 23, 2026</td></tr></table>"
        raise AssertionError(f"Unexpected URL: {url}")

    cat = load_eol_catalog(
        offline=False,
        cache_path=str(tmp_path / "cache2.json"),
        baseline_path="catalog/eol_baseline.json",
        http_fetcher=http_and_html_error_fetcher,
        products_subset=["aws-lambda", "amazon-eks"],
    )
    assert len(requested_urls_2) == 4
    assert cat.metadata.products_from_endoflife == 1
    assert cat.metadata.products_from_aws_docs == 1
    assert cat.metadata.source_mode == "online+partial"


def test_corrupted_cache_recovers_with_warning_and_falls_back_to_baseline(tmp_path: Path):
    cache_file = tmp_path / "eol_cache.json"
    cache_file.write_text("{corrupted-json", encoding="utf-8")

    catalog = load_eol_catalog(
        offline=True,
        cache_path=str(cache_file),
        baseline_path="catalog/eol_baseline.json",
    )
    assert catalog.metadata.source_mode == "baseline"
    assert any("Cache EOL corrompido" in w for w in catalog.metadata.warnings)
    assert len(catalog.get_cycles("python")) >= 2


def test_partial_online_fetch_preserves_historical_baseline_cycles(tmp_path: Path):
    cache_file = tmp_path / "eol_cache.json"

    def partial_fetcher(url: str, timeout: float) -> str:
        if "aws-lambda.json" in url:
            raise HTTPError(url, 503, "Service Unavailable", Message(), None)
        if "lambda-runtimes" in url:
            return (
                "<table><tr><th>Identifier</th><th>Deprecation date</th></tr>"
                "<tr><td>python3.12</td><td>Nov 30, 2028</td></tr></table>"
            )
        raise AssertionError(f"Unexpected URL: {url}")

    catalog = load_eol_catalog(
        offline=False,
        cache_path=str(cache_file),
        baseline_path="catalog/eol_baseline.json",
        http_fetcher=partial_fetcher,
        products_subset=["aws-lambda"],
    )
    cycles = {c.cycle: c for c in catalog.get_cycles("aws-lambda")}
    assert "python3.12" in cycles
    assert cycles["python3.12"].eol_date == "2028-11-30"
    assert cycles["python3.12"].lts is True  # Preserved from baseline
    assert "python3.8" in cycles  # Historical baseline cycle preserved
    assert "python3.9" in cycles


def test_parse_aws_docs_table_html_skips_date_columns_for_id_col():
    html = """
    <table>
      <tr><th>RDS release date</th><th>Major version</th><th>RDS end of standard support</th></tr>
      <tr><td>Nov 2023</td><td>PostgreSQL 16</td><td>Feb 28, 2029</td></tr>
      <tr><td>Feb 2021</td><td>PostgreSQL 13</td><td>Feb 28, 2026</td></tr>
    </table>
    """
    cycles = parse_aws_docs_table_html(html, "amazon-rds-postgresql")
    by_cycle = {c.cycle: c for c in cycles}
    assert set(by_cycle.keys()) == {"16", "13"}
    assert by_cycle["16"].eol_date == "2029-02-28"
    assert by_cycle["13"].eol_date == "2026-02-28"


def test_load_eol_catalog_works_outside_repo_cwd(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    catalog = load_eol_catalog(offline=True)
    assert catalog.metadata.source_mode == "baseline"
    assert len(catalog.get_cycles("python")) >= 2
    assert len(catalog.get_cycles("amazon-rds-postgresql")) >= 2
    assert catalog.policy.approaching_eol_days > 0


def test_corrupted_baseline_and_default_policy_recover_with_warnings(tmp_path: Path, monkeypatch):
    bad_baseline = tmp_path / "bad_baseline.json"
    bad_baseline.write_text("{broken-baseline", encoding="utf-8")

    # Corrupted default catalog/tech_policy.json in CWD recovers with warning
    cwd_catalog = tmp_path / "catalog"
    cwd_catalog.mkdir()
    (cwd_catalog / "tech_policy.json").write_text("{broken-policy", encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    catalog = load_eol_catalog(
        offline=True,
        cache_path=str(tmp_path / "missing_cache.json"),
        baseline_path=str(bad_baseline),
    )
    assert any("Baseline EOL corrompido" in w for w in catalog.metadata.warnings)
    assert any("Política EOL padrão corrompida" in w for w in catalog.metadata.warnings)
    assert catalog.policy.approaching_eol_days == 180

    # Explicit invalid or missing policy_path still fails loudly
    missing_policy = tmp_path / "nonexistent_policy.json"
    with pytest.raises(FileNotFoundError):
        load_tech_policy(str(missing_policy))

    bad_explicit_policy = tmp_path / "explicit_bad_policy.json"
    bad_explicit_policy.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError):
        load_tech_policy(str(bad_explicit_policy))

