# Word Architecture Diagram Rendering Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Integrar a compilação e renderização visual de diagramas Mermaid em imagens PNG de alta resolução incorporadas diretamente nos documentos executivos Word (.docx) e persistidas na pasta `output/diagrams/`.

**Architecture:** Implementar um módulo independente `src/exporters/diagram_renderer.py` com estratégia de resolução híbrida (CLI local `mmdc` -> Web API Kroki/Mermaid.ink via `urllib.request` nativo -> fallback seguro para código Consolas). Atualizar `src/exporters/docx_report.py` para detectar blocos ````mermaid`, renderizar/obter a imagem PNG e inseri-la centralizada com legenda no Word. Atualizar `src/main.py` para criar `output/diagrams/`, passar o diretório ao exportador e adicionar a flag `--no-diagram-images`.

**Tech Stack:** Python 3.10+, python-docx, urllib.request, subprocess, shutil, pytest.

**Spec:** [docs/superpowers/specs/2026-11-12-word-architecture-diagram-rendering-design.md](file:///C:/Users/andre.luiz/Documents/github/resources%20multicanais/docs/superpowers/specs/2026-11-12-word-architecture-diagram-rendering-design.md)

## Global Constraints

- **Offline-first e Resiliência:** Caso a máquina esteja sem conexão ou ferramentas, o pipeline nunca deve quebrar; ele emite aviso e mantém o bloco textual Consolas no Word.
- **Zero novas dependências de terceiros:** Não adicionar novos pacotes no `pip`. Utilizar exclusivamente a biblioteca padrão do Python (`urllib.request`, `base64`, `subprocess`, `shutil`, `pathlib`) e o `python-docx` já existente.
- **Diretório dedicado:** Diagramas renderizados avulsos devem ser salvos em `output/diagrams/`.
- **Estilização Word:** Diagramas no documento Word devem ser centralizados, com largura ajustada para `Inches(6.0)` e acompanhados de legenda corporativa em itálico 8.5pt cinza.
- **Preservação de Regressão:** Todos os testes automatizados existentes (87+ testes) devem continuar passando.

---

### Task 1: Módulo Renderizador de Diagramas (`diagram_renderer.py`)

**Files:**
- Create: `src/exporters/diagram_renderer.py`
- Test: `tests/test_diagram_renderer.py`

**Interfaces:**
- Produces: `render_mermaid_to_png(mermaid_code: str, output_png_path: Union[str, Path], timeout_seconds: int = 10, allow_web: bool = True) -> Optional[Path]`
- Consumes: Biblioteca padrão do Python (`urllib.request`, `base64`, `subprocess`, `shutil`, `pathlib`, `re`, `os`).

- [ ] **Step 1: Write the failing unit tests for `diagram_renderer`**

Criar `tests/test_diagram_renderer.py`:
```python
from pathlib import Path
from unittest.mock import patch, MagicMock
import urllib.error
import pytest

from src.exporters.diagram_renderer import (
    render_mermaid_to_png,
    _sanitize_mermaid_code,
    _is_valid_image_bytes
)

def test_sanitize_mermaid_code():
    raw = "```mermaid\nflowchart LR\n  A --> B\n```"
    sanitized = _sanitize_mermaid_code(raw)
    assert sanitized == "flowchart LR\n  A --> B"
    assert "```" not in sanitized

def test_is_valid_image_bytes():
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    jpg_bytes = b"\xff\xd8\xff\xe0\x00\x10JFIF"
    html_error = b"<html><head><title>Error</title></head><body>500 Internal Server Error</body></html>"
    empty = b""

    assert _is_valid_image_bytes(png_bytes) is True
    assert _is_valid_image_bytes(jpg_bytes) is True
    assert _is_valid_image_bytes(html_error) is False
    assert _is_valid_image_bytes(empty) is False

