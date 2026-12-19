import asyncio
from collections import defaultdict
from datetime import datetime, timezone
import inspect
import logging
import time
from typing import Optional

from app.client import GitHubAPIError, GitHubRateLimitError
from app.config import settings
from app.constants import slug_for
from app.deps import get_db
from app.jobs import JobManager, gather_scan_tasks
from app.models import PKGInfo
from app.reporting.persist import persist_run_reports
from app.reporting.runs import RunContext
from app.reporting.taxonomy import NO_LOGO_EXPECTED, summarize_failures
from app.services.icons import ImageResolver
from app.services.scanning import GraphGithubAPI

log = logging.getLogger(__name__)


def _build_summary(
    run: RunContext,
    started_monotonic: float,
    status: str,
    error: str,
    api: Optional[GraphGithubAPI],
    resolver: Optional[ImageResolver],
    package_count: int,
    resolved_count: int,
) -> dict:
    finished_at = datetime.now(timezone.utc)
    parser = api.parser if api else None
    failed_icons = resolver.failed_icons if resolver else []
    failure_summary = summarize_failures(failed_icons)
    validation_failures = resolver.validation_failures if resolver else []
    icon_attempts = getattr(resolver, "icon_attempts", []) if resolver else []
    unnormalized = parser.unnormalized_rows() if parser else []
    filtered = parser.can_records if parser else []

    summary = {
        "finished_at": finished_at,
        "status": status,
        "duration_ms": int((time.monotonic() - started_monotonic) * 1000),
        "repo_count": api.repo_count if api else 0,
        "package_count": package_count,
        "resolved_count": resolved_count,
        # Real misses only. Packages with no logo expected are counted
        # separately below and are not failures.
        "failed_count": failure_summary["hard_failure_count"],
        "no_logo_expected_count": failure_summary["no_logo_expected_count"],
        "unnormalized_count": len(unnormalized),
        "filtered_count": len(filtered),
        "validation_failure_count": len(validation_failures),
        "icon_attempt_count": len(icon_attempts),
        "resolution_methods": dict(resolver.recovery_stats) if resolver else {},
    }
    summary.update(failure_summary)
    ml = getattr(resolver, "ml", None) if resolver else None
    ml_summary = ml.summary() if ml is not None else {"mode": settings.ml_mode}
    if ml is not None:
        ml_summary.update(dict(getattr(resolver, "ml_stats", {}) or {}))
    summary["ml"] = ml_summary
    if error:
        summary["error"] = error
    return summary


def _build_details(
    api: Optional[GraphGithubAPI],
    resolver: Optional[ImageResolver],
    badge_items,
    pkg_dic: Optional[dict] = None,
):
    parser = api.parser if api else None
    resolved = []
    for norm_name, _icon, count in badge_items:
        info = (pkg_dic or {}).get(norm_name)
        raw_names = sorted(info.raw_names) if info else []
        origin_paths = sorted(info.origin_paths) if info else []
        resolved.append({
            "slug": slug_for(norm_name),
            "norm_name": norm_name,
            "count": count,
            "method": resolver.resolved_methods.get(norm_name, "unknown") if resolver else "unknown",
            "source_url": resolver.resolved_urls.get(norm_name, "") if resolver else "",
            "raw_name": raw_names[0] if raw_names else "",
            "language": info.dep_origin if info else "",
            "dep_origin": info.manifest if info else "",
            "origin_path": origin_paths[0] if origin_paths else "",
            "ml_alias": (getattr(resolver, "ml_aliases", {}) or {}).get(norm_name, "") if resolver else "",
        })

    all_failures = list(resolver.failed_icons) if resolver else []
    failures = [f for f in all_failures if f.get("reason") != NO_LOGO_EXPECTED]
    no_logo = [f for f in all_failures if f.get("reason") == NO_LOGO_EXPECTED]

    return {
        "resolved": resolved,
        "failures": failures,
        "no_logo": no_logo,
        "unnormalized": parser.unnormalized_rows() if parser else [],
        "filtered": list(parser.can_records) if parser else [],
        "validation": list(resolver.validation_failures) if resolver else [],
        "attempts": list(getattr(resolver, "icon_attempts", [])) if resolver else [],
    }


