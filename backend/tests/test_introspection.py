import pytest
from unittest.mock import AsyncMock, patch

from app.models import (
    CratesIOResponse,
    MavenResponse,
    NPMResponse,
    ProjectLinks,
    PyPIResponse,
    RubyGemsResponse,
    extract_target_sdk_generic,
    is_wrapper_monorepo,
)
from app.sources.registry import RegistryStrategy


def test_dynamic_target_extraction_polyglot():
    cases = [
        # Python
        ("langchain-nomic", ["langchain-core", "nomic", "pillow"], "nomic"),
        ("langchain-voyageai", ["langchain-core", "voyageai"], "voyageai"),
        ("llama-index-llms-openai", ["llama-index-core", "openai"], "openai"),
        ("django-redis", ["django", "redis"], "redis"),
        # TypeScript / JavaScript (npm)
        ("@chat-adapter/slack", ["@chat-adapter/shared", "@slack/web-api"], "@slack/web-api"),
        ("@auth/prisma-adapter", ["@auth/core", "@prisma/client"], "@prisma/client"),
        # Ruby (RubyGems)
        ("omniauth-google-oauth2", ["omniauth", "omniauth-oauth2", "oauth2", "jwt"], "oauth2"),
        ("redis-actionpack", ["redis-store", "redis-rack", "actionpack"], "actionpack"),
        # Rust (Cargo / Crates.io)
        ("tauri-plugin-sql", ["tauri-plugin", "sqlx", "tokio"], "sqlx"),
        ("tokio-postgres", ["tokio", "postgres"], "postgres"),
        # Java / Kotlin (Maven)
        (
            "org.springframework.boot:spring-boot-starter-data-redis",
            ["org.springframework.boot:spring-boot-starter", "io.lettuce:lettuce-core", "org.springframework.data:spring-data-redis"],
            "org.springframework.data:spring-data-redis",
        ),
        (
            "quarkus-redis-client",
            ["io.quarkus:quarkus-vertx", "io.smallrye.reactive:smallrye-mutiny-vertx-redis-client"],
            "smallrye-mutiny-vertx-redis-client",
        ),
        # Negative cases: missing host prefix (independent libraries sharing generic words)
        ("stripe-mock", ["mock-server"], None),
        ("my-awesome-tool", ["tool-helper"], None),
    ]

    for pkg, deps, expected in cases:
        assert extract_target_sdk_generic(pkg, deps) == expected


def test_dynamic_monorepo_guard():
    # Collisions: umbrella frameworks wrapping third-party tools
    assert is_wrapper_monorepo("langchain-ai", "langchain", "nomic") is True
    assert is_wrapper_monorepo("vercel", "chat", "slack") is True
    assert is_wrapper_monorepo("run-llama", "llama_index", "openai") is True
    assert is_wrapper_monorepo("spring-projects", "spring-boot", "redis") is True

    # Authentic provider repositories
    assert is_wrapper_monorepo("nomic-ai", "nomic", "nomic") is False
    assert is_wrapper_monorepo("openai", "openai-python", "openai") is False
    assert is_wrapper_monorepo("redis", "redis-py", "redis") is False
    assert is_wrapper_monorepo("slackapi", "node-slack-sdk", "slack") is False
    assert is_wrapper_monorepo("prisma", "prisma", "prisma") is False

    # Authentic repositories with raw_name and normalized brands (psycopg2, boto3)
    assert is_wrapper_monorepo("psycopg", "psycopg2", target_brand="PostgreSQL", raw_name="psycopg2") is False
    assert is_wrapper_monorepo("psycopg", "psycopg2", target_brand="psycopg2", raw_name="psycopg2") is False
    assert is_wrapper_monorepo("boto", "boto3", target_brand="AWS SDK", raw_name="boto3") is False
    assert is_wrapper_monorepo("boto", "boto3", target_brand="boto3", raw_name="boto3") is False

    # Introspected wrapper packages with raw_name and host framework check
    assert is_wrapper_monorepo("slackapi", "node-slack-sdk", target_brand="@slack/web-api", raw_name="@chat-adapter/slack") is False
    assert is_wrapper_monorepo("vercel", "chat", target_brand="@slack/web-api", raw_name="@chat-adapter/slack") is True
    assert is_wrapper_monorepo("chat-adapter", "chat-adapter", target_brand="@slack/web-api", raw_name="@chat-adapter/slack") is True
    assert is_wrapper_monorepo("langchain-ai", "langchain", target_brand="nomic", raw_name="langchain-nomic") is True
    assert is_wrapper_monorepo("nomic-ai", "nomic", target_brand="nomic", raw_name="langchain-nomic") is False


