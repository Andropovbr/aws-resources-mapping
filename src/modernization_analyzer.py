from collections import Counter
from datetime import date, datetime
import re
from typing import Dict, List, Optional, Tuple

from src.models import InventoryReportData, OrphanAnalysisResult
from src.modernization_models import (
    STATUS_EOL,
    STATUS_EOL_SOON,
    STATUS_INVESTIGATE,
    STATUS_PRIORITY_RANK,
    STATUS_UP_TO_DATE,
    STATUS_UPGRADE_RECOMMENDED,
    EolCatalog,
    ExtractedVersionSignal,
    ModernizationAnalysisResult,
    ModernizationFinding,
    ModernizationPlaybookGuide,
    ReleaseCycle,
    TechPolicyConfig,
    VersionExtractionResult,
)


def _version_tuple(raw: str) -> Tuple[int, ...]:
    nums = re.findall(r"\d+", raw or "")
    return tuple(int(n) for n in nums) if nums else (0,)


def _parse_iso_date(raw: Optional[str]) -> Optional[date]:
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return None


def _match_cycle(cycles: List[ReleaseCycle], current_version: str) -> Optional[ReleaseCycle]:
    low = (current_version or "").strip().lower()
    if not low or not cycles:
        return None
    for c in cycles:
        if c.cycle.lower() == low:
            return c
    # Prefix match on dotted/major version (e.g. "13.14" -> "13", "3.10.12" -> "3.10")
    sorted_cycles = sorted(cycles, key=lambda c: len(c.cycle), reverse=True)
    for c in sorted_cycles:
        clow = c.cycle.lower()
        if low.startswith(clow + ".") or low.startswith(clow + "-"):
            return c
    cur_t = _version_tuple(low)
    cur_fam_m = re.match(r"^[a-z]+", low)
    cur_fam = cur_fam_m.group(0) if cur_fam_m else None
    for c in sorted_cycles:
        clow = c.cycle.lower()
        c_fam_m = re.match(r"^[a-z]+", clow)
        c_fam = c_fam_m.group(0) if c_fam_m else None
        if (cur_fam is not None or c_fam is not None) and cur_fam != c_fam:
            continue
        ct = _version_tuple(c.cycle)
        if cur_t[: len(ct)] == ct:
            return c
    return None


def _is_cycle_expired(c: ReleaseCycle, ref_date: date) -> bool:
    if c.is_eol is True:
        return True
    eol_dt = _parse_iso_date(c.eol_date)
    return eol_dt is not None and eol_dt < ref_date


def _pick_latest_stable_cycle(cycles: List[ReleaseCycle], ref_date: date) -> Optional[ReleaseCycle]:
    active = [c for c in cycles if not _is_cycle_expired(c, ref_date)]
    if not active:
        return None
    return max(active, key=lambda c: _version_tuple(c.cycle))


def _filter_lambda_family(cycles: List[ReleaseCycle], product_id: str, current_cycle: Optional[ReleaseCycle]) -> List[ReleaseCycle]:
    if product_id == "aws-lambda" and current_cycle:
        family = re.match(r"^[a-z]+", current_cycle.cycle.lower())
        if family:
            fam_cycles = [c for c in cycles if c.cycle.lower().startswith(family.group(0))]
            if fam_cycles:
                return fam_cycles
    return cycles


def _pick_recommended_cycle(
    cycles: List[ReleaseCycle],
    product_id: str,
    policy: TechPolicyConfig,
    ref_date: date,
    current_cycle: Optional[ReleaseCycle] = None,
) -> Tuple[Optional[ReleaseCycle], str]:
    approved = policy.approved_versions.get(product_id)
    if approved and approved.get("recommended_cycle"):
        target_id = str(approved["recommended_cycle"]).lower()
        matched = next((c for c in cycles if c.cycle.lower() == target_id), None)
        if matched:
            return matched, "Política Corporativa"

    # For multi-runtime products (aws-lambda), filter by runtime family prefix if available
    candidate_pool = _filter_lambda_family(cycles, product_id, current_cycle)

    active = [c for c in candidate_pool if not _is_cycle_expired(c, ref_date)]
    if not active:
        return (
            (max(candidate_pool, key=lambda c: _version_tuple(c.cycle)), "LTS / Standard Support")
            if candidate_pool
            else (None, "Manual")
        )

    lts_active = [c for c in active if c.lts]
    if lts_active:
        return max(lts_active, key=lambda c: _version_tuple(c.cycle)), "LTS / Standard Support"

    return max(active, key=lambda c: _version_tuple(c.cycle)), "LTS / Standard Support"


