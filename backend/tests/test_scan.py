import contextlib
from collections import defaultdict
from unittest.mock import AsyncMock

import pytest

from app.models import PKGInfo
from app.services.scanning import GraphGithubAPI
from tests.helpers import make_api, manifest_nodes


class TestDependencyGraphLockfiles:
    @pytest.mark.anyio
    async def test_lockfile_manifests_are_skipped(self):
        api = GraphGithubAPI("test_user")
        api.dep_db.get_repo_deps = AsyncMock(return_value=None)
        api.dep_db.save_repo_deps = AsyncMock()

        async def fake_execute(*args, **kwargs):
            return {
                "repository": {
                    "dependencyGraphManifests": {
                        "nodes": [
                            {"filename": "Cargo.lock", "dependencies": {"nodes": [{"packageName": "bytemuck"}]}},
                            {"filename": "package-lock.json", "dependencies": {"nodes": [{"packageName": "left-pad"}]}},
                            {"filename": "Cargo.toml", "dependencies": {"nodes": [{"packageName": "serde"}]}},
                            {"filename": "package.json", "dependencies": {"nodes": [{"packageName": "react"}]}},
                        ]
                    }
                }
            }

        api.ghc.execute = fake_execute
        try:
            pkg_dic = await api.fetch_repo_deps("test-repo")
        finally:
            await api.aclose()

        assert "Serde" in pkg_dic
        assert "React" in pkg_dic


class TestManifestProvenance:
    @pytest.mark.anyio
    async def test_graphql_scan_records_manifest_basename_and_origin_paths(self):
        api, _ = make_api()

        async def fake_execute(*args, **kwargs):
            return manifest_nodes(("apps/web/package.json", ["react"]))

        api.ghc.execute = fake_execute
        try:
            pkg_dic = await api.fetch_repo_deps("test-repo")
        finally:
            await api.aclose()

        assert pkg_dic["React"].manifest == "package.json"
        assert pkg_dic["React"].origin_paths == {"apps/web/package.json"}

    def test_tarball_scan_records_manifest_basename_and_origin_paths(self):
        import io
        import tarfile

        api, _ = make_api()
        buf = io.BytesIO()
        content = b'{"dependencies": {"react": "^18.0.0"}}'
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            info = tarfile.TarInfo("owner-repo-sha/apps/web/package.json")
            info.size = len(content)
            tf.addfile(info, io.BytesIO(content))

        pkg_dic = defaultdict(PKGInfo)
        api._scan_tarball_bytes(buf.getvalue(), pkg_dic, repo="test-repo")

        assert pkg_dic["React"].manifest == "package.json"
        assert pkg_dic["React"].origin_paths == {"apps/web/package.json"}

    def test_scan_manifest_entries_records_manifest_basename_and_origin_paths(self, tmp_path):
        api, _ = make_api()
        manifest = tmp_path / "apps" / "web" / "package.json"
        manifest.parent.mkdir(parents=True)
        manifest.write_text('{"dependencies": {"react": "^18.0.0"}}', encoding="utf-8")

        pkg_dic = defaultdict(PKGInfo)
        rel_path = manifest.relative_to(tmp_path).as_posix()
        api._scan_manifest_entries([(rel_path, manifest.read_bytes)], pkg_dic, repo="test-repo")

        assert pkg_dic["React"].manifest == "package.json"
        assert pkg_dic["React"].origin_paths == {"apps/web/package.json"}


class TestSharedScanSemaphore:
    def test_scan_semaphore_is_shared(self):
        from app.services.scanning import get_scan_semaphore
        sem1 = get_scan_semaphore()
        sem2 = get_scan_semaphore()
        assert sem1 is sem2


class TestManifestPackageEvents:
    @pytest.mark.anyio
    async def test_manifest_deltas_and_remaining_are_emitted_once(self):
        api, job_manager = make_api()

        async def fake_execute(*args, **kwargs):
            payload = manifest_nodes(
                ("package.json", ["react", "react", "next"]),
                ("requirements.txt", ["fastapi", "flask"]),
            )
            payload["repository"]["dockerfile"] = True
            return payload

        api.ghc.execute = fake_execute
        try:
            pkg_dic = await api.fetch_repo_deps("test-repo")
        finally:
            await api.aclose()

        packages = job_manager.emitted_packages()
        by_slug = defaultdict(int)
        for pkg in packages:
            by_slug[pkg["slug"]] += pkg["count"]

        # Resolver-compatible slugs (Next.js -> nextdotjs) and no duplicates.
        assert by_slug == {
            "react": 2,
            "nextdotjs": 1,
            "fastapi": 1,
            "flask": 1,
            "docker": 1,
        }
        assert {pkg["slug"] for pkg in packages}.isdisjoint({"React", "Next.js"})
        assert len(packages) == len(by_slug)

        event_types = [event_type for event_type, _ in job_manager.events]
        assert event_types[-1] == "repo.scan.done"
        assert event_types.count("package.found") == 3

        # The sum streamed to the frontend matches the backend aggregate.
        assert sum(by_slug.values()) == sum(p.count for p in pkg_dic.values())

    @pytest.mark.anyio
    async def test_emit_packages_uses_resolver_slug_and_display_name(self):
        api, job_manager = make_api()
        try:
            await api._emit_packages(
                "test-repo",
                {
                    "Next.js": PKGInfo(count=2, dep_origin="ts", raw_names={"next"}),
                    "Radix UI": PKGInfo(count=1, dep_origin="ts", raw_names={"@radix-ui/react"}),
                },
            )
        finally:
            await api.aclose()

        packages = job_manager.emitted_packages()
        assert packages == [
            {"slug": "nextdotjs", "name": "Next.js", "count": 2, "dep_origin": "ts"},
            {"slug": "radixui", "name": "Radix UI", "count": 1, "dep_origin": "ts"},
        ]


