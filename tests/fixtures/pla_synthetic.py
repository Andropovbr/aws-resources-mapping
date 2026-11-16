from pathlib import Path
from typing import Dict, List, Optional
import openpyxl
from src.vulnerability_models import PLA_OFFICIAL_HEADERS


def create_synthetic_pla_xlsx(
    output_path: Path,
    rows: Optional[List[Dict[str, object]]] = None,
    headers: Optional[List[str]] = None,
) -> Path:
    """Cria um arquivo XLSX sintético do PLA para testes automatizados sem dados reais."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Planilha1"

    active_headers = headers if headers is not None else list(PLA_OFFICIAL_HEADERS)
    ws.append(active_headers)

    for row_data in (rows or []):
        row_values = [row_data.get(col, "") for col in active_headers]
        ws.append(row_values)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return output_path
