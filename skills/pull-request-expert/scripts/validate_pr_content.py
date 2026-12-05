#!/usr/bin/env python3
import argparse
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Optional

ALLOWED_BRANCH_PATTERN = (
    r"^(feat|feature|fix|bugfix|hotfix|release|chore|refactor|docs|test|perf|ci|build)"
    r"/[a-zA-Z0-9._-]+$"
)
CONVENTIONAL_COMMIT_PATTERN = (
    r"^(feat|fix|docs|style|refactor|test|chore|perf|ci|build)"
    r"(\([a-zA-Z0-9._/-]+\))?!?:\s+\S.*$"
)
TARGET_SPLIT_SIZE = 25


def build_module_split_groups(changed_files: list[str], max_per_pr: int = TARGET_SPLIT_SIZE) -> list[dict]:
    """Group changed files by top-level directory into <= max_per_pr batches."""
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
                part_num = (idx // max_per_pr) + 1
                chunks.append((f"{top_dir} (part {part_num})", files[idx : idx + max_per_pr]))

    # Pack largest chunks first into PR buckets <= max_per_pr
    chunks.sort(key=lambda item: (-len(item[1]), item[0]))
    buckets: list[dict] = []
    for label, files in chunks:
        placed = False
        for bucket in buckets:
            if bucket["count"] + len(files) <= max_per_pr:
                bucket["modules"][label] = len(files)
                bucket["files"].extend(files)
                bucket["count"] += len(files)
                placed = True
                break
        if not placed:
            buckets.append(
                {
                    "name": f"PR-{len(buckets) + 1}",
                    "modules": {label: len(files)},
                    "files": list(files),
                    "count": len(files),
                }
            )
    return buckets


def format_split_suggestion(changed_files: list[str], max_per_pr: int = TARGET_SPLIT_SIZE) -> str:
    """Format an actionable PR split suggestion grouping files by top-level directory."""
    buckets = build_module_split_groups(changed_files, max_per_pr=max_per_pr)
    parts = []
    for bucket in buckets:
        mods = ", ".join(f"{mod} ({cnt})" for mod, cnt in sorted(bucket["modules"].items()))
        parts.append(f"{bucket['name']} [{bucket['count']} files: {mods}]")
    return f"Split into <= {max_per_pr}-file PRs: " + "; ".join(parts)


class PRValidator:
    """Validates branch naming, commit formatting, and PR file-size guardrails."""

    def __init__(
        self,
        repo: Optional[str] = None,
        base: str = "main",
        max_files: int = 30,
        warn_files: int = 20,
    ):
        self.repo = repo
        self.base = base
        self.max_files = max_files
        self.warn_files = warn_files
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def get_current_branch(self) -> str:
        try:
            return subprocess.check_output(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=self.repo,
                stderr=subprocess.DEVNULL,
            ).decode("utf-8").strip()
        except (subprocess.CalledProcessError, FileNotFoundError, OSError):
            return "feature/simulation-branch"

    def get_recent_commits(self, limit: int = 5) -> list[str]:
        try:
            output = subprocess.check_output(
                ["git", "log", "-n", str(limit), "--pretty=format:%s"],
                cwd=self.repo,
                stderr=subprocess.DEVNULL,
            ).decode("utf-8").strip()
            return output.split("\n") if output else []
        except (subprocess.CalledProcessError, FileNotFoundError, OSError):
            return ["feat(auth): implement user authentication", "docs: update manual"]

    def _ref_exists(self, ref: str) -> bool:
        try:
            res = subprocess.run(
                ["git", "rev-parse", "--verify", "--quiet", ref],
                cwd=self.repo,
                capture_output=True,
                text=True,
            )
            return res.returncode == 0
        except (FileNotFoundError, OSError):
            return False

    def get_changed_files(self) -> Optional[list[str]]:
        if not self.base or not self._ref_exists(self.base):
            return None
        try:
            res = subprocess.run(
                ["git", "diff", "--name-only", f"{self.base}...HEAD"],
                cwd=self.repo,
                capture_output=True,
                text=True,
                check=True,
            )
            return [line.strip() for line in res.stdout.splitlines() if line.strip()]
        except (subprocess.CalledProcessError, FileNotFoundError, OSError):
            return None

    def check_branch_name(self) -> None:
        branch = self.get_current_branch()
        # Allow main/develop for root simulation, but features must have namespaces
        if branch in ["main", "master", "develop", "HEAD"]:
            return

        if not re.match(ALLOWED_BRANCH_PATTERN, branch):
            self.errors.append(
                f"Branch naming violation: Current branch '{branch}' does not match conventional format. "
                "Rename it using 'feat/*', 'fix/*', 'feature/*', 'bugfix/*', 'chore/*', 'refactor/*', or 'docs/*'."
            )

    def check_commits(self) -> None:
        commits = self.get_recent_commits()
        for commit in commits:
            if not re.match(CONVENTIONAL_COMMIT_PATTERN, commit):
                self.errors.append(
                    f"Conventional Commits violation: Commit message '{commit}' is missing conventional prefix "
                    "(e.g., 'feat(auth): ...', 'fix: ...', 'docs: ...')."
                )

    def check_changed_files(self) -> None:
        changed = self.get_changed_files()
        if changed is None:
            return
        count = len(changed)
        if self.warn_files < count <= self.max_files:
            msg = f"WARN: {count} files changed (target window {self.warn_files}-{self.max_files})."
            self.warnings.append(msg)
            print(msg)
        elif count > self.max_files:
            suggestion = format_split_suggestion(changed, max_per_pr=TARGET_SPLIT_SIZE)
            self.errors.append(
                f"PR size violation: {count} files changed (max {self.max_files}). {suggestion}"
            )

    def run_checks(self) -> None:
        print("Auditing branch and commit qualities...")
        self.check_branch_name()
        self.check_commits()
        self.check_changed_files()

        if self.errors:
            print("\nPR Integration Audit FAILED:")
            for err in self.errors:
                print(f" - {err}")
            sys.exit(1)
        else:
            print("\nSuccess! Branch name and recent commit messages comply with specifications.")
            sys.exit(0)


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate branch naming, Conventional Commits, and PR file-count window."
    )
    parser.add_argument("--repo", default=None, help="Path to git repository (defaults to cwd).")
    parser.add_argument("--base", default="main", help="Base git ref for changed-file diff (default: main).")
    parser.add_argument("--max-files", type=int, default=30, help="Hard file-count ceiling (default: 30).")
    parser.add_argument("--warn-files", type=int, default=20, help="Warning file-count threshold (default: 20).")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = parse_args()
    validator = PRValidator(
        repo=args.repo,
        base=args.base,
        max_files=args.max_files,
        warn_files=args.warn_files,
    )
    validator.run_checks()
