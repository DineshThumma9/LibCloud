import csv
import io
from pathlib import Path
from typing import Any, Mapping, Sequence, Union


def write_csv_rows(filepath: Union[str, Path], fieldnames: Sequence[str], rows: Sequence[dict]) -> Path:
    out_path = Path(filepath)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(
            {key: csv_safe(value) for key, value in row.items()}
            for row in rows
        )
    return out_path


def csv_safe(value: Any) -> str:
    """Prevent spreadsheet formula injection from package names."""
    text = "" if value is None else str(value)
    if text.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + text
    return text


def render_detail_csv(
    rows: Sequence[Mapping[str, Any]],
    run_id: str,
    username: str,
) -> str:
    """Render run detail rows with identity columns and formula-safe values."""
    decorated = [{**row, "run_id": run_id, "username": username} for row in rows]
    fieldnames = ["run_id", "username"]
    for row in decorated:
        for key in row:
            if key not in fieldnames:
                fieldnames.append(key)

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(
        {key: csv_safe(value) for key, value in row.items()}
        for row in decorated
    )
    return buffer.getvalue()
