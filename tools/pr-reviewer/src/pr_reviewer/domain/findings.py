"""Which findings deserve to be published."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from pr_reviewer.domain.models import SEVERITY_RANK, DiffBundle, Finding, Severity

DEFAULT_MAX_FINDINGS = 10
SAME_PLACE_LINES = 3
MAX_MULTILINE_SUGGESTION_LINES = 5


@dataclass(frozen=True)
class PublishOptions:
    max_findings: int = DEFAULT_MAX_FINDINGS
    min_severity: Severity = "low"


@dataclass(frozen=True)
class Selection:
    kept: list[Finding]
    outside_diff: int = 0
    filtered: int = 0
    over_limit: int = 0


def fingerprint(finding: Finding) -> str:
    """Identify a finding across runs. Excludes the line, which moves between commits."""
    title = " ".join(finding.title.lower().split())
    return hashlib.sha256(f"{finding.file}|{finding.category}|{title}".encode()).hexdigest()[:16]


def is_already_posted(finding: Finding, posted: set[tuple[str, int, str]]) -> bool:
    """The model rewords a finding between runs, so also match the same problem by place."""
    return any(
        path == finding.file and category == finding.category and abs(line - finding.line) <= SAME_PLACE_LINES
        for path, line, category in posted
    )


def _normalize_span(finding: Finding, commentable: set[int]) -> Finding:
    """Keep a multiline `end_line` only when every covered line is commentable and within the 5-line cap."""
    end_line = finding.end_line
    if end_line is None:
        return finding
    if end_line == finding.line:
        return finding.model_copy(update={"end_line": None})
    span = end_line - finding.line + 1
    if end_line < finding.line or span > MAX_MULTILINE_SUGGESTION_LINES or not all(
        ln in commentable for ln in range(finding.line, end_line + 1)
    ):
        # Drop the unsafe span and suggestion so GitHub does not replace one line with a multiline block.
        return finding.model_copy(update={"end_line": None, "suggested_code": ""})
    return finding


def select_findings(findings: list[Finding], bundle: DiffBundle, options: PublishOptions) -> Selection:
    """Keep findings that point at the diff, pass the filters and fit the limit."""
    lines = {file.path: set(file.commentable_lines) for file in bundle.files}
    in_diff = [_normalize_span(f, lines[f.file]) for f in findings if f.line in lines.get(f.file, set())]
    threshold = SEVERITY_RANK[options.min_severity]
    relevant = [f for f in in_diff if SEVERITY_RANK[f.severity] <= threshold and f.confidence != "low"]
    ordered = sorted(relevant, key=lambda f: SEVERITY_RANK[f.severity])
    return Selection(
        kept=ordered[: options.max_findings],
        outside_diff=len(findings) - len(in_diff),
        filtered=len(in_diff) - len(relevant),
        over_limit=max(len(ordered) - options.max_findings, 0),
    )
