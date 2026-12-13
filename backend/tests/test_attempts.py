from app.reporting.attempts import (
    OUTCOME_FAILED,
    OUTCOME_RESOLVED,
    package_attempts,
    record_attempt,
)


def test_attempt_rows_are_stamped_with_outcome_and_fallback():
    with package_attempts("zap", "go") as telemetry:
        record_attempt("catalog", "https://cdn.simpleicons.org/zap", "404", elapsed_ms=8)
        record_attempt("registry_json", "https://proxy.golang.org/zap", "200", elapsed_ms=12)
        rows = telemetry.finalize(OUTCOME_RESOLVED)

    assert len(rows) == 2
    assert rows[0]["package"] == "zap"
    assert rows[0]["attempt_no"] == 1
    assert rows[0]["outcome"] == OUTCOME_RESOLVED
    assert rows[1]["fallback_used"] is True
    assert rows[1]["elapsed_ms"] == 12


def test_failed_outcome_carries_reason_on_every_row():
    with package_attempts("Nope", "ts") as telemetry:
        record_attempt("catalog", "https://cdn.simpleicons.org/nope", "404", elapsed_ms=5)
        record_attempt("favicon", "https://nope.test/", "403", elapsed_ms=9)
        rows = telemetry.finalize(OUTCOME_FAILED, "provider_missing")

    assert {row["failure_reason"] for row in rows} == {"provider_missing"}
    assert all(row["outcome"] == OUTCOME_FAILED for row in rows)
    assert all(row["fallback_used"] is False for row in rows)


def test_package_without_attempts_gets_an_explicit_skipped_row():
    with package_attempts("unknown", "") as telemetry:
        rows = telemetry.finalize(OUTCOME_FAILED, "identity_unmapped")

    assert rows == [
        {
            "package": "unknown",
            "dep_origin": "",
            "attempt_no": 1,
            "source": "resolver",
            "url": "",
            "status": "skipped",
            "validation_reason": "",
            "elapsed_ms": 0,
            "fallback_used": False,
            "outcome": OUTCOME_FAILED,
            "failure_reason": "identity_unmapped",
        }
    ]


def test_cold_cache_bypass_is_not_counted_as_a_fallback():
    with package_attempts("zap", "go") as telemetry:
        record_attempt("db_cache", "zap", "disabled")
        record_attempt("resolver", "zap-alias", "miss_cache")
        record_attempt("catalog", "https://cdn.simpleicons.org/zap", "200", elapsed_ms=10)
        rows = telemetry.finalize(OUTCOME_RESOLVED)

    assert all(row["fallback_used"] is False for row in rows)


def test_record_attempt_outside_context_is_a_noop():
    record_attempt("catalog", "https://example.test/a.svg", "200")
