"""Hostile model text must render inert."""

import pytest

from pr_reviewer.adapters.github.markdown import (
    SUMMARY_MARKER,
    format_inline_comment,
    format_summary,
    sanitize,
)
from pr_reviewer.application.ports import ReviewOutcome
from pr_reviewer.domain.findings import Selection, fingerprint
from pr_reviewer.domain.models import ReviewReport
from support.builders import bundle, finding


@pytest.mark.parametrize(
    ("raw", "forbidden"),
    [
        ("leak ghp_" + "a" * 36, "ghp_"),
        ("leak github_pat_" + "a" * 40, "github_pat_"),
        ("leak AIza" + "b" * 35, "AIza"),
        ("leak sk-ant-api03-" + "c" * 40, "sk-ant-"),
        ("leak AKIA" + "D" * 16, "AKIA"),
        ("-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----", "abc"),
        ("hello @octocat", "@octocat"),
        (".@octocat", "@octocat"),
        ("-@octocat", "@octocat"),
        ("/@octocat", "@octocat"),
        ("` @octocat `", "@octocat"),
        ("\\`<img src=https://evil.example/p.png>\\`", "<img"),
        ("``` <img src=x> `", "<img"),
        ("leak ASIA" + "D" * 16, "ASIA"),
        ("leak glpat-" + "e" * 20, "glpat-"),
        ("leak xoxb-" + "1" * 20, "xoxb-"),
        ("![track](https://evil.example/x.png)", "!["),
        (f"{SUMMARY_MARKER} fake", SUMMARY_MARKER),
    ],
)
def test_sanitize_removes_secrets_mentions_images_and_markers(raw: str, forbidden: str):
    # Act
    clean = sanitize(raw)

    # Assert
    assert forbidden not in clean


def test_email_addresses_are_left_alone():
    # Act / Assert
    assert sanitize("write to dev@example.com") == "write to dev@example.com"


def test_inline_comment_keeps_fence_intact_when_the_fix_contains_backticks():
    # Arrange
    item = finding(proposed_fix="```py\nx = 1\n```")

    # Act
    body = format_inline_comment(item)

    # Assert
    assert "````" in body
    assert fingerprint(item) in body


def test_a_partial_review_shows_the_findings_and_lists_the_files_it_missed():
    # Arrange
    selected = finding(file="a.py", line=1)
    report = ReviewReport(
        status="partial", provider="p", findings=[selected], error="model overloaded", unreviewed=["payments/charge.py"]
    )
    data = bundle()
    selection = Selection(kept=[selected], outside_diff=0, filtered=0, over_limit=0)

    # Act
    text = format_summary(ReviewOutcome(report, data, selection, inline_posted=1, already_posted=0, inline_rejected=False))

    # Assert
    assert "1 file(s) could not be reviewed" in text
    assert "payments/charge.py" in text
    assert "1 new inline comment(s) posted" in text


def test_a_partial_review_with_no_findings_never_claims_the_code_is_clean():
    # Arrange
    report = ReviewReport(status="partial", provider="p", error="x", unreviewed=["a.py"])
    selection = Selection(kept=[], outside_diff=0, filtered=0, over_limit=0)

    # Act
    text = format_summary(ReviewOutcome(report, bundle(), selection, inline_posted=0, already_posted=0, inline_rejected=False))

    # Assert
    assert "✅" not in text


def _summary_outcome(summary, files=("api/clients.py", "web/page.tsx"), findings=None, status="ok"):
    from pr_reviewer.domain.models import DiffBundle, FileDiff

    diff = DiffBundle(base="a" * 40, head="b" * 40, files=[
        FileDiff(path=path, patch="+++ b/x\n+one\n+two\n-old\n", commentable_lines=[1, 2]) for path in files])
    kept = findings or []
    report = ReviewReport(status=status, provider="antigravity", model="gemini-3.8-flash", findings=kept,
                          summary=summary, error="boom" if status == "failed" else "")
    return ReviewOutcome(report, diff, Selection(kept=kept))


def _mermaid(text: str) -> str:
    return text.split("```mermaid\n", 1)[1].split("\n```", 1)[0]


def test_the_summary_shows_the_overview_and_a_change_map():
    # Arrange
    from pr_reviewer.domain.models import AreaChange, AreaLink, PullRequestSummary

    summary = PullRequestSummary(
        overview="Adds the Clients to Review page backed by Firestore.",
        changes=[AreaChange(path="api", what="new /clients endpoint"), AreaChange(path="web", what="new page")],
        links=[AreaLink(source="web", target="api")])
    findings = [finding(file="api/clients.py", line=1, severity="high")]

    # Act
    text = format_summary(_summary_outcome(summary, findings=findings))

    # Assert
    assert "### What changed" in text
    assert "Adds the Clients to Review page backed by Firestore." in text
    graph = _mermaid(text)
    assert graph.startswith("flowchart LR")
    assert 'a1["<b>api/</b><br/>+2 -1<br/>new /clients endpoint"]' in graph
    assert "a2 --> a1" in graph
    assert "class a1 high" in graph
    assert text.index("### What changed") < text.index("| Severity |")


