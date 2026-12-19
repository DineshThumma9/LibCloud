import base64
import struct

import pytest

from app.imaging import ImageProcessor
from app.storage import DepsDB


class TestDepsDB:
    @pytest.mark.anyio
    async def test_deps_db_source_url_tracking(self):
        db = DepsDB()
        await db.save_icon("test-tech", "data:image/png;base64,BBB", source_url="https://example.com/logo.png")
        entry = await db.get_icon_entry("test-tech")
        assert entry is not None
        icon, source_url = entry
        assert icon == "data:image/png;base64,BBB"
        assert source_url == "https://example.com/logo.png"

        # Backwards compatible get_icon
        cached_icon = await db.get_icon("test-tech")
        assert cached_icon == "data:image/png;base64,BBB"


class TestDBCache:
    @pytest.mark.anyio
    async def test_db_cache_evicts_invalid_banner(self):
        from app.sources.dbcache import DBCache

        db = DepsDB()
        proc = ImageProcessor()
        db_cache = DBCache(cache=db, processor=proc)

        # Create a 1280x640 banner data URI
        banner_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + struct.pack(">II", 1280, 640) + b"\x08\x06\x00\x00\x00" + (b"\x00" * 30)
        banner_uri = f"data:image/png;base64,{base64.b64encode(banner_bytes).decode()}"

        await db.save_icon("test-banner-pkg", banner_uri, source_url="https://example.com/banner.png")
        # DBCache should validate and reject the banner, returning None
        res = await db_cache.resolve("test-banner-pkg")
        assert res is None


class TestRepoStore:
    @pytest.mark.anyio
    async def test_repo_store_cache_key_collision_avoidance(self):
        from unittest.mock import MagicMock
        from app.models import PKGInfo
        from app.storage.repos import RepoStore

        mock_db = MagicMock()
        mock_collection = MagicMock()
        mock_db.__getitem__.return_value = mock_collection
        mock_collection.find_one = MagicMock(return_value=None)
        mock_collection.update_one = MagicMock()

        store = RepoStore(mock_db)
        store._db_available = False

        pkg_alice = {"pkgA": PKGInfo(count=1)}
        pkg_alice_my = {"pkgB": PKGInfo(count=2)}

        # alice / my_lib vs alice_my / lib
        await store.save_repo_deps("alice", "my_lib", "sha1", pkg_alice)
        await store.save_repo_deps("alice_my", "lib", "sha2", pkg_alice_my)

        res1 = await store.get_repo_deps("alice", "my_lib", "sha1")
        res2 = await store.get_repo_deps("alice_my", "lib", "sha2")

        assert res1 is not None
        assert res2 is not None
        assert "pkgA" in res1
        assert "pkgB" in res2
        assert "alice/my_lib" in store._mem_repos
        assert "alice_my/lib" in store._mem_repos
        assert "alice_my_lib" not in store._mem_repos


class TestSharedCacheAndBounds:
    def test_components_default_to_shared_get_db(self):
        from app.deps import get_db
        from app.services.icons import ImageResolver
        from app.services.scanning import GraphGithubAPI
        from app.sources.dbcache import DBCache

        shared = get_db()
        api = GraphGithubAPI("octocat")
        resolver = ImageResolver(github_token=None)
        db_cache = DBCache()
        assert api.dep_db is shared
        assert resolver.cache is shared
        assert db_cache.cache is shared

    @pytest.mark.anyio
    async def test_memory_caches_are_bounded_lru(self, monkeypatch):
        from unittest.mock import AsyncMock, MagicMock
        from app.models import PKGInfo
        from app.storage.catalog import CatalogStore
        from app.storage.icons import IconStore
        from app.storage.repos import RepoStore

        mock_db = MagicMock()
        mock_col = MagicMock()
        mock_col.find_one = AsyncMock(return_value=None)
        mock_db.__getitem__.return_value = mock_col

        icons = IconStore(mock_db)
        icons._db_available = False
        monkeypatch.setattr(icons, "MAX_MEM_ICONS", 2)
        await icons.save_icon("a", "data:1", "u1")
        await icons.save_icon("b", "data:2", "u2")
        await icons.get_icon_entry("a")  # touch "a" so "b" is oldest
        await icons.save_icon("c", "data:3", "u3")
        assert list(icons._mem_icons.keys()) == ["a", "c"]
        assert list(icons._mem_urls.keys()) == ["a", "c"]

        repos = RepoStore(mock_db)
        repos._db_available = False
        monkeypatch.setattr(repos, "MAX_MEM_REPOS", 2)
        await repos.save_repo_deps("u", "r1", "s1", {"p": PKGInfo(count=1)})
        await repos.save_repo_deps("u", "r2", "s2", {"p": PKGInfo(count=1)})
        await repos.get_repo_deps("u", "r1", "s1")  # touch r1
        await repos.save_repo_deps("u", "r3", "s3", {"p": PKGInfo(count=1)})
        assert list(repos._mem_repos.keys()) == ["u/r1", "u/r3"]

        catalog = CatalogStore(mock_db)
        monkeypatch.setattr(catalog, "MAX_MEM_ALIASES", 2)
        await catalog.find_by_alias("a1")
        await catalog.find_by_alias("a2")
        await catalog.find_by_alias("a1")  # touch a1
        await catalog.find_by_alias("a3")
        assert list(catalog._mem_alias_cache.keys()) == ["a1", "a3"]


