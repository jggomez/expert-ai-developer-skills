"""Which findings get published."""

from pr_reviewer.domain.findings import PublishOptions, fingerprint, select_findings
from support.builders import bundle, finding


def test_select_drops_findings_outside_the_diff_and_counts_them():
    # Arrange
    findings = [finding(), finding(line=99), finding(file="other.py")]

    # Act
    selected = select_findings(findings, bundle(), PublishOptions())

    # Assert
    assert [(f.file, f.line) for f in selected.kept] == [("app.py", 10)]
    assert selected.outside_diff == 2


def test_select_applies_confidence_and_severity_filters():
    # Arrange
    findings = [
        finding(confidence="low"),
        finding(severity="low", title="minor"),
        finding(severity="critical", title="major"),
    ]

    # Act
    selected = select_findings(findings, bundle(), PublishOptions(min_severity="medium"))

    # Assert
    assert [f.title for f in selected.kept] == ["major"]
    assert selected.filtered == 2


def test_select_orders_by_severity_caps_the_list_and_declares_the_overflow():
    # Arrange
    findings = [
        finding(severity="low", title="c"),
        finding(severity="critical", title="a"),
        finding(severity="medium", title="b"),
    ]

    # Act
    selected = select_findings(findings, bundle(), PublishOptions(max_findings=2))

    # Assert
    assert [f.title for f in selected.kept] == ["a", "b"]
    assert selected.over_limit == 1


def test_fingerprint_is_stable_across_line_moves_and_whitespace():
    # Act / Assert
    assert fingerprint(finding(line=10)) == fingerprint(finding(line=12, title=" Query  inside a LOOP "))
    assert fingerprint(finding()) != fingerprint(finding(file="b.py"))


def test_select_keeps_contiguous_multiline_span_and_clears_invalid_spans():
    # Arrange
    from pr_reviewer.domain.models import DiffBundle, FileDiff

    diff = DiffBundle(
        base="a" * 40,
        head="b" * 40,
        files=[FileDiff(path="app.py", commentable_lines=[10, 11, 12, 20, 22])],
    )
    valid_multi = finding(line=10, end_line=12, category="correctness", title="Off-by-one", suggested_code="a\nb\nc")
    same_line = finding(line=10, end_line=10, title="Single line", suggested_code="x")
    gap_span = finding(line=20, end_line=22, title="Gap span", suggested_code="x\ny\nz")
    too_wide = finding(line=10, end_line=16, title="Too wide", suggested_code="a\nb")

    # Act
    selected = select_findings([valid_multi, same_line, gap_span, too_wide], diff, PublishOptions())
    by_title = {item.title: item for item in selected.kept}

    # Assert
    assert by_title["Off-by-one"].end_line == 12
    assert by_title["Off-by-one"].suggested_code == "a\nb\nc"
    assert by_title["Single line"].end_line is None
    assert by_title["Single line"].suggested_code == "x"
    assert by_title["Gap span"].end_line is None
    assert by_title["Gap span"].suggested_code == ""
    assert by_title["Too wide"].end_line is None
    assert by_title["Too wide"].suggested_code == ""
