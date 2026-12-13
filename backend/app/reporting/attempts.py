"""Per-attempt icon resolution telemetry.

One row is recorded for every outbound lookup made while resolving a package:
catalog probes, registry metadata, GitHub calls, favicon fetches. The rows are
collected per package and stamped with the final outcome, so a failure can be
traced to the exact source, URL, HTTP status, and validation verdict instead of
a single ``no_icon_found`` reason.

The recorder is context-local rather than global: ``ImageResolver`` opens a
context for each package and the strategies call :func:`record_attempt`
without having to thread a recorder through every call signature.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Iterator, Optional

_SUCCESS_STATUSES = frozenset({"200", "hit", "cache_hit"})
# Statuses that mean "no request was made", not "the source failed".
_NEUTRAL_STATUSES = frozenset({"disabled", "miss", "miss_cache", "cache_miss", "skipped"})

# Public outcomes.
OUTCOME_RESOLVED = "resolved"
OUTCOME_FAILED = "failed"
OUTCOME_NO_LOGO_EXPECTED = "no_logo_expected"


@dataclass
class IconAttempt:
    package: str
    dep_origin: str
    attempt_no: int
    source: str
    url: str
    status: str
    validation_reason: str = ""
    elapsed_ms: int = 0
    fallback_used: bool = False
    outcome: str = ""
    failure_reason: str = ""

    @property
    def succeeded(self) -> bool:
        return self.status in _SUCCESS_STATUSES and not self.validation_reason

    def as_row(self) -> dict:
        return {
            "package": self.package,
            "dep_origin": self.dep_origin,
            "attempt_no": self.attempt_no,
            "source": self.source,
            "url": self.url,
            "status": self.status,
            "validation_reason": self.validation_reason,
            "elapsed_ms": self.elapsed_ms,
            "fallback_used": self.fallback_used,
            "outcome": self.outcome,
            "failure_reason": self.failure_reason,
        }


@dataclass
class PackageTelemetry:
    """Attempts recorded for one package group."""

    package: str
    dep_origin: str = ""
    attempts: list[IconAttempt] = field(default_factory=list)
    _next_attempt: int = 0

    def record(
        self,
        source: str,
        url: str = "",
        status: str = "",
        validation_reason: str = "",
        elapsed_ms: int = 0,
    ) -> None:
        self._next_attempt += 1
        self.attempts.append(
            IconAttempt(
                package=self.package,
                dep_origin=self.dep_origin,
                attempt_no=self._next_attempt,
                source=source,
                url=url,
                status=str(status),
                validation_reason=validation_reason or "",
                elapsed_ms=max(0, int(elapsed_ms)),
            )
        )

    def finalize(self, outcome: str, failure_reason: str = "") -> list[dict]:
        """Stamp the package outcome and return the attempt rows."""
        if not self.attempts:
            # A package can fail before any request is made (unknown ecosystem,
            # malformed coordinate, filtered early). Keep an explicit row so it
            # does not disappear from the telemetry.
            self.record(source="resolver", status="skipped")

        successful = [a for a in self.attempts if a.succeeded]
        first_success = successful[0].attempt_no if successful else None
        used_fallback = bool(
            outcome == OUTCOME_RESOLVED
            and first_success is not None
            and any(
                not attempt.succeeded
                and attempt.status not in _NEUTRAL_STATUSES
                and attempt.attempt_no < first_success
                for attempt in self.attempts
            )
        )

        for attempt in self.attempts:
            attempt.outcome = outcome
            attempt.failure_reason = failure_reason if outcome != OUTCOME_RESOLVED else ""
            attempt.fallback_used = used_fallback
        return [attempt.as_row() for attempt in self.attempts]


_CURRENT: ContextVar[Optional[PackageTelemetry]] = ContextVar(
    "icon_package_telemetry", default=None
)


@contextmanager
def package_attempts(package: str, dep_origin: str = "") -> Iterator[PackageTelemetry]:
    """Collect every attempt made while resolving ``package``."""
    telemetry = PackageTelemetry(package=package, dep_origin=dep_origin)
    token = _CURRENT.set(telemetry)
    try:
        yield telemetry
    finally:
        _CURRENT.reset(token)


def record_attempt(
    source: str,
    url: str = "",
    status: str = "",
    validation_reason: str = "",
    elapsed_ms: int = 0,
) -> None:
    """Record an attempt in the current package context, if any."""
    telemetry = _CURRENT.get()
    if telemetry is None:
        return
    telemetry.record(
        source=source,
        url=url,
        status=status,
        validation_reason=validation_reason,
        elapsed_ms=elapsed_ms,
    )