class TestMongoCooldownRecovery:
    @pytest.mark.anyio
    async def test_cooldown_skips_mongo_then_recovers_across_stores(self, monkeypatch):
        from unittest.mock import AsyncMock, MagicMock
        from app.storage.catalog import CatalogStore
        from app.storage.icons import IconStore
        from app.storage.repos import RepoStore
        from app.storage.shares import ShareStore

        now = [100.0]
        monkeypatch.setattr("app.storage.base.time.monotonic", lambda: now[0])

        mock_db = MagicMock()
        mock_col = MagicMock()
        mock_col.find_one = AsyncMock(side_effect=RuntimeError("db down"))
        mock_db.__getitem__.return_value = mock_col

        for store_cls, call in (
            (IconStore, lambda s: s.get_icon_entry("react")),
            (RepoStore, lambda s: s.get_repo_deps("u", "r", "sha")),
            (CatalogStore, lambda s: s.find_by_alias("react")),
            (ShareStore, lambda s: s.get_share("id1")),
        ):
            mock_col.find_one.reset_mock()
            mock_col.find_one.side_effect = RuntimeError("db down")
            store = store_cls(mock_db)
            store.DB_RETRY_COOLDOWN_SECONDS = 30.0

            assert await call(store) is None
            assert mock_col.find_one.await_count == 1
            assert not store._db_available

            # During cooldown, MongoDB is NOT queried
            now[0] += 10.0
            assert await call(store) is None
            assert mock_col.find_one.await_count == 1

            # After cooldown expires, store retries MongoDB and recovers
            now[0] += 25.0
            mock_col.find_one.side_effect = None
            mock_col.find_one.return_value = None
            await call(store)
            assert mock_col.find_one.await_count == 2
            assert store._db_available

    @pytest.mark.anyio
    async def test_run_store_ensure_indexes_does_not_mark_ready_on_failure(self, monkeypatch):
        from unittest.mock import AsyncMock, MagicMock
        from app.storage.runs import RunStore

        now = [100.0]
        monkeypatch.setattr("app.storage.base.time.monotonic", lambda: now[0])

        mock_db = MagicMock()
        collections = {}
        def get_col(name):
            if name not in collections:
                c = MagicMock()
                c.create_index = AsyncMock()
                collections[name] = c
            return collections[name]
        mock_db.__getitem__.side_effect = get_col

        store = RunStore(mock_db)
        store.DB_RETRY_COOLDOWN_SECONDS = 30.0
        collections["runs"].create_index.side_effect = RuntimeError("transient error")

        await store.ensure_indexes()
        assert store._indexes_ready is False
        assert not store._db_available

        # After cooldown, ensure_indexes succeeds and marks _indexes_ready = True
        now[0] += 35.0
        collections["runs"].create_index.side_effect = None
        await store.ensure_indexes()
        assert store._indexes_ready is True
        assert store._db_available



@pytest.mark.anyio
async def test_repo_cache_rejects_old_normalization_version():
    from unittest.mock import MagicMock
    from app.models import PKGInfo
    from app.storage.repos import RepoStore

    store = RepoStore(MagicMock())
    store._db_available = False
    store._mem_repos["u/r"] = {"repo_sha": "sha", "pkg_dic": {"React": {"count": 3}}}
    assert await store.get_repo_deps("u", "r", "sha") is None
    await store.save_repo_deps("u", "r", "sha", {"date-fns": PKGInfo(count=3)})
    assert "date-fns" in await store.get_repo_deps("u", "r", "sha")
