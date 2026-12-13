"""Write one run's ops detail rows to local CSV/JSON files.

Web runs normally live only in MongoDB and are exported through /ops. When
PERSIST_RUN_REPORTS is enabled, the same detail sets are also written under
RUNS_DIR/<username>/<run_id>/ so they can be inspected and shared directly.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Mapping, Sequence

from app.config import settings
from app.reporting.csv import render_detail_csv
from app.reporting.runs import RunContext

log = logging.getLogger(__name__)

REPORT_FILES: dict[str, str] = {
    "resolved": "resolved.csv",
    "failures": "failed_icons.csv",
    "no_logo": "no_logo_expected.csv",
    "unnormalized": "unnormalized.csv",
    "filtered": "filtered.csv",
    "validation": "validation_failures.csv",
    "attempts": "icon_attempts.csv",
}


def persist_run_reports(
    run: RunContext,
    summary: Mapping[str, Any],
    details: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    root: str | Path | None = None,
) -> Path:
    """Write the run's ops detail CSVs and summary JSON; return the run directory."""
    report_dir = Path(root or settings.runs_dir) / run.username / run.run_id
    report_dir.mkdir(parents=True, exist_ok=True)

    for kind, filename in REPORT_FILES.items():
        with (report_dir / filename).open("w", newline="", encoding="utf-8") as f:
            f.write(render_detail_csv(details.get(kind) or [], run.run_id, run.username))

    payload = {
        "run_id": run.run_id,
        "username": run.username,
        "started_at": run.started_at.isoformat(),
        **dict(summary),
        "reports_dir": str(report_dir),
    }
    (report_dir / "summary.json").write_text(
        json.dumps(payload, indent=2, default=str) + "\n",
        encoding="utf-8",
    )

    log.info("✓ Persisted run reports to %s", report_dir)
    return report_dir
