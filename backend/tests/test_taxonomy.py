from app.reporting.attempts import IconAttempt
from app.reporting.taxonomy import (
    HARD_FAILURE_REASONS,
    IDENTITY_UNMAPPED,
    NO_LOGO_EXPECTED,
    PROVIDER_MISSING,
    RATE_LIMITED,
    REJECTED_BANNER,
    REJECTED_PLACEHOLDER,
    classify_failure,
    describe_attempts,
    summarize_failures,
)


def attempt(source, status, validation_reason=""):
    return IconAttempt(
        package="pkg",
        dep_origin="ts",
        attempt_no=1,
        source=source,
        url="https://example.test",
        status=status,
        validation_reason=validation_reason,
    )


def test_no_logo_expected_wins_over_fetch_evidence():
    assert classify_failure("commander", attempts=[attempt("catalog", "404")]) == NO_LOGO_EXPECTED
    assert classify_failure("commander") not in HARD_FAILURE_REASONS


def test_generic_identity_is_identified_before_validation():
    assert classify_failure("core", raw_name="@langchain/core", dep_origin="ts") == IDENTITY_UNMAPPED
    assert classify_failure("Web", dep_origin="java") == IDENTITY_UNMAPPED
    assert (
        classify_failure("pkg-linux-x64", raw_name="@pkg/linux-x64", dep_origin="ts")
        == IDENTITY_UNMAPPED
    )


def test_github_403_is_rate_limited_but_cdn_403_is_not():
    github = [attempt("github_graphql", "403")]
    cdn = [attempt("catalog", "403")]
    assert classify_failure("some-brand", attempts=github) == RATE_LIMITED
    assert classify_failure("some-brand", attempts=cdn) == PROVIDER_MISSING


def test_banner_and_placeholder_rejections_are_separate():
    banner = [attempt("github", "200", "rejected_banner_aspect_ratio_1280x640")]
    placeholder = [attempt("favicon", "200", "rejected_default_placeholder_favicon")]
    assert classify_failure("some-brand", attempts=banner) == REJECTED_BANNER
    assert classify_failure("some-brand", attempts=placeholder) == REJECTED_PLACEHOLDER


def test_default_github_avatar_is_a_placeholder_rejection():
    attempts = [
        attempt("github", "200"),
        attempt("github", "rejected_default_avatar", "rejected_default_github_avatar"),
    ]
    assert classify_failure("some-brand", attempts=attempts) == REJECTED_PLACEHOLDER


def test_provider_missing_when_everything_is_a_404():
    attempts = [attempt("registry_json", "404"), attempt("catalog", "404")]
    assert classify_failure("some-brand", attempts=attempts) == PROVIDER_MISSING


def test_curated_utilities_are_no_logo_expected_but_brands_are_not():
    from app.constants.no_logo import is_no_logo_expected

    for name in ("minimist", "typeface-inter", "compass_radix", "query-string", "@stomp/stompjs", "fire"):
        assert is_no_logo_expected(name), name
    # Recognizable brands stay hard failures so mapping fixes stay visible.
    for name in ("prop-types", "googleapis", "vue-tsc", "next-seo", "Reqwest"):
        assert not is_no_logo_expected(name), name


def test_describe_attempts_keeps_a_short_csv_safe_trail():
    attempts = [
        attempt("registry_json", "200"),
        attempt("catalog", "404"),
        attempt("github", "200", "rejected_banner_aspect_ratio_1280x640"),
    ]
    detail = describe_attempts(attempts)
    assert "3 attempts" in detail
    assert "registry_json:200" in detail
    assert "catalog:404" in detail
    assert "rejected_banner" in detail


def test_summarize_failures_separates_hard_failures():
    summary = summarize_failures(
        [
            {"reason": NO_LOGO_EXPECTED},
            {"reason": NO_LOGO_EXPECTED},
            {"reason": PROVIDER_MISSING},
        ]
    )
    # No-logo rows are reported in their own count, never as failure reasons.
    assert summary["failure_reasons"] == {PROVIDER_MISSING: 1}
    assert summary["hard_failure_count"] == 1
    assert summary["no_logo_expected_count"] == 2
