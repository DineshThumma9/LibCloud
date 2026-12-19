from unittest.mock import AsyncMock, MagicMock
import httpx
import pytest

from app.config import settings
from app.imaging import ImageProcessor
from app.services.icons import ImageResolver
from app.sources.registry import RegistryStrategy


class TestActionsFallback:
    @pytest.mark.anyio
    async def test_action_owner_avatar_fallback(self):
        resolver = ImageResolver(github_token=None)
        resolver.db_cache.resolve = AsyncMock(return_value=None)
        resolver.github.resolve = AsyncMock(return_value=None)
        avatar = ("data:image/png;base64,AAA", "github_org_avatar", "https://github.com/foundry-rs.png")
        resolver.github.resolve_avatar = AsyncMock(return_value=avatar)
        try:
            res = await resolver.resolve_package(
                "foundry-rs/foundry-toolchain@v1", "actions", "foundry-rs/foundry-toolchain"
            )
        finally:
            await resolver.aclose()

        assert res == avatar
        resolver.github.resolve.assert_awaited_once_with(
            "foundry-rs", "foundry-toolchain", "foundry-rs/foundry-toolchain@v1"
        )
        resolver.github.resolve_avatar.assert_awaited_once_with(
            "foundry-rs", "foundry-rs/foundry-toolchain@v1"
        )


class TestGoFallback:
    @pytest.mark.anyio
    async def test_go_module_owner_avatar_fallback(self):
        resolver = ImageResolver(github_token=None)
        resolver.db_cache.resolve = AsyncMock(return_value=None)
        resolver.github.resolve = AsyncMock(return_value=None)
        avatar = ("data:image/png;base64,GORILLA", "github_org_avatar", "https://github.com/gorilla.png")
        resolver.github.resolve_avatar = AsyncMock(return_value=avatar)
        try:
            res = await resolver.resolve_package(
                "github.com/gorilla/csrf", "go", "Gorilla"
            )
        finally:
            await resolver.aclose()

        assert res == avatar
        resolver.github.resolve.assert_awaited_once_with(
            "gorilla", "csrf", "github.com/gorilla/csrf"
        )
        resolver.github.resolve_avatar.assert_awaited_once_with(
            "gorilla", "github.com/gorilla/csrf"
        )


class TestRegistryHeaders:
    @pytest.mark.anyio
    async def test_crates_io_contact_user_agent_passed(self):
        seen_headers = {}

        class DummyClient:
            async def get(self, url, headers=None, follow_redirects=True):
                nonlocal seen_headers
                seen_headers = headers or {}
                return httpx.Response(404)

        strategy = RegistryStrategy(DummyClient(), ImageProcessor())
        await strategy.get_links("tiny_http", "rust")

        assert "User-Agent" in seen_headers
        assert "dineshthumma15@gmail.com" in seen_headers["User-Agent"]
        assert "DineshThumma9/LibCloud" in seen_headers["User-Agent"]
        assert seen_headers.get("Accept") == "application/json"

    @pytest.mark.anyio
    async def test_image_resolver_default_user_agent(self):
        resolver = ImageResolver(github_token=None)
        try:
            raw_ua = resolver.client._client.headers.get("user-agent", "")
            assert "dineshthumma15@gmail.com" in raw_ua
            assert "DineshThumma9/LibCloud" in raw_ua
        finally:
            await resolver.aclose()



def test_icon_resolve_semaphore_is_shared():
    from app.services.icons import get_icon_resolve_semaphore
    sem1 = get_icon_resolve_semaphore()
    sem2 = get_icon_resolve_semaphore()
    assert sem1 is sem2


