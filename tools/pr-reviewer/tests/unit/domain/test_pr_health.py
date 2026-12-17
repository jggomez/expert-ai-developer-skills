"""PR health checks and incremental review status."""

from pr_reviewer.domain.models import (
    DiffBundle,
    FileDiff,
    Finding,
    OmittedFile,
    PullRequestMeta,
)
from pr_reviewer.domain.pr_health import (
    DEFAULT_MAX_CHANGED_LINES,
    DEFAULT_MAX_FILES,
    IncrementalStatus,
    PrHealthReport,
    assess_pr_health,
    compute_incremental_status,
)


def _bundle(files: list[FileDiff] | None = None, omitted: list[OmittedFile] | None = None) -> DiffBundle:
    return DiffBundle(base="a" * 40, head="b" * 40, files=files or [], omitted=omitted or [])


def _patch(added: int = 0, deleted: int = 0) -> str:
    lines = ["--- a/f.py", "+++ b/f.py", "@@ -1,1 +1,1 @@"]
    lines.extend("+x" for _ in range(added))
    lines.extend("-y" for _ in range(deleted))
    return "\n".join(lines) + "\n"


def test_finding_defaults_keep_backward_compatibility_with_legacy_json():
    # Arrange
    legacy_payload = {
        "file": "app.py",
        "line": 10,
        "severity": "high",
        "category": "security",
        "confidence": "high",
        "title": "SQL injection",
        "impact": "Arbitrary database read",
        "proposed_fix": "Use parameterized query",
    }

    # Act
    parsed = Finding.model_validate(legacy_payload)

    # Assert
    assert parsed.suggested_code == ""
    assert parsed.prevent_with == ""


def test_clean_small_pr_has_zero_warnings():
    # Arrange
    bundle = _bundle(files=[FileDiff(path="src/orders.py", patch=_patch(added=10, deleted=4))])
    meta = PullRequestMeta(title="Add order discount", body="Applies coupon percentage.")

    # Act
    report = assess_pr_health(bundle, meta)

    # Assert
    assert report == PrHealthReport(total_files=1, added_lines=10, deleted_lines=4, warnings=())


def test_pr_exceeding_file_limit_emits_size_warning():
    # Arrange
    files = [FileDiff(path=f"src/file_{i}.py", patch=_patch(added=2)) for i in range(DEFAULT_MAX_FILES)]
    omitted = [OmittedFile(path="assets/logo.png", reason="binary")]
    bundle = _bundle(files=files, omitted=omitted)

    # Act
    report = assess_pr_health(bundle)

    # Assert
    assert report.total_files == DEFAULT_MAX_FILES + 1
    assert report.added_lines == DEFAULT_MAX_FILES * 2
    assert report.deleted_lines == 0
    assert len(report.warnings) == 1
    assert f"{DEFAULT_MAX_FILES + 1} files" in report.warnings[0]
    assert f"<= {DEFAULT_MAX_FILES}" in report.warnings[0]


def test_pr_exceeding_line_limit_emits_size_warning():
    # Arrange
    bundle = _bundle(files=[FileDiff(path="src/big.py", patch=_patch(added=500, deleted=301))])

    # Act
    report = assess_pr_health(bundle, max_lines=DEFAULT_MAX_CHANGED_LINES)

    # Assert
    assert report.added_lines == 500
    assert report.deleted_lines == 301
    assert len(report.warnings) == 1
    assert "+500/-301 lines" in report.warnings[0]


def test_unmentioned_sensitive_areas_emit_one_combined_warning():
    # Arrange
    bundle = _bundle(
        files=[
            FileDiff(path="src/auth/jwt_tokens.py", patch=_patch(added=5)),
            FileDiff(path="db/migrations/004_roles.sql", patch=_patch(added=3)),
            FileDiff(path=".github/workflows/release.yml", patch=_patch(added=2)),
        ],
        omitted=[OmittedFile(path="billing/stripe_webhook.py", reason="excluded")],
    )
    meta = PullRequestMeta(title="Fix typo in readme", body="Small documentation cleanup.")

    # Act
    report = assess_pr_health(bundle, meta)

    # Assert
    assert len(report.warnings) == 1
    warning = report.warnings[0]
    for area in ("auth", "billing", "migrations", "ci/infra"):
        assert area in warning


def test_mentioned_sensitive_areas_suppress_scope_warning():
    # Arrange
    bundle = _bundle(
        files=[
            FileDiff(path="src/auth/session.py", patch=_patch(added=4)),
            FileDiff(path="src/security/cors.py", patch=_patch(added=2)),
            FileDiff(path="infra/Dockerfile", patch=_patch(added=1)),
        ]
    )
    meta = PullRequestMeta(
        title="Harden Session and CORS settings",
        body="Also updates the Dockerfile base image.",
    )

    # Act
    report = assess_pr_health(bundle, meta)

    # Assert
    assert report.warnings == ()