class TestCachedRepoPackageEvents:
    @pytest.mark.anyio
    async def test_cache_hit_emits_full_package_list_before_scan_done(self):
        cached = {
            "React": {"count": 3, "dep_origin": "ts", "raw_names": ["react"]},
            "FastAPI": {"count": 2, "dep_origin": "py", "raw_names": ["fastapi"]},
        }
        api, job_manager = make_api(cached=cached)
        try:
            pkg_dic = await api.fetch_repo_deps("test-repo")
        finally:
            await api.aclose()

        assert [event_type for event_type, _ in job_manager.events] == [
            "repo.scan.start",
            "package.found",
            "repo.scan.done",
        ]
        packages = {pkg["slug"]: pkg["count"] for pkg in job_manager.emitted_packages()}
        assert packages == {"react": 3, "fastapi": 2}
        assert sum(packages.values()) == sum(p.count for p in pkg_dic.values())
        assert job_manager.events[-1][1]["cache_hit"] is True

    @pytest.mark.anyio
    async def test_cache_hit_renormalizes_stale_rules(self):
        cached = {
            "expo-splash-screen": {"count": 1, "dep_origin": "ts", "raw_names": ["expo-splash-screen"]},
            "expo-asset": {"count": 2, "dep_origin": "ts", "raw_names": ["expo-asset"]},
            "watchdog": {"count": 1, "dep_origin": "py", "raw_names": ["watchdog"]},
        }
        api, job_manager = make_api(cached=cached)
        try:
            pkg_dic = await api.fetch_repo_deps("test-repo")
        finally:
            await api.aclose()

        assert "Expo" in pkg_dic
        assert pkg_dic["Expo"].count == 3
        assert "expo-splash-screen" not in pkg_dic
        assert "expo-asset" not in pkg_dic
        assert "watchdog" not in pkg_dic

    @pytest.mark.anyio
    async def test_cache_hit_recovers_scoped_identity_from_raw_names(self):
        cached = {
            "core": {"count": 3, "dep_origin": "ts", "raw_names": ["@rakazo/core"]},
            "sdk": {"count": 2, "dep_origin": "ts", "raw_names": ["@modelcontextprotocol/sdk"]},
        }
        api, _ = make_api(cached=cached)
        try:
            pkg_dic = await api.fetch_repo_deps("test-repo")
        finally:
            await api.aclose()

        assert pkg_dic["@rakazo/core"].count == 3
        assert pkg_dic["MCP"].count == 2
        assert "core" not in pkg_dic
        assert "sdk" not in pkg_dic


class TestCloneFallbackPackageEvents:
    @pytest.mark.anyio
    async def test_clone_fallback_emits_every_package_once(self, tmp_path, monkeypatch):
        api, job_manager = make_api()
        (tmp_path / "package.json").write_text(
            '{"dependencies": {"react": "^18.0.0", "next": "^14.0.0"}}',
            encoding="utf-8",
        )

        async def fake_execute(*args, **kwargs):
            return {"repository": {}}

        class FakeProcess:
            returncode = 0

            async def communicate(self):
                return b"", b""

        async def fake_subprocess(*args, **kwargs):
            return FakeProcess()

        monkeypatch.setattr(api.ghc, "execute", fake_execute)
        monkeypatch.setattr(api, "_fetch_tarball_bytes", AsyncMock(return_value=None))
        monkeypatch.setattr("app.services.scanning.asyncio.create_subprocess_exec", fake_subprocess)
        monkeypatch.setattr("app.services.scanning.tempfile.TemporaryDirectory", lambda: contextlib.nullcontext(tmp_path))

        try:
            pkg_dic = await api.fetch_repo_deps("test-repo")
        finally:
            await api.aclose()

        packages = job_manager.emitted_packages()
        by_slug = {pkg["slug"]: pkg["count"] for pkg in packages}
        assert by_slug == {"react": 1, "nextdotjs": 1}
        assert len(packages) == len(by_slug)
        assert [event_type for event_type, _ in job_manager.events][-2:] == [
            "package.found",
            "repo.scan.done",
        ]
        assert sum(by_slug.values()) == sum(p.count for p in pkg_dic.values())