def test_pypi_response_model():
    pypi_data = {
        "info": {
            "name": "langchain-nomic",
            "home_page": "https://github.com/langchain-ai/langchain",
            "requires_dist": [
                "langchain-core<0.4.0,>=0.3.0",
                "nomic>=3.5.3; extra == 'test'",
                "pillow>=10.0.0",
            ],
        }
    }
    resp = PyPIResponse.model_validate(pypi_data)
    assert resp.extract_target_sdk("langchain-nomic") == "nomic"

    links = resp.extract_links()
    assert links.github_owner == "langchain-ai"
    assert links.github_repo == "langchain"


def test_npm_response_model():
    # Top-level dependencies format
    npm_data = {
        "homepage": "https://github.com/chat-adapter/chat",
        "peerDependencies": {"@chat-adapter/shared": "^1.0.0"},
        "dependencies": {"@slack/web-api": "^6.0.0"},
    }
    resp = NPMResponse.model_validate(npm_data)
    assert resp.extract_target_sdk("@chat-adapter/slack") == "@slack/web-api"

    # Full packument format with versions and dist-tags
    packument_data = {
        "dist-tags": {"latest": "1.2.0"},
        "versions": {
            "1.2.0": {
                "peerDependencies": {"@auth/core": "^0.34.0"},
                "dependencies": {"@prisma/client": "^5.0.0"},
            }
        },
    }
    resp_packument = NPMResponse.model_validate(packument_data)
    assert resp_packument.extract_target_sdk("@auth/prisma-adapter") == "@prisma/client"


def test_rubygems_response_model():
    ruby_data = {
        "name": "redis-actionpack",
        "homepage_uri": "https://github.com/redis-store/redis-actionpack",
        "dependencies": {
            "runtime": [
                {"name": "actionpack", "requirements": ">= 5"},
                {"name": "redis-rack", "requirements": ">= 2"},
                {"name": "redis-store", "requirements": ">= 1.6"},
            ],
            "development": [
                {"name": "rake", "requirements": ">= 10"},
            ],
        },
    }
    resp = RubyGemsResponse.model_validate(ruby_data)
    assert resp.extract_target_sdk("redis-actionpack") == "actionpack"

    links = resp.extract_links()
    assert links.github_owner == "redis-store"
    assert links.github_repo == "redis-actionpack"


def test_crates_response_model():
    crates_data = {
        "crate": {
            "id": "tauri-plugin-sql",
            "repository": "https://github.com/tauri-apps/plugins-workspace",
        },
        "dependencies": [
            {"crate_id": "tauri-plugin", "kind": "normal"},
            {"crate_id": "sqlx", "kind": "normal"},
            {"crate_id": "tokio", "kind": "normal"},
        ],
    }
    resp = CratesIOResponse.model_validate(crates_data)
    assert resp.extract_target_sdk("tauri-plugin-sql") == "sqlx"

    links = resp.extract_links()
    assert links.github_owner == "tauri-apps"
    assert links.github_repo == "plugins-workspace"


def test_maven_response_model():
    maven_data = {
        "response": {
            "docs": [
                {
                    "g": "org.springframework.boot",
                    "a": "spring-boot-starter-data-redis",
                    "latestVersion": "3.2.0",
                }
            ]
        },
        "dependencies": [
            "org.springframework.boot:spring-boot-starter",
            "io.lettuce:lettuce-core",
            "org.springframework.data:spring-data-redis",
        ],
    }
    resp = MavenResponse.model_validate(maven_data)
    assert resp.extract_target_sdk("spring-boot-starter-data-redis") == "spring-data-redis"
    assert resp.extract_target_sdk("org.springframework.boot:spring-boot-starter-data-redis") == "org.springframework.data:spring-data-redis"