def test_render_mermaid_empty_returns_none(tmp_path: Path):
    out_file = tmp_path / "empty.png"
    result = render_mermaid_to_png("", out_file)
    assert result is None
    assert not out_file.exists()

def test_render_mermaid_allow_web_false_no_cli(tmp_path: Path):
    out_file = tmp_path / "no_web.png"
    with patch("shutil.which", return_value=None):
        result = render_mermaid_to_png("flowchart LR\n  A --> B", out_file, allow_web=False)
        assert result is None
        assert not out_file.exists()

def test_render_mermaid_kroki_success(tmp_path: Path):
    out_file = tmp_path / "diagram.png"
    fake_png = b"\x89PNG\r\n\x1a\n" + b"fakepngcontent12345"

    mock_resp = MagicMock()
    mock_resp.read.return_value = fake_png
    mock_resp.__enter__.return_value = mock_resp

    with patch("shutil.which", return_value=None):
        with patch("urllib.request.urlopen", return_value=mock_resp) as mock_urlopen:
            result = render_mermaid_to_png("flowchart LR\n  A --> B", out_file, allow_web=True)
            assert result == out_file
            assert out_file.exists()
            assert out_file.read_bytes() == fake_png
            assert mock_urlopen.called

def test_render_mermaid_kroki_fails_fallback_to_mermaid_ink(tmp_path: Path):
    out_file = tmp_path / "fallback.png"
    fake_png = b"\x89PNG\r\n\x1a\n" + b"mermaidinkbytes"

    mock_success_resp = MagicMock()
    mock_success_resp.read.return_value = fake_png
    mock_success_resp.__enter__.return_value = mock_success_resp

    def side_effect(req, *args, **kwargs):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "kroki.io" in url:
            raise urllib.error.URLError("Connection refused")
        return mock_success_resp

    with patch("shutil.which", return_value=None):
        with patch("urllib.request.urlopen", side_effect=side_effect):
            result = render_mermaid_to_png("flowchart LR\n  A --> B", out_file, allow_web=True)
            assert result == out_file
            assert out_file.exists()
            assert out_file.read_bytes() == fake_png

def test_render_mermaid_total_network_failure_returns_none(tmp_path: Path):
    out_file = tmp_path / "failed.png"
    with patch("shutil.which", return_value=None):
        with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("Network unreachable")):
            result = render_mermaid_to_png("flowchart LR\n  A --> B", out_file, allow_web=True)
            assert result is None
            assert not out_file.exists()

def test_render_mermaid_via_local_mmdc(tmp_path: Path):
    out_file = tmp_path / "local.png"
    fake_png = b"\x89PNG\r\n\x1a\n" + b"localmmdcbytes"

    def fake_subprocess_run(cmd, *args, **kwargs):
        # Escreve o arquivo simulando o mmdc
        out_file.write_bytes(fake_png)
        mock_proc = MagicMock()
        mock_proc.returncode = 0
        return mock_proc

    with patch("shutil.which", return_value="C:\\Tools\\mmdc.cmd"):
        with patch("subprocess.run", side_effect=fake_subprocess_run):
            result = render_mermaid_to_png("flowchart LR\n  A --> B", out_file, allow_web=False)
            assert result == out_file
            assert out_file.exists()
            assert out_file.read_bytes() == fake_png
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_diagram_renderer.py -v`  
Expected: FAIL with `ModuleNotFoundError: No module named 'src.exporters.diagram_renderer'`

- [ ] **Step 3: Implement `src/exporters/diagram_renderer.py`**

Criar `src/exporters/diagram_renderer.py`:
```python
import base64
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from typing import Optional, Union
import urllib.error
import urllib.request

KROKI_URL = "https://kroki.io/mermaid/png"
MERMAID_INK_URL_TEMPLATE = "https://mermaid.ink/img/{encoded}"

