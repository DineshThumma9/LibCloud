"""Per-language dependency normalization policy.

The normalization pipeline is generic:

    clean -> match names -> filter -> lookup -> record

A ``LanguagePack`` holds the only per-language decisions: how to clean a raw
manifest entry, which names to test, which names count as noise, and whether a
language rejects an entry for a reason of its own. Everything else lives in
``app.constants`` as data.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from app.constants import NOISE, NOISE_PATTERNS, NORM, NORM_PATTERNS, clean_pkg, pkg_to_lang


def _dedupe(names: list[str]) -> list[str]:
    return list(dict.fromkeys(name for name in names if name))


# Case-insensitive views. Package names are not case-sensitive in npm, PyPI,
# Maven, or Go, but NORM/NOISE contain mixed-case legacy entries.
_NORM_CASEFOLD = {
    lang: {name.lower(): canonical for name, canonical in mapping.items()}
    for lang, mapping in NORM.items()
}
_NOISE_CASEFOLD = {
    lang: {name.lower() for name in names}
    for lang, names in NOISE.items()
}


def _plain_match_names(raw: str, cleaned: str) -> list[str]:
    return _dedupe([raw.strip(), cleaned.strip()])


def _ts_match_names(raw: str, cleaned: str) -> list[str]:
    name = raw.strip()
    clean = cleaned.strip()
    if name.startswith("@") and "/" in name:
        # The scope is the identity. A package leaf only maps to a canonical
        # brand when the full name or the scope says so; `@unknown/react`
        # must not collapse into React.
        scope = name[1:].split("/", 1)[0]
        return _dedupe([name, clean, scope.strip()])
    return _dedupe([name, clean])


def _go_match_names(raw: str, cleaned: str) -> list[str]:
    name = re.sub(r"/v[0-9]+$", "", raw.strip())
    parts = [p for p in name.split("/") if p]
    clean = cleaned.strip()
    if len(parts) >= 3 and "." in parts[0]:
        names = [parts[2], clean, parts[1], "/".join(parts[:3]), name]
    elif len(parts) == 2 and "." in parts[0]:
        names = [parts[1], clean, name]
    else:
        names = [parts[-1] if parts else name, clean, name]
    return _dedupe(names)


def _actions_match_names(raw: str, cleaned: str) -> list[str]:
    return [cleaned]


def _java_match_names(raw: str, cleaned: str) -> list[str]:
    name = raw.strip()
    names = [name]
    if ":" in name:
        names.append(name.split(":")[-1].strip())
    names.append(cleaned)
    return _dedupe(names)


def _default_noise_names(raw: str, cleaned: str, matched: list[str]) -> list[str]:
    return _dedupe([raw, cleaned])


def _ts_noise_names(raw: str, cleaned: str, matched: list[str]) -> list[str]:
    # Scoped npm noise lives on the scope (@types/*, @babel/*), not on the
    # package segment: `@jest/globals` is Jest, not the noisy word "globals".
    name = raw.strip()
    if name.startswith("@") and "/" in name:
        return _dedupe([name, name[1:].split("/", 1)[0]])
    return matched


def _java_noise_names(raw: str, cleaned: str, matched: list[str]) -> list[str]:
    return _dedupe([raw, cleaned, *matched])


@dataclass(frozen=True)
class Rejection:
    """A filter-stage result: why the entry was dropped and what to report."""

    reason: str
    name: str


def _no_reject(raw: str, cleaned: str) -> Optional[Rejection]:
    return None


def _java_reject(raw: str, cleaned: str) -> Optional[Rejection]:
    # Check the raw artifact before subject extraction so
    # `spring-boot-starter-kafka-test` is not reduced to Kafka first.
    artifact = raw.split(":")[-1].strip()
    if re.search(r"(^|[-_.])tests?$", artifact):
        return Rejection("test_suffix", artifact)
    if artifact.endswith("-maven-plugin"):
        return Rejection("maven_build_plumbing", artifact)
    return None


@dataclass(frozen=True)
class LanguagePack:
    clean: Callable[[str], str]
    match_names: Callable[[str, str], list[str]]
    noise_names: Callable[[str, str, list[str]], list[str]] = _default_noise_names
    reject_reason: Callable[[str, str], Optional[Rejection]] = _no_reject


# Java and Kotlin share one pack: the same Maven/Gradle conventions apply.
_JAVA = LanguagePack(
    clean=clean_pkg["java"],
    match_names=_java_match_names,
    noise_names=_java_noise_names,
    reject_reason=_java_reject,
)

LANG_PACKS: dict[str, LanguagePack] = {
    "actions": LanguagePack(
        clean=clean_pkg["actions"],
        match_names=_actions_match_names,
    ),
    "go": LanguagePack(
        clean=clean_pkg["go"],
        match_names=_go_match_names,
    ),
    "java": _JAVA,
    "kotlin": _JAVA,
    "py": LanguagePack(
        clean=clean_pkg["py"],
        match_names=_plain_match_names,
    ),
    "ruby": LanguagePack(
        clean=clean_pkg["ruby"],
        match_names=_plain_match_names,
    ),
    "rust": LanguagePack(
        clean=clean_pkg["rust"],
        match_names=_plain_match_names,
    ),
    "ts": LanguagePack(
        clean=clean_pkg["ts"],
        match_names=_ts_match_names,
        noise_names=_ts_noise_names,
    ),
}


def is_requirements_file(fname: str) -> bool:
    return fname.startswith("requirements") and fname.endswith(".txt")


def detect_lang(dep_origin: str) -> Optional[str]:
    fname = Path(dep_origin).name
    lang = dep_origin if dep_origin in LANG_PACKS else pkg_to_lang.get(fname)

    if not lang and is_requirements_file(fname):
        lang = "py"

    if not lang and (
        "workflow" in str(dep_origin).lower()
        or fname.endswith((".yml", ".yaml"))
    ):
        lang = "actions"

    return lang


def filter_reason(
    lang: str,
    raw: str,
    cleaned: str,
    matched: list[str],
) -> Optional[Rejection]:
    """Noise and language-specific rejection rules in one filter stage."""
    pack = LANG_PACKS[lang]
    noise = _NOISE_CASEFOLD.get(lang, set())
    noise_patterns = NOISE_PATTERNS.get(lang, ())
    candidates = pack.noise_names(raw, cleaned, matched)
    if any(
        name.lower() in noise or any(p.search(name.lower()) for p in noise_patterns)
        for name in candidates
    ):
        return Rejection("noise_blocklist", cleaned)
    return pack.reject_reason(raw, cleaned)


def is_workspace_pkg(raw: str, cleaned: str, owner: str = "", repo: str = "") -> bool:
    """True when an unnormalized dependency is an internal/same-repo workspace package."""
    repo_l = repo.strip().lower()
    owner_l = owner.strip().lower()
    if len(repo_l) < 3:
        return False

    candidates = [raw.strip().lower(), cleaned.strip().lower()]
    if owner_l:
        self_repo = f"{owner_l}/{repo_l}"
        for cand in candidates:
            if (
                cand == self_repo
                or cand.startswith(f"{self_repo}/")
                or cand.startswith(f"@{self_repo}")
                or f"/{self_repo}" in cand
            ):
                return True

    for cand in candidates:
        bare = cand.lstrip("@")
        if (
            bare == repo_l
            or bare.startswith(f"{repo_l}-")
            or bare.startswith(f"{repo_l}_")
            or bare.startswith(f"{repo_l}/")
        ):
            return True
    return False


def lookup_norm(lang: str, names: list[str]) -> Optional[str]:
    exact = _NORM_CASEFOLD.get(lang, {})
    patterns = NORM_PATTERNS.get(lang, ())

    # Candidate-major: an exact match for a full/scoped name wins over a
    # pattern on the same name, but a scope pattern wins over an exact match
    # for a generic leaf (`@testing-library/react` is Testing Library, not
    # React).
    for name in names:
        key = name.lower()
        canonical = exact.get(key)
        if canonical:
            return canonical
        for pattern, canonical in patterns:
            if pattern.match(key):
                return canonical

    return None