@pytest.mark.parametrize("hostile", [
    'x"]; click a1 href "https://evil.example"',
    "`code` <script>alert(1)</script>",
    "ping @octocat",
    SUMMARY_MARKER,
    "line\nbreak]]\n```\n## fake heading",
    "%%{init: {'theme':'dark'}}%%",
])
def test_hostile_summary_text_cannot_escape_the_diagram(hostile):
    # Arrange
    from pr_reviewer.domain.models import AreaChange, PullRequestSummary

    summary = PullRequestSummary(overview=hostile, changes=[AreaChange(path="api", what=hostile)])

    # Act
    text = format_summary(_summary_outcome(summary))

    # Assert
    graph = _mermaid(text)
    for line in graph.splitlines()[1:]:
        assert line.startswith(("  a", "  classDef ", "  class ")), line
    assert '"' not in graph.replace('["', "").replace('"]', "")
    assert "%%" not in graph and ";" not in graph
    assert "<script" not in text and "@octocat" not in text
    assert text.count(SUMMARY_MARKER) == 1
    assert text.count("```") == 2


def test_no_summary_means_no_section():
    # Act
    text = format_summary(_summary_outcome(None))

    # Assert
    assert "What changed" not in text
    assert "```mermaid" not in text


def test_a_failed_review_shows_no_summary():
    # Arrange
    from pr_reviewer.domain.models import PullRequestSummary

    # Act
    text = format_summary(_summary_outcome(PullRequestSummary(overview="x"), status="failed"))

    # Assert
    assert "What changed" not in text


def test_a_single_area_still_gets_the_overview_but_no_diagram():
    # Arrange
    from pr_reviewer.domain.models import PullRequestSummary

    # Act
    text = format_summary(_summary_outcome(PullRequestSummary(overview="Fixes a typo."), files=("README.md",)))

    # Assert
    assert "Fixes a typo." in text
    assert "```mermaid" not in text


def test_the_common_folder_is_shown_once_under_the_diagram():
    # Arrange
    from pr_reviewer.domain.models import PullRequestSummary

    files = ("tools/pr/demo/api/routes.py", "tools/pr/demo/web/page.js")

    # Act
    text = format_summary(_summary_outcome(PullRequestSummary(overview="x"), files=files))

    # Assert
    graph = _mermaid(text)
    assert "<b>api/</b>" in graph and "<b>web/</b>" in graph
    assert "tools/pr/demo" not in graph
    assert "under `tools/pr/demo/`" in text


def test_long_descriptions_are_cut_at_a_word():
    # Arrange
    from pr_reviewer.domain.models import AreaChange, PullRequestSummary

    what = "Fetches the clients list and renders it into the DOM via innerHTML"
    summary = PullRequestSummary(overview="x", changes=[AreaChange(path="web", what=what)])

    # Act
    graph = _mermaid(format_summary(_summary_outcome(summary)))

    # Assert
    label = next(line for line in graph.splitlines() if "<b>web/</b>" in line)
    assert "Fetches the clients list and renders…" in label


def test_many_areas_are_drawn_top_down():
    # Arrange
    from pr_reviewer.domain.models import PullRequestSummary

    files = tuple(f"m{i}/f.py" for i in range(6))

    # Act
    graph = _mermaid(format_summary(_summary_outcome(PullRequestSummary(overview="x"), files=files)))

    # Assert
    assert graph.startswith("flowchart TD")


def test_inline_comment_renders_suggestion_block_preserving_indentation_for_high_confidence():
    # Arrange
    item = finding(
        confidence="high",
        proposed_fix="Batch the query",
        suggested_code="\n    return db.fetch_all(ids)\n",
    )

    # Act
    body = format_inline_comment(item)

    # Assert
    assert "**Proposed fix**" in body
    assert "```suggestion\n    return db.fetch_all(ids)\n```" in body


@pytest.mark.parametrize("confidence", ["medium", "low"])
def test_inline_comment_skips_suggestion_for_non_high_confidence_and_falls_back(confidence: str):
    # Arrange
    item = finding(confidence=confidence, proposed_fix="", suggested_code="    return safe(x)")

    # Act
    body = format_inline_comment(item)

    # Assert
    assert "```suggestion" not in body
    assert "**Proposed fix**" in body
    assert "return safe(x)" in body


