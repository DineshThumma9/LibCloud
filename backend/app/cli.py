"""Developer & AI-friendly CLI for LibCloud scans, run audits, diffs, and cache cleanup."""
from __future__ import annotations

import asyncio
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from app.config import settings
from app.jobs import JobManager
from app.services.pipeline import run_pipeline
from app.deps import get_db
from app.reporting.evaluation import build_evaluation, score_evaluation

app = typer.Typer(help="LibCloud developer & AI testing CLI.", no_args_is_help=True)
console = Console()


def _runs_root() -> Path:
    return Path(settings.runs_dir)


def _load_completed_runs(user: str) -> list[dict]:
    user_dir = _runs_root() / user.strip().lower()
    if not user_dir.exists():
        return []
    runs = []
    for sp in sorted(user_dir.glob("*/summary.json")):
        data = json.loads(sp.read_text())
        if data.get("status") == "completed":
            runs.append(data)
    return runs


def _load_run_summary(user: str, run_id: str) -> Optional[dict]:
    if not run_id:
        return None
    sp = _runs_root() / user.strip().lower() / run_id / "summary.json"
    if not sp.exists():
        return None
    return json.loads(sp.read_text())


def _drain_job_events(jm: JobManager) -> tuple[str, str]:
    """Extract (run_id, error_message) from a completed JobManager queue."""
    run_id = ""
    error_msg = ""
    while not jm.queue.empty():
        ev = jm.queue.get_nowait()
        data = ev.data if isinstance(ev.data, dict) else {}
        if data.get("run_id"):
            run_id = data["run_id"]
        if ev.type == "error" and data.get("message"):
            error_msg = str(data["message"])
    return run_id, error_msg


@app.command()
def scan(
    usernames: list[str] = typer.Argument(..., help="One or more GitHub usernames to scan."),
    json_out: bool = typer.Option(False, "--json", help="Print machine-readable JSON output."),
    scan_all: bool = typer.Option(False, "--scan-all", help="Scan every eligible repository instead of the 300 most recent."),
):
    """Run the dependency scan pipeline for one or more GitHub users."""

    async def _run_all() -> list[dict]:
        results = []
        for user in usernames:
            if not json_out:
                console.print(f"[bold cyan]Scanning[/bold cyan] {user}...")
            jm = JobManager()
            await run_pipeline(jm, user, scan_all=scan_all)
            run_id, error_msg = _drain_job_events(jm)
            summary = _load_run_summary(user, run_id) or {
                "username": user,
                "run_id": run_id or "?",
                "status": "failed" if error_msg else "completed",
            }
            if error_msg and not summary.get("error"):
                summary["error"] = error_msg
            results.append(summary)
        return results

    results = asyncio.run(_run_all())
    had_failure = any(s.get("status") != "completed" or s.get("error") for s in results)
    if json_out:
        typer.echo(json.dumps(results, indent=2))
        if had_failure:
            raise typer.Exit(code=1)
        return

    table = Table(title="Scan Results")
    for col in ("User", "Run ID", "Status", "Pkgs", "Resolved", "Failed", "Unnorm", "Filtered", "Duration"):
        table.add_column(col, justify="right" if col not in ("User", "Run ID", "Status") else "left")
    for s in results:
        table.add_row(
            s.get("username", "?"),
            s.get("run_id", "?"),
            s.get("status", "?"),
            str(s.get("package_count", 0)),
            str(s.get("resolved_count", 0)),
            str(s.get("failed_count", 0)),
            str(s.get("unnormalized_count", 0)),
            str(s.get("filtered_count", 0)),
            f"{(s.get('duration_ms') or 0) / 1000:.1f}s",
        )
    console.print(table)
    if had_failure:
        for s in results:
            if s.get("error"):
                console.print(f"[red]{s.get('username', '?')}: {s['error']}[/red]")
        raise typer.Exit(code=1)