def test_sensitive_path_matching_avoids_partial_word_false_positives():
    # Arrange
    bundle = _bundle(files=[FileDiff(path="src/author_profile.py", patch=_patch(added=5))])
    meta = PullRequestMeta(title="Update profile card", body="Minor layout refactor.")

    # Act
    report = assess_pr_health(bundle, meta)

    # Assert
    assert report.warnings == ()


def test_blank_metadata_skips_sensitive_scope_warning():
    # Arrange
    bundle = _bundle(files=[FileDiff(path="src/auth/oauth.py", patch=_patch(added=5))])
    meta = PullRequestMeta(title="   ", body="\n")

    # Act
    report = assess_pr_health(bundle, meta)

    # Assert
    assert report.warnings == ()


def test_ui_changes_without_visual_evidence_emit_hint():
    # Arrange
    bundle = _bundle(files=[FileDiff(path="web/components/CheckoutButton.tsx", patch=_patch(added=8))])
    meta = PullRequestMeta(title="Update checkout button", body="Adjusts spacing and color.")

    # Act
    report = assess_pr_health(bundle, meta)

    # Assert
    assert len(report.warnings) == 1
    assert "screenshot" in report.warnings[0].lower()


def test_ui_changes_with_visual_evidence_suppress_hint():
    # Arrange
    bundle = _bundle(files=[FileDiff(path="web/styles/theme.scss", patch=_patch(added=8))])
    meta = PullRequestMeta(
        title="Refresh theme palette",
        body="Verified locally:\n![updated theme](https://example.com/after.png)",
    )

    # Act
    report = assess_pr_health(bundle, meta)

    # Assert
    assert report.warnings == ()


def test_ui_hint_skipped_when_meta_is_none():
    # Arrange
    bundle = _bundle(files=[FileDiff(path="app/page.vue", patch=_patch(added=4))])

    # Act
    report = assess_pr_health(bundle, meta=None)

    # Assert
    assert report.warnings == ()


def test_compute_incremental_status_returns_none_on_first_review():
    # Act
    status = compute_incremental_status(set(), already_posted=0, newly_posted=3)

    # Assert
    assert status is None


def test_compute_incremental_status_tracks_all_resolved():
    # Act
    status = compute_incremental_status({"fp1", "fp2"}, already_posted=0, newly_posted=0)

    # Assert
    assert status == IncrementalStatus(resolved=2, still_open=0, new=0)


def test_compute_incremental_status_tracks_partial_resolved_still_open_and_new():
    # Act
    status = compute_incremental_status({"fp1", "fp2", "fp3"}, already_posted=1, newly_posted=2)

    # Assert
    assert status == IncrementalStatus(resolved=2, still_open=1, new=2)


def test_compute_incremental_status_clamps_resolved_at_zero():
    # Act
    status = compute_incremental_status({"fp1"}, already_posted=3, newly_posted=1)

    # Assert
    assert status == IncrementalStatus(resolved=0, still_open=3, new=1)


def test_compute_incremental_status_returns_none_for_partial_reviews():
    # Act / Assert
    assert compute_incremental_status({"fp1", "fp2"}, already_posted=0, newly_posted=1, is_partial=True) is None


def test_workflow_adding_pull_request_target_emits_security_warning():
    # Arrange
    patch = "--- a/.github/workflows/ci.yml\n+++ b/.github/workflows/ci.yml\n@@ -1,2 +1,3 @@\n on:\n+  pull_request_target:\n"
    bundle = _bundle(files=[FileDiff(path=".github/workflows/ci.yml", patch=patch)])

    # Act
    report = assess_pr_health(bundle)

    # Assert
    assert any("pull_request_target" in warning for warning in report.warnings)


def test_removing_pull_request_target_or_mentioning_it_in_docs_does_not_warn():
    # Arrange
    wf_patch = "--- a/.github/workflows/ci.yml\n+++ b/.github/workflows/ci.yml\n@@ -1,2 +1,1 @@\n-  pull_request_target:\n+  pull_request:\n"
    doc_patch = "--- a/README.md\n+++ b/README.md\n@@ -1 +1 @@\n+Never use pull_request_target.\n"
    bundle = _bundle(
        files=[
            FileDiff(path=".github/workflows/ci.yml", patch=wf_patch),
            FileDiff(path="README.md", patch=doc_patch),
        ]
    )

    # Act
    report = assess_pr_health(bundle)

    # Assert
    assert report.warnings == ()