async def run_pipeline(job_manager: JobManager, username: str, token: str = None, scan_all: bool = False):
    clean_username = (username or "").strip()
    if not clean_username:
        await job_manager.emit("error", {
            "phase": "pipeline",
            "message": "User does not exist.",
            "retryable": "false",
            "run_id": "",
        })
        return

    run = RunContext.create(clean_username)
    db = None
    started_monotonic = time.monotonic()
    status = "completed"
    error_message = ""
    error_code = ""
    error_retryable = True
    api: Optional[GraphGithubAPI] = None
    resolver: Optional[ImageResolver] = None
    pkg_dic = {}
    badge_items = []
    summary: dict = {}

    try:
        db = get_db()
        await db.run_store.start_run(run)

        await job_manager.emit("job.accepted", {
            "username": clean_username,
            "params": "",
            "job_taken": job_manager.job_id,
            "run_id": run.run_id,
        })

        async with ImageResolver(github_token=token, cache=db, job_manager=job_manager) as resolver:
            async with GraphGithubAPI(
                username=clean_username,
                token=token,
                job_manager=job_manager,
                client=resolver.client,
                cache=db,
                scan_all=scan_all,
            ) as api:
                supports_stream = (
                    hasattr(resolver, "resolve_stream")
                    and "pkg_queue" in inspect.signature(api.fetch_all_repos_deps).parameters
                )
                if supports_stream:
                    pkg_queue: asyncio.Queue = asyncio.Queue()
                    scan_done = asyncio.Event()
                    pkg_dic = defaultdict(PKGInfo)
                    _, badge_items = await gather_scan_tasks(
                        api.fetch_all_repos_deps(
                            pkg_queue=pkg_queue,
                            scan_done=scan_done,
                            shared_pkg_dic=pkg_dic,
                        ),
                        resolver.resolve_stream(pkg_queue, pkg_dic, scan_done),
                    )
                else:
                    pkg_dic = await api.fetch_all_repos_deps()
                    badge_items = await resolver.resolve(pkg_dic)
    except asyncio.CancelledError:
        status = "cancelled"
        raise
    except Exception as e:
        status = "failed"
        error_message = str(e)
        if isinstance(e, GitHubRateLimitError):
            error_code = "github_rate_limit"
        error_retryable = not (
            "does not exist" in error_message.lower()
            or (isinstance(e, GitHubAPIError) and e.status_code == 401)
        )
    finally:
        summary = _build_summary(
            run=run,
            started_monotonic=started_monotonic,
            status=status,
            error=error_message,
            api=api,
            resolver=resolver,
            package_count=len(pkg_dic),
            resolved_count=len(badge_items),
        )
        details = _build_details(api, resolver, badge_items, pkg_dic)
        if db is not None:
            try:
                await db.run_store.finish_run(run, summary, **details)
            except Exception:
                log.exception("Failed to persist run %s", run.run_id)

        if settings.persist_run_reports:
            try:
                report_dir = await asyncio.to_thread(
                    persist_run_reports,
                    run,
                    summary,
                    details,
                    root=settings.runs_dir,
                )
                log.info("Run %s reports written to %s", run.run_id, report_dir)
            except Exception:
                log.exception("Failed to persist local reports for run %s", run.run_id)

    if status == "failed":
        await job_manager.emit("error", {
            "phase": "pipeline",
            "message": error_message,
            "code": error_code,
            "retryable": "true" if error_retryable else "false",
            "run_id": run.run_id,
        })
    else:
        github = getattr(resolver, "github", None)
        if (
            getattr(getattr(resolver, "ghc", None), "rate_limited", False)
            or getattr(github, "rest_rate_limited", False)
        ):
            await job_manager.emit("warn", {
                "code": "github_rate_limit",
                "message": "GitHub API rate limit reached during icon resolution. Some logos may be missing.",
            })
        await job_manager.emit("done", {
            "job_id": job_manager.job_id,
            "scene_url": "",
            "stats": "",
            "run_id": run.run_id,
            "ml": summary.get("ml", {}) if isinstance(summary, dict) else {},
        })
