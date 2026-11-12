from pathlib import Path
from unittest.mock import patch
import docx
import pytest

from src.exporters.docx_report import convert_markdown_to_docx


def test_convert_markdown_to_docx_basic(tmp_path: Path):
    md_file = tmp_path / "test.md"
    docx_file = tmp_path / "docs" / "test.docx"

    content = (
        "# Título Principal\n\n"
        "> Este é um aviso consultivo importante.\n\n"
        "## Subtítulo 1\n\n"
        "Este é um parágrafo normal com texto **em negrito** e código `inline`.\n\n"
        "### Listas e Comandos\n\n"
        "- Item de lista 1\n"
        "- Item de lista 2\n\n"
        "1. Primeiro passo\n"
        "2. Segundo passo\n\n"
        "```bash\n"
        "aws ec2 describe-instances --output table\n"
        "aws s3 ls\n"
        "```\n\n"
        "## Tabela de Dados\n\n"
        "| Coluna A | Coluna B | Coluna C |\n"
        "| :--- | :--- | :--- |\n"
        "| Valor 1 | Valor 2<br>Linha 2 | [`Link`](#pb-1) |\n"
        "| **Negrito** | `Código` | *Itálico* |\n"
    )
    md_file.write_text(content, encoding="utf-8")

    result_path = convert_markdown_to_docx(str(md_file), str(docx_file))
    assert Path(result_path).exists()

    doc = docx.Document(result_path)

    # Paragraphs check
    paras = [p.text for p in doc.paragraphs if p.text.strip()]
    assert any("Título Principal" in p for p in paras)
    assert any("Este é um aviso consultivo importante." in p for p in paras)
    assert any("Subtítulo 1" in p for p in paras)
    assert any("Item de lista 1" in p for p in paras)
    assert any("Primeiro passo" in p for p in paras)
    assert any("aws ec2 describe-instances" in p for p in paras)

    # Tables check
    assert len(doc.tables) == 1
    table = doc.tables[0]
    assert len(table.rows) == 3
    assert table.rows[0].cells[0].text == "Coluna A"
    assert "Linha 2" in table.rows[1].cells[1].text
    assert table.rows[1].cells[2].text == "Link"
    assert table.rows[2].cells[0].text == "Negrito"


def test_convert_markdown_to_docx_empty(tmp_path: Path):
    md_file = tmp_path / "empty.md"
    docx_file = tmp_path / "empty.docx"
    md_file.write_text("", encoding="utf-8")

    result_path = convert_markdown_to_docx(str(md_file), str(docx_file))
    assert Path(result_path).exists()
    doc = docx.Document(result_path)
    assert len(doc.paragraphs) == 0 or all(p.text == "" for p in doc.paragraphs)


def test_convert_markdown_to_docx_nested_dir(tmp_path: Path):
    md_file = tmp_path / "report.md"
    md_file.write_text("# Test Title\nParagraph", encoding="utf-8")
    nested_docx = tmp_path / "deep" / "nested" / "subfolder" / "report.docx"

    convert_markdown_to_docx(str(md_file), str(nested_docx))
    assert nested_docx.exists()


def test_convert_markdown_to_docx_with_mermaid_image(tmp_path: Path):
    md_file = tmp_path / "topo.md"
    docx_file = tmp_path / "docs" / "topo.docx"
    diagrams_dir = tmp_path / "diagrams"

    content = (
        "# Relatório de Topologia\n\n"
        "## Aplicação: Sistema de Vendas\n\n"
        "```mermaid\n"
        "flowchart LR\n"
        "  ALB[Load Balancer] --> App[Instância EC2]\n"
        "```\n\n"
        "Texto subsequente.\n"
    )
    md_file.write_text(content, encoding="utf-8")

    fake_png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
        b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\xdacd\xf8\xcfP\x0f\x00\x03\x86\x01\x80Z4}k"
        b"\x00\x00\x00\x00IEND\xaeB`\x82"
    )

    captured_paths = []
    def fake_render(code, out_path, **kwargs):
        p = Path(out_path)
        captured_paths.append(p)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(fake_png)
        return p

    with patch("src.exporters.docx_report.render_mermaid_to_png", side_effect=fake_render):
        res = convert_markdown_to_docx(
            str(md_file),
            str(docx_file),
            diagrams_dir=str(diagrams_dir),
            allow_web_diagrams=True
        )
        assert Path(res).exists()
        assert len(captured_paths) == 1
        # Verifica normalização NFKD sem acentos (ç -> c, ã -> a)
        assert "aplicacao_sistema_de_vendas" in captured_paths[0].name

        doc = docx.Document(res)
        # Verifica se inline_shapes contém a imagem inserida
        assert len(doc.inline_shapes) >= 1
        # Verifica se legenda foi gerada
        texts = [p.text for p in doc.paragraphs]
        assert any("Figura: Diagrama de Topologia & Arquitetura" in t for t in texts)


def test_convert_markdown_to_docx_with_mermaid_fallback_to_text(tmp_path: Path):
    md_file = tmp_path / "fallback.md"
    docx_file = tmp_path / "docs" / "fallback.docx"

    content = (
        "## Aplicação: Legado\n\n"
        "```mermaid\n"
        "flowchart LR\n"
        "  A --> B\n"
        "```\n"
    )
    md_file.write_text(content, encoding="utf-8")

    # Renderizador retorna None simulando erro ou offline
    with patch("src.exporters.docx_report.render_mermaid_to_png", return_value=None):
        res = convert_markdown_to_docx(
            str(md_file),
            str(docx_file),
            allow_web_diagrams=False
        )
        assert Path(res).exists()

        doc = docx.Document(res)
        # Nenhuma imagem inserida
        assert len(doc.inline_shapes) == 0
        # Texto Consolas preservado no parágrafo
        texts = [p.text for p in doc.paragraphs]
        assert any("flowchart LR" in t for t in texts)


def test_convert_markdown_to_docx_permission_error_message(tmp_path: Path):
    md_file = tmp_path / "test.md"
    md_file.write_text("# Test\n", encoding="utf-8")
    docx_file = tmp_path / "test.docx"

    with patch("docx.document.Document.save", side_effect=PermissionError(13, "Permission denied")):
        with pytest.raises(PermissionError, match="porque o arquivo já está aberto no Microsoft Word"):
            convert_markdown_to_docx(str(md_file), str(docx_file))

