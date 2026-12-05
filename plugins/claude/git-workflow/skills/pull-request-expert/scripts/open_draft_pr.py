#!/usr/bin/env python3
"""Deterministic Draft PR automation with 20-30 file guardrails and Diff-Truth body generation."""

import argparse
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Optional

PROTECTED_BRANCHES = frozenset({"main", "master", "develop", "dev"})
MAX_BODY_LINES = 40
TARGET_SPLIT_SIZE = 25


def _run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True)


def get_current_branch(repo: Path) -> str:
    res = _run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo)
    if res.returncode != 0:
        raise RuntimeError(f"Unable to determine git branch: {res.stderr.strip()}")
    return res.stdout.strip()


def get_latest_commit_subject(repo: Path) -> str:
    res = _run_cmd(["git", "log", "-n", "1", "--pretty=format:%s"], cwd=repo)
    if res.returncode != 0 or not res.stdout.strip():
        return "chore: draft pull request"
    return res.stdout.strip()


def get_changed_files(repo: Path, base: str) -> list[str]:
    res = _run_cmd(["git", "diff", "--name-only", f"{base}...HEAD"], cwd=repo)
    if res.returncode != 0:
        raise RuntimeError(f"git diff failed against '{base}': {res.stderr.strip()}")
    return [line.strip() for line in res.stdout.splitlines() if line.strip()]


def get_diff_stat(repo: Path, base: str) -> list[str]:
    res = _run_cmd(["git", "diff", "--stat", f"{base}...HEAD"], cwd=repo)
    if res.returncode != 0:
        return []
    return [line.rstrip() for line in res.stdout.splitlines() if line.strip()]