def _build_upgrade_path(
    sig: ExtractedVersionSignal,
    rec_version: str,
    eol_status: str,
    is_orphan: bool,
    orphan_status: str,
    newer_stable_version: Optional[str] = None,
    current_cycle: Optional[str] = None,
) -> Tuple[str, str]:
    if is_orphan:
        target_suffix = f" para {rec_version}" if rec_version not in ("-", "N/A") else ""
        return (
            f"Avaliar Descomissionamento ({orphan_status}) antes de investir em atualização{target_suffix}",
            "Recurso sinalizado como potencial órfão; confirmar uso real via playbook antes de modernizar.",
        )

    if eol_status == STATUS_INVESTIGATE:
        return (
            "Investigar manualmente versão em uso e alvo compatível",
            "Ciclo/tecnologia não mapeado automaticamente no catálogo EOL; consultar playbook PLAY-MOD-OS-INTERNO.",
        )

    if eol_status == STATUS_UP_TO_DATE:
        cur_cmp_ver = current_cycle or sig.current_version
        is_above_rec = (
            rec_version not in ("-", "N/A")
            and _version_tuple(cur_cmp_ver) > _version_tuple(rec_version)
        )
        if is_above_rec:
            note = (
                f"Recurso operando em versão estável mais recente ({sig.current_version}), "
                f"acima do alvo LTS padrão ({rec_version})."
            )
        else:
            note = "Recurso já está na versão LTS/Standard recomendada."
        if newer_stable_version and _version_tuple(newer_stable_version) > _version_tuple(cur_cmp_ver):
            note += f" Versão estável mais recente ({newer_stable_version}) disponível para avaliação futura."
        return (
            "Manter versão atual (em conformidade com o alvo recomendado)",
            note,
        )

    if rec_version in ("-", "N/A"):
        return (
            "Investigar manualmente versão alvo compatível com a aplicação",
            "Tecnologia sem ciclo mapeado no catálogo EOL.",
        )

    if sig.product_id in ("amazon-linux", "ubuntu", "rhel", "windows-server"):
        cur_ver_norm = sig.current_version.strip().lower()
        is_al2 = cur_ver_norm == "2" or cur_ver_norm.startswith(("2.", "2-"))
        if sig.product_id == "amazon-linux" and is_al2 and rec_version == "2023":
            return (
                "Migração imutável: provisionar nova instância/AMI Amazon Linux 2023 (sem upgrade in-place)",
                "AWS não suporta upgrade in-place de Amazon Linux 2 para AL2023; utilizar Golden AMI / IaC.",
            )
        return (
            f"Planejar rebuild via Golden AMI / IaC para {sig.product_display} {rec_version}",
            "Preferir substituição imutável (Blue/Green) com validação de pacotes e agentes.",
        )

    if sig.product_id.startswith("amazon-rds-"):
        cur_major = _version_tuple(sig.current_version)[0]
        rec_major = _version_tuple(rec_version)[0]
        if rec_major - cur_major > 1:
            return (
                f"Upgrade em etapas ou AWS Blue/Green Deployment até {sig.product_display} {rec_version}",
                "Salto de múltiplas major versions: validar extensões, parameter groups e queries em homologação.",
            )
        return (
            f"Aplicar Minor/Major Engine Upgrade via janela de manutenção ou Blue/Green para {rec_version}",
            "Validar compatibilidade de drivers e backup snapshot prévio.",
        )

    if sig.product_id == "amazon-eks":
        return (
            f"Atualizar Control Plane e Node Groups 1 minor version por vez até EKS {rec_version}",
            "Validar APIs depreciadas do Kubernetes e compatibilidade de add-ons (VPC CNI, CoreDNS, kube-proxy).",
        )

    if sig.product_id == "aws-lambda":
        return (
            f"Atualizar Runtime da função para {rec_version} e validar dependências/Lambda Layers",
            "Testar compatibilidade do código e AWS SDK embarcado antes de promover o alias.",
        )

    return (
        f"Atualizar {sig.product_display} de {sig.current_version} para {rec_version}",
        "Executar testes regressivos da aplicação em ambiente de staging antes da produção.",
    )


