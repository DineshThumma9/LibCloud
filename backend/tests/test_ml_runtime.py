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
        "aliases": {"@fortawesome/vue-fontawesome": "fontawesome"},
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
    assert runtime.summary()["aliases_available"] == 1


def test_aliases_are_case_insensitive(artifact):
    runtime = MLRuntime(path=artifact, mode="active")
    assert runtime.alias("@FortAwesome/Vue-FontAwesome") == "fontawesome"


def test_missing_artifact_degrades_to_disabled(tmp_path):
    runtime = MLRuntime(path=tmp_path / "absent.json", mode="active")
    assert runtime.enabled is True
    assert runtime.loaded is False
    assert runtime.alias("anything") is None
    assert runtime.is_generic_icon(_data_uri(b"placeholder")) is False


def test_get_ml_runtime_is_cached():
    first = get_ml_runtime(reload=True)
    second = get_ml_runtime()
    assert first is second