class TestUserNotFound:
    @pytest.mark.anyio
    async def test_non_existent_user_raises_friendly_error(self):
        api = GraphGithubAPI("non_existent_user_xyz")

        async def fake_execute(*args, **kwargs):
            return {"user": None}

        api.ghc.execute = fake_execute
        try:
            with pytest.raises(ValueError, match="User 'non_existent_user_xyz' does not exist."):
                await api.fetch_all_user_repos()
        finally:
            await api.aclose()

    @pytest.mark.anyio
    async def test_api_error_is_not_masked_as_user_not_found(self):
        from app.client import GitHubAPIError

        api = GraphGithubAPI("octocat", token="bad-token")

        async def fake_execute(*args, **kwargs):
            raise GitHubAPIError("Invalid or expired GitHub token.", status_code=401)

        api.ghc.execute = fake_execute
        try:
            with pytest.raises(GitHubAPIError, match="Invalid or expired GitHub token."):
                await api.fetch_all_user_repos()
        finally:
            await api.aclose()

    @pytest.mark.anyio
    async def test_pipeline_marks_401_non_retryable_and_500_retryable(self, monkeypatch):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        from app.client import GitHubAPIError, GitHubRateLimitError
        from tests.helpers import RecordingJobManager
        from app.services.pipeline import run_pipeline

        store = SimpleNamespace(start_run=AsyncMock(), finish_run=AsyncMock())
        monkeypatch.setattr("app.services.pipeline.get_db", lambda: SimpleNamespace(run_store=store))
        monkeypatch.setattr("app.services.pipeline.settings.persist_run_reports", False)

        for status, msg, expected_retryable in (
            (401, "Invalid or expired GitHub token.", "false"),
            (503, "GitHub API error (HTTP 503).", "true"),
            (429, "GitHub API rate limit exceeded.", "true"),
        ):
            class FailingAPI:
                def __init__(self, *args, **kwargs):
                    self.repo_count = 0
                    self.parser = SimpleNamespace(unnormalized_rows=lambda: [], can_records=[])

                async def __aenter__(self):
                    return self

                async def __aexit__(self, *args):
                    return None

                async def fetch_all_repos_deps(self):
                    if status == 429:
                        raise GitHubRateLimitError()
                    raise GitHubAPIError(msg, status_code=status)

            class DummyResolver:
                def __init__(self, *args, **kwargs):
                    self.client = object()
                    self.failed_icons = []
                    self.validation_failures = []
                    self.recovery_stats = {}
                    self.resolved_methods = {}
                    self.resolved_urls = {}

                async def __aenter__(self):
                    return self

                async def __aexit__(self, *args):
                    return None

                async def resolve(self, pkg_dic):
                    return []

            monkeypatch.setattr("app.services.pipeline.GraphGithubAPI", FailingAPI)
            monkeypatch.setattr("app.services.pipeline.ImageResolver", DummyResolver)

            jm = RecordingJobManager()
            await run_pipeline(jm, "octocat", token="tok")
            err = [d for t, d in jm.events if t == "error"][0]
            assert err["message"] == msg
            assert err["retryable"] == expected_retryable
            assert err["code"] == ("github_rate_limit" if status == 429 else "")

    @pytest.mark.anyio
    async def test_empty_username_in_pipeline_emits_error(self):
        from tests.helpers import RecordingJobManager
        from app.services.pipeline import run_pipeline

        jm = RecordingJobManager()
        await run_pipeline(jm, "   ", token=None)
        event_types = [t for t, _ in jm.events]
        assert "error" in event_types
        err = [d for t, d in jm.events if t == "error"][0]
        assert err["message"] == "User does not exist."
        assert err["retryable"] == "false"


