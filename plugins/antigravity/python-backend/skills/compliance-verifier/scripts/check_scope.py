#!/usr/bin/env python3
"""Checks whether changed files stay within the scope declared in PLAN.md and handoff/*.md.

Compares committed changes (`git diff --name-only <base>...HEAD`) plus working tree
modifications and untracked files (`git status --porcelain`) against file paths,
directory prefixes, globs, and brace patterns extracted from `docs/<feature-name>/PLAN.md`
and `docs/<feature-name>/handoff/*.md`.

Always auto-allows `docs/<feature-name>/**` and `context/memory/**`.
Runs in advisory mode (`WARN`, exit 0) by default; pass `--strict` to fail (`FAIL`, exit 1).

Usage:
    python3 check_scope.py --repo . --base main
    python3 check_scope.py --repo . --base main --plan docs/feat/PLAN.md --strict
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

_EXCLUDED_LINE_RE = re.compile(
    r"^\s*(?:[-*+]\s*)?(?:\*\*|__)?(?:forbidden|out\s+of\s+scope|excluded|do\s+not\s+touch|not\s+in\s+scope)(?:\*\*|__)?\s*:",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"https?://\S+")
_CODE_SPAN_RE = re.compile(r"`([^`]+)`")
_MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
_BRACE_GROUP_RE = re.compile(r"\{([^{}]*,[^{}]*)\}")
_EXT_WITH_LETTER_RE = re.compile(r"\.[A-Za-z0-9*?{},]*[A-Za-z][A-Za-z0-9*?{},]*$")
_PATH_CHARS_RE = re.compile(r"^[A-Za-z0-9._*?{}/,-]+$")
_KNOWN_ROOT_FILES = {"Makefile", "Dockerfile", "LICENSE", "Procfile", "Gemfile", "Rakefile", "Jenkinsfile"}
_ABBREVIATIONS = {"e.g", "i.e", "a.m", "p.m", "etc", "vs"}


def normalize_rel_path(raw: str) -> str:
    cleaned = raw.replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def discover_plan(repo: Path, explicit_plan: str | None) -> Path | None:
    if explicit_plan:
        candidate = Path(explicit_plan)
        if not candidate.is_absolute():
            candidate = repo / candidate
        return candidate.resolve() if candidate.is_file() else None

    docs_dir = repo / "docs"
    if not docs_dir.is_dir():
        return None
    plans = [p for p in docs_dir.glob("*/PLAN.md") if p.is_file()]
    if not plans:
        return None
    plans.sort(key=lambda p: (p.stat().st_mtime, p.as_posix()), reverse=True)
    return plans[0].resolve()


def _run_git(repo: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def git_changed_files(repo: Path, base: str) -> list[str]:
    changed: set[str] = set()

    verify = _run_git(repo, ["rev-parse", "--verify", "--quiet", base])
    if verify.returncode == 0:
        diff = _run_git(repo, ["diff", "--name-only", "-z", f"{base}...HEAD"])
        if diff.returncode == 0 and diff.stdout:
            for item in diff.stdout.split("\0"):
                norm = normalize_rel_path(item)
                if norm:
                    changed.add(norm)

    status = _run_git(repo, ["status", "--porcelain", "-uall", "-z"])
    if status.returncode == 0 and status.stdout:
        tokens = status.stdout.split("\0")
        idx = 0
        while idx < len(tokens):
            entry = tokens[idx]
            idx += 1
            if len(entry) < 4:
                continue
            xy = entry[:2]
            path = normalize_rel_path(entry[3:])
            if path:
                changed.add(path)
            if xy[0] in ("R", "C") or xy[1] in ("R", "C"):
                # Next NUL-terminated token is the original source path for rename/copy.
                if idx < len(tokens):
                    idx += 1

    return sorted(changed)


def expand_braces(pattern: str, limit: int = 256) -> list[str]:
    results = [pattern]
    while len(results) < limit:
        next_results: list[str] = []
        expanded_any = False
        for item in results:
            match = _BRACE_GROUP_RE.search(item)
            if not match:
                next_results.append(item)
                continue
            expanded_any = True
            prefix = item[: match.start()]
            suffix = item[match.end() :]
            for option in match.group(1).split(","):
                next_results.append(f"{prefix}{option.strip()}{suffix}")
                if len(next_results) >= limit:
                    break
            if len(next_results) >= limit:
                break
        results = next_results
        if not expanded_any:
            break
    return results


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    norm = normalize_rel_path(pattern)
    if norm.endswith("/"):
        return re.compile("^" + re.escape(norm) + ".+$")

    parts: list[str] = ["^"]
    idx = 0
    length = len(norm)
    while idx < length:
        if norm.startswith("**/", idx):
            parts.append("(?:.*/)?")
            idx += 3
        elif norm[idx:] == "/**":
            parts.append("/.*")
            idx += 3
        elif norm.startswith("**", idx):
            parts.append(".*")
            idx += 2
        elif norm[idx] == "*":
            parts.append("[^/]*")
            idx += 1
        elif norm[idx] == "?":
            parts.append("[^/]")
            idx += 1
        else:
            parts.append(re.escape(norm[idx]))
            idx += 1
    parts.append("$")
    return re.compile("".join(parts))


def _split_brace_aware(text: str) -> list[str]:
    tokens: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in text:
        if ch == "{":
            depth += 1
            buf.append(ch)
        elif ch == "}":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif depth == 0 and (ch.isspace() or ch in ",;"):
            if buf:
                tokens.append("".join(buf))
                buf = []
        else:
            buf.append(ch)
    if buf:
        tokens.append("".join(buf))
    return tokens


def _strip_token_punctuation(token: str) -> str:
    cleaned = token.strip("\"'()[]<>:;!?|")
    return cleaned.rstrip(".,;:!?|")


def is_path_candidate(token: str, from_code_span: bool) -> bool:
    norm = normalize_rel_path(token)
    if not norm or norm.startswith("/") or norm.startswith("-"):
        return False
    if "://" in norm or ".." in norm.split("/"):
        return False
    if not _PATH_CHARS_RE.match(norm):
        return False
    if "," in norm and not ("{" in norm and "}" in norm):
        return False
    if norm.lower() in _ABBREVIATIONS:
        return False

    if "/" in norm:
        if norm.endswith("/"):
            return any(ch.isalnum() for ch in norm)
        if any(ch in norm for ch in ("*", "?")) or ("{" in norm and "," in norm and "}" in norm):
            return True
        last = norm.rsplit("/", 1)[-1]
        if _EXT_WITH_LETTER_RE.search(last):
            return True
        if from_code_span and (last in _KNOWN_ROOT_FILES or last.startswith(".")):
            return True
        return False

    if norm in _KNOWN_ROOT_FILES:
        return True
    return bool(_EXT_WITH_LETTER_RE.search(norm))


def extract_patterns_from_markdown(text: str) -> list[str]:
    patterns: list[str] = []
    seen: set[str] = set()

    def _add(raw_token: str, from_code_span: bool) -> None:
        cleaned = _strip_token_punctuation(raw_token)
        if not is_path_candidate(cleaned, from_code_span):
            return
        for expanded in expand_braces(normalize_rel_path(cleaned)):
            if expanded and expanded not in seen:
                seen.add(expanded)
                patterns.append(expanded)

    for line in text.splitlines():
        if _EXCLUDED_LINE_RE.match(line):
            continue
        sanitized = _URL_RE.sub(" ", line)

        for match in _CODE_SPAN_RE.finditer(sanitized):
            for part in _split_brace_aware(match.group(1)):
                _add(part, from_code_span=True)

        for match in _MD_LINK_RE.finditer(sanitized):
            target = match.group(1).strip().split()[0].split("#", 1)[0]
            _add(target, from_code_span=False)

        without_code = _CODE_SPAN_RE.sub(" ", sanitized)
        for part in _split_brace_aware(without_code):
            _add(part, from_code_span=False)

    return patterns


def collect_allowed_patterns(repo: Path, plan_path: Path) -> list[str]:
    allowed: list[str] = ["context/memory/**"]

    try:
        plan_rel = plan_path.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        plan_rel = ""

    plan_parts = Path(plan_rel).parts if plan_rel else ()
    if len(plan_parts) >= 3 and plan_parts[0] == "docs":
        feature_dir = Path(plan_rel).parent.as_posix()
        allowed.append(f"{feature_dir}/**")

    sources = [plan_path]
    handoff_dir = plan_path.parent / "handoff"
    if handoff_dir.is_dir():
        sources.extend(sorted(p for p in handoff_dir.glob("*.md") if p.is_file()))

    seen = set(allowed)
    for src in sources:
        for pat in extract_patterns_from_markdown(src.read_text(encoding="utf-8")):
            if pat not in seen:
                seen.add(pat)
                allowed.append(pat)

    return allowed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify changed files are within the scope declared in PLAN.md and handoff/*.md."
    )
    parser.add_argument("--repo", default=".", help="Repository root directory (default: .).")
    parser.add_argument("--base", default="main", help="Base git ref for branch diff (default: main).")
    parser.add_argument(
        "--plan",
        default=None,
        help="Path to PLAN.md (default: auto-discover newest docs/*/PLAN.md).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit 1 on out-of-scope files (default: advisory WARN with exit 0).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repo = Path(args.repo).resolve()

    plan_path = discover_plan(repo, args.plan)
    if plan_path is None:
        print("SKIP: no PLAN.md found (Tier 1)")
        return 0

    try:
        plan_rel = plan_path.relative_to(repo).as_posix()
    except ValueError:
        plan_rel = plan_path.as_posix()

    allowed_patterns = collect_allowed_patterns(repo, plan_path)
    compiled = [glob_to_regex(pat) for pat in allowed_patterns]
    changed = git_changed_files(repo, args.base)

    out_of_scope = [path for path in changed if not any(rx.match(path) for rx in compiled)]
    if not out_of_scope:
        print(f"PASS: {len(changed)} changed file(s) within declared scope ({plan_rel})")
        return 0

    level = "FAIL" if args.strict else "WARN"
    for path in out_of_scope:
        print(f"{level} out-of-scope: {path} is not declared in {plan_rel} or handoff/*.md.")
        print(
            f"  Fix: revert unrelated edits (`git checkout -- {path}`) "
            f"or declare it in {plan_rel} before marking DONE."
        )
    return 1 if args.strict else 0


if __name__ == "__main__":
    raise SystemExit(main())
