"""Render findings as GitHub Markdown.

All text here comes from the model or from the pull request author, so it is
treated as hostile: it may have been steered by text in the diff.
"""

from __future__ import annotations

import re

from pr_reviewer.application.ports import ReviewOutcome
from pr_reviewer.domain.change_map import OTHER, ROOT, ChangeMap, build_change_map
from pr_reviewer.domain.findings import fingerprint
from pr_reviewer.domain.models import DiffBundle, Finding, ReviewReport
from pr_reviewer.domain.pricing import estimate_cost

SUMMARY_MARKER = "<!-- pr-reviewer:summary -->"
MAX_COMMENT_CHARS = 65_000  # GitHub rejects comment bodies over 65,536 characters.
MAX_TITLE_CHARS = 200
MAX_IMPACT_CHARS = 2_000
MAX_FIX_CHARS = 4_000
MAX_SUGGESTION_CHARS = 500
MAX_SUGGESTION_LINES = 5
MAX_PREVENT_CHARS = 240
MAX_OMITTED_ROWS = 100
CATEGORY_PATTERN = re.compile(r"· (\w+)\*\*:")
FINGERPRINT_PATTERN = re.compile(r"<!-- pr-reviewer:finding=([0-9a-f]{16}) -->")

_SECRETS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"),
    re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bxox[abeoprs]-[A-Za-z0-9-]{10,}"),
)
_MENTION = re.compile(r"(?<!\w)@(?=[A-Za-z0-9])")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_BADGE = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🔵"}
MAX_OVERVIEW_CHARS = 1_000
MAX_LABEL_CHARS = 60
MAX_WHAT_CHARS = 40
MAX_SIDE_BY_SIDE = 4
# Diagram labels keep only letters, digits and plain punctuation: no quotes, brackets, `;`, `%`, `#`,
# `&` or `<`, so model text can neither close a label nor start a Mermaid directive.
_LABEL_UNSAFE = re.compile(r"[^\w .,:/()+\-·]")
_CLASS_STYLES = {
    "critical": "fill:#fde2e1,stroke:#cf222e,color:#1f2328",
    "high": "fill:#fff1e5,stroke:#bc4c00,color:#1f2328",
    "medium": "fill:#fff8c5,stroke:#9a6700,color:#1f2328",
    "low": "fill:#ddf4ff,stroke:#0969da,color:#1f2328",
    "clean": "fill:#f6f8fa,stroke:#8c959f,color:#1f2328",
}


def redact_secrets(text: str) -> str:
    for pattern in _SECRETS:
        text = pattern.sub("[redacted]", text)
    return text


def sanitize(text: str) -> str:
    """Make model text safe to render: no secrets, pings, images, HTML or forged markers.

    Code spans get no exemption. Their limits are hard to match exactly as
    GitHub parses them, and a mismatch would let raw HTML through.
    """
    clean = redact_secrets(text).replace("<", "&lt;").replace("![", "!\\[")
    return _MENTION.sub("@\u200b", clean)


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _one_line(text: str, limit: int = MAX_TITLE_CHARS) -> str:
    return _clip(" ".join(sanitize(text).split()), limit)


