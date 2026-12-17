"""Regressões: padrões AWS de cache, comandos do plano de ação, contagem dupla e chave por ARN."""

from src.correlator import correlate_and_classify_resources
from src.finops import evaluate_finops_rules
from src.finops_action_plan import build_finops_action_plan
from src.finops_analyzer import analyze_finops_opportunities
from src.models import InventoryReportData, ResourceRecord
from src.orphan_analyzer import analyze_orphaned_resources

ACCOUNT = "807445251352"


def _rec(ident, rtype, region, arn_suffix=None):
    service = rtype.split(":")[0]
    arn = f"arn:aws:{service}:{region}:{ACCOUNT}:{arn_suffix or ident}"
    return ResourceRecord(
        identifier=ident, arn=arn, resource_type=rtype, region=region,
        aws_account=ACCOUNT, service=service,
    )


def _inventory(resources):
    resources, clusters = correlate_and_classify_resources(resources)
    resources = evaluate_finops_rules(resources)
    regions = {}
    for r in resources:
        regions[r.region] = regions.get(r.region, 0) + 1
    return InventoryReportData(
        account_id=ACCOUNT, total_resources=len(resources), unique_arns=len(resources),
        regions=regions, services={}, macro_domains={}, finops_summary={},
        clusters=clusters, all_resources=resources,
    )


def test_aws_managed_cache_defaults_are_not_orphans():
    inv = _inventory([
        _rec("open-access", "memorydb:acl", "sa-east-1", "acl/open-access"),
        _rec("open-access", "memorydb:acl", "us-east-1", "acl/open-access"),
        _rec("default", "memorydb:user", "us-east-1", "user/default"),
        _rec("default.iam-user", "elasticache:user", "us-east-1", "user:default.iam-user"),
        _rec("app-user", "memorydb:user", "us-east-1", "user/app-user"),
    ])
    orphans = analyze_orphaned_resources(inv)
    ids = [c.resource_identifier for cs in orphans.categories_breakdown.values() for c in cs]
    assert ids == ["app-user"]
    defaults = [r for r in inv.all_resources if r.identifier != "app-user"]
    assert all(r.finops_suggestion == "Manter (Padrão AWS)" for r in defaults)


def test_candidate_gets_inspection_command_with_arn():
    inv = _inventory([
        _rec("app/alb-canais-dig-3/4e81", "elasticloadbalancing:loadbalancer/app", "ca-central-1",
             "loadbalancer/app/alb-canais-dig-3/4e81"),
        _rec("cert-1", "acm:certificate", "ca-central-1", "certificate/cert-1"),
    ])
    plan = build_finops_action_plan(
        analyze_finops_opportunities(inv), analyze_orphaned_resources(inv), inv
    )
    orphan_items = [i for i in plan if i.category == "Recurso Órfão / Desperdício"]
    assert orphan_items
    for item in orphan_items:
        assert item.recommended_action != "Excluir / Decomissionar"
        assert "delete-" not in item.playbook_command
        assert "<" not in item.playbook_command
        assert item.resource_arn.startswith("arn:aws:")
    cert = next(i for i in orphan_items if i.resource_id == "cert-1")
    assert cert.resource_arn in cert.playbook_command


def test_savings_counted_once_per_resource_and_regions_kept_apart():
    inv = _inventory([
        _rec(f"app/alb-{n}/abc{n}", "elasticloadbalancing:loadbalancer/app", "ca-central-1",
             f"loadbalancer/app/alb-{n}/abc{n}")
        for n in range(4)
    ] + [
        _rec("app-user", "memorydb:user", "us-east-1", "user/app-user"),
        _rec("app-user", "memorydb:user", "eu-west-1", "user/app-user"),
    ])
    plan = build_finops_action_plan(
        analyze_finops_opportunities(inv), analyze_orphaned_resources(inv), inv
    )
    per_resource = {}
    for item in plan:
        if item.monthly_savings_usd > 0:
            per_resource[item.resource_arn] = per_resource.get(item.resource_arn, 0) + 1
    assert all(count == 1 for count in per_resource.values())
    app_user_regions = {i.region for i in plan if i.resource_id == "app-user"}
    assert app_user_regions == {"us-east-1", "eu-west-1"}
