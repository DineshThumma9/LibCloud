"""Failure taxonomy for icon resolution.

Before this, every miss was written as ``no_icon_found``. That made a missing
brand, a rate limit, a rejected banner, and a package that never had a logo
look identical. The classifier reads the per-attempt telemetry and assigns one
root cause, so the failed-icons report can be acted on.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Iterable, Mapping

from app.constants.no_logo import is_generic_identity, is_no_logo_expected

# Failure reasons emitted from the resolver.
NO_LOGO_EXPECTED = "no_logo_expected"
IDENTITY_UNMAPPED = "identity_unmapped"
IDENTITY_UNVERIFIED = "identity_unverified"
BRAND_ASSET_MISSING = "brand_asset_missing"
LINKED_ASSET_MISSING = "linked_asset_missing"
PROVIDER_MISSING = "provider_missing"
REJECTED_BANNER = "rejected_banner"
REJECTED_PLACEHOLDER = "rejected_placeholder"
RATE_LIMITED = "rate_limited"
DEFERRED = "deferred"  # reserved for the deferred-resolution queue
WRONG_ICON = "wrong_icon"  # reserved for correctness audits, never a miss
PROVIDER_ERROR = "provider_error"
UNKNOWN = "unknown"

FAILURE_REASONS = (
    NO_LOGO_EXPECTED,
    IDENTITY_UNMAPPED,
    IDENTITY_UNVERIFIED,
    BRAND_ASSET_MISSING,
    LINKED_ASSET_MISSING,
    PROVIDER_MISSING,
    REJECTED_BANNER,
    REJECTED_PLACEHOLDER,
    RATE_LIMITED,
    DEFERRED,
    PROVIDER_ERROR,
    UNKNOWN,
)

# Reasons that mean "the logo should exist and we failed to get it".
HARD_FAILURE_REASONS = frozenset(
    {
        IDENTITY_UNMAPPED,
        IDENTITY_UNVERIFIED,
        BRAND_ASSET_MISSING,
        LINKED_ASSET_MISSING,
        PROVIDER_MISSING,
        REJECTED_BANNER,
        REJECTED_PLACEHOLDER,
        RATE_LIMITED,
        DEFERRED,
        PROVIDER_ERROR,
        UNKNOWN,
    }
)


def _field(attempt: Any, key: str, default: Any = "") -> Any:
    if isinstance(attempt, Mapping):
        return attempt.get(key, default)
    return getattr(attempt, key, default)


def _is_rate_limited(attempts: Iterable[Any]) -> bool:
    for attempt in attempts:
        status = str(_field(attempt, "status"))
        source = str(_field(attempt, "source")).lower()
        if status == "429":
            return True
        # GitHub uses 403 for primary/secondary limits. Other hosts also use
        # 403 for auth/hotlink failures, so keep this source-specific.
        if status == "403" and source.startswith("github"):
            return True
    return False


def _has_validation(attempts: Iterable[Any], needle: str) -> bool:
    needle = needle.lower()
    return any(
        needle in str(_field(attempt, "validation_reason")).lower()
        or needle in str(_field(attempt, "status")).lower()
        for attempt in attempts
    )


def _has_provider_error(attempts: Iterable[Any]) -> bool:
    for attempt in attempts:
        status = str(_field(attempt, "status"))
        if status in {
            "500", "502", "503", "504", "exception", "timeout",
            "no_response", "invalid_json", "empty",
        }:
            return True
    return False


def classify_failure(
    norm_name: str,
    raw_name: str = "",
    dep_origin: str = "",
    attempts: Iterable[Any] = (),
) -> str:
    """Assign one actionable reason to a failed package."""
    attempts = list(attempts)

    if is_no_logo_expected(norm_name):
        return NO_LOGO_EXPECTED
    if is_generic_identity(norm_name, raw_name, dep_origin):
        return IDENTITY_UNMAPPED
    if _is_rate_limited(attempts):
        return RATE_LIMITED
    if _has_validation(attempts, "banner"):
        return REJECTED_BANNER
    if _has_validation(attempts, "placeholder"):
        return REJECTED_PLACEHOLDER
    if _has_validation(attempts, "generic"):
        return REJECTED_PLACEHOLDER
    if _has_validation(attempts, "default"):
        return REJECTED_PLACEHOLDER
    if _has_provider_error(attempts):
        return PROVIDER_ERROR
    if _has_validation(attempts, "rejected_identity"):
        return IDENTITY_UNVERIFIED
    identity_statuses = {str(_field(a, "status")) for a in attempts if _field(a, "source") == "identity"}
    if "catalog_match" in identity_statuses:
        return BRAND_ASSET_MISSING
    if "registry_link" in identity_statuses:
        return LINKED_ASSET_MISSING
    if "name_search" in identity_statuses:
        return IDENTITY_UNVERIFIED
    return PROVIDER_MISSING if attempts else UNKNOWN


def describe_attempts(attempts: Iterable[Any], *, limit: int = 8) -> str:
    """Build a short, CSV-safe explanation from the attempt rows."""
    attempts = list(attempts)
    if not attempts:
        return "no attempts recorded"

    seen: list[str] = []
    for attempt in attempts:
        source = str(_field(attempt, "source") or "?")
        status = str(_field(attempt, "status") or "?")
        label = f"{source}:{status}"
        if label not in seen:
            seen.append(label)
        if len(seen) >= limit:
            break

    details = [f"{len(attempts)} attempt{'s' if len(attempts) != 1 else ''}", ", ".join(seen)]
    rejected = [
        str(_field(attempt, "validation_reason"))
        for attempt in attempts
        if _field(attempt, "validation_reason")
    ]
    if rejected:
        details.append("rejected=" + rejected[0])
    return "; ".join(details)


def summarize_failures(failed_icons: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Split real misses from packages that were never expected to have a logo."""
    all_rows = list(failed_icons)
    hard_rows = [row for row in all_rows if row.get("reason") != NO_LOGO_EXPECTED]
    no_logo_rows = [row for row in all_rows if row.get("reason") == NO_LOGO_EXPECTED]
    reasons = Counter(str(row.get("reason") or UNKNOWN) for row in hard_rows)
    return {
        "failure_reasons": dict(reasons),
        "hard_failure_count": len(hard_rows),
        "no_logo_expected_count": len(no_logo_rows),
    }