def build_modernization_playbooks() -> List[ModernizationPlaybookGuide]:
    """Return manual inspection playbooks for AWS services and internal OS/runtime checks."""
    return [
        ModernizationPlaybookGuide(
            playbook_id="PLAY-MOD-RDS",
            title="Playbook 1: Inspeção de Engine e Versão Amazon RDS / Aurora",
            target_scope="Instâncias e Clusters RDS sem EngineVersion no CSV",
            console_path="AWS Console > RDS > Databases > aba Configuration > Engine version",
            aws_cli_command='aws rds describe-db-instances --query "DBInstances[*].{DBInstanceIdentifier:DBInstanceIdentifier,DBInstanceArn:DBInstanceArn,Engine:Engine,EngineVersion:EngineVersion}" --output json > snapshots/rds.json',
            os_inspection_commands="N/A (serviço gerenciado AWS)",
            snapshot_filename_hint="snapshots/rds.json",
            decision_criteria="Identificar se EngineVersion está em Standard Support, Extended Support pago ou EOL.",
        ),
        ModernizationPlaybookGuide(
            playbook_id="PLAY-MOD-LAMBDA",
            title="Playbook 2: Inspeção de Runtimes AWS Lambda",
            target_scope="Funções Lambda sem Runtime identificado",
            console_path="AWS Console > Lambda > Functions > Runtime settings",
            aws_cli_command='aws lambda list-functions --query "Functions[*].{FunctionName:FunctionName,FunctionArn:FunctionArn,Runtime:Runtime}" --output json > snapshots/lambda.json',
            os_inspection_commands="N/A (serviço gerenciado AWS)",
            snapshot_filename_hint="snapshots/lambda.json",
            decision_criteria="Verificar data de deprecation/block-create do runtime na tabela oficial AWS Lambda.",
        ),
        ModernizationPlaybookGuide(
            playbook_id="PLAY-MOD-EC2-SSM",
            title="Playbook 3: Inspeção de SO e AMI em Instâncias EC2 (SSM / Describe Instances)",
            target_scope="Instâncias EC2 sem cobertura SSM ou PLA",
            console_path="AWS Console > Systems Manager > Fleet Manager (ou EC2 > Instances > Details > AMI ID)",
            aws_cli_command="aws ssm describe-instance-information --output json > snapshots/ssm_instances.json",
            os_inspection_commands='Linux: cat /etc/os-release && uname -r | Windows: systeminfo | findstr /B /C:"OS Name" /C:"OS Version"',
            snapshot_filename_hint="snapshots/ssm_instances.json",
            decision_criteria="Confirmar SO base e planejar migração imutável caso esteja próximo do EOL.",
        ),
        ModernizationPlaybookGuide(
            playbook_id="PLAY-MOD-CACHE",
            title="Playbook 4: Inspeção de Engine ElastiCache / MemoryDB",
            target_scope="Clusters Redis / Memcached / Valkey sem EngineVersion",
            console_path="AWS Console > ElastiCache (ou MemoryDB) > Clusters > Engine version",
            aws_cli_command="aws elasticache describe-cache-clusters --output json > snapshots/elasticache.json",
            os_inspection_commands="N/A (serviço gerenciado AWS)",
            snapshot_filename_hint="snapshots/elasticache.json",
            decision_criteria="Avaliar upgrade para Redis 7.2 / Valkey gerenciado.",
        ),
        ModernizationPlaybookGuide(
            playbook_id="PLAY-MOD-EKS",
            title="Playbook 5: Inspeção de Versão Kubernetes no Amazon EKS",
            target_scope="Clusters EKS sem versão Kubernetes no CSV",
            console_path="AWS Console > EKS > Clusters > Overview > Kubernetes version",
            aws_cli_command="aws eks describe-cluster --name <CLUSTER_NAME> --output json > snapshots/eks_<CLUSTER_NAME>.json",
            os_inspection_commands="kubectl version --short",
            snapshot_filename_hint="snapshots/eks_<cluster>.json",
            decision_criteria="Confirmar se o cluster entrou em Extended Support pago no EKS.",
        ),
        ModernizationPlaybookGuide(
            playbook_id="PLAY-MOD-OPENSEARCH",
            title="Playbook 6: Inspeção de Versão Amazon OpenSearch / Elasticsearch",
            target_scope="Domínios OpenSearch/ES sem EngineVersion",
            console_path="AWS Console > OpenSearch Service > Domains > General information > Version",
            aws_cli_command="aws opensearch describe-domains --domain-names <DOMAIN_1> --output json > snapshots/opensearch.json",
            os_inspection_commands="N/A (serviço gerenciado AWS)",
            snapshot_filename_hint="snapshots/opensearch.json",
            decision_criteria="Planejar upgrade para versão OpenSearch 2.x suportada.",
        ),
        ModernizationPlaybookGuide(
            playbook_id="PLAY-MOD-OS-INTERNO",
            title="Playbook 7: Inspeção Manual de Serviços e Runtimes Dentro do SO",
            target_scope="Serviços internos, containers ECS ou hosts sem agente detalhado",
            console_path="AWS Console > Systems Manager > Session Manager (ou acesso SSH/Bastion autorizado)",
            aws_cli_command="aws ecs list-task-definitions --status ACTIVE --output json",
            os_inspection_commands="Linux: java -version; python3 --version; node -v; nginx -v; openssl version; systemctl list-units --type=service --state=running | Windows: dotnet --list-runtimes; Get-Service",
            snapshot_filename_hint="N/A (inspeção direta no host / repositório de imagens)",
            decision_criteria="Comparar versões em execução com políticas LTS e vulnerabilidades da PLA.",
        ),
    ]