@pytest.mark.anyio
async def test_resolve_skips_cross_language_all_norm_remap_when_origin_set():
    from app.models import PKGInfo

    resolver = ImageResolver(github_token=None)
    resolver.db_cache.resolve = AsyncMock(return_value=None)
    seen_slugs = []

    async def fake_iconlib(slug, theme=None):
        seen_slugs.append(slug)
        return ("data:image/svg+xml;base64,MCP", "cdn_catalog", "https://cdn.simpleicons.org/modelcontextprotocol")

    resolver.iconlib.resolve = fake_iconlib
    try:
        items = await resolver.resolve(
            {"MCP": PKGInfo(count=2, dep_origin="ts", raw_names={"@modelcontextprotocol/sdk"})},
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    assert seen_slugs == ["modelcontextprotocol"]
    assert len(items) == 1
    assert items[0][0] == "MCP"


@pytest.mark.anyio
async def test_resolve_groups_by_canonical_name_and_miss_cache_by_slug():
    from app.models import PKGInfo
    from tests.helpers import RecordingJobManager

    jm = RecordingJobManager()
    cache = MagicMock()
    cache.get_icon_miss = AsyncMock(return_value=None)
    cache.save_icon = AsyncMock()
    cache.save_icon_miss = AsyncMock()
    resolver = ImageResolver(github_token=None, job_manager=jm, cache=cache)
    resolver.db_cache.resolve = AsyncMock(return_value=None)
    resolver.resolve_package = AsyncMock(return_value=None)

    async def fake_iconlib(slug, theme=None):
        if slug in {"black", "beautifulsoup4"}:
            return (f"data:image/svg+xml;base64,{slug}", "cdn_catalog", f"https://example.test/{slug}.svg")
        return None

    resolver.iconlib.resolve = fake_iconlib
    try:
        await resolver.resolve(
            {
                "Black": PKGInfo(count=2, dep_origin="py", raw_names={"black"}),
                "Beautiful Soup": PKGInfo(count=3, dep_origin="py", raw_names={"beautifulsoup4"}),
                "MissingA": PKGInfo(count=1, dep_origin="py", raw_names={"shared-raw"}),
                "MissingB": PKGInfo(count=1, dep_origin="py", raw_names={"shared-raw"}),
            },
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    resolved_names = {d["name"] for t, d in jm.events if t == "icon.resolved"}
    failed_names = {d["name"] for t, d in jm.events if t == "icon.failed"}
    assert resolved_names == {"Black", "Beautiful Soup"}
    assert failed_names == {"MissingA", "MissingB"}
    assert {f["norm_name"] for f in resolver.failed_icons} == {"MissingA", "MissingB"}
    assert "shared-raw" not in resolver._miss_cache
    assert resolver._miss_cache == {"missinga", "missingb"}


def _ml_runtime_with_remotion_family(tmp_path):
    import json

    from app.services.ml_runtime import MLRuntime

    payload = {
        "version": 3,
        "aliases": {},
        "scope_families": {"remotion": {"brand": None, "members": 11, "dominant_share": 1.0}},
        "generic_digests": [],
    }
    path = tmp_path / "runtime.json"
    path.write_text(json.dumps(payload))
    return MLRuntime(path=path, mode="active")


@pytest.mark.anyio
async def test_resolve_groups_validated_scope_family_into_one_badge(tmp_path):
    from app.models import PKGInfo
    from tests.helpers import RecordingJobManager

    jm = RecordingJobManager()
    cache = MagicMock()
    cache.get_icon_miss = AsyncMock(return_value=None)
    cache.save_icon = AsyncMock()
    cache.save_icon_miss = AsyncMock()
    resolver = ImageResolver(github_token=None, job_manager=jm, cache=cache)
    resolver.ml = _ml_runtime_with_remotion_family(tmp_path)
    resolver.db_cache.resolve = AsyncMock(return_value=None)
    seen_slugs = []

    async def fake_iconlib(slug, theme=None):
        seen_slugs.append(slug)
        return ("data:image/png;base64,REMOTION", "cdn_catalog", "https://remotion.dev/favicon.png")

    resolver.iconlib.resolve = fake_iconlib
    try:
        items = await resolver.resolve(
            {
                "@remotion/bundler": PKGInfo(count=2, dep_origin="ts", raw_names={"@remotion/bundler"}),
                "@remotion/player": PKGInfo(count=3, dep_origin="ts", raw_names={"@remotion/player"}),
                "@remotion/renderer": PKGInfo(count=4, dep_origin="ts", raw_names={"@remotion/renderer"}),
            },
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    assert len(items) == 1
    assert items[0][2] == 9
    # One lookup for the whole family, under the most-used member.
    assert seen_slugs == ["@remotion/renderer"]
    resolved = [d for t, d in jm.events if t == "icon.resolved"]
    assert len(resolved) == 1
    assert resolved[0]["count"] == 9
    assert resolver.ml_stats["family_merged"] == 2


@pytest.mark.anyio
async def test_resolve_merges_near_duplicate_icons_and_emits_merge_event(tmp_path):
    import base64

    from app.models import PKGInfo
    from tests.helpers import RecordingJobManager

    def svg(text):
        return "data:image/svg+xml;base64," + base64.b64encode(text.encode()).decode()

    jm = RecordingJobManager()
    resolver = ImageResolver(github_token=None, job_manager=jm)
    resolver.ml = _ml_runtime_with_remotion_family(tmp_path)
    resolver.db_cache.resolve = AsyncMock(return_value=None)

    async def fake_iconlib(slug, theme=None):
        if slug == "alphacore":
            return (svg('<svg viewBox="0 0 10 10"><path d="M0 0L10 10"/></svg>'), "cdn_catalog", "https://example.com/a.svg")
        if slug == "alphacli":
            return (svg('<svg   viewBox="0 0 10 10" >\n<path  d="M0 0L10 10" /></svg>'), "cdn_catalog", "https://example.com/b.svg")
        return None

    resolver.iconlib.resolve = fake_iconlib
    try:
        items = await resolver.resolve(
            {
                "AlphaCore": PKGInfo(count=2, dep_origin="py", raw_names={"alphacore"}),
                "AlphaCLI": PKGInfo(count=1, dep_origin="py", raw_names={"alphacli"}),
            },
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    assert len(items) == 1
    assert items[0][2] == 3
    merged = [d for t, d in jm.events if t == "icon.merged"]
    assert len(merged) == 1
    assert merged[0]["winner_slug"] == "alphacore"
    assert merged[0]["total_count"] == 3
    assert [a["slug"] for a in merged[0]["absorbed"]] == ["alphacli"]
    assert resolver.ml_stats["phash_merged"] == 1


@pytest.mark.anyio
async def test_shadow_mode_does_not_mutate_badges_or_emit_phash_merges(tmp_path):
    import base64
    import json

    from app.models import PKGInfo
    from app.services.ml_runtime import MLRuntime
    from tests.helpers import RecordingJobManager

    def svg(text):
        return "data:image/svg+xml;base64," + base64.b64encode(text.encode()).decode()

    payload = {
        "version": 3,
        "aliases": {},
        "scope_families": {},
        "generic_digests": [],
    }
    path = tmp_path / "runtime.json"
    path.write_text(json.dumps(payload))

    jm = RecordingJobManager()
    resolver = ImageResolver(github_token=None, job_manager=jm)
    resolver.ml = MLRuntime(path=path, mode="shadow")
    resolver.db_cache.resolve = AsyncMock(return_value=None)

    async def fake_iconlib(slug, theme=None):
        icons = {
            "alphacore": '<svg viewBox="0 0 10 10"><path d="M0 0L10 10"/></svg>',
            "alphacorecli": '<svg   viewBox="0 0 10 10" >\n<path  d="M0 0L10 10" /></svg>',
            "alphacoresdk": '<svg viewBox="0 0 10 10"><!-- x --><path d="M0 0L10 10"/></svg>',
        }
        if slug in icons:
            return (svg(icons[slug]), "cdn_catalog", f"https://example.com/{slug}.svg")
        return None

    resolver.iconlib.resolve = fake_iconlib
    try:
        items = await resolver.resolve(
            {
                "AlphaCore": PKGInfo(count=2, dep_origin="py", raw_names={"alphacore"}),
                "AlphaCoreCLI": PKGInfo(count=1, dep_origin="py", raw_names={"alphacorecli"}),
                "AlphaCoreSDK": PKGInfo(count=4, dep_origin="py", raw_names={"alphacoresdk"}),
            },
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    assert [(name, count) for name, _, count in items] == [
        ("AlphaCore", 2),
        ("AlphaCoreCLI", 1),
        ("AlphaCoreSDK", 4),
    ]
    assert [d for t, d in jm.events if t == "icon.merged"] == []
    assert resolver.ml_stats["phash_would_merge"] == 2


@pytest.mark.anyio
async def test_resolve_preserves_root_package_matching_family_group_key(tmp_path):
    import json

    from app.models import PKGInfo
    from app.services.ml_runtime import MLRuntime

    payload = {
        "version": 3,
        "aliases": {"@biomejs/biome": "biome"},
        "scope_families": {},
        "generic_digests": [],
    }
    path = tmp_path / "runtime.json"
    path.write_text(json.dumps(payload))

    resolver = ImageResolver(github_token=None)
    resolver.ml = MLRuntime(path=path, mode="active")
    resolver.db_cache.resolve = AsyncMock(return_value=None)
    resolver.resolve_package = AsyncMock(return_value=None)

    async def fake_iconlib(slug, theme=None):
        if slug == "biome":
            return ("data:image/png;base64,BIOME", "cdn_catalog", "https://biomejs.dev/icon.png")
        return None

    resolver.iconlib.resolve = fake_iconlib
    try:
        items = await resolver.resolve(
            {
                "@biomejs/biome": PKGInfo(count=1, dep_origin="ts", raw_names={"@biomejs/biome"}),
                "biome": PKGInfo(count=5, dep_origin="ts", raw_names={"biome"}),
            },
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    assert len(items) == 1
    assert items[0][2] == 6


@pytest.mark.anyio
async def test_resolve_emits_merge_event_for_premerged_family_members(tmp_path):
    from app.models import PKGInfo
    from tests.helpers import RecordingJobManager

    jm = RecordingJobManager()
    resolver = ImageResolver(github_token=None, job_manager=jm)
    resolver.ml = _ml_runtime_with_remotion_family(tmp_path)
    resolver.db_cache.resolve = AsyncMock(return_value=None)
    resolver.iconlib.resolve = AsyncMock(
        return_value=("data:image/png;base64,REMOTION", "cdn_catalog", "https://remotion.dev/favicon.png")
    )
    try:
        await resolver.resolve(
            {
                "@remotion/bundler": PKGInfo(count=2, dep_origin="ts", raw_names={"@remotion/bundler"}),
                "@remotion/player": PKGInfo(count=3, dep_origin="ts", raw_names={"@remotion/player"}),
            },
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    merged = [d for t, d in jm.events if t == "icon.merged"]
    assert len(merged) == 1
    assert merged[0]["winner_slug"] == "@remotion/player"
    assert merged[0]["winner_name"] == "@remotion/player"
    assert merged[0]["total_count"] == 5
    assert merged[0]["absorbed"] == [
        {"slug": "@remotion/bundler", "name": "@remotion/bundler", "count": 2}
    ]


@pytest.mark.anyio
async def test_active_mode_falls_back_to_registry_when_db_cache_has_generic_icon(tmp_path):
    import base64
    import hashlib
    import json

    from app.models import PKGInfo, ProjectLinks
    from app.services.ml_runtime import MLRuntime

    generic_bytes = b"generic-placeholder"
    generic_uri = "data:image/png;base64," + base64.b64encode(generic_bytes).decode()
    real_uri = "data:image/png;base64," + base64.b64encode(b"real-brand-logo").decode()

    payload = {
        "version": 3,
        "aliases": {},
        "scope_families": {},
        "generic_digests": [hashlib.sha256(generic_bytes).hexdigest()],
    }
    path = tmp_path / "runtime.json"
    path.write_text(json.dumps(payload))

    resolver = ImageResolver(github_token=None)
    resolver.ml = MLRuntime(path=path, mode="active")
    resolver.db_cache.resolve = AsyncMock(
        return_value=(generic_uri, "db_cache", "https://example.com/generic.png")
    )
    resolver.iconlib.resolve = AsyncMock(return_value=None)
    resolver.registry.get_links = AsyncMock(
        return_value=ProjectLinks(github_owner="acme", github_repo="widget")
    )
    resolver.github.resolve = AsyncMock(
        return_value=(real_uri, "github", "https://github.com/acme/widget/logo.png")
    )
    resolver.cache.save_icon = AsyncMock()
    try:
        items = await resolver.resolve(
            {"widget": PKGInfo(count=2, dep_origin="ts", raw_names={"widget"})},
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    assert items == [("widget", real_uri, 2)]
    assert resolver.ml_stats["generic_rejected"] == 1
    resolver.registry.get_links.assert_awaited_once()


@pytest.mark.anyio
async def test_resolve_tries_ml_alias_before_own_slug_in_active_mode(tmp_path):
    import json

    from app.models import PKGInfo
    from app.services.ml_runtime import MLRuntime
    from tests.helpers import RecordingJobManager

    payload = {
        "version": 3,
        "aliases": {"@fortawesome/vue-fontawesome": "fontawesome"},
        "scope_families": {},
        "generic_digests": [],
    }
    path = tmp_path / "runtime.json"
    path.write_text(json.dumps(payload))

    jm = RecordingJobManager()
    resolver = ImageResolver(github_token=None, job_manager=jm)
    resolver.ml = MLRuntime(path=path, mode="active")
    resolver.db_cache.resolve = AsyncMock(return_value=None)
    seen_slugs = []

    async def fake_iconlib(slug, theme=None):
        seen_slugs.append(slug)
        if slug == "fontawesome":
            return ("data:image/svg+xml;base64,FA", "cdn_catalog", "https://cdn.simpleicons.org/fontawesome")
        return None

    resolver.iconlib.resolve = fake_iconlib
    try:
        items = await resolver.resolve(
            {
                "@fortawesome/vue-fontawesome": PKGInfo(
                    count=2, dep_origin="ts", raw_names={"@fortawesome/vue-fontawesome"}
                )
            },
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    assert seen_slugs == ["fontawesome"]
    assert len(items) == 1
    assert resolver.ml_stats["alias_applied"] == 1
    assert resolver.ml_aliases["@fortawesome/vue-fontawesome"] == "fontawesome"
    resolved = [d for t, d in jm.events if t == "icon.resolved"]
    assert resolved[0]["ml_alias"] == "fontawesome"


@pytest.mark.anyio
async def test_shadow_mode_records_would_counts_without_applying_alias_or_rejecting_generic(tmp_path):
    import base64
    import hashlib
    import json

    from app.models import PKGInfo
    from app.services.ml_runtime import MLRuntime

    generic_bytes = b"generic-placeholder"
    generic_uri = "data:image/png;base64," + base64.b64encode(generic_bytes).decode()

    payload = {
        "version": 3,
        "aliases": {"@fortawesome/vue-fontawesome": "fontawesome"},
        "scope_families": {},
        "generic_digests": [hashlib.sha256(generic_bytes).hexdigest()],
    }
    path = tmp_path / "runtime.json"
    path.write_text(json.dumps(payload))

    resolver = ImageResolver(github_token=None)
    resolver.ml = MLRuntime(path=path, mode="shadow")
    resolver.db_cache.resolve = AsyncMock(
        return_value=(generic_uri, "db_cache", "https://example.com/generic.png")
    )
    resolver.iconlib.resolve = AsyncMock(return_value=None)
    try:
        items = await resolver.resolve(
            {
                "@fortawesome/vue-fontawesome": PKGInfo(
                    count=2, dep_origin="ts", raw_names={"@fortawesome/vue-fontawesome"}
                )
            },
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    assert items == [("@fortawesome/vue-fontawesome", generic_uri, 2)]
    resolver.db_cache.resolve.assert_awaited_once_with("@fortawesome/vue-fontawesome")
    assert resolver.ml_stats["alias_would_apply"] == 1
    assert resolver.ml_stats["generic_would_reject"] == 1
    assert resolver.ml_stats["alias_applied"] == 0
    assert resolver.ml_stats["generic_rejected"] == 0


@pytest.mark.anyio
async def test_slug_for_preserves_url_case_across_call_sites(monkeypatch):
    from app.constants import slug_map
    from app.constants import slug_for
    from app.models import PKGInfo
    from app.services.pipeline import _build_details
    from app.services.scanning import GraphGithubAPI
    from tests.helpers import RecordingJobManager

    url = "https://example.com/Assets/MyLogo.PNG"
    monkeypatch.setitem(slug_map.SLUG_MAP, "CustomPkg", url)
    monkeypatch.setitem(slug_map.SLUG_MAP, "MySQL", "MySQL")

    assert slug_for("CustomPkg") == url
    assert slug_for("MySQL") == "mysql"

    details = _build_details(
        None, None, [("CustomPkg", "data:image/png;base64,AAA", 1)]
    )
    assert details["resolved"][0]["slug"] == url

    jm = RecordingJobManager()
    api = GraphGithubAPI("octocat", job_manager=jm)
    await api._emit_packages("octocat/repo", {"CustomPkg": PKGInfo(count=1, dep_origin="ts")})
    found = [d for t, d in jm.events if t == "package.found"]
    assert found[0]["packages"][0]["slug"] == url


@pytest.mark.anyio
async def test_fallback_brand_candidates_and_resolution():
    from app.constants import fallback_brand_candidates
    from app.models import PKGInfo

    assert fallback_brand_candidates("codecov.io", "codecov.io") == ["codecov"]
    assert fallback_brand_candidates("nextra-theme-docs", "nextra-theme-docs") == ["nextra"]
    assert fallback_brand_candidates("zod-to-json-schema", "zod-to-json-schema") == ["zod"]
    assert fallback_brand_candidates("mdx-deck-theme-berkshire", "mdx-deck-theme-berkshire") == ["mdx-deck", "mdx"]
    assert fallback_brand_candidates("jekyll-tagging", "jekyll-tagging") == ["jekyll"]
    assert fallback_brand_candidates("@google-cloud/storage", "@google-cloud/storage") == ["google-cloud", "storage"]

    resolver = ImageResolver(github_token=None)
    resolver.db_cache.resolve = AsyncMock(return_value=None)
    resolver.resolve_package = AsyncMock(return_value=None)

    async def fake_iconlib(slug, theme=None):
        if slug == "codecov":
            return ("data:image/svg+xml;base64,CC", "cdn_catalog", "https://cdn.simpleicons.org/codecov")
        return None

    resolver.iconlib.resolve = AsyncMock(side_effect=fake_iconlib)
    try:
        items = await resolver.resolve(
            {"codecov.io": PKGInfo(count=1, dep_origin="ts", raw_names={"codecov.io"})},
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    assert items == [("codecov.io", "data:image/svg+xml;base64,CC", 1)]


@pytest.mark.anyio
async def test_cold_run_skips_icon_cache_reads(monkeypatch):
    """A cold benchmark must ignore the icon cache without clearing it."""
    resolver = ImageResolver(github_token=None)
    cached = ("data:image/png;base64,CACHED", "db_cache", "https://example.test/cached.png")
    resolver.db_cache.resolve = AsyncMock(return_value=cached)
    resolver.registry.get_links = AsyncMock(return_value=None)
    resolver.github.resolve = AsyncMock(return_value=None)
    resolver.github.resolve_avatar = AsyncMock(return_value=None)
    resolver.favicon.resolve_domain = AsyncMock(return_value=None)
    monkeypatch.setattr(settings, "icon_cache_read", False)
    try:
        res = await resolver.resolve_package("requests", "py", "Requests")
    finally:
        await resolver.aclose()

    assert res is None
    resolver.db_cache.resolve.assert_not_awaited()


@pytest.mark.anyio
async def test_resolve_records_attempt_telemetry_and_taxonomy_reason():
    """A failed package must carry an actionable reason plus attempt evidence."""
    from app.models import PKGInfo

    resolver = ImageResolver(github_token=None)
    resolver.db_cache.resolve = AsyncMock(return_value=None)
    resolver.resolve_package = AsyncMock(return_value=None)
    resolver.iconlib.resolve = AsyncMock(return_value=None)
    try:
        await resolver.resolve(
            {"NoSuchBrand": PKGInfo(count=3, dep_origin="ts", raw_names={"no-such-brand"})},
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    failure = resolver.failed_icons[0]
    assert failure["reason"] == "provider_missing"
    assert failure["reason_detail"]

    rows = [r for r in resolver.icon_attempts if r["package"] == "NoSuchBrand"]
    assert rows
    assert {row["outcome"] for row in rows} == {"failed"}
    assert {row["failure_reason"] for row in rows} == {"provider_missing"}


@pytest.mark.anyio
async def test_no_logo_expected_packages_are_not_requested():
    """Curated no-brand packages (fire, @stomp/stompjs) skip all lookups."""
    from app.models import PKGInfo

    resolver = ImageResolver(github_token=None)
    resolver.db_cache.resolve = AsyncMock(return_value=None)
    resolver.iconlib.resolve = AsyncMock(
        return_value=("data:image/png;base64,ICON", "cdn_catalog", "https://example.test/i.svg")
    )
    resolver.resolve_package = AsyncMock(return_value=None)
    try:
        await resolver.resolve(
            {
                "fire": PKGInfo(count=1, dep_origin="py", raw_names={"fire"}),
                "@stomp/stompjs": PKGInfo(count=1, dep_origin="ts", raw_names={"@stomp/stompjs"}),
            },
            export_csv=False,
        )
    finally:
        await resolver.aclose()

    resolver.db_cache.resolve.assert_not_awaited()
    resolver.iconlib.resolve.assert_not_awaited()
    resolver.resolve_package.assert_not_awaited()
    assert {f["norm_name"] for f in resolver.no_logo_expected} == {"fire", "@stomp/stompjs"}
    assert resolver.hard_failures == []
    rows = resolver.icon_attempts
    assert len(rows) == 2
    assert {r["status"] for r in rows} == {"skipped"}
    assert {r["outcome"] for r in rows} == {"no_logo_expected"}


def test_export_reports_excludes_no_logo_expected_from_resolution_metrics(tmp_path):
    """resolution_metrics.csv only counts hard failures as unresolved."""
    import csv
    from app.reporting.ops import DepOpsLogger

    resolver = ImageResolver(github_token=None, exporter=DepOpsLogger(tmp_path))
    resolver.recovery_stats["cdn_catalog"] = 1
    resolver.resolved_methods["React"] = "cdn_catalog"
    resolver.failed_icons = [
        {"norm_name": "fire", "raw_name": "fire", "dep_origin": "py", "count": 1, "slug_tried": "fire", "reason": "no_logo_expected"},
        {"norm_name": "missing-pkg", "raw_name": "missing-pkg", "dep_origin": "py", "count": 1, "slug_tried": "missing-pkg", "reason": "provider_missing"},
    ]

    resolver.export_reports([("React", "data:image/png;base64,ICON", 1)], should_export=True)

    with (tmp_path / "resolution_metrics.csv").open() as f:
        metrics = {row["method"]: row for row in csv.DictReader(f)}

    assert metrics["cdn_catalog"]["resolved_count"] == "1"
    assert metrics["cdn_catalog"]["percentage"] == "50.0%"
    assert metrics["unresolved"]["resolved_count"] == "1"
    assert metrics["unresolved"]["percentage"] == "50.0%"


@pytest.mark.anyio
async def test_resolve_stream_deduplicates_and_uses_final_counts():
    import asyncio
    from collections import defaultdict
    from unittest.mock import AsyncMock
    from app.models import PKGInfo

    resolver = ImageResolver(github_token=None)
    resolver.db_cache.resolve = AsyncMock(return_value=("data:image/png;base64,REACT", "db_cache", "cache://react"))

    pkg_queue: asyncio.Queue = asyncio.Queue()
    pkg_dic: dict[str, PKGInfo] = defaultdict(PKGInfo)
    scan_done = asyncio.Event()

    async def producer():
        pkg_dic["React"] = PKGInfo(count=2, dep_origin="ts", raw_names={"react"})
        await pkg_queue.put(("React", pkg_dic["React"]))
        await asyncio.sleep(0)
        pkg_dic["React"].count += 3
        await pkg_queue.put(("React", PKGInfo(count=3, dep_origin="ts", raw_names={"react"})))
        scan_done.set()
        await pkg_queue.put(None)

    try:
        _, badge_items = await asyncio.gather(
            producer(),
            resolver.resolve_stream(pkg_queue, pkg_dic, scan_done, export_csv=False),
        )
    finally:
        await resolver.aclose()

    assert resolver.db_cache.resolve.await_count == 1
    assert badge_items == [("React", "data:image/png;base64,REACT", 5)]


@pytest.mark.anyio
async def test_resolve_stream_gates_github_heuristic_until_scan_done():
    import asyncio
    from collections import defaultdict
    from unittest.mock import AsyncMock
    from app.models import PKGInfo, ProjectLinks

    resolver = ImageResolver(github_token=None)
    resolver.db_cache.resolve = AsyncMock(return_value=None)
    resolver.iconlib.resolve = AsyncMock(return_value=None)
    resolver.registry.get_links = AsyncMock(return_value=ProjectLinks(github_owner="acme", github_repo="lib"))

    events: list[str] = []

    async def fake_github_resolve(owner, repo, pkg_name):
        events.append("github_resolve")
        return ("data:image/png;base64,GH", "github_repo_tree", "https://github.com/acme/lib")

    resolver.github.resolve = AsyncMock(side_effect=fake_github_resolve)

    pkg_queue: asyncio.Queue = asyncio.Queue()
    pkg_dic: dict[str, PKGInfo] = defaultdict(PKGInfo)
    scan_done = asyncio.Event()

    async def producer():
        pkg_dic["AcmeLib"] = PKGInfo(count=1, dep_origin="ts", raw_names={"acme-lib"})
        await pkg_queue.put(("AcmeLib", pkg_dic["AcmeLib"]))
        await asyncio.sleep(0.02)
        events.append("scan_done")
        scan_done.set()
        await pkg_queue.put(None)

    try:
        _, badge_items = await asyncio.gather(
            producer(),
            resolver.resolve_stream(pkg_queue, pkg_dic, scan_done, export_csv=False),
        )
    finally:
        await resolver.aclose()

    assert events == ["scan_done", "github_resolve"]
    assert badge_items == [("AcmeLib", "data:image/png;base64,GH", 1)]


@pytest.mark.anyio
async def test_resolve_stream_empty_queue_returns_empty():
    import asyncio
    from collections import defaultdict

    resolver = ImageResolver(github_token=None)
    pkg_queue: asyncio.Queue = asyncio.Queue()
    pkg_dic = defaultdict()
    scan_done = asyncio.Event()
    scan_done.set()
    await pkg_queue.put(None)

    try:
        badge_items = await resolver.resolve_stream(pkg_queue, pkg_dic, scan_done, export_csv=False)
    finally:
        await resolver.aclose()

    assert badge_items == []


@pytest.mark.anyio
async def test_resolve_stream_emits_live_merge_on_duplicate_icon_uri():
    import asyncio
    from collections import defaultdict
    from unittest.mock import AsyncMock
    from app.models import PKGInfo
    from tests.helpers import RecordingJobManager

    jm = RecordingJobManager()
    resolver = ImageResolver(github_token=None, job_manager=jm)
    resolver.db_cache.resolve = AsyncMock(return_value=("data:image/png;base64,SAME", "db_cache", "cache://same"))

    pkg_queue: asyncio.Queue = asyncio.Queue()
    pkg_dic: dict[str, PKGInfo] = defaultdict(PKGInfo)
    scan_done = asyncio.Event()

    pkg_dic["PkgA"] = PKGInfo(count=1, dep_origin="ts", raw_names={"pkg-a"})
    pkg_dic["PkgB"] = PKGInfo(count=2, dep_origin="ts", raw_names={"pkg-b"})
    await pkg_queue.put(("PkgA", pkg_dic["PkgA"]))
    await pkg_queue.put(("PkgB", pkg_dic["PkgB"]))
    scan_done.set()
    await pkg_queue.put(None)

    try:
        badge_items = await resolver.resolve_stream(pkg_queue, pkg_dic, scan_done, export_csv=False)
    finally:
        await resolver.aclose()

    merged_events = [data for ev_type, data in jm.events if ev_type == "icon.merged"]
    assert len(merged_events) >= 1
    assert len(badge_items) == 1
    assert badge_items[0][2] == 3


@pytest.mark.anyio
async def test_negative_cache_skips_second_probe_for_provider_missing_only(monkeypatch):
    from unittest.mock import AsyncMock
    from app.models import PKGInfo
    from app.storage.icons import IconStore

    class FakeCollection:
        def __init__(self):
            self.docs = {}

        async def create_index(self, *args, **kwargs):
            return "idx"

        async def find_one(self, query):
            return self.docs.get(query.get("_id"))

        async def update_one(self, filt, update, upsert=False):
            doc = dict(self.docs.get(filt["_id"], {"_id": filt["_id"]}))
            doc.update(update.get("$set", {}))
            self.docs[filt["_id"]] = doc

        async def delete_one(self, filt):
            self.docs.pop(filt["_id"], None)

    class FakeDB:
        def __init__(self):
            self.cols = {"icons": FakeCollection(), "icon_misses": FakeCollection()}

        def __getitem__(self, name):
            return self.cols[name]

    store = IconStore(FakeDB())
    cache = type("StubCache", (), {
        "get_icon_entry": store.get_icon_entry,
        "save_icon": store.save_icon,
        "get_icon_miss": store.get_miss,
        "save_icon_miss": store.save_miss,
        "delete_icon_miss": store.delete_miss,
    })()

    # Transient failures (e.g., provider_error) must NOT be negative-cached.
    await store.save_miss("transient-pkg", "provider_error")
    assert await store.get_miss("transient-pkg") is None

    # Deterministic miss (provider_missing) IS negative-cached per ecosystem.
    monkeypatch.setattr("app.services.icons.settings.icon_cache_read", True)
    r1 = ImageResolver(github_token=None, cache=cache)
    r1.iconlib.resolve = AsyncMock(return_value=None)
    r1.resolve_package = AsyncMock(return_value=None)
    try:
        await r1.resolve({"GhostPkg": PKGInfo(count=1, dep_origin="ts", raw_names={"ghost-pkg"})}, export_csv=False)
    finally:
        await r1.aclose()

    assert await store.get_miss("ts:ghostpkg") == "provider_missing"

    r2 = ImageResolver(github_token=None, cache=cache)
    r2.iconlib.resolve = AsyncMock(return_value=None)
    r2.resolve_package = AsyncMock(return_value=None)
    try:
        out = await r2.resolve({"GhostPkg": PKGInfo(count=1, dep_origin="ts", raw_names={"ghost-pkg"})}, export_csv=False)
    finally:
        await r2.aclose()

    assert out == []
    assert r2.failed_icons[0]["reason"] == "provider_missing"
    # The cached candidate is skipped, but registry fallback still runs.
    assert all(call.args[0] != "ghostpkg" for call in r2.iconlib.resolve.await_args_list)
    assert r2.resolve_package.await_count >= 1





def test_family_representative_compares_individual_member_counts(tmp_path):
    from collections import Counter
    from app.models import PKGInfo

    resolver = ImageResolver.__new__(ImageResolver)
    resolver.ml = _ml_runtime_with_remotion_family(tmp_path)
    resolver.ml_stats = Counter()
    grouped = resolver._group_packages([
        ("@remotion/bundler", PKGInfo(count=2, dep_origin="ts")),
        ("@remotion/player", PKGInfo(count=3, dep_origin="ts")),
        ("@remotion/renderer", PKGInfo(count=4, dep_origin="ts")),
    ])
    merged, events = resolver._merge_family_groups(grouped)

    assert list(merged) == ["@remotion/renderer"]
    assert merged["@remotion/renderer"]["count"] == 9
    assert events[0]["total_count"] == 9
