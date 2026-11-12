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
        elif output_path.exists():
            try:
                output_path.unlink()
            except OSError:
                pass
    except Exception as exc:
        print(f"[AVISO] Falha ao executar mmdc local: {exc}")
        if output_path.exists():
            try:
                output_path.unlink()
            except OSError:
                pass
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
        encoded = base64.urlsafe_b64encode(mermaid_code.encode("utf-8")).decode("ascii").rstrip("=")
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
