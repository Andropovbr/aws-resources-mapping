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

def test_render_mermaid_urlsafe_base64_for_mermaid_ink(tmp_path: Path):
    out_file = tmp_path / "urlsafe.png"
    fake_png = b"\x89PNG\r\n\x1a\n" + b"mermaidinkbytes"
    mermaid_code = "flowchart LR\n  A --> B\n  C --> D???"

    # Em base64 padrão, esse código gera '+' ou '/' e padding '='
    import base64
    std_b64 = base64.b64encode(mermaid_code.encode("utf-8")).decode("ascii")
    assert "/" in std_b64 or "+" in std_b64 or std_b64.endswith("=")

    mock_success_resp = MagicMock()
    mock_success_resp.read.return_value = fake_png
    mock_success_resp.__enter__.return_value = mock_success_resp

    requested_urls = []

    def side_effect(req, *args, **kwargs):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        requested_urls.append(url)
        if "kroki.io" in url:
            raise urllib.error.URLError("Kroki offline")
        return mock_success_resp

    with patch("shutil.which", return_value=None):
        with patch("urllib.request.urlopen", side_effect=side_effect):
            result = render_mermaid_to_png(mermaid_code, out_file, allow_web=True)
            assert result == out_file
            assert out_file.exists()
            assert out_file.read_bytes() == fake_png

            # Verifica se mermaid.ink foi chamado com base64 urlsafe sem '/' e sem '='
            assert len(requested_urls) == 2
            mermaid_ink_url = requested_urls[1]
            assert "mermaid.ink/img/" in mermaid_ink_url
            encoded_part = mermaid_ink_url.split("mermaid.ink/img/")[-1]
            assert "/" not in encoded_part
            assert "+" not in encoded_part
            assert not encoded_part.endswith("=")
            assert "_" in encoded_part or "-" in encoded_part

def test_render_mermaid_local_mmdc_failure_cleans_up_empty_file(tmp_path: Path):
    out_file = tmp_path / "corrupt.png"

    def fake_subprocess_failure(cmd, *args, **kwargs):
        out_file.write_bytes(b"")
        mock_proc = MagicMock()
        mock_proc.returncode = 1
        return mock_proc

    with patch("shutil.which", return_value="C:\\Tools\\mmdc.cmd"):
        with patch("subprocess.run", side_effect=fake_subprocess_failure):
            result = render_mermaid_to_png("flowchart LR\n  A --> B", out_file, allow_web=False)
            assert result is None
            assert not out_file.exists()
