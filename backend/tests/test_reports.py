import csv

from app.reporting.ops import DepOpsLogger


class TestRunReportWriter:
    def test_output_csv_includes_source_url(self, tmp_path):
        logger = DepOpsLogger(tmp_path)
        badge_items = [("FastAPI", "data:image/svg+xml;base64,AAA", 5)]
        methods = {"FastAPI": "cdn_catalog"}
        urls = {"FastAPI": "https://cdn.simpleicons.org/fastapi"}
        csv_path = logger.export_output_csv(badge_items, methods, urls)

        assert csv_path == tmp_path / "resolved.csv"
        with csv_path.open() as f:
            reader = list(csv.reader(f))
            assert reader[0] == ["technology", "count", "resolution_method", "source_url"]
            assert reader[1] == ["FastAPI", "5", "cdn_catalog", "https://cdn.simpleicons.org/fastapi"]

    def test_all_reports_stay_inside_run_root(self, tmp_path):
        logger = DepOpsLogger(tmp_path)
        badge_items = [("FastAPI", "data:image/svg+xml;base64,AAA", 5)]

        logger.export_output_csv(badge_items, {"FastAPI": "cdn_catalog"}, {})
        logger.export_failed_icons_csv(
            [{"norm_name": "Nope", "raw_name": "nope", "dep_origin": "ts", "count": 1, "slug_tried": "nope", "reason": "provider_missing"}]
        )
        logger.export_resolution_metrics_csv({"cdn_catalog": 1}, [])
        logger.export_validation_failures_csv([{"url": "https://x.test/a.svg", "reason": "bad", "size_bytes": 10}])
        logger.export_no_logo_expected_csv(
            [{"norm_name": "commander", "raw_name": "commander", "dep_origin": "ts", "count": 2, "slug_tried": "commander", "reason": "no_logo_expected"}]
        )
        logger.export_icon_attempts_csv(
            [{
                "package": "Nope", "dep_origin": "ts", "attempt_no": 1,
                "source": "catalog", "url": "https://cdn.simpleicons.org/nope",
                "status": "404", "validation_reason": "", "elapsed_ms": 5,
                "fallback_used": False, "outcome": "failed",
                "failure_reason": "provider_missing",
            }]
        )

        assert {p.name for p in tmp_path.iterdir()} == {
            "resolved.csv",
            "failed_icons.csv",
            "resolution_metrics.csv",
            "validation_failures.csv",
            "no_logo_expected.csv",
            "icon_attempts.csv",
        }

    def test_dep_ops_logger_escapes_csv_formulas(self, tmp_path):
        logger = DepOpsLogger(tmp_path)
        csv_path = logger.export_output_csv(
            [("=cmd", "data:image/svg+xml;base64,AAA", 2)],
            {"=cmd": "+method"},
            {"=cmd": "@url"},
        )
        with csv_path.open() as f:
            rows = list(csv.reader(f))
        assert rows[1] == ["'=cmd", "2", "'+method", "'@url"]


def test_sync_runs_casts_numeric_csv_columns_to_int(tmp_path, monkeypatch):
    import json
    from unittest.mock import MagicMock
    from scripts import sync_runs_to_db

    run_dir = tmp_path / "octocat" / "run-1"
    run_dir.mkdir(parents=True)
    (run_dir / "summary.json").write_text(
        json.dumps({"run_id": "run-1", "username": "octocat", "started_at": "2026-11-27T05:00:00+00:00"}),
        encoding="utf-8",
    )
    (run_dir / "resolved.csv").write_text(
        "slug,norm_name,count,method,source_url\nreact,React,12,cdn_catalog,https://cdn.simpleicons.org/react\n",
        encoding="utf-8",
    )
    (run_dir / "validation_failures.csv").write_text(
        "url,reason,size_bytes\nhttps://x.test/a.png,bad,4096\n",
        encoding="utf-8",
    )

    inserted = {}

    class FakeCollection:
        def __init__(self, name):
            self.name = name

        def create_index(self, *args, **kwargs):
            return None

        def replace_one(self, *args, **kwargs):
            return None

        def delete_many(self, *args, **kwargs):
            return None

        def insert_many(self, rows):
            inserted[self.name] = rows

        def count_documents(self, *args, **kwargs):
            return 1

    fake_db = MagicMock()
    fake_db.name = "test_db"
    fake_db.__getitem__.side_effect = lambda name: FakeCollection(name)
    fake_client = MagicMock()
    fake_client.__getitem__.return_value = fake_db

    monkeypatch.setattr(sync_runs_to_db.pymongo, "MongoClient", lambda uri: fake_client)
    monkeypatch.setattr(sync_runs_to_db.settings, "runs_dir", str(tmp_path))

    sync_runs_to_db.sync_runs()

    assert inserted["run_resolved"][0]["count"] == 12
    assert isinstance(inserted["run_resolved"][0]["count"], int)
    assert inserted["run_validation"][0]["size_bytes"] == 4096
    assert isinstance(inserted["run_validation"][0]["size_bytes"], int)
