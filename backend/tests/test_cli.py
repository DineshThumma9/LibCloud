import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from typer.testing import CliRunner

from app import cli
from app.config import settings

runner = CliRunner()


def _write_run(
    runs_dir: Path,
    user: str,
    run_id: str,
    summary: dict,
    failed_rows: str = "",
    unnorm_rows: str = "",
) -> None:
    d = runs_dir / user.lower() / run_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "summary.json").write_text(json.dumps({"run_id": run_id, "username": user, **summary}))
    if failed_rows:
        (d / "failed_icons.csv").write_text(failed_rows)
    if unnorm_rows:
        (d / "unnormalized.csv").write_text(unnorm_rows)


def test_audit_aggregates_runs_and_strips_formula_prefix(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "runs_dir", str(tmp_path))
    _write_run(
        tmp_path,
        "alice",
        "20261207_01",
        {"status": "completed"},
        failed_rows="norm_name,dep_origin,count\n'@acme/foo,package.json,2\n",
        unnorm_rows="cleaned_name,language,count\n'-weird,py,3\n",
    )

    res = runner.invoke(cli.app, ["audit", "--date", "20261207", "--json"])
    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert payload["runs"] == 1
    assert payload["failed"] == [{"name": "@acme/foo", "origin": "package.json", "users": 1, "count": 2}]
    assert payload["unnormalized"] == [{"name": "-weird", "lang": "py", "users": 1, "count": 3}]


def test_diff_requires_two_completed_runs_and_computes_delta(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "runs_dir", str(tmp_path))
    _write_run(tmp_path, "bob", "20261201_01", {"status": "completed", "package_count": 10, "resolved_count": 8})

    res = runner.invoke(cli.app, ["diff", "bob"])
    assert res.exit_code == 1

    _write_run(tmp_path, "bob", "20261207_01", {"status": "completed", "package_count": 12, "resolved_count": 11})
    res = runner.invoke(cli.app, ["diff", "bob", "--json"])
    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert payload["delta"]["package_count"] == 2
    assert payload["delta"]["resolved_count"] == 3


def test_scan_does_not_return_stale_run_on_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "runs_dir", str(tmp_path))
    _write_run(tmp_path, "carol", "20261201_01", {"status": "completed", "package_count": 99})

    async def fake_run_pipeline(jm, user, token=None, scan_all=False):
        assert scan_all is True
        _write_run(tmp_path, user, "20261207_99", {"status": "failed", "error": "rate limited", "package_count": 0})
        await jm.emit("error", {"phase": "pipeline", "message": "rate limited", "run_id": "20261207_99"})

    monkeypatch.setattr(cli, "run_pipeline", fake_run_pipeline)

    res = runner.invoke(cli.app, ["scan", "carol", "--json", "--scan-all"])
    assert res.exit_code == 1
    payload = json.loads(res.stdout)
    assert payload[0]["run_id"] == "20261207_99"
    assert payload[0]["status"] == "failed"


def test_cache_purge_deletes_once_and_handles_db_error(monkeypatch):
    delete_many = AsyncMock(return_value=SimpleNamespace(deleted_count=2))
    delete_icon = AsyncMock()
    fake_db = SimpleNamespace(
        icon_store=SimpleNamespace(
            collection=SimpleNamespace(delete_many=delete_many),
            delete_icon=delete_icon,
            _mem_icons={"foo": "x"},
            _mem_urls={"foo": "y"},
        )
    )
    monkeypatch.setattr(cli, "get_db", lambda: fake_db)

    res = runner.invoke(cli.app, ["cache-purge", "Foo", "bar", "--json"])
    assert res.exit_code == 0
    assert json.loads(res.stdout) == {"requested": 2, "deleted": 2}
    delete_many.assert_awaited_once_with({"_id": {"$in": ["foo", "bar"]}})
    delete_icon.assert_not_called()
    assert "foo" not in fake_db.icon_store._mem_icons

    delete_many.side_effect = RuntimeError("mongo down")
    res_err = runner.invoke(cli.app, ["cache-purge", "foo", "--json"])
    assert res_err.exit_code == 1
    assert "mongo down" in res_err.stdout