def _fence(code: str) -> str:
    longest = max((len(run) for run in re.findall(r"`+", code)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{code.strip()}\n{fence}"


def _is_safe_suggestion(finding: Finding, raw: str) -> bool:
    return (
        finding.confidence == "high"
        and bool(raw.strip())
        and redact_secrets(raw) == raw
        and "```" not in raw
        and len(raw) <= MAX_SUGGESTION_CHARS
        and len(raw.splitlines()) <= MAX_SUGGESTION_LINES
        and "\x00" not in raw
    )


def _render_suggestion(finding: Finding) -> list[str]:
    raw = finding.suggested_code.strip("\r\n")
    if not raw.strip():
        return []
    if _is_safe_suggestion(finding, raw):
        return ["", "```suggestion", raw, "```"]
    if finding.proposed_fix.strip():
        return []
    fallback = _clip(redact_secrets(raw).strip(), MAX_FIX_CHARS)
    return ["", "**Proposed fix**", "", _fence(fallback)] if fallback else []


def format_inline_comment(finding: Finding) -> str:
    badge = _BADGE[finding.severity]
    body = [
        f"{badge} **{finding.severity.capitalize()} · {finding.category}**: {_one_line(finding.title)}",
        "",
        _clip(sanitize(finding.impact), MAX_IMPACT_CHARS),
    ]
    fix = _clip(redact_secrets(finding.proposed_fix).strip(), MAX_FIX_CHARS)
    if fix:
        body += ["", "**Proposed fix**", "", _fence(fix)]
    body += _render_suggestion(finding)
    if finding.prevent_with.strip():
        body += ["", f"**Prevent with**: {_one_line(finding.prevent_with, MAX_PREVENT_CHARS)}"]
    body += ["", f"<!-- pr-reviewer:finding={fingerprint(finding)} -->"]
    return "\n".join(body)


def _usage_line(report: ReviewReport) -> str:
    usage = report.usage
    total = usage.input_tokens + usage.output_tokens
    if report.provider == "claude-code":
        return f"{report.model or report.provider} · billed to your Claude plan or API key"
    cost = estimate_cost(report.model, usage)
    price = f"~${cost:.3f}" if cost is not None else "cost unknown"
    return f"{report.model or report.provider} · {total:,} tokens · {price}"


def _path(path: str) -> str:
    """Render a path the pull request author chose as one inert table or list cell."""
    flat = _CONTROL.sub("?", path).replace("`", "'").replace("|", "\\|")
    return "`" + _clip(sanitize(flat), MAX_TITLE_CHARS) + "`"


def _findings_table(findings: list[Finding]) -> list[str]:
    rows = ["| Severity | Location | Problem |", "| --- | --- | --- |"]
    for finding in findings:
        title = _one_line(finding.title).replace("|", "\\|")
        span = f"{finding.line}-{finding.end_line}" if finding.end_line and finding.end_line > finding.line else str(finding.line)
        rows.append(f"| {_BADGE[finding.severity]} {finding.severity} | {_path(f'{finding.file}:{span}')} | {title} |")
    return rows


def _file_list(paths: list[str], reason: str) -> list[str]:
    rows = [f"- {_path(path)} ({reason})" for path in paths[:MAX_OMITTED_ROWS]]
    if len(paths) > len(rows):
        rows.append(f"- and {len(paths) - len(rows)} more")
    return ["", f"<details><summary>{len(paths)} file(s) failed</summary>", "", *rows, "", "</details>"]


def _omitted_section(bundle: DiffBundle) -> list[str]:
    if not bundle.omitted:
        return []
    rows = [f"- {_path(item.path)} ({item.reason})" for item in bundle.omitted[:MAX_OMITTED_ROWS]]
    hidden = len(bundle.omitted) - len(rows)
    if hidden:
        rows.append(f"- and {hidden} more")
    return [
        "",
        f"<details><summary>{len(bundle.omitted)} file(s) not reviewed</summary>",
        "",
        *rows,
        "",
        "</details>",
    ]


def _label(text: str) -> str:
    flat = " ".join(_LABEL_UNSAFE.sub(" ", redact_secrets(text).replace("@", " ")).split())
    return _clip(flat, MAX_LABEL_CHARS)


def _cut_at_word(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    head = text[: limit - 1]
    return (head.rsplit(" ", 1)[0] if " " in head else head).rstrip(" ,.:") + "…"


def common_folder(names: list[str]) -> str:
    """The folders every area shares, leaving each area at least one folder of its own."""
    if len(names) < 2 or ROOT in names or OTHER in names:
        return ""
    parts = [name.split("/") for name in names]
    shared: list[str] = []
    for column in zip(*parts, strict=False):
        if len(set(column)) != 1 or any(len(p) <= len(shared) + 1 for p in parts):
            break
        shared.append(column[0])
    return "/".join(shared)


def _area_title(name: str, prefix: str) -> str:
    if name in (ROOT, OTHER):
        return name
    return f"{_label(name[len(prefix) + 1:] if prefix else name)}/"


def _diagram(change_map: ChangeMap, prefix: str) -> list[str]:
    """A Mermaid flowchart written by this tool; only sanitized label text comes from the model."""
    direction = "LR" if len(change_map.areas) <= MAX_SIDE_BY_SIDE else "TD"
    lines = ["```mermaid", f"flowchart {direction}"]
    for number, area in enumerate(change_map.areas, start=1):
        label = f"<b>{_area_title(area.name, prefix)}</b><br/>+{area.added} -{area.deleted}"
        what = _cut_at_word(_label(area.what), MAX_WHAT_CHARS)
        lines.append(f'  a{number}["{label}<br/>{what}"]' if what else f'  a{number}["{label}"]')
    lines += [f"  a{source + 1} --> a{target + 1}" for source, target in change_map.links]
    used = {area.severity or "clean" for area in change_map.areas}
    lines += [f"  classDef {name} {style}" for name, style in _CLASS_STYLES.items() if name in used]
    for number, area in enumerate(change_map.areas, start=1):
        lines.append(f"  class a{number} {area.severity or 'clean'}")
    return [*lines, "```"]


def _what_changed(outcome: ReviewOutcome) -> list[str]:
    report = outcome.report
    if report.status == "failed" or report.summary is None:
        return []
    change_map = build_change_map(outcome.bundle, report.summary, outcome.selection.kept)
    overview = _clip(" ".join(sanitize(change_map.overview).replace("`", "'").split()), MAX_OVERVIEW_CHARS)
    lines = ["### What changed", ""]
    if overview:
        lines += [overview, ""]
    if len(change_map.areas) > 1:
        prefix = common_folder([area.name for area in change_map.areas])
        where = f" under `{_label(prefix)}/`" if prefix else ""
        note = f"<sub>Changed areas{where}, colored by their most severe finding.</sub>"
        lines += [*_diagram(change_map, prefix), "", note, ""]
    return lines if len(lines) > 2 else []


def _pr_health_section(outcome: ReviewOutcome) -> list[str]:
    if outcome.pr_health is None or not outcome.pr_health.warnings:
        return []
    bullets = [f"- ⚠️ {sanitize(warning)}" for warning in outcome.pr_health.warnings]
    return ["### PR health", "", *bullets, ""]


def format_summary(outcome: ReviewOutcome) -> str:
    report, bundle, selection = outcome.report, outcome.bundle, outcome.selection
    lines = [SUMMARY_MARKER, "## AI review", "", *_what_changed(outcome), *_pr_health_section(outcome)]
    if len(lines) > 3:
        lines += ["### Findings", ""]

    if report.status == "partial":
        reason = _one_line(report.error) or "unknown error"
        lines += [f"⚠️ {len(report.unreviewed)} file(s) could not be reviewed: `{reason}`", ""]
    if outcome.incremental is not None and report.status != "failed":
        inc = outcome.incremental
        lines += [
            f"**Since last review**: ✅ {inc.resolved} resolved · ⚠️ {inc.still_open} still open · 🆕 {inc.new} new",
            "",
        ]
    if report.status == "failed":
        lines.append(f"⚠️ The review could not finish: `{_one_line(report.error) or 'unknown error'}`")
    elif not bundle.files:
        lines.append("Nothing was reviewed: no file in this pull request could be included.")
    elif not selection.kept:
        lines.append("✅ No problems found in the reviewed code." if report.status == "ok" else "No problems found in the files that were reviewed.")
    else:
        lines += _findings_table(selection.kept)
        lines.append("")
        if outcome.inline_rejected and outcome.inline_posted:
            lines.append(
                f"{outcome.inline_posted} new inline comment(s) posted; remaining finding(s) could not be attached inline and are listed above."
            )
        elif outcome.inline_rejected:
            lines.append("GitHub rejected the inline comments, so the findings are listed only here.")
        elif outcome.inline_posted:
            lines.append(f"{outcome.inline_posted} new inline comment(s) posted.")
        if outcome.already_posted:
            lines.append(f"{outcome.already_posted} finding(s) already posted in an earlier run.")

    hidden = selection.outside_diff + selection.filtered + selection.over_limit
    if hidden:
        lines += [
            "",
            f"{hidden} finding(s) not shown: {selection.outside_diff} outside the diff, "
            f"{selection.filtered} below the thresholds, {selection.over_limit} over the limit.",
        ]
    lines += _file_list(report.unreviewed, "failed") if report.status == "partial" else []
    lines += _omitted_section(bundle)
    lines += ["", f"<sub>{_usage_line(report)} · commit {bundle.head[:7]} · comment `/review` to run again</sub>"]
    return _clip("\n".join(lines), MAX_COMMENT_CHARS)