@app.command()
def audit(
    date: Optional[str] = typer.Option(None, "--date", help="Filter run_ids starting with YYYYMMDD."),
    limit: int = typer.Option(25, "--limit", help="Max rows per section."),
    json_out: bool = typer.Option(False, "--json", help="Print machine-readable JSON output."),
    include_benchmarks: bool = typer.Option(False, "--include-benchmarks", help="Include saved benchmark runs."),
):
    """Aggregate failed icons and unnormalized packages across stored runs."""
    pattern = f"*/{date}*" if date else "*/*"
    run_dirs = [p for p in sorted(_runs_root().glob(pattern)) if (p / "summary.json").exists()]
    if include_benchmarks:
        known = {(p.parent.name, p.name) for p in run_dirs}
        for summary in sorted((_runs_root().parent / "benchmarks").rglob("summary.json")):
            d = summary.parent
            key = (d.parent.name, d.name)
            if (not date or d.name.startswith(date)) and key not in known:
                run_dirs.append(d)
                known.add(key)

    failed = defaultdict(lambda: {"users": set(), "count": 0})
    unnorm = defaultdict(lambda: {"users": set(), "count": 0})

    for d in run_dirs:
        user = d.parent.name
        f_csv = d / "failed_icons.csv"
        if f_csv.exists():
            with f_csv.open() as fh:
                for row in csv.DictReader(fh):
                    key = (row["norm_name"].lstrip("'"), row["dep_origin"])
                    failed[key]["users"].add(user)
                    failed[key]["count"] += int(row.get("count") or 1)
        u_csv = d / "unnormalized.csv"
        if u_csv.exists():
            with u_csv.open() as fh:
                for row in csv.DictReader(fh):
                    key = (row["cleaned_name"].lstrip("'"), row["language"])
                    unnorm[key]["users"].add(user)
                    unnorm[key]["count"] += int(row.get("count") or 1)

    top_failed = [
        {"name": k[0], "origin": k[1], "users": len(v["users"]), "count": v["count"]}
        for k, v in sorted(failed.items(), key=lambda x: (-len(x[1]["users"]), -x[1]["count"], x[0][0]))[:limit]
    ]
    top_unnorm = [
        {"name": k[0], "lang": k[1], "users": len(v["users"]), "count": v["count"]}
        for k, v in sorted(unnorm.items(), key=lambda x: (-len(x[1]["users"]), -x[1]["count"], x[0][0]))[:limit]
    ]

    if json_out:
        typer.echo(json.dumps({"runs": len(run_dirs), "failed": top_failed, "unnormalized": top_unnorm}, indent=2))
        return

    for title, rows, key2 in (("Top Failed Icons", top_failed, "origin"), ("Top Unnormalized", top_unnorm, "lang")):
        table = Table(title=f"{title} ({len(run_dirs)} runs)")
        table.add_column("Package")
        table.add_column(key2.title())
        table.add_column("Users", justify="right")
        table.add_column("Count", justify="right")
        for r in rows:
            table.add_row(r["name"], r[key2], str(r["users"]), str(r["count"]))
        console.print(table)


@app.command("evaluation-build")
def evaluation_build(
    out: Path = typer.Option(..., "--out", help="Output CSV; existing labels are preserved."),
    date: str = typer.Option("", "--date", help="Run ID prefix (YYYYMMDD)."),
    limit: int = typer.Option(500, "--limit", min=1, help="Target review sample size."),
    roots: Optional[list[Path]] = typer.Option(None, "--root", help="Override report roots; repeatable."),
):
    """Build a stratified logo evaluation dataset from historical run reports."""
    run_root = _runs_root()
    result = build_evaluation(roots or [run_root, run_root.parent / "benchmarks"], out, date=date, limit=limit)
    typer.echo(json.dumps(result, indent=2))


@app.command("evaluation-score")
def evaluation_score(dataset: Path = typer.Argument(..., exists=True, dir_okay=False)):
    """Summarize labels and calculate precision on the assessed sample."""
    typer.echo(json.dumps(score_evaluation(dataset), indent=2))


@app.command()
def diff(
    username: str = typer.Argument(..., help="GitHub username to compare last 2 completed runs."),
    json_out: bool = typer.Option(False, "--json", help="Print machine-readable JSON output."),
):
    """Compare a user's two most recent completed runs."""
    runs = _load_completed_runs(username)
    if len(runs) < 2:
        console.print(f"[red]Need at least 2 completed runs for {username!r} (found {len(runs)}).[/red]")
        raise typer.Exit(code=1)

    prev, curr = runs[-2], runs[-1]
    metrics = ("package_count", "resolved_count", "failed_count", "unnormalized_count", "filtered_count", "duration_ms")
    delta = {m: (curr.get(m, 0) or 0) - (prev.get(m, 0) or 0) for m in metrics}

    if json_out:
        typer.echo(json.dumps({"previous": prev, "current": curr, "delta": delta}, indent=2))
        return

    table = Table(title=f"Diff for {username}: {prev['run_id']} → {curr['run_id']}")
    table.add_column("Metric")
    table.add_column("Before", justify="right")
    table.add_column("After", justify="right")
    table.add_column("Delta", justify="right")
    for m in metrics:
        d = delta[m]
        sign = "+" if d > 0 else ""
        table.add_row(m, str(prev.get(m, 0)), str(curr.get(m, 0)), f"{sign}{d}")
    console.print(table)


@app.command("cache-purge")
def cache_purge(
    slugs: list[str] = typer.Argument(..., help="Icon cache _id slugs to delete from MongoDB."),
    json_out: bool = typer.Option(False, "--json", help="Print machine-readable JSON output."),
):
    """Delete false-positive or stale icon slugs from MongoDB's icons cache."""
    keys = [s.strip().lower() for s in slugs if s.strip()]

    async def _purge() -> int:
        db = get_db()
        res = await db.icon_store.collection.delete_many({"_id": {"$in": keys}})
        for key in keys:
            db.icon_store._mem_icons.pop(key, None)
            db.icon_store._mem_urls.pop(key, None)
        return res.deleted_count

    try:
        deleted = asyncio.run(_purge())
    except Exception as exc:
        if json_out:
            typer.echo(json.dumps({"error": str(exc)}))
        else:
            console.print(f"[red]Failed to purge MongoDB cache: {exc}[/red]")
        raise typer.Exit(code=1)

    if json_out:
        typer.echo(json.dumps({"requested": len(keys), "deleted": deleted}))
    else:
        console.print(f"[green]Purged {deleted} icon(s) from MongoDB cache.[/green]")


if __name__ == "__main__":
    app()
