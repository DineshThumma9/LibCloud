"""Compare independent logo source identities with package names.

URLs provide provenance, not ground truth. A mismatch requires verification
against project metadata.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, unquote, urlparse


def identity_keys(name: str, *, include_prefixes: bool = True) -> set[str]:
    """Canonical, scoped and coordinate identities using delimiter boundaries."""
    name = name.strip().lstrip("'")
    if not name:
        return set()
    if name.startswith("@"):
        scope, _, leaf = name[1:].partition("/")
        parts = [scope, f"{scope}-{leaf}"]
    elif "/" in name:
        parts = name.split("/")[1:] if "." in name.split("/")[0] else name.split("/")
    elif ":" in name:
        parts = name.split(":")
    else:
        parts = [name]
    result = set()
    for part in parts:
        part = part.split("@", 1)[0]
        separated = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", part)
        tokens = re.findall(r"[a-z0-9]+", separated.lower())
        if not tokens:
            continue
        result.add("".join(tokens))
        result.add(re.sub(r"[^a-z0-9]", "", part.lower().replace(".", "dot")))
        # Leading complete tokens can identify a family. Trailing words often
        # describe the framework integration.
        if include_prefixes:
            for end in range(1, len(tokens)):
                prefix = "".join(tokens[:end])
                if len(prefix) >= 4:
                    result.add(prefix)
    return result - {""}


def source_identity(url: str) -> tuple[str, set[str]]:
    """Return the identity exposed by a catalog, repository or site URL."""
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        parts = unquote(parsed.path).strip("/").split("/")
        if host == "t1.gstatic.com":
            target = parse_qs(parsed.query).get("url", [""])[0]
            parsed = urlparse(target)
            host = (parsed.hostname or "").lower()
            parts = unquote(parsed.path).strip("/").split("/")
        if host == "cdn.simpleicons.org":
            return "catalog", identity_keys(parts[0].removesuffix(".svg"), include_prefixes=False)
        if host == "api.iconify.design":
            slug = parts[-1].removesuffix(".svg").split(":")[-1]
            return "catalog", identity_keys(slug, include_prefixes=False)
        if host == "cdn.jsdelivr.net" and len(parts) >= 4 and parts[:2] == ["gh", "devicons"] and "icons" in parts:
            index = parts.index("icons")
            if index + 1 < len(parts):
                return "catalog", identity_keys(parts[index + 1], include_prefixes=False)
        if host == "raw.githubusercontent.com" and len(parts) >= 6 and parts[:2] == ["github", "explore"] and parts[3] == "topics":
            return "topic", identity_keys(parts[4], include_prefixes=False)
        if host in {"raw.githubusercontent.com", "github.com", "www.github.com"}:
            if len(parts) >= 2:
                return "repository", identity_keys(parts[0], include_prefixes=False) | identity_keys(parts[1], include_prefixes=False)
            return "avatar", identity_keys(parts[0].removesuffix(".png"), include_prefixes=False)
        if host in {"repository-images.githubusercontent.com", "avatars.githubusercontent.com", "opengraph.githubassets.com"}:
            return "opaque", set()
        if host:
            labels = host.removeprefix("www.").split(".")[:-1]
            return "website", set().union(*(identity_keys(label, include_prefixes=False) for label in labels))
    except ValueError:
        pass
    return "opaque", set()


def source_matches(names: tuple[str, ...], url: str, *, include_prefixes: bool = True) -> bool:
    _, source = source_identity(url)
    expected = set().union(*(identity_keys(name, include_prefixes=include_prefixes) for name in names))
    return bool(expected & source)


def package_cache_key(package: str, ecosystem: str) -> str:
    return f"pkg:v1:{ecosystem}:{package.strip().lower()}"


def cached_package_name(key: str) -> str:
    """Decode package-scoped cache keys for offline family and icon analysis."""
    if key.startswith("pkg:v1:"):
        return key.split(":", 3)[-1]
    return key