def _sanitize_mermaid_code(raw_code: str) -> str:
    """Remove delimitadores de markdown e normaliza quebras de linha."""
    cleaned = raw_code.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\n?", "", cleaned)
    if cleaned.endswith("```"):
        cleaned = re.sub(r"\n?```$", "", cleaned)
    return cleaned.strip()

def _is_valid_image_bytes(data: bytes) -> bool:
    """Verifica se os bytes correspondem a uma assinatura de imagem válida (PNG ou JPEG)."""
    if not data or len(data) < 8:
        return False
    # Assinatura PNG: \x89PNG\r\n\x1a\n
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    # Assinatura JPEG: \xff\xd8
    if data.startswith(b"\xff\xd8"):
        return True
    return False

def _render_via_local_mmdc(mermaid_code: str, output_path: Path) -> bool:
    """Tenta renderizar o diagrama usando a ferramenta local mmdc se presente no PATH."""
    mmdc_path = shutil.which("mmdc")
    if not mmdc_path:
        return False

    with tempfile.NamedTemporaryFile("w", suffix=".mmd", delete=False, encoding="utf-8") as temp_mmd:
        temp_mmd.write(mermaid_code)
        temp_mmd_path = temp_mmd.name

    try:
        cmd = [
            mmdc_path,
            "-i", temp_mmd_path,
            "-o", str(output_path),
            "-b", "transparent"
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20, check=False)
        if res.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0:
            return True
    except Exception as exc:
        print(f"[AVISO] Falha ao executar mmdc local: {exc}")
    finally:
        if os.path.exists(temp_mmd_path):
            try:
                os.remove(temp_mmd_path)
            except OSError:
                pass
    return False