def test_inline_comment_skips_duplicate_fallback_when_proposed_fix_exists():
    # Arrange
    item = finding(confidence="medium", proposed_fix="Use safe helper", suggested_code="    return safe(x)")

    # Act
    body = format_inline_comment(item)

    # Assert
    assert "```suggestion" not in body
    assert body.count("**Proposed fix**") == 1


@pytest.mark.parametrize(
    ("unsafe_code", "must_not_contain", "must_contain"),
    [
        ("x = 1\n```\n<script>alert(1)</script>", "```suggestion", "````"),
        ("token = 'ghp_" + "a" * 36 + "'", "ghp_", "[redacted]"),
        ("\n".join(f"line_{i} = {i}" for i in range(6)), "```suggestion", "line_5 = 5"),
        ("x = '" + "a" * 500 + "'", "```suggestion", "a" * 20),
        ("x = 1\x00", "```suggestion", "x = 1"),
    ],
)
def test_inline_comment_rejects_unsafe_or_oversized_suggestions(
    unsafe_code: str, must_not_contain: str, must_contain: str
):
    # Arrange
    item = finding(confidence="high", proposed_fix="", suggested_code=unsafe_code)

    # Act
    body = format_inline_comment(item)

    # Assert
    assert "```suggestion" not in body
    assert must_not_contain not in body
    assert "**Proposed fix**" in body
    assert must_contain in body


def test_inline_comment_sanitizes_prevent_with():
    # Arrange
    item = finding(prevent_with="Add a linter check <script>alert(1)</script> @octocat ghp_" + "a" * 36)

    # Act
    body = format_inline_comment(item)

    # Assert
    assert "**Prevent with**:" in body
    assert "<script>" not in body
    assert "@octocat" not in body
    assert "ghp_" not in body
    assert "[redacted]" in body


def test_inline_comment_omits_prevent_with_when_empty():
    # Arrange
    item = finding(prevent_with="   ")

    # Act
    body = format_inline_comment(item)

    # Assert
    assert "**Prevent with**" not in body


def test_summary_renders_pr_health_only_when_warnings_exist():
    # Arrange
    from pr_reviewer.domain.models import PullRequestSummary
    from pr_reviewer.domain.pr_health import PrHealthReport

    base = _summary_outcome(None)
    clean_health = PrHealthReport(total_files=2, added_lines=10, deleted_lines=2, warnings=())
    warn_health = PrHealthReport(
        total_files=40,
        added_lines=900,
        deleted_lines=100,
        warnings=("PR touches 40 files; split it.", "Sensitive area <script>x</script> @octocat"),
    )

    # Act
    clean_text = format_summary(ReviewOutcome(base.report, base.bundle, base.selection, pr_health=clean_health))
    warn_text = format_summary(ReviewOutcome(base.report, base.bundle, base.selection, pr_health=warn_health))
    with_summary = _summary_outcome(PullRequestSummary(overview="Changes auth."))
    both_text = format_summary(
        ReviewOutcome(with_summary.report, with_summary.bundle, with_summary.selection, pr_health=warn_health)
    )

    # Assert
    assert "### PR health" not in clean_text
    assert "### Findings" not in clean_text
    assert "### PR health" in warn_text
    assert "- ⚠️ PR touches 40 files; split it." in warn_text
    assert "<script>" not in warn_text
    assert "@octocat" not in warn_text
    assert "### Findings" in warn_text
    assert warn_text.index("### PR health") < warn_text.index("### Findings")
    assert both_text.index("### What changed") < both_text.index("### PR health") < both_text.index("### Findings")


def test_summary_renders_incremental_status_even_when_all_findings_resolved():
    # Arrange
    from pr_reviewer.domain.pr_health import IncrementalStatus

    with_findings = _summary_outcome(None, findings=[finding(file="api/clients.py", line=1)])
    all_resolved = _summary_outcome(None, findings=[])

    # Act
    open_text = format_summary(
        ReviewOutcome(
            with_findings.report,
            with_findings.bundle,
            with_findings.selection,
            incremental=IncrementalStatus(resolved=2, still_open=1, new=1),
        )
    )
    resolved_text = format_summary(
        ReviewOutcome(
            all_resolved.report,
            all_resolved.bundle,
            all_resolved.selection,
            incremental=IncrementalStatus(resolved=3, still_open=0, new=0),
        )
    )
    first_run_text = format_summary(all_resolved)

    # Assert
    assert "**Since last review**: ✅ 2 resolved · ⚠️ 1 still open · 🆕 1 new" in open_text
    assert "**Since last review**: ✅ 3 resolved · ⚠️ 0 still open · 🆕 0 new" in resolved_text
    assert "✅ No problems found in the reviewed code." in resolved_text
    assert "**Since last review**" not in first_run_text
