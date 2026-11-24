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
            async def communicate(self):
                return b"", b""

        async def fake_subprocess(*args, **kwargs):
            return FakeProcess()

        monkeypatch.setattr(api.ghc, "execute", fake_execute)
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
    async def test_no_data_returned_raises_friendly_error(self):
        api = GraphGithubAPI("non_existent_user_xyz")

        async def fake_execute(*args, **kwargs):
            return None

        api.ghc.execute = fake_execute
        try:
            with pytest.raises(ValueError, match="User 'non_existent_user_xyz' does not exist."):
                await api.fetch_all_user_repos()
        finally:
            await api.aclose()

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