class TestDependencyGraphAndEmptyRepoCaching:
    @pytest.mark.anyio
    async def test_dependency_graph_scan_saves_to_repo_cache(self):
        from unittest.mock import AsyncMock
        from tests.helpers import RecordingJobManager, manifest_nodes

        api = GraphGithubAPI("test_user", job_manager=RecordingJobManager())
        saved = []

        class RecordingDepDB:
            async def get_repo_deps(self, **kwargs):
                return None

            async def save_repo_deps(self, **kwargs):
                saved.append(kwargs)
                return kwargs["pkg_dic"]

        api.dep_db = RecordingDepDB()
        api.ghc.execute = AsyncMock(return_value=manifest_nodes(("package.json", ["react"])))
        try:
            pkg_dic = await api.fetch_repo_deps("dg-repo", repo_sha="abc123")
        finally:
            await api.aclose()

        assert "React" in pkg_dic
        assert len(saved) == 1
        assert saved[0]["username"] == "test_user"
        assert saved[0]["repo"] == "dg-repo"
        assert saved[0]["repo_sha"] == "abc123"
        assert "React" in saved[0]["pkg_dic"]

    @pytest.mark.anyio
    async def test_cached_empty_repo_skips_graphql_and_clone(self, monkeypatch):
        from unittest.mock import AsyncMock

        api, job_manager = make_api(cached={})
        api.ghc.execute = AsyncMock(side_effect=AssertionError("GraphQL should not be called on empty cache hit"))
        monkeypatch.setattr(
            "app.services.scanning.asyncio.create_subprocess_exec",
            AsyncMock(side_effect=AssertionError("git clone should not run on empty cache hit")),
        )
        try:
            pkg_dic = await api.fetch_repo_deps("empty-repo", repo_sha="sha0")
        finally:
            await api.aclose()

        assert pkg_dic == {}
        assert job_manager.events[-1][0] == "repo.scan.done"
        assert job_manager.events[-1][1]["cache_hit"] is True
        assert job_manager.events[-1][1]["package_count"] == 0

    @pytest.mark.anyio
    async def test_null_manifest_dependencies_do_not_crash_scan(self):
        from unittest.mock import AsyncMock

        api, _ = make_api()
        api.ghc.execute = AsyncMock(
            return_value={
                "repository": {
                    "dependencyGraphManifests": {
                        "nodes": [
                            {"filename": "broken.toml", "dependencies": None},
                            {"filename": "package.json", "dependencies": {"nodes": [{"packageName": "react"}]}},
                        ]
                    }
                }
            }
        )
        try:
            pkg_dic = await api.fetch_repo_deps("mixed-repo")
        finally:
            await api.aclose()

        assert "React" in pkg_dic

    @pytest.mark.anyio
    async def test_git_clone_hides_token_from_args_and_skips_cache_on_nonzero_exit(self, monkeypatch):
        import asyncio
        import base64
        from unittest.mock import AsyncMock
        from tests.helpers import RecordingJobManager

        api = GraphGithubAPI("test_user", token="secret-pat-123", job_manager=RecordingJobManager())
        saved = []

        class RecordingDepDB:
            async def get_repo_deps(self, **kwargs):
                return None

            async def save_repo_deps(self, **kwargs):
                saved.append(kwargs)
                return kwargs["pkg_dic"]

        api.dep_db = RecordingDepDB()
        api.ghc.execute = AsyncMock(return_value={"repository": {}})
        monkeypatch.setattr(api, "_fetch_tarball_bytes", AsyncMock(return_value=None))
        captured = {}

        class FailedProcess:
            returncode = 128

            async def communicate(self):
                return b"", b""

        async def fake_subprocess(*args, **kwargs):
            captured["args"] = args
            captured["kwargs"] = kwargs
            return FailedProcess()

        monkeypatch.setattr("app.services.scanning.asyncio.create_subprocess_exec", fake_subprocess)
        try:
            pkg_dic = await api.fetch_repo_deps("private-repo", repo_sha="deadbeef")
        finally:
            await api.aclose()

        assert pkg_dic == {}
        assert saved == []  # failed clone must NOT cache {}
        assert all("secret-pat-123" not in str(a) for a in captured["args"])
        assert captured["kwargs"]["stdin"] is asyncio.subprocess.DEVNULL
        env = captured["kwargs"]["env"]
        assert env["GIT_TERMINAL_PROMPT"] == "0"
        expected_creds = base64.b64encode(b"x-access-token:secret-pat-123").decode("ascii")
        assert env["GIT_CONFIG_VALUE_0"] == f"AUTHORIZATION: basic {expected_creds}"