@pytest.mark.anyio
async def test_registry_strategy_recursive_target_sdk():
    strategy = RegistryStrategy(client=AsyncMock(), processor=AsyncMock())

    wrapper_data = {
        "info": {
            "name": "langchain-nomic",
            "home_page": "https://github.com/langchain-ai/langchain",
            "requires_dist": ["langchain-core>=0.1", "nomic>=3.0"],
        }
    }
    target_data = {
        "info": {
            "name": "nomic",
            "home_page": "https://github.com/nomic-ai/nomic",
            "requires_dist": ["requests", "numpy"],
        }
    }

    async def mock_fetch_json(url, headers=None):
        if "langchain-nomic" in url:
            return wrapper_data
        if "nomic" in url:
            return target_data
        return None

    with patch.object(strategy, "_fetch_json", side_effect=mock_fetch_json):
        links = await strategy.get_links("langchain-nomic", "py")
        assert links is not None
        assert links.github_owner == "nomic-ai"
        assert links.github_repo == "nomic"
        assert links.target_sdk == "nomic"


@pytest.mark.anyio
async def test_registry_strategy_circular_dependency_bounded_recursion():
    strategy = RegistryStrategy(client=AsyncMock(), processor=AsyncMock())

    # Package A wraps Package B, and Package B wraps Package A (reciprocal peer dependencies)
    pkg_a_data = {
        "info": {
            "name": "django-redis",
            "home_page": "https://github.com/django-pkg/django-redis",
            "requires_dist": ["django", "celery-redis"],
        }
    }
    pkg_b_data = {
        "info": {
            "name": "celery-redis",
            "home_page": "https://github.com/celery-pkg/celery-redis",
            "requires_dist": ["celery", "django-redis"],
        }
    }

    async def mock_fetch_json(url, headers=None):
        if "django-redis" in url:
            return pkg_a_data
        if "celery-redis" in url:
            return pkg_b_data
        return None

    with patch.object(strategy, "_fetch_json", side_effect=mock_fetch_json):
        # Must terminate without infinite recursion, stack overflow, or hanging
        links = await strategy.get_links("django-redis", "py")
        assert links is not None
        assert links.github_owner == "celery-pkg"
        assert links.github_repo == "celery-redis"


@pytest.mark.anyio
async def test_registry_strategy_max_depth_guard():
    strategy = RegistryStrategy(client=AsyncMock(), processor=AsyncMock())

    chain = {
        "django-redis": {
            "info": {
                "name": "django-redis",
                "home_page": "https://github.com/django-pkg/django-redis",
                "requires_dist": ["django", "celery-redis"],
            }
        },
        "celery-redis": {
            "info": {
                "name": "celery-redis",
                "home_page": "https://github.com/celery-pkg/celery-redis",
                "requires_dist": ["celery", "rq-redis"],
            }
        },
        "rq-redis": {
            "info": {
                "name": "rq-redis",
                "home_page": "https://github.com/rq-pkg/rq-redis",
                "requires_dist": ["rq", "redis"],
            }
        },
        "redis": {
            "info": {
                "name": "redis",
                "home_page": "https://github.com/redis/redis-py",
                "requires_dist": [],
            }
        },
    }

    async def mock_fetch_json(url, headers=None):
        for name, data in chain.items():
            if name in url:
                return data
        return None

    with patch.object(strategy, "_fetch_json", side_effect=mock_fetch_json):
        # max_depth=1 should stop after 1 recursion step
        links = await strategy.get_links("django-redis", "py", max_depth=1)
        assert links is not None
        assert links.github_owner == "celery-pkg"
        assert links.github_repo == "celery-redis"

        # max_depth=2 should stop after 2 recursion steps
        links2 = await strategy.get_links("django-redis", "py", max_depth=2)
        assert links2 is not None
        assert links2.github_owner == "rq-pkg"
        assert links2.github_repo == "rq-redis"


@pytest.mark.anyio
async def test_registry_strategy_url_encoding_maven_fallback():
    strategy = RegistryStrategy(client=AsyncMock(), processor=AsyncMock())
    captured_urls = []

    async def mock_fetch_json(url, headers=None):
        captured_urls.append(url)
        return None

    with patch.object(strategy, "_fetch_json", side_effect=mock_fetch_json):
        await strategy.get_links("smallrye mutiny+redis", "java")
        assert len(captured_urls) == 1
        assert "smallrye%20mutiny%2Bredis" in captured_urls[0]
