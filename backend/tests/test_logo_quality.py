import base64
import csv
import hashlib
import json
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from app.reporting.evaluation import build_evaluation, score_evaluation
from app.services.icons import ImageResolver
from app.services.ml_runtime import MLRuntime
from app.sources.github import _readme_assets


GENERIC_SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0h10v10z"/></svg>'
REAL_SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><circle cx="16" cy="16" r="12"/></svg>'


def test_readme_ranking_ignores_badges_external_images_and_bundled_assets():
    readme = """
![build](https://img.shields.io/build.svg)
![Widget](https://raw.githubusercontent.com/acme/other/main/other-logo.svg)
![Logo](lib/dependency/logo.svg)
![Logo](assets/logo.png)
<img src="assets/widget-logo.svg" alt="Widget logo">
![Banner](assets/banner.svg)
"""
    assert _readme_assets(readme, "acme", "widget") == ["assets/widget-logo.svg", "assets/logo.png"]


def test_readme_project_name_in_alt_text_does_not_prove_branding():
    readme = """
![Nimbus data pipeline](docs/assets/data-pipeline.svg)
<img src="docs/assets/overview-light.svg" alt="Nimbus">
![Nimbus logo](assets/nimbus-mark.svg)
"""
    assert _readme_assets(readme, "acme", "nimbus") == ["assets/nimbus-mark.svg"]


@pytest.mark.anyio
async def test_generic_graphql_icon_falls_through_to_readme(tmp_path):
    artifact = tmp_path / "runtime.json"
    artifact.write_text(json.dumps({
        "version": 3, "aliases": {},
        "generic_digests": [hashlib.sha256(GENERIC_SVG).hexdigest()],
    }))
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if request.url.path.endswith("/assets/river-tree-logo.svg"):
            return httpx.Response(200, content=REAL_SVG, headers={"content-type": "image/svg+xml"})
        return httpx.Response(404)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    cache = MagicMock(catalog_store=None)
    resolver = ImageResolver(client=client, cache=cache)
    resolver.ml = MLRuntime(path=artifact, mode="active")
    resolver.ghc.execute = AsyncMock(return_value={"repository": {
        "nameWithOwner": "acme/river-tree",
        "logo_root": {"text": GENERIC_SVG.decode()},
        "readme": {"text": "![River Tree logo](assets/river-tree-logo.svg)"},
        "usesCustomOpenGraphImage": False,
    }})
    try:
        result = await resolver.github.resolve("acme", "river-tree", "River Tree")
    finally:
        await resolver.aclose()
        await client.aclose()

    assert result is not None
    icon, method, url = result
    assert icon.startswith("data:image/svg+xml;base64,")
    assert method == "github_readme"
    assert url == "https://raw.githubusercontent.com/acme/river-tree/HEAD/assets/river-tree-logo.svg"
    assert resolver.ml_stats["generic_rejected"] == 1
    assert len(calls) == 2
    assert calls[0].startswith("https://raw.githubusercontent.com/github/explore/main/topics/")
    assert calls[1] == "https://raw.githubusercontent.com/acme/river-tree/HEAD/assets/river-tree-logo.svg"


def test_generic_placeholder_learning_requires_independent_families():
    from ml.build_runtime_artifact import build_generic_digests, build_generic_fingerprints

    uri = "data:image/svg+xml;base64," + base64.b64encode(GENERIC_SVG).decode()

    def favicon(domain):
        return f"https://t1.gstatic.com/faviconV2?url=https://{domain}.example"

    unrelated = [(name, uri, favicon(name)) for name in ("river", "pebble", "cloud")]
    related = [(f"@river/{name}", uri, favicon(name)) for name in ("red", "blue", "green")]
    digests = build_generic_digests(unrelated, 3)
    assert len(digests) == 1
    assert build_generic_digests(related, 3) == []
    assert len(build_generic_fingerprints(unrelated, digests)) == 1


def test_evaluation_build_deduplicates_runs_and_preserves_manual_labels(tmp_path):
    runs = tmp_path / "runs"
    run = runs / "alice" / "20261219T123456"
    run.mkdir(parents=True)
    (run / "summary.json").write_text(json.dumps({
        "run_id": run.name, "username": "alice", "status": "completed",
    }))
    (run / "resolved.csv").write_text(
        "norm_name,raw_name,language,source_url,method\n"
        "River Tree,river-tree,ts,https://cdn.simpleicons.org/framework,db_cache\n"
        "React,react,ts,https://cdn.simpleicons.org/react,db_cache\n"
        "Some Tool,some-tool,py,https://example.org/logo.svg,homepage_favicon\n"
    )
    out = tmp_path / "evaluation.csv"
    result = build_evaluation([runs, runs], out, date="20261219", limit=10)
    assert result["runs"] == 1
    assert result["samples"] == 3
    assert result["labels"] == {"correct": 1, "pending": 2}
    with out.open(newline="") as fh:
        reader = csv.DictReader(fh)
        fields = reader.fieldnames
        rows = list(reader)
    for row in rows:
        if row["package"] == "Some Tool":
            row.update(label="valid_parent_brand", label_source="manual", notes="Reviewed")
    with out.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    build_evaluation([runs], out, date="20261219", limit=10)
    assert score_evaluation(out)["manual_precision"]["precision"] == 1.0