def build_split_plan(changed_files: list[str], max_per_pr: int = TARGET_SPLIT_SIZE) -> list[dict]:
    """Group changed files by top-level directory into <= max_per_pr PR batches."""
    by_dir: dict[str, list[str]] = defaultdict(list)
    for file_path in sorted(changed_files):
        parts = Path(file_path).parts
        top_dir = parts[0] if len(parts) > 1 else "(root)"
        by_dir[top_dir].append(file_path)

    chunks: list[tuple[str, list[str]]] = []
    for top_dir in sorted(by_dir):
        files = by_dir[top_dir]
        if len(files) <= max_per_pr:
            chunks.append((top_dir, files))
        else:
            for idx in range(0, len(files), max_per_pr):
                part = (idx // max_per_pr) + 1
                chunks.append((f"{top_dir} (part {part})", files[idx : idx + max_per_pr]))

    chunks.sort(key=lambda item: (-len(item[1]), item[0]))
    plan: list[dict] = []
    for label, files in chunks:
        placed = False
        for bucket in plan:
            if bucket["count"] + len(files) <= max_per_pr:
                bucket["modules"][label] = len(files)
                bucket["files"].extend(files)
                bucket["count"] += len(files)
                placed = True
                break
        if not placed:
            plan.append(
                {
                    "name": f"PR-{len(plan) + 1}",
                    "modules": {label: len(files)},
                    "files": list(files),
                    "count": len(files),
                }
            )
    return plan


def format_split_plan(plan: list[dict], total_files: int, max_files: int) -> str:
    lines = [
        f"ERROR: {total_files} files changed exceeds max of {max_files} files.",
        f"Split Plan (<= {TARGET_SPLIT_SIZE} files per PR):",
    ]
    for bucket in plan:
        mods = ", ".join(f"{mod} ({cnt})" for mod, cnt in sorted(bucket["modules"].items()))
        lines.append(f"  - {bucket['name']}: {bucket['count']} files -> {mods}")
    lines.append("Pass --allow-oversized \"<reason>\" only if this change cannot be split.")
    return "\n".join(lines)


def detect_feature_dir(repo: Path, branch: str, explicit_dir: Optional[str]) -> Optional[Path]:
    if explicit_dir:
        candidate = Path(explicit_dir)
        if not candidate.is_absolute():
            candidate = repo / candidate
        return candidate if candidate.is_dir() else None

    slug = branch.split("/", 1)[1] if "/" in branch else branch
    candidate = repo / "docs" / slug
    return candidate if candidate.is_dir() else None


def extract_handoff_decisions(feature_dir: Optional[Path], limit: int = 5) -> list[str]:
    if feature_dir is None:
        return []
    handoff_dir = feature_dir / "handoff"
    if not handoff_dir.is_dir():
        return []

    decisions: list[str] = []
    seen: set[str] = set()
    for md_file in sorted(handoff_dir.glob("*.md")):
        in_decisions_section = False
        for raw_line in md_file.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = raw_line.strip()
            if not stripped:
                continue
            if re.match(r"^#{1,6}\s+", stripped):
                in_decisions_section = "decision" in stripped.lower()
                continue
            cleaned = re.sub(r"^[-*]\s+", "", stripped)
            if in_decisions_section or re.match(r"^(?:\*\*)?decisions?(?:\*\*)?:", cleaned, re.IGNORECASE):
                cleaned = re.sub(r"^(?:\*\*)?decisions?(?:\*\*)?:\s*", "", cleaned, flags=re.IGNORECASE).strip()
                if cleaned and cleaned not in seen:
                    seen.add(cleaned)
                    decisions.append(cleaned[:140])
                    if len(decisions) >= limit:
                        return decisions
    return decisions


def build_pr_body(
    repo: Path,
    base: str,
    feature_dir: Optional[Path] = None,
    allow_oversized: Optional[str] = None,
) -> str:
    """Build a concise <= 40-line Diff-Truth PR description."""
    subject = " ".join(get_latest_commit_subject(repo).splitlines()).strip()
    stat_lines = get_diff_stat(repo, base)
    decisions = extract_handoff_decisions(feature_dir)

    test_matrix_rel: Optional[str] = None
    if feature_dir is not None and (feature_dir / "test-matrix.md").is_file():
        try:
            test_matrix_rel = (feature_dir / "test-matrix.md").resolve().relative_to(repo.resolve()).as_posix()
        except ValueError:
            test_matrix_rel = (feature_dir / "test-matrix.md").as_posix()

    header_lines = ["## Summary", f"- {subject}"]
    if allow_oversized:
        safe_reason = " ".join(allow_oversized.splitlines()).strip()
        header_lines.append(f"- Oversized Override: {safe_reason}")

    decision_lines: list[str] = []
    if decisions:
        decision_lines.append("")
        decision_lines.append("## Decisions")
        for item in decisions:
            decision_lines.append(f"- {item}")

    footer_lines = ["", "## Completion Proof"]
    if test_matrix_rel:
        footer_lines.append(f"- Test Matrix: [{test_matrix_rel}]({test_matrix_rel})")
    else:
        footer_lines.append("- Test Matrix: n/a (attach scoped test command and exit code)")
    footer_lines.append("- Status: pr-draft (human merge required)")

    # Reserve exact line budget for Diff-Truth stat block (heading + 2 code fences + blank line = 4)
    fixed_count = len(header_lines) + len(decision_lines) + len(footer_lines) + 4
    available_for_stat = max(1, MAX_BODY_LINES - fixed_count)

    # Trim decisions if still tight
    while fixed_count + 1 > MAX_BODY_LINES and len(decision_lines) > 3:
        decision_lines.pop()
        fixed_count = len(header_lines) + len(decision_lines) + len(footer_lines) + 4
        available_for_stat = max(1, MAX_BODY_LINES - fixed_count)

    if len(stat_lines) > available_for_stat:
        if available_for_stat >= 3:
            omitted = len(stat_lines) - (available_for_stat - 2)
            trimmed_stat = stat_lines[: available_for_stat - 2] + [f"... ({omitted} more files)", stat_lines[-1]]
        else:
            trimmed_stat = [stat_lines[-1]] if stat_lines else ["(no diff stat)"]
    else:
        trimmed_stat = stat_lines or ["(no diff stat)"]

    diff_block = ["", "## Diff-Truth", "```text", *trimmed_stat, "```"]
    body_lines = header_lines + diff_block + decision_lines + footer_lines
    return "\n".join(body_lines[:MAX_BODY_LINES])


def check_gh_auth(repo: Path) -> tuple[bool, str]:
    try:
        res = _run_cmd(["gh", "auth", "status"], cwd=repo)
    except (FileNotFoundError, OSError) as exc:
        return False, str(exc)
    if res.returncode != 0:
        detail = (res.stderr or res.stdout).strip() or "gh auth status returned non-zero"
        return False, detail
    return True, ""


def find_existing_pr(repo: Path, branch: str) -> Optional[dict]:
    res = _run_cmd(
        ["gh", "pr", "list", "--head", branch, "--state", "open", "--json", "number,url"],
        cwd=repo,
    )
    if res.returncode != 0 or not res.stdout.strip():
        return None
    try:
        items = json.loads(res.stdout)
    except json.JSONDecodeError:
        return None
    if isinstance(items, list) and items:
        return items[0]
    return None


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Open or update a concise Draft PR with 20-30 file guardrails."
    )
    parser.add_argument("--repo", default=".", help="Path to git repository (default: .).")
    parser.add_argument("--base", default="main", help="Base branch/ref (default: main).")
    parser.add_argument("--title", default=None, help="PR title (defaults to latest commit subject).")
    parser.add_argument("--feature-dir", default=None, help="Feature docs directory (auto-detected if omitted).")
    parser.add_argument("--warn-files", type=int, default=20, help="Warning threshold (default: 20).")
    parser.add_argument("--max-files", type=int, default=30, help="Maximum allowed files without override (default: 30).")
    parser.add_argument("--allow-oversized", default=None, help="Explicit reason to allow > max-files.")
    parser.add_argument("--dry-run", action="store_true", help="Print PR payload without pushing or calling gh (default).")
    parser.add_argument("--create", action="store_true", help="Push branch and create/update Draft PR via gh.")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    repo = Path(args.repo).resolve()

    try:
        branch = get_current_branch(repo)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if branch in PROTECTED_BRANCHES or branch == "HEAD":
        print(
            f"ERROR: Refusing to open PR from protected or detached branch '{branch}'.\n"
            "Fix: create a feature branch first, e.g. `git checkout -b feat/<slug>`.",
            file=sys.stderr,
        )
        return 1

    try:
        changed_files = get_changed_files(repo, args.base)
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    count = len(changed_files)
    if count == 0:
        print(f"ERROR: No changes vs {args.base}. Commit changes before opening a Draft PR.", file=sys.stderr)
        return 1

    if count > args.max_files and not args.allow_oversized:
        plan = build_split_plan(changed_files, max_per_pr=TARGET_SPLIT_SIZE)
        print(format_split_plan(plan, total_files=count, max_files=args.max_files), file=sys.stderr)
        return 1

    if args.warn_files < count <= args.max_files:
        print(f"WARN: {count} files changed (target window {args.warn_files}-{args.max_files}).")

    title = args.title or get_latest_commit_subject(repo)
    feature_dir = detect_feature_dir(repo, branch, args.feature_dir)
    body = build_pr_body(repo, args.base, feature_dir=feature_dir, allow_oversized=args.allow_oversized)

    if not args.create:
        print(f"DRY-RUN Draft PR: {title}")
        print(f"Base: {args.base} <- Head: {branch} ({count} files)")
        print("---")
        print(body)
        return 0

    gh_ok, gh_reason = check_gh_auth(repo)
    if not gh_ok:
        print(f"BLOCKED: gh CLI unavailable or not authenticated ({gh_reason}).", file=sys.stderr)
        print("Ready-to-paste PR Title & Body:")
        print(f"Title: {title}")
        print("---")
        print(body)
        return 2

    push_res = _run_cmd(["git", "push", "-u", "origin", branch], cwd=repo)
    if push_res.returncode != 0:
        print(f"ERROR: git push failed: {push_res.stderr.strip()}", file=sys.stderr)
        return 1

    existing = find_existing_pr(repo, branch)
    if existing and existing.get("number") is not None:
        pr_num = str(existing["number"])
        pr_res = _run_cmd(["gh", "pr", "edit", pr_num, "--title", title, "--body", body], cwd=repo)
    else:
        pr_res = _run_cmd(
            [
                "gh",
                "pr",
                "create",
                "--draft",
                "--base",
                args.base,
                "--head",
                branch,
                "--title",
                title,
                "--body",
                body,
            ],
            cwd=repo,
        )

    if pr_res.returncode != 0:
        print(f"ERROR: gh PR operation failed: {pr_res.stderr.strip()}", file=sys.stderr)
        return 1

    print(pr_res.stdout.strip() or f"Draft PR synced for {branch}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
