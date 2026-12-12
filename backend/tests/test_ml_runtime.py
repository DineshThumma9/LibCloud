import base64
import hashlib
import json

import pytest

from app.services.ml_runtime import MLRuntime, get_ml_runtime


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _data_uri(data: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(data).decode()


@pytest.fixture
def artifact(tmp_path):
    payload = {
        "version": 3,
        "aliases": {
            "@fortawesome/vue-fontawesome": "fontawesome",
            "@biomejs/biome": "biome",
            "@types/node": "nodejs",
            "@types/react": "react",
            "eslint-plugin": "eslint",
            "eslint-config": "eslint",
            "@napi-rs/canvas": "canvas",
        },
        "alias_meta": {
            "@fortawesome/vue-fontawesome": {
                "brand": "fontawesome",
                "brand_share": 1.0,
                "family_size": 7,
                "cohesion": 0.47,
                "key_share": 0.71,
            }
        },
        "generic_digests": [_digest(b"placeholder")],
        "scope_families": {"remotion": {"brand": None, "members": 11, "dominant_share": 1.0}},
    }
    path = tmp_path / "runtime.json"
    path.write_text(json.dumps(payload))
    return path


def test_off_mode_never_loads_or_answers(artifact):
    runtime = MLRuntime(path=artifact, mode="off")
    assert runtime.enabled is False
    assert runtime.active is False
    assert runtime.loaded is False
    assert runtime.alias("@fortawesome/vue-fontawesome") is None
    assert runtime.is_generic_icon(_data_uri(b"placeholder")) is False


def test_shadow_mode_suggests_without_applying(artifact):
    runtime = MLRuntime(path=artifact, mode="shadow")
    assert runtime.enabled is True
    assert runtime.active is False
    assert runtime.loaded is True
    assert runtime.alias("@fortawesome/vue-fontawesome") == "fontawesome"
    assert runtime.alias_detail("@fortawesome/vue-fontawesome")["family_size"] == 7
    # Shadow still reports the generic image so the caller can count it.
    assert runtime.is_generic_icon(_data_uri(b"placeholder")) is True
    assert runtime.is_generic_icon(_data_uri(b"a real logo")) is False


def test_active_mode_applies(artifact):
    runtime = MLRuntime(path=artifact, mode="active")
    assert runtime.active is True
    assert runtime.alias("@fortawesome/vue-fontawesome") == "fontawesome"
    assert runtime.summary()["artifact_version"] == 3
    assert runtime.summary()["aliases_available"] == 7


def test_aliases_are_case_insensitive(artifact):
    runtime = MLRuntime(path=artifact, mode="active")
    assert runtime.alias("@FortAwesome/Vue-FontAwesome") == "fontawesome"


def test_missing_artifact_degrades_to_disabled(tmp_path):
    runtime = MLRuntime(path=tmp_path / "absent.json", mode="active")
    assert runtime.enabled is True
    assert runtime.loaded is False
    assert runtime.alias("anything") is None
    assert runtime.is_generic_icon(_data_uri(b"placeholder")) is False


def test_scope_family_generalises_to_unseen_members(artifact):
    runtime = MLRuntime(path=artifact, mode="active")
    # Learned from @biomejs/biome; the CLI platform package was never aliased.
    assert runtime.alias("@biomejs/cli-linux-x64") == "biome"
    assert runtime.scope_brands["biomejs"] == "biome"


def test_ambiguous_scope_does_not_generalise(artifact):
    runtime = MLRuntime(path=artifact, mode="active")
    # @types/* learned two different brands, so it is not one family.
    assert "types" not in runtime.scope_brands
    assert runtime.alias("@types/lodash") is None


def test_lone_scope_member_unrelated_to_brand_does_not_generalise(artifact):
    runtime = MLRuntime(path=artifact, mode="active")
    # @napi-rs/canvas -> canvas is one package, not the scope's brand.
    assert "napi-rs" not in runtime.scope_brands
    assert runtime.alias("@napi-rs/cli") is None
    assert runtime.alias("@napi-rs/canvas") == "canvas"


def test_prefix_family_generalises_to_unseen_members(artifact):
    runtime = MLRuntime(path=artifact, mode="active")
    assert runtime.alias("eslint-plugin-import") == "eslint"
    assert runtime.prefix_brands["eslint"] == "eslint"


def test_scope_family_validated_brandless_scope(artifact):
    runtime = MLRuntime(path=artifact, mode="active")
    assert runtime.scope_family("@remotion/player") == "@remotion"
    assert runtime.scope_family("@remotion/bundler") == "@remotion"
    assert runtime.scope_family("@types/node") is None
    assert runtime.scope_family("remotion") is None
    assert runtime.summary()["scope_families_available"] == 1


def test_scope_family_disabled_when_off(artifact):
    runtime = MLRuntime(path=artifact, mode="off")
    assert runtime.scope_family("@remotion/player") is None


def test_get_ml_runtime_is_cached():
    first = get_ml_runtime(reload=True)
    second = get_ml_runtime()
    assert first is second
