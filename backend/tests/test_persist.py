import csv
import json
from collections import Counter
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.reporting.persist import persist_run_reports
from app.reporting.runs import RunContext
from app.services.pipeline import run_pipeline
from tests.helpers import RecordingJobManager


class TestPersistRunReports:
    def test_writes_ops_csvs_and_summary(self, tmp_path):
        run = RunContext.create("OctoCat")
        summary = {
            "status": "completed",
            "finished_at": datetime.now(timezone.utc),
            "failed_count": 1,
            "resolved_count": 1,
            "resolution_methods": {"cdn_catalog": 1},
        }
        details = {
            "resolved": [{
                "slug": "react",
                "norm_name": "React",
                "count": 2,
                "method": "cdn_catalog",
                "source_url": "https://cdn.simpleicons.org/react",
            }],
            "failures": [{
                "norm_name": "zap",
                "raw_name": "go.uber.org/zap",
                "dep_origin": "go",
                "count": 1,
                "slug_tried": "zap",
                "reason": "no_icon_found",
            }],
            "no_logo": [{
                "norm_name": "commander",
                "raw_name": "commander",
                "dep_origin": "ts",
                "count": 2,
                "slug_tried": "commander",
                "reason": "no_logo_expected",
            }],
            "unnormalized": [{
                "cleaned_name": "=cmd()",
                "raw_name": "=cmd()",
                "count": 1,
                "language": "go",
                "dep_origin": "go.mod",
                "origin_path": "go.mod",
            }],
            "filtered": [],
            "validation": [{
                "url": "https://x.test/a.svg",
                "reason": "bad",
                "size_bytes": 10,
            }],
            "attempts": [{
                "package": "zap",
                "dep_origin": "go",
                "attempt_no": 1,
                "source": "catalog",
                "url": "https://cdn.simpleicons.org/zap",
                "status": "404",
                "validation_reason": "",
                "elapsed_ms": 12,
                "fallback_used": False,
                "outcome": "failed",
                "failure_reason": "provider_missing",
            }],
        }

        report_dir = persist_run_reports(run, summary, details, root=tmp_path)

        assert report_dir == tmp_path / "octocat" / run.run_id
        assert {path.name for path in report_dir.iterdir()} == {
            "resolved.csv",
            "failed_icons.csv",
            "no_logo_expected.csv",
            "unnormalized.csv",
            "filtered.csv",
            "validation_failures.csv",
            "icon_attempts.csv",
            "summary.json",
        }

        with (report_dir / "resolved.csv").open() as f:
            rows = list(csv.DictReader(f))
        assert rows[0]["run_id"] == run.run_id
        assert rows[0]["username"] == "octocat"
        assert rows[0]["norm_name"] == "React"

        with (report_dir / "no_logo_expected.csv").open() as f:
            rows = list(csv.DictReader(f))
        assert [r["norm_name"] for r in rows] == ["commander"]

        with (report_dir / "failed_icons.csv").open() as f:
            rows = list(csv.DictReader(f))
        assert [r["norm_name"] for r in rows] == ["zap"]

        with (report_dir / "unnormalized.csv").open() as f:
            rows = list(csv.DictReader(f))
        assert rows[0]["cleaned_name"] == "'=cmd()"

        payload = json.loads((report_dir / "summary.json").read_text())
        assert payload["run_id"] == run.run_id
        assert payload["status"] == "completed"
        assert payload["reports_dir"] == str(report_dir)


class TestPipelinePersistsReports:
    @pytest.mark.anyio
    async def test_pipeline_writes_reports_when_enabled(self, monkeypatch, tmp_path):
        store = SimpleNamespace(start_run=AsyncMock(), finish_run=AsyncMock())
        monkeypatch.setattr(
            "app.services.pipeline.get_db",
            lambda: SimpleNamespace(run_store=store),
        )
        monkeypatch.setattr("app.services.pipeline.settings.persist_run_reports", True)
        monkeypatch.setattr("app.services.pipeline.settings.runs_dir", str(tmp_path))

        class FakeAPI:
            def __init__(self, *args, **kwargs):
                self.repo_count = 1
                self.parser = SimpleNamespace(
                    unnormalized_rows=lambda: [],
                    can_records=[],
                )

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def fetch_all_repos_deps(self):
                return {}

        class FakeResolver:
            def __init__(self, *args, **kwargs):
                self.client = object()
                self.failed_icons = []
                self.validation_failures = []
                self.recovery_stats = Counter()
                self.resolved_methods = {"React": "cdn_catalog"}
                self.resolved_urls = {"React": "https://cdn.simpleicons.org/react"}

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return None

            async def resolve(self, pkg_dic):
                return [("React", "data:image/svg+xml;base64,AAA", 1)]

        monkeypatch.setattr("app.services.pipeline.GraphGithubAPI", FakeAPI)
        monkeypatch.setattr("app.services.pipeline.ImageResolver", FakeResolver)

        job_manager = RecordingJobManager()
        await run_pipeline(job_manager, "OctoCat", token=None)

        run_id = job_manager.events[0][1]["run_id"]
        report_dir = tmp_path / "octocat" / run_id
        assert (report_dir / "resolved.csv").exists()
        assert (report_dir / "failed_icons.csv").exists()
        assert (report_dir / "summary.json").exists()