def analyze_modernization(
    report_data: InventoryReportData,
    extraction: VersionExtractionResult,
    catalog: EolCatalog,
    orphan_analysis: Optional[OrphanAnalysisResult] = None,
    reference_date: Optional[str] = None,
) -> ModernizationAnalysisResult:
    """Evaluate extracted version signals against the EOL catalog, policy, and orphan status."""
    ref_dt = _parse_iso_date(reference_date) or date.today()
    ref_str = ref_dt.strftime("%Y-%m-%d")

    orphan_map: Dict[str, str] = {}
    if orphan_analysis:
        for cands in orphan_analysis.categories_breakdown.values():
            for cand in cands:
                orphan_map[cand.resource_identifier.lower()] = cand.status

    findings: List[ModernizationFinding] = []
    for sig in extraction.signals:
        ostatus = orphan_map.get(sig.resource_identifier.lower(), "-")
        is_orphan = ostatus != "-"

        cycles = catalog.get_cycles(sig.product_id)
        cur_cycle = _match_cycle(cycles, sig.current_version)

        eol_date_str = "-"
        days_to_eol: Optional[int] = None
        if cur_cycle is None:
            eol_status = STATUS_INVESTIGATE
            rec_ver = "-"
            rec_basis = "Manual"
            latest_str = "-"
            newer_stable: Optional[str] = None
        else:
            rec_cycle, rec_basis = _pick_recommended_cycle(
                cycles, sig.product_id, catalog.policy, ref_dt, current_cycle=cur_cycle
            )
            latest_pool = _filter_lambda_family(cycles, sig.product_id, cur_cycle)
            latest_cycle = _pick_latest_stable_cycle(latest_pool, ref_dt)

            rec_ver = rec_cycle.cycle if rec_cycle else "-"
            newer_stable = (
                latest_cycle.cycle
                if (
                    latest_cycle
                    and rec_cycle
                    and latest_cycle.cycle != rec_cycle.cycle
                    and _version_tuple(latest_cycle.cycle) > _version_tuple(rec_cycle.cycle)
                )
                else None
            )
            if newer_stable:
                latest_str = f"{newer_stable} (estável mais recente disponível)"
            elif latest_cycle and rec_cycle:
                latest_str = f"{latest_cycle.cycle} (já é a mais recente)"
            else:
                latest_str = "-"

            eol_dt = _parse_iso_date(cur_cycle.eol_date)
            if eol_dt is not None:
                eol_date_str = cur_cycle.eol_date or "-"
                days_to_eol = (eol_dt - ref_dt).days
            if cur_cycle.is_eol is True or (days_to_eol is not None and days_to_eol < 0):
                eol_status = STATUS_EOL
            elif days_to_eol is not None and days_to_eol <= catalog.policy.approaching_eol_days:
                eol_status = STATUS_EOL_SOON
            elif rec_cycle and _version_tuple(cur_cycle.cycle) < _version_tuple(rec_cycle.cycle):
                eol_status = STATUS_UPGRADE_RECOMMENDED
            else:
                eol_status = STATUS_UP_TO_DATE

        upgrade_path, mod_notes = _build_upgrade_path(
            sig,
            rec_ver,
            eol_status,
            is_orphan,
            ostatus,
            newer_stable_version=newer_stable,
            current_cycle=cur_cycle.cycle if cur_cycle else None,
        )
        if cur_cycle and cur_cycle.extended_support_date and eol_status == STATUS_EOL:
            mod_notes += f" Extended Support AWS até {cur_cycle.extended_support_date} (custo adicional)."

        findings.append(
            ModernizationFinding(
                resource_identifier=sig.resource_identifier,
                resource_arn=sig.resource_arn,
                resource_name=sig.resource_name,
                aws_service=sig.aws_service,
                resource_type=sig.resource_type,
                region=sig.region,
                inferred_app=sig.inferred_app,
                layer=sig.layer,
                product_id=sig.product_id,
                product_display=sig.product_display,
                current_version=sig.current_version,
                version_source=sig.version_source,
                eol_status=eol_status,
                eol_date=eol_date_str,
                days_to_eol=days_to_eol,
                recommended_version=rec_ver,
                recommendation_basis=rec_basis,
                latest_stable_version=latest_str,
                upgrade_path=upgrade_path,
                modernization_notes=mod_notes,
                is_orphan_candidate=is_orphan,
                orphan_status=ostatus,
                discrepancy_detected=bool(cur_cycle and cur_cycle.discrepancy_detected),
                discrepancy_note=cur_cycle.discrepancy_note if cur_cycle else "",
                playbook_id="PLAY-MOD-OS-INTERNO" if eol_status == STATUS_INVESTIGATE else None,
            )
        )

    findings.sort(key=lambda f: (-STATUS_PRIORITY_RANK.get(f.eol_status, 0), f.inferred_app, f.resource_identifier))
    status_counts = dict(Counter(f.eol_status for f in findings))
    if extraction.manual_items:
        status_counts[STATUS_INVESTIGATE] = status_counts.get(STATUS_INVESTIGATE, 0) + len(extraction.manual_items)

    orphan_overlap = sum(1 for f in findings if f.is_orphan_candidate) + sum(
        1 for m in extraction.manual_items if m.is_orphan_candidate
    )

    return ModernizationAnalysisResult(
        account_id=report_data.account_id,
        account_name=report_data.account_name,
        account_display=report_data.display_title,
        reference_date=ref_str,
        catalog_metadata=catalog.metadata,
        findings=findings,
        manual_items=extraction.manual_items,
        os_package_findings=extraction.os_package_findings,
        playbooks=build_modernization_playbooks(),
        snapshots_detected=extraction.snapshots_detected,
        status_counts=status_counts,
        orphan_overlap_count=orphan_overlap,
    )