def _fetch_from_kroki(mermaid_code: str, timeout: int) -> Optional[bytes]:
    """Obtém imagem PNG através da API Kroki."""
    try:
        data = mermaid_code.encode("utf-8")
        req = urllib.request.Request(
            KROKI_URL,
            data=data,
            headers={
                "Content-Type": "text/plain; charset=utf-8",
                "User-Agent": "AWS-FinOps-Pipeline"
            }
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            content = resp.read()
            if _is_valid_image_bytes(content):
                return content
    except Exception as e:
        print(f"[AVISO] Kroki rendering indisponível: {e}")
    return None

def _fetch_from_mermaid_ink(mermaid_code: str, timeout: int) -> Optional[bytes]:
    """Obtém imagem PNG/JPEG através da API Mermaid.ink."""
    try:
        encoded = base64.b64encode(mermaid_code.encode("utf-8")).decode("ascii")
        url = MERMAID_INK_URL_TEMPLATE.format(encoded=encoded)
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "AWS-FinOps-Pipeline"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            content = resp.read()
            if _is_valid_image_bytes(content):
                return content
    except Exception as e:
        print(f"[AVISO] Mermaid.ink rendering indisponível: {e}")
    return None

def render_mermaid_to_png(
    mermaid_code: str,
    output_png_path: Union[str, Path],
    timeout_seconds: int = 10,
    allow_web: bool = True
) -> Optional[Path]:
    """
    Renderiza código Mermaid para um arquivo PNG.

    1. Tenta CLI local `mmdc`.
    2. Se indisponível e allow_web=True, consulta Kroki (com fallback para mermaid.ink).
    3. Em caso de falha de todos os métodos, retorna None.
    """
    code = _sanitize_mermaid_code(mermaid_code)
    if not code:
        return None

    out_path = Path(output_png_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # 1. Estratégia Local (mmdc)
    if _render_via_local_mmdc(code, out_path):
        return out_path

    # Se não permitir chamadas web e não tiver CLI local
    if not allow_web:
        return None

    # 2. Estratégia Web (Kroki -> Mermaid.ink)
    img_data = _fetch_from_kroki(code, timeout=timeout_seconds)
    if not img_data:
        img_data = _fetch_from_mermaid_ink(code, timeout=timeout_seconds)

    if img_data:
        try:
            out_path.write_bytes(img_data)
            return out_path
        except Exception as e:
            print(f"[AVISO] Erro ao gravar arquivo de imagem {out_path}: {e}")
            return None

    return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_diagram_renderer.py -v`  
Expected: PASS (all tests pass)

- [ ] **Step 5: Commit**

```bash
git add src/exporters/diagram_renderer.py tests/test_diagram_renderer.py
git commit -m "feat(renderer): add hybrid mermaid to png diagram renderer with web fallback"
```

---

### Task 2: Integração de Imagens no Exportador Word (`docx_report.py`)

**Files:**
- Modify: `src/exporters/docx_report.py`
- Modify: `tests/test_docx_exporter.py`

**Interfaces:**
- Consumes: `render_mermaid_to_png` de `src.exporters.diagram_renderer`
- Produces: `convert_markdown_to_docx(markdown_path: str, output_docx_path: str, diagrams_dir: Optional[str] = None, allow_web_diagrams: bool = True) -> str`

- [ ] **Step 1: Write the failing tests in `tests/test_docx_exporter.py`**

Adicionar testes em `tests/test_docx_exporter.py`:
```python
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

    fake_png = b"\x89PNG\r\n\x1a\n" + b"fake_valid_png_content"
    
    def fake_render(code, out_path, **kwargs):
        p = Path(out_path)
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_docx_exporter.py::test_convert_markdown_to_docx_with_mermaid_image -v`  
Expected: FAIL (argument mismatch or inline_shapes == 0)

- [ ] **Step 3: Implement updates in `src/exporters/docx_report.py`**

Modificar `src/exporters/docx_report.py`:
- Importar `render_mermaid_to_png` de `src.exporters.diagram_renderer`.
- Atualizar assinatura de `convert_markdown_to_docx`:
  ```python
  def convert_markdown_to_docx(
      markdown_path: str,
      output_docx_path: str,
      diagrams_dir: Optional[str] = None,
      allow_web_diagrams: bool = True
  ) -> str:
  ```
- Rastrear contexto atual (`current_context = ""`) quando encontrar cabeçalhos `#`, `##`, `###`.
- Identificar se o bloco de código é `mermaid` (`code_block_lang = stripped[3:].strip().lower()`).
- No `flush_code_block()`:
  - Se `code_block_lang == "mermaid"`:
    - Definir pasta de diagramas (usar `diagrams_dir` se fornecido, senão `Path(output_docx_path).parent.parent / "diagrams"`).
    - Montar nome do arquivo sanitizado a partir de `current_context` e índice de diagrama (`diagram_counter`).
    - Chamar `render_mermaid_to_png(code_text, img_path, allow_web=allow_web_diagrams)`.
    - Se retornar `Path` válido e arquivo existir:
      - Adicionar parágrafo centralizado com imagem `doc.add_picture(str(img_path), width=Inches(6.0))`.
      - Adicionar parágrafo de legenda em itálico 8.5pt cinza (`Figura: Diagrama de Topologia & Arquitetura — {legenda}`).
      - Limpar buffer e encerrar bloco sem renderizar texto monoespaçado.
  - Caso contrário (ou se a renderização retornar `None`):
    - Executar a rotina existente de parágrafo monoespaçado em Consolas.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_docx_exporter.py -v`  
Expected: PASS (all tests in test_docx_exporter pass)

- [ ] **Step 5: Commit**

```bash
git add src/exporters/docx_report.py tests/test_docx_exporter.py
git commit -m "feat(docx): render and embed visual mermaid diagram images with captions"
```

---

### Task 3: Pipeline Principal, Diretório `output/diagrams/` e Flag CLI

**Files:**
- Modify: `src/main.py`
- Modify: `tests/test_e2e.py`

**Interfaces:**
- Consumes: `convert_markdown_to_docx` atualizado
- Produces: CLI com suporte a `--no-diagram-images` e criação de `output/diagrams/`.

- [ ] **Step 1: Write failing e2e tests for diagrams and `--no-diagram-images`**

Em `tests/test_e2e.py`, adicionar asserções:
- Verificar que `(out_dir / "diagrams").exists()` após a execução do pipeline.
- Adicionar teste `test_main_cli_no_diagram_images(tmp_path: Path, monkeypatch)` validando execução com flag `--no-diagram-images`.

```python
def test_main_cli_no_diagram_images(tmp_path: Path, monkeypatch):
    csv_file = tmp_path / "resources.csv"
    header = "Identificador,ARN,Tipo de recurso,Região,Conta da AWS,Aplicação,CfnResourceType,LastReportedAt,Serviço,Tags\n"
    row = "alb-test,arn:aws:elasticloadbalancing:ca-central-1:807445251352:loadbalancer/app/alb-test/1,elasticloadbalancing:loadbalancer,ca-central-1,807445251352,-,AWS::ElasticLoadBalancingV2::LoadBalancer,2026-10-10,elasticloadbalancing,0\n"
    csv_file.write_text(header + row, encoding="utf-8")

    out_dir = tmp_path / "output"
    test_args = [
        "src/main.py",
        "--input-dir", str(tmp_path),
        "--output-dir", str(out_dir),
        "--account", "offline-account",
        "--no-diagram-images"
    ]
    monkeypatch.setattr("sys.argv", test_args)
    main()

    assert (out_dir / "diagrams").exists()
    assert (out_dir / "docs" / "relatorio_arquitetura_aplicacoes_offline-account.docx").exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_e2e.py::test_main_cli_no_diagram_images -v`  
Expected: FAIL (unrecognized argument `--no-diagram-images`)

- [ ] **Step 3: Update `src/main.py`**

Em `src/main.py`:
1. Atualizar assinatura de `run_pipeline`:
   ```python
   def run_pipeline(
       input_dir: str,
       output_dir: str,
       account: str = "",
       catalog: str = "",
       no_diagram_images: bool = False
   ) -> Tuple[str, str, str, str, str]:
   ```
2. Criar pasta `diagrams_dir = out_path / "diagrams"` com `diagrams_dir.mkdir(parents=True, exist_ok=True)`.
3. Na chamada de `convert_markdown_to_docx(topology_md_path, topology_docx)`:
   ```python
   convert_markdown_to_docx(
       topology_md_path,
       topology_docx,
       diagrams_dir=str(diagrams_dir),
       allow_web_diagrams=not no_diagram_images
   )
   ```
4. Em `main()`:
   Adicionar argumento:
   ```python
   parser.add_argument(
       "--no-diagram-images",
       action="store_true",
       default=False,
       help="Desabilita renderização de imagens para diagramas de arquitetura (mantém código Mermaid em texto)"
   )
   ```
   E repassar `args.no_diagram_images` para `run_pipeline`.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_e2e.py -v`  
Expected: PASS (all tests in test_e2e pass)

- [ ] **Step 5: Commit**

```bash
git add src/main.py tests/test_e2e.py
git commit -m "feat(cli): integrate output/diagrams directory and --no-diagram-images flag"
```

---

### Task 4: Atualização da Documentação (`README.md`) e Validação Global

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Update `README.md`**
- Adicionar a pasta `output/diagrams/` na árvore de estrutura do repositório e na tabela de entregáveis.
- Explicar a renderização visual de diagramas no relatório Word (.docx) e o comportamento híbrido (local / web com Kroki / Mermaid.ink / fallback).
- Documentar o novo parâmetro `--no-diagram-images` na tabela de parâmetros de linha de comando.

- [ ] **Step 2: Run full test suite**

Run: `pytest -v`  
Expected: PASS (100% dos testes passando sem regressões)

- [ ] **Step 3: Commit**

```bash
git add README.md
git commit -m "docs: document visual architecture diagram rendering and --no-diagram-images flag"
```