class TestLibcloudHttpRoute:
    def test_libcloud_extracts_bearer_token_and_streams_sse(self, monkeypatch):
        import json
        from fastapi.testclient import TestClient
        from app.main import app

        calls = []

        async def fake_run_pipeline(job_manager, username: str, token: str = None, scan_all: bool = False):
            calls.append((username, token, scan_all))
            await job_manager.emit("job.accepted", {"username": username, "run_id": "run-1"})
            await job_manager.emit("done", {"job_id": job_manager.job_id, "run_id": "run-1"})

        monkeypatch.setattr("app.routes.scan.run_pipeline", fake_run_pipeline)

        client = TestClient(app)
        # GET with Authorization: Bearer header
        resp = client.get(
            "/libcloud?username=%20octocat%20",
            headers={"Authorization": "Bearer header-pat-999"},
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        assert resp.headers["cache-control"] == "no-cache"
        assert resp.headers["x-accel-buffering"] == "no"

        events = [
            json.loads(line[len("data: "):])
            for line in resp.text.splitlines()
            if line.startswith("data: ")
        ]
        assert [e["type"] for e in events] == ["job.accepted", "done"]
        assert events[0]["data"]["username"] == "octocat"
        assert calls[0] == ("octocat", "header-pat-999", False)

        # Query tokens are ignored so PATs never land in access logs.
        resp2 = client.post(
            "/libcloud?username=alice&token=query-pat-111&scan_all=true",
            headers={"Authorization": "Bearer header-pat-999"},
        )
        assert resp2.status_code == 200
        assert calls[1] == ("alice", "header-pat-999", True)

        resp3 = client.post("/libcloud?username=bob&token=query-pat-222")
        assert resp3.status_code == 200
        assert calls[2] == ("bob", None, False)


class TestEmptyRepoFilteringAndSingleWalk:
    @pytest.mark.anyio
    async def test_fetch_all_user_repos_skips_empty_repos_without_default_branch(self):
        from unittest.mock import AsyncMock
        from tests.helpers import RecordingJobManager

        jm = RecordingJobManager()
        api = GraphGithubAPI("octocat", job_manager=jm)
        api.ghc.execute = AsyncMock(
            return_value={
                "user": {
                    "repositories": {
                        "totalCount": 2,
                        "pageInfo": {"hasNextPage": False, "endCursor": None},
                        "nodes": [
                            {"name": "empty-repo", "isFork": False, "isPrivate": False, "defaultBranchRef": None},
                            {
                                "name": "real-repo",
                                "isFork": False,
                                "isPrivate": False,
                                "defaultBranchRef": {"target": {"oid": "abc"}},
                            },
                        ],
                    }
                }
            }
        )
        try:
            repos = await api.fetch_all_user_repos()
        finally:
            await api.aclose()

        assert [r["name"] for r in repos] == ["real-repo"]
        listed = [d for t, d in jm.events if t == "repo.listed"][0]
        assert listed["total"] == 1

    @pytest.mark.anyio
    async def test_clone_fallback_walks_once_and_prunes_ignored_dirs(self, tmp_path, monkeypatch):
        import os

        api, _ = make_api()
        (tmp_path / "package.json").write_text('{"dependencies": {"react": "^18.0.0"}}', encoding="utf-8")
        nm = tmp_path / "node_modules" / "pkg"
        nm.mkdir(parents=True)
        (nm / "package.json").write_text('{"dependencies": {"left-pad": "1.0.0"}}', encoding="utf-8")
        wf_dir = tmp_path / ".github" / "workflows"
        wf_dir.mkdir(parents=True)
        (wf_dir / "ci.yml").write_text("jobs:\n  build:\n    steps:\n      - uses: actions/checkout@v4\n", encoding="utf-8")

        class FakeProcess:
            returncode = 0

            async def communicate(self):
                return b"", b""

        visited_dirs = []
        orig_walk = os.walk

        def tracking_walk(top, *args, **kwargs):
            for dirpath, dirnames, filenames in orig_walk(top, *args, **kwargs):
                visited_dirs.append(dirpath)
                yield dirpath, dirnames, filenames

        api.ghc.execute = AsyncMock(return_value={"repository": {}})
        monkeypatch.setattr(api, "_fetch_tarball_bytes", AsyncMock(return_value=None))
        monkeypatch.setattr("app.services.scanning.asyncio.create_subprocess_exec", AsyncMock(return_value=FakeProcess()))
        monkeypatch.setattr("app.services.scanning.tempfile.TemporaryDirectory", lambda: contextlib.nullcontext(tmp_path))
        monkeypatch.setattr("app.services.scanning.os.walk", tracking_walk)

        try:
            pkg_dic = await api.fetch_repo_deps("walk-repo")
        finally:
            await api.aclose()

        assert "React" in pkg_dic
        assert "GitHub Actions" in pkg_dic
        assert "left-pad" not in pkg_dic
        assert not any("node_modules" in d for d in visited_dirs)

    @pytest.mark.anyio
    async def test_tarball_fallback_parses_manifests_and_workflows_without_git(self, monkeypatch):
        import io
        import tarfile
        from unittest.mock import AsyncMock
        from app.services.scanning import GraphGithubAPI
        from tests.helpers import RecordingJobManager

        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tf:
            def add_file(rel: str, content: str):
                raw = content.encode("utf-8")
                info = tarfile.TarInfo(name=f"demo-deadbeef/{rel}")
                info.size = len(raw)
                tf.addfile(info, io.BytesIO(raw))

            add_file("package.json", '{"dependencies": {"react": "^18.0.0"}}')
            add_file("node_modules/left-pad/package.json", '{"dependencies": {"left-pad": "^1.0.0"}}')
            add_file(".github/workflows/ci.yml", "jobs:\n  build:\n    steps:\n      - uses: actions/checkout@v4\n")
            add_file("Dockerfile", "FROM python:3.12-slim\n")

        class FakeResp:
            status_code = 200
            content = buf.getvalue()

        api = GraphGithubAPI("test_user", job_manager=RecordingJobManager())
        api.dep_db = type("StubDB", (), {
            "get_repo_deps": AsyncMock(return_value=None),
            "save_repo_deps": AsyncMock(return_value={}),
        })()
        api.ghc.execute = AsyncMock(return_value={"repository": {}})
        api.ghc.client.get = AsyncMock(return_value=FakeResp())
        monkeypatch.setattr(
            "app.services.scanning.asyncio.create_subprocess_exec",
            AsyncMock(side_effect=AssertionError("git clone should not run when tarball succeeds")),
        )

        try:
            pkg_dic = await api.fetch_repo_deps("demo")
        finally:
            await api.aclose()

        assert "React" in pkg_dic
        assert "GitHub Actions" in pkg_dic
        assert "Docker" in pkg_dic
        assert "left-pad" not in pkg_dic

    @pytest.mark.anyio
    async def test_missing_git_skips_cleanly_when_tarball_unavailable(self, monkeypatch):
        from unittest.mock import AsyncMock
        from app.services.scanning import GraphGithubAPI
        from tests.helpers import RecordingJobManager

        class NotFoundResp:
            status_code = 404
            content = b""

        api = GraphGithubAPI("test_user", token="tok-123", job_manager=RecordingJobManager())
        api.dep_db = type("StubDB", (), {
            "get_repo_deps": AsyncMock(return_value=None),
            "save_repo_deps": AsyncMock(return_value={}),
        })()
        api.ghc.execute = AsyncMock(return_value={"repository": {}})
        api.ghc.client.get = AsyncMock(return_value=NotFoundResp())
        monkeypatch.setattr("app.services.scanning.shutil.which", lambda _: None)

        try:
            pkg_dic = await api.fetch_repo_deps("missing-repo")
        finally:
            await api.aclose()

        assert pkg_dic == {}
        assert api.ghc.client.get.await_count == 2  # public archive, then authenticated API tarball


def test_build_batch_repo_dep_query_aliases_and_variables():
    from app.queries import build_batch_repo_dep_query

    payload, alias_map = build_batch_repo_dep_query("octocat", ["hello-world", "spoon-knife"])
    assert payload["variables"] == {
        "owner": "octocat",
        "r0": "hello-world",
        "r1": "spoon-knife",
    }
    assert alias_map == {"r0": "hello-world", "r1": "spoon-knife"}
    assert "fragment RepoDeps on Repository" in payload["query"]
    assert "r0: repository(owner: $owner, name: $r0)" in payload["query"]
    assert "r1: repository(owner: $owner, name: $r1)" in payload["query"]


@pytest.mark.anyio
@pytest.mark.parametrize("token, expected_calls", [(None, 2), ("tok-personal", 1)])
async def test_fetch_all_repos_deps_batches_graphql_and_skips_cached(monkeypatch, token, expected_calls):
    from unittest.mock import AsyncMock
    from app.services.scanning import GraphGithubAPI

    monkeypatch.setattr("app.services.scanning.settings.github_graphql_batch_size", 2)
    monkeypatch.setattr("app.services.scanning.settings.personal_github_graphql_batch_size", 4)

    repos = [
        {"name": f"repo-{i}", "defaultBranchRef": {"target": {"oid": f"sha-{i}"}}}
        for i in range(5)
    ]

    async def fake_get_cache(username, repo, repo_sha):
        if repo == "repo-0":
            return {"React": {"count": 1, "dep_origin": "ts", "raw_names": ["react"]}}
        return None

    graphql_calls = []

    async def fake_execute(payload):
        graphql_calls.append(payload)
        variables = payload["variables"]
        data = {}
        for key, repo_name in variables.items():
            if key == "owner":
                continue
            data[key] = {
                "dependencyGraphManifests": {
                    "nodes": [
                        {
                            "filename": "package.json",
                            "dependencies": {
                                "nodes": [{"packageName": "axios"}]
                            },
                        }
                    ]
                }
            }
        return data

    api = GraphGithubAPI("test_user", token=token)
    api.fetch_all_user_repos = AsyncMock(return_value=repos)
    api.dep_db = type("StubDB", (), {
        "get_repo_deps": AsyncMock(side_effect=fake_get_cache),
        "save_repo_deps": AsyncMock(return_value={}),
    })()
    api.ghc.execute = AsyncMock(side_effect=fake_execute)

    try:
        pkg_dic = await api.fetch_all_repos_deps(export_csv=False)
    finally:
        await api.aclose()

    # One cached repo; personal scans batch the four uncached repos together.
    assert len(graphql_calls) == expected_calls
    assert pkg_dic["React"].count == 1
    assert pkg_dic["Axios"].count == 4


@pytest.mark.anyio
async def test_fetch_all_repos_deps_partial_null_falls_back_to_tarball(monkeypatch):
    import io
    import tarfile
    from unittest.mock import AsyncMock
    from app.services.scanning import GraphGithubAPI

    monkeypatch.setattr("app.services.scanning.settings.github_graphql_batch_size", 5)

    repos = [
        {"name": "gql-repo", "defaultBranchRef": {"target": {"oid": "sha-1"}}},
        {"name": "tar-repo", "defaultBranchRef": {"target": {"oid": "sha-2"}}},
    ]

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        raw = b'{"dependencies": {"lodash": "^4.17.21"}}'
        ti = tarfile.TarInfo("tar-repo-main/package.json")
        ti.size = len(raw)
        tf.addfile(ti, io.BytesIO(raw))

    async def fake_execute(payload):
        return {
            "r0": {
                "dependencyGraphManifests": {
                    "nodes": [
                        {
                            "filename": "package.json",
                            "dependencies": {"nodes": [{"packageName": "react"}]},
                        }
                    ]
                }
            },
            "r1": None,
        }

    api = GraphGithubAPI("test_user", token="tok-123")
    api.fetch_all_user_repos = AsyncMock(return_value=repos)
    api.dep_db = type("StubDB", (), {
        "get_repo_deps": AsyncMock(return_value=None),
        "save_repo_deps": AsyncMock(return_value={}),
    })()
    api.ghc.execute = AsyncMock(side_effect=fake_execute)
    api._fetch_tarball_bytes = AsyncMock(return_value=buf.getvalue())

    try:
        pkg_dic = await api.fetch_all_repos_deps(export_csv=False)
    finally:
        await api.aclose()

    assert "React" in pkg_dic
    assert "Lodash" in pkg_dic
    api._fetch_tarball_bytes.assert_awaited_once_with("tar-repo")


@pytest.mark.anyio
async def test_fetch_all_repos_deps_batch_error_falls_back_per_repo(monkeypatch):
    from unittest.mock import AsyncMock
    from app.client import GitHubAPIError
    from app.services.scanning import GraphGithubAPI
    from app.config import settings
    from app.models import PKGInfo

    monkeypatch.setattr(settings, "github_graphql_batch_size", 5)

    repos = [
        {"name": "repo-a", "defaultBranchRef": {"target": {"oid": "sha-a"}}},
        {"name": "repo-b", "defaultBranchRef": {"target": {"oid": "sha-b"}}},
    ]

    api = GraphGithubAPI("test_user", token="tok-123")
    api.fetch_all_user_repos = AsyncMock(return_value=repos)
    api.dep_db = type("StubDB", (), {
        "get_repo_deps": AsyncMock(return_value=None),
        "save_repo_deps": AsyncMock(return_value={}),
    })()
    api.ghc.execute = AsyncMock(side_effect=GitHubAPIError("Bad gateway", status_code=502))
    api.fetch_repo_deps = AsyncMock(return_value={"React": PKGInfo(count=1, dep_origin="javascript")})

    try:
        pkg_dic = await api.fetch_all_repos_deps(export_csv=False)
    finally:
        await api.aclose()

    assert api.fetch_repo_deps.await_count == 2
    assert pkg_dic["React"].count == 2


@pytest.mark.anyio
async def test_fetch_all_repos_deps_streams_to_queue_and_sets_scan_done():
    import asyncio
    from unittest.mock import AsyncMock
    from app.services.scanning import GraphGithubAPI

    repos = [
        {"name": "repo-0", "defaultBranchRef": {"target": {"oid": "sha-0"}}},
    ]

    api = GraphGithubAPI("test_user", token="tok-123")
    api.fetch_all_user_repos = AsyncMock(return_value=repos)
    api.dep_db = type("StubDB", (), {
        "get_repo_deps": AsyncMock(return_value={"React": {"count": 2, "dep_origin": "ts", "raw_names": ["react"]}}),
        "save_repo_deps": AsyncMock(return_value={}),
    })()

    pkg_queue: asyncio.Queue = asyncio.Queue()
    scan_done = asyncio.Event()

    try:
        pkg_dic = await api.fetch_all_repos_deps(
            export_csv=False, pkg_queue=pkg_queue, scan_done=scan_done
        )
    finally:
        await api.aclose()

    assert scan_done.is_set()
    items = []
    while not pkg_queue.empty():
        items.append(await pkg_queue.get())
    assert items[-1] is None
    assert any(item is not None and item[0] == "React" for item in items)
    assert pkg_dic["React"].count == 2


@pytest.mark.anyio
async def test_emit_packages_filters_noise_packages():
    from app.models import PKGInfo
    from app.services.scanning import GraphGithubAPI
    from tests.helpers import RecordingJobManager

    jm = RecordingJobManager()
    api = GraphGithubAPI("test_user", token="tok-123", job_manager=jm)
    try:
        await api._emit_packages(
            "demo",
            {
                "React": PKGInfo(count=1, dep_origin="ts"),
                "typescript": PKGInfo(count=1, dep_origin="ts"),
            },
        )
    finally:
        await api.aclose()

    pkg_events = [data for ev_type, data in jm.events if ev_type == "package.found"]
    assert len(pkg_events) == 1
    assert [p["name"] for p in pkg_events[0]["packages"]] == ["React"]


def test_repos_query_includes_disk_usage():
    from app.queries import REPOS_QUERY

    assert "diskUsage" in REPOS_QUERY


@pytest.mark.anyio
async def test_large_repo_skips_tarball_and_uses_git_tree(monkeypatch):
    from unittest.mock import AsyncMock
    from app.services.scanning import GraphGithubAPI

    monkeypatch.setattr("app.services.scanning.settings.large_repo_disk_usage_kb", 15_000)

    repos = [
        {"name": "giant-cpp-repo", "diskUsage": 85_000, "defaultBranchRef": {"target": {"oid": "sha-big"}}},
    ]

    class FakeResp:
        def __init__(self, status_code, payload=None, content=b""):
            self.status_code = status_code
            self._payload = payload
            self.content = content
            self.headers = {}

        def json(self):
            return self._payload

    async def fake_get(url, **kwargs):
        if "/git/trees/HEAD" in url:
            return FakeResp(200, payload={
                "truncated": False,
                "tree": [
                    {"path": "src/main.cpp", "type": "blob"},
                    {"path": "tools/package.json", "type": "blob"},
                    {"path": "node_modules/foo/package.json", "type": "blob"},
                ],
            })
        if "raw.githubusercontent.com/test_user/giant-cpp-repo/HEAD/tools/package.json" in url:
            return FakeResp(200, content=b'{"dependencies": {"vite": "^5.0.0"}}')
        return FakeResp(404)

    api = GraphGithubAPI("test_user", token="tok-123")
    api.fetch_all_user_repos = AsyncMock(return_value=repos)
    api.dep_db = type("StubDB", (), {
        "get_repo_deps": AsyncMock(return_value=None),
        "save_repo_deps": AsyncMock(return_value={}),
    })()
    api.ghc.execute = AsyncMock(return_value={"r0": {"dependencyGraphManifests": {"nodes": []}}})
    api._fetch_tarball_bytes = AsyncMock(side_effect=AssertionError("should not fetch tarball for large repo"))
    api.ghc.client.get = AsyncMock(side_effect=fake_get)

    try:
        pkg_dic = await api.fetch_all_repos_deps(export_csv=False)
    finally:
        await api.aclose()

    assert "Vite" in pkg_dic
    api._fetch_tarball_bytes.assert_not_awaited()







@pytest.mark.anyio
@pytest.mark.parametrize("scan_all, expected_count, expected_pages", [(False, 300, 4), (True, 449, 5)])
async def test_repo_limit_counts_eligible_repos_in_recent_order(scan_all, expected_count, expected_pages):
    nodes = [
        {"name": f"repo-{i}", "isFork": i == 0, "defaultBranchRef": {"target": {"oid": str(i)}}}
        for i in range(450)
    ]
    pages = [
        {"user": {"repositories": {
            "totalCount": len(nodes),
            "nodes": nodes[i:i + 100],
            "pageInfo": {"hasNextPage": i + 100 < len(nodes), "endCursor": str(i + 100)},
        }}}
        for i in range(0, len(nodes), 100)
    ]
    api = GraphGithubAPI("octocat", scan_all=scan_all)
    api.ghc.execute = AsyncMock(side_effect=pages)
    try:
        repos = await api.fetch_all_user_repos()
    finally:
        await api.aclose()

    assert [repo["name"] for repo in repos] == [f"repo-{i}" for i in range(1, expected_count + 1)]
    assert api.ghc.execute.await_count == expected_pages
    assert api.repo_count == expected_count


@pytest.mark.anyio
async def test_batch_rate_limit_does_not_fall_back_to_individual_scans():
    from app.client import GitHubRateLimitError

    api, _ = make_api()
    api.fetch_all_user_repos = AsyncMock(return_value=[
        {"name": "repo", "defaultBranchRef": {"target": {"oid": "sha"}}}
    ])
    api.ghc.execute = AsyncMock(side_effect=GitHubRateLimitError())
    api.fetch_repo_deps = AsyncMock()
    try:
        with pytest.raises(GitHubRateLimitError):
            await api.fetch_all_repos_deps(export_csv=False)
    finally:
        await api.aclose()

    api.fetch_repo_deps.assert_not_awaited()


@pytest.mark.anyio
async def test_dependency_scope_denied_only_probes_once(monkeypatch):
    from app.client import GitHubInsufficientScopesError
    from tests.helpers import make_api

    monkeypatch.setattr("app.services.scanning.settings.github_graphql_batch_size", 2)
    api, job_manager = make_api()
    api.fetch_all_user_repos = AsyncMock(return_value=[
        {"name": f"repo-{i}", "defaultBranchRef": {"target": {"oid": str(i)}}}
        for i in range(5)
    ])
    api.ghc.execute = AsyncMock(side_effect=GitHubInsufficientScopesError())

    async def fallback(repo, repo_sha, pkg_dic, disk_usage_kb=0):
        pkg_dic["Axios"] = PKGInfo(count=1, dep_origin="ts", raw_names={"axios"})

    api._fallback_scan_repo = AsyncMock(side_effect=fallback)
    try:
        packages = await api.fetch_all_repos_deps(export_csv=False)
    finally:
        await api.aclose()

    assert api.ghc.execute.await_count == 1
    assert api._fallback_scan_repo.await_count == 5
    assert packages["Axios"].count == 5
    warnings = [data for event, data in job_manager.events if event == "warn"]
    assert [warning["code"] for warning in warnings] == ["github_dependency_scope"]
