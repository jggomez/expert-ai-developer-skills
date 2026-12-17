"""Deterministic pull request health signals and incremental review tracking."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from pr_reviewer.domain.models import DiffBundle, PullRequestMeta

DEFAULT_MAX_FILES = 30
DEFAULT_MAX_CHANGED_LINES = 800

_TOKEN_RE = re.compile(r"[a-z0-9]+")

_SENSITIVE_CATEGORIES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("auth", ("auth", "oauth", "jwt", "session", "permission", "rbac")),
    ("security", ("security", "crypto", "secret", "csp", "cors")),
    ("billing", ("billing", "payment", "payments", "stripe", "checkout", "invoice")),
    ("migrations", ("migration", "migrations", "schema")),
    ("ci/infra", (".github/workflows", "terraform", "infra", "deploy", "k8s", "dockerfile")),
)

_UI_EXTENSIONS: frozenset[str] = frozenset(
    {".tsx", ".jsx", ".vue", ".svelte", ".astro", ".dart", ".css", ".scss", ".html"}
)

_VISUAL_EVIDENCE_MARKERS: tuple[str, ...] = (
    "![",
    "<img",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".mp4",
    ".mov",
    "screenshot",
    "recording",
    "evidence",
    "preview",
    "captura",
)


@dataclass(frozen=True)
class PrHealthReport:
    """Non-blocking hygiene metrics and warnings computed from a pull request diff."""

    total_files: int
    added_lines: int
    deleted_lines: int
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class IncrementalStatus:
    """Comparison between previously posted findings and the current review pass."""

    resolved: int
    still_open: int
    new: int


def _line_counts(patch: str) -> tuple[int, int]:
    added = deleted = 0
    for line in patch.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            deleted += 1
    return added, deleted


def _path_matches_keywords(path: str, keywords: tuple[str, ...]) -> bool:
    normalized = path.lower().replace("\\", "/")
    tokens = set(_TOKEN_RE.findall(normalized))
    for keyword in keywords:
        if "/" in keyword:
            if normalized == keyword or normalized.startswith(f"{keyword}/") or f"/{keyword}/" in normalized:
                return True
        elif keyword in tokens or f"{keyword}s" in tokens:
            return True
    return False


def _description_mentions_any(description: str, keywords: tuple[str, ...]) -> bool:
    for keyword in keywords:
        if re.search(rf"(?:^|[^a-z0-9]){re.escape(keyword)}", description):
            return True
    return False


def _unmentioned_sensitive_areas(paths: list[str], meta: PullRequestMeta) -> list[str]:
    description = f"{meta.title}\n{meta.body}".lower()
    unmentioned: list[str] = []
    for category, keywords in _SENSITIVE_CATEGORIES:
        if any(_path_matches_keywords(path, keywords) for path in paths) and not _description_mentions_any(
            description, keywords
        ):
            unmentioned.append(category)
    return unmentioned


def _has_ui_files(paths: list[str]) -> bool:
    return any(PurePosixPath(path).suffix.lower() in _UI_EXTENSIONS for path in paths)


def _has_visual_evidence(body: str) -> bool:
    lowered = body.lower()
    return any(marker in lowered for marker in _VISUAL_EVIDENCE_MARKERS)


def _adds_pull_request_target(bundle: DiffBundle) -> list[str]:
    flagged: list[str] = []
    for file in bundle.files:
        normalized = file.path.lower().replace("\\", "/")
        if not normalized.startswith(".github/workflows/"):
            continue
        if any(
            line.startswith("+") and not line.startswith("+++") and "pull_request_target" in line
            for line in file.patch.splitlines()
        ):
            flagged.append(file.path)
    return flagged


def assess_pr_health(
    bundle: DiffBundle,
    meta: PullRequestMeta | None = None,
    *,
    max_files: int = DEFAULT_MAX_FILES,
    max_lines: int = DEFAULT_MAX_CHANGED_LINES,
) -> PrHealthReport:
    """Evaluate PR size, sensitive-area disclosure and UI verification evidence."""
    added_lines = 0
    deleted_lines = 0
    for file in bundle.files:
        added, deleted = _line_counts(file.patch)
        added_lines += added
        deleted_lines += deleted

    paths = [file.path for file in bundle.files] + [item.path for item in bundle.omitted]
    total_files = len(paths)
    warnings: list[str] = []

    if total_files > max_files or (added_lines + deleted_lines) > max_lines:
        warnings.append(
            f"PR touches {total_files} files (+{added_lines}/-{deleted_lines} lines); "
            f"consider splitting into smaller focused PRs (<= {max_files} files) for faster, safer review."
        )

    if meta is not None and (meta.title.strip() or meta.body.strip()):
        unmentioned = _unmentioned_sensitive_areas(paths, meta)
        if unmentioned:
            warnings.append(
                f"Diff touches sensitive area(s) not mentioned in PR title/description: {', '.join(unmentioned)}."
            )

    if meta is not None and _has_ui_files(paths) and not _has_visual_evidence(meta.body):
        warnings.append(
            "UI files changed without visual evidence in the PR description; "
            "consider attaching a screenshot or brief verification note."
        )

    risky_workflows = _adds_pull_request_target(bundle)
    if risky_workflows:
        warnings.append(
            f"Workflow adds `pull_request_target` ({', '.join(risky_workflows)}); "
            "verify fork code cannot reach secrets or write tokens."
        )

    return PrHealthReport(
        total_files=total_files,
        added_lines=added_lines,
        deleted_lines=deleted_lines,
        warnings=tuple(warnings),
    )


def compute_incremental_status(
    previous_fingerprints: set[str],
    already_posted: int,
    newly_posted: int,
    *,
    is_partial: bool = False,
) -> IncrementalStatus | None:
    """Return resolved/open/new counts when this pull request was reviewed before."""
    if not previous_fingerprints or is_partial:
        return None
    return IncrementalStatus(
        resolved=max(0, len(previous_fingerprints) - already_posted),
        still_open=already_posted,
        new=newly_posted,
    )
