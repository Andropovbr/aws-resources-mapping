import json
from pathlib import Path
from urllib.error import URLError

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
