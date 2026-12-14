"""Unit tests for live resolved clustering and template-icon guard."""

from __future__ import annotations

import base64
import json

from app.services.icon_fingerprint import icon_fingerprint
from app.services.live_cluster import cluster_resolved_badge
from app.services.ml_runtime import MLRuntime


def _svg_uri(body: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(body.encode()).decode()


def test_cluster_handles_empty_and_single_item():
    assert cluster_resolved_badge([], []) == []
    assert cluster_resolved_badge(["react"], [None]) == [0]


def test_cluster_merges_related_family_with_close_icons():
    fp = ("svg", "m00l1010")
    labels = cluster_resolved_badge(
        ["@acme/core", "@acme/cli"],
        [fp, fp],
    )
    assert labels[0] == labels[1]


def test_cluster_merges_cross_delimiter_family_with_close_icons():
    fp = ("svg", "m00l1010")
    labels = cluster_resolved_badge(
        ["riverpod_lint", "riverpod-cli"],
        [fp, fp],
    )
    assert labels[0] == labels[1]


def test_cluster_blocks_unrelated_apps_sharing_template_icon():
    fp = ("svg", "m00l1010")
    labels = cluster_resolved_badge(
        ["my-blog", "invoice-api"],
        [fp, fp],
    )
    assert labels[0] != labels[1]


def test_cluster_blocks_spelling_lookalikes_with_different_icons():
    labels = cluster_resolved_badge(
        ["tiktoken", "tiktok"],
        [("svg", "m00l1010"), ("svg", "m55c101020203030")],
    )
    assert labels[0] != labels[1]


def test_cluster_blocks_distinct_tools_with_different_icons():
    labels = cluster_resolved_badge(
        ["React", "React Query"],
        [("svg", "m00l1010"), ("svg", "m55c101020203030")],
    )
    assert labels[0] != labels[1]


def test_cluster_blocks_merge_when_template_flag_is_set():
    fp = ("svg", "m00l1010")
    labels = cluster_resolved_badge(
        ["acme-app", "acme-web"],
        [fp, fp],
        template_flags=[True, True],
    )
    assert labels[0] != labels[1]


def test_ml_runtime_is_template_icon_respects_brand_allowlist(tmp_path):
    vercel_svg = _svg_uri('<svg viewBox="0 0 10 10"><path d="M5 0L10 10H0Z"/></svg>')
    fp = icon_fingerprint(vercel_svg)
    assert fp is not None

    payload = {
        "version": 3,
        "aliases": {},
        "scope_families": {},
        "generic_digests": [],
        "generic_fingerprints": [
            {"kind": fp[0], "fp": fp[1], "brand": "vercel"},
        ],
    }
    path = tmp_path / "runtime.json"
    path.write_text(json.dumps(payload))

    rt = MLRuntime(path=path, mode="active")
    assert rt.is_template_icon(vercel_svg, "my-random-blog") is True
    assert rt.is_template_icon(vercel_svg, "@vercel/analytics") is False
