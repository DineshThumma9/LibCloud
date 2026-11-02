from types import SimpleNamespace

import pytest

from app.constants import is_generic_host
from app.sources.favicon import FaviconStrategy
from app.sources.github import HeuristicStrategy


def test_registry_hosts_are_generic():
    for host in (
        "docs.rs",
        "pkg.go.dev",
        "go.dev",
        "golang.org",
        "gopkg.in",
        "google.golang.org",
        "rust-lang.org",
        "lib.rs",
        "www.docs.rs",
        "foo.github.io",
    ):
        assert is_generic_host(host), host


def test_real_product_domains_are_not_generic():
    for host in ("spark.apache.org", "cobra.dev", "bubbletea.dev", "example.com"):
        assert not is_generic_host(host), host


@pytest.mark.anyio
async def test_favicon_strategy_refuses_generic_hosts():
    class ExplodingClient:
        async def get(self, *args, **kwargs):
            raise AssertionError("generic host must not be fetched")

    strategy = FaviconStrategy(ExplodingClient(), object(), {})
    assert await strategy.resolve_domain("docs.rs") is None
    assert await strategy.resolve_domain("pkg.go.dev") is None


@pytest.mark.anyio
async def test_generic_org_avatar_is_rejected_without_a_request():
    class ExplodingClient:
        async def get(self, *args, **kwargs):
            raise AssertionError("generic org avatar must not be fetched")

    strategy = HeuristicStrategy(client=ExplodingClient(), processor=object(), ghc=object())
    assert await strategy.resolve_avatar("golang", "go") is None
    assert await strategy.resolve_avatar("rust-lang", "libc") is None


@pytest.mark.anyio
async def test_search_repo_drops_generic_homepage_domain():
    class FakeResponse:
        status_code = 200

        def json(self):
            return {
                "items": [
                    {
                        "name": "serde",
                        "owner": {"login": "serde-rs"},
                        "homepage": "https://docs.rs/serde",
                    }
                ]
            }

    class FakeClient:
        async def get(self, *args, **kwargs):
            return FakeResponse()

    strategy = HeuristicStrategy(client=FakeClient(), processor=object(), ghc=object())
    assert await strategy.search_repo("serde") == ("serde-rs", "serde", None)
