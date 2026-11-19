import os
from src.modernization_models import (
    STATUS_EOL,
    STATUS_EOL_SOON,
    STATUS_INVESTIGATE,
    STATUS_UP_TO_DATE,
    STATUS_UPGRADE_RECOMMENDED,
    ModernizationAnalysisResult,
)


def _escape_md_cell(value: object) -> str:
    """Escape pipes and collapse line breaks for Markdown table cells."""
    text = str(value if value is not None else "")
    text = text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    return text.replace("|", "\\|")


def export_modernization_report_markdown(analysis: ModernizationAnalysisResult, output_path: str) -> None:
    """Exporta o relatório consultivo de EOL e modernização em formato Markdown."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    meta = analysis.catalog_metadata

    md = []
    md.append(f"# Relatório de Defasagem Tecnológica (EOL) e Modernização — {analysis.display_title}\n")
    md.append(
        "> **Aviso Consultivo:** As versões recomendadas priorizam ciclos LTS / *Standard Support* ou política "
        "corporativa homologada (`catalog/tech_policy.json`), mantendo visibilidade explícita da versão estável "
        "posterior quando disponível. Sempre valide compatibilidade de aplicação antes de executar upgrades em produção.\n"
    )

    md.append("## 1. Resumo Executivo & Status da Coleta\n")
    md.append("| Indicador | Valor | Observações |")
    md.append("| :--- | :--- | :--- |")
    md.append(f"| **Data de Referência** | `{_escape_md_cell(analysis.reference_date)}` | Base para cálculo de expiração EOL |")
    md.append(f"| **Modo do Catálogo EOL** | `{_escape_md_cell(meta.source_mode)}` | Primária: `endoflife.date` + Secundária: `AWS Docs` |")
    snapshots_label = (
        ", ".join(_escape_md_cell(s) for s in analysis.snapshots_detected)
        if analysis.snapshots_detected
        else "Nenhum (usando PLA + CSVs)"
    )
    md.append(
        f"| **Snapshots Locais Detectados** | `{len(analysis.snapshots_detected)}` | "
        f"{snapshots_label} |"
    )
    md.append(f"| **Componentes em EOL / Sem Suporte** | `{analysis.status_counts.get(STATUS_EOL, 0)}` | Ação prioritária / Extended Support pago |")
    md.append(f"| **Componentes com EOL Próximo** | `{analysis.status_counts.get(STATUS_EOL_SOON, 0)}` | Expiram dentro da janela configurada |")
    md.append(f"| **Suportado (Upgrade Recomendado)** | `{analysis.status_counts.get(STATUS_UPGRADE_RECOMMENDED, 0)}` | Abaixo da versão LTS/política recomendada |")
    md.append(f"| **Atualizado (LTS / Standard)** | `{analysis.status_counts.get(STATUS_UP_TO_DATE, 0)}` | Em conformidade com o alvo recomendado |")
    md.append(f"| **Ativos para Investigação Manual** | `{analysis.status_counts.get(STATUS_INVESTIGATE, 0)}` | Sem versão inferida nos insumos disponíveis |")
    md.append(f"| **Sobreposição com Recursos Órfãos** | `{analysis.orphan_overlap_count}` | Avaliar descomissionamento antes de modernizar |")
    md.append("\n")

    if meta.warnings:
        md.append("### Avisos de Coleta (Fallback Gracioso)\n")
        for w in meta.warnings:
            md.append(f"- **[WARNING]** {_escape_md_cell(w)}")
        md.append("\n")

    md.append("## 2. Matriz de Componentes, Versões e Caminhos de Modernização\n")
    if not analysis.findings:
        md.append("_Nenhum componente com versão identificada automaticamente a partir de snapshots ou PLA nesta execução._\n\n")
    else:
        md.append(
            "| Status EOL | Recurso / Ativo | Aplicação | Tecnologia | Versão Atual | "
            "Data EOL | Versão Recomendada (Alvo) | Versão Estável Posterior | Caminho de Atualização / Modernização |"
        )
        md.append("| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for f in analysis.findings:
            orphan_tag = f" *(Órfão: {_escape_md_cell(f.orphan_status)})*" if f.is_orphan_candidate else ""
            disc_tag = " `[DIVERGÊNCIA]`" if f.discrepancy_detected else ""
            md.append(
                f"| **{_escape_md_cell(f.eol_status)}**{disc_tag} | `{_escape_md_cell(f.resource_identifier)}`{orphan_tag} | "
                f"{_escape_md_cell(f.inferred_app)} | {_escape_md_cell(f.product_display)} | `{_escape_md_cell(f.current_version)}` | "
                f"{_escape_md_cell(f.eol_date)} | `{_escape_md_cell(f.recommended_version)}` ({_escape_md_cell(f.recommendation_basis)}) | "
                f"{_escape_md_cell(f.latest_stable_version)} | {_escape_md_cell(f.upgrade_path)} |"
            )
        md.append("\n")

    if meta.discrepancies:
        md.append("## 3. Divergências Detectadas Entre Fontes (`endoflife.date` vs `AWS Docs`)\n")
        md.append("| Produto | Ciclo | `endoflife.date` | `AWS Docs` | Resolução Adotada |")
        md.append("| :--- | :--- | :--- | :--- | :--- |")
        for d in meta.discrepancies:
            md.append(
                f"| {_escape_md_cell(d.product)} | `{_escape_md_cell(d.cycle)}` | "
                f"{_escape_md_cell(d.endoflife_value)} | {_escape_md_cell(d.aws_docs_value)} | "
                f"{_escape_md_cell(d.resolution)} |"
            )
        md.append("\n")

    md.append("## 4. Ativos Pendentes de Investigação Manual\n")
    if not analysis.manual_items:
        md.append("_Todos os serviços sensíveis a versão possuíam metadados em snapshots ou PLA._\n\n")
    else:
        md.append("| Recurso | Tipo | Aplicação | Região | Motivo | Playbook |")
        md.append("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for m in analysis.manual_items:
            orphan_note = f" (Órfão: {_escape_md_cell(m.orphan_status)})" if m.is_orphan_candidate else ""
            md.append(
                f"| `{_escape_md_cell(m.resource_identifier)}`{orphan_note} | {_escape_md_cell(m.resource_type)} | "
                f"{_escape_md_cell(m.inferred_app)} | {_escape_md_cell(m.region)} | "
                f"{_escape_md_cell(m.reason)} | [`{_escape_md_cell(m.playbook_id)}`](#{_escape_md_cell(m.playbook_id)}) |"
            )
        md.append("\n")

    md.append("## 5. Playbooks Práticos de Investigação Manual\n")
    md.append(
        "Execute os comandos abaixo para descobrir versões de serviços sem snapshot ou softwares internos do SO. "
        "Ao salvar os JSONs na subpasta `snapshots/` da conta, a próxima execução do pipeline fará a leitura automática.\n\n"
    )
    for pb in analysis.playbooks:
        md.append(f'<a id="{pb.playbook_id}"></a>')
        md.append(f"### {pb.title} (`{pb.playbook_id}`)\n")
        md.append(f"- **Escopo:** {pb.target_scope}")
        md.append(f"- **Caminho no Console AWS:** {pb.console_path}")
        md.append(f"- **Arquivo Snapshot Esperado:** `{pb.snapshot_filename_hint}`")
        md.append(f"- **Critério de Decisão:** {pb.decision_criteria}\n")
        md.append("```bash")
        md.append(f"# AWS CLI\n{pb.aws_cli_command}")
        if pb.os_inspection_commands and pb.os_inspection_commands != "N/A (serviço gerenciado AWS)":
            md.append(f"\n# Inspeção dentro do SO\n{pb.os_inspection_commands}")
        md.append("```\n")

    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(md))
