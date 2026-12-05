#!/usr/bin/env python3
"""Maintains a rolling mistake ledger at context/memory/mistakes.md.

Stdlib-only CLI for logging recurring mistakes, deduplicating open patterns,
flagging patterns that occur 2+ times for promotion into automated checks,
and resolving patterns once automated.

Usage:
    python3 log_mistake.py add --pattern <slug> --what <text> \
        --caught-by <source> --check <prevention> [--repo <dir>] [--date YYYY-MM-DD]
    python3 log_mistake.py resolve --id <M-NN> --check-ref <ref> [--repo <dir>]
    python3 log_mistake.py list [--open] [--promote] [--json] [--repo <dir>]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

LEDGER_REL = Path("context/memory/mistakes.md")
MAX_LINES = 80
CAUGHT_BY_CHOICES = ("human", "qa", "compliance", "critic", "ci", "hook", "pr-review")

HEADER_LINES = [
    "# Mistake Ledger",
    "",
    "_Rolling ledger (<= 80 lines). Open patterns with Count >= 2 are marked `open (PROMOTE)`._",
    "",
    "| ID | Date | Pattern | What happened | Caught by | Prevention check | Count | Status |",
    "| :--- | :--- | :--- | :--- | :--- | :--- | ---: | :--- |",
]

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ID_RE = re.compile(r"^M-(\d+)$")
_FALLBACK_SECRET_PATTERNS = [
    ("stripe-key", re.compile(r"sk_live_[0-9a-zA-Z]{24}")),
    ("aws-akid", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("aws-secret", re.compile(r"(?i)aws_secret_access_key\s*[:=]\s*['\"][0-9a-zA-Z/+=]{40}['\"]")),
    ("openai-key", re.compile(r"sk-[0-9a-zA-Z]{48}")),
    ("google-api-key", re.compile(r"AIza[0-9A-Za-z\-_]{35}")),
    ("private-key-block", re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----")),
    ("slack-webhook", re.compile(r"https://hooks\.slack\.com/services/T[0-9A-Za-z_]+/B[0-9A-Za-z_]+/[0-9A-Za-z_]+")),
    ("bearer-token", re.compile(r"(?i)bearer\s+[0-9a-zA-Z._\-]{20,}")),
    (
        "generic-secret",
        re.compile(r"(?i)(api[_-]?key|secret|passwd|password|token|credential)s?\s*[:=]\s*['\"][0-9a-zA-Z_\-./+=]{16,}['\"]"),
    ),
]


def _load_common_redactor():
    script_dir = str(Path(__file__).resolve().parent)
    if script_dir not in sys.path:
        sys.path.insert(0, script_dir)
    try:
        import context_common  # type: ignore[import-not-found]
    except ImportError:
        return None
    return getattr(context_common, "redact_text", None) or getattr(context_common, "redact", None)


_COMMON_REDACT = _load_common_redactor()


def redact(text: str) -> str:
    """Redact credentials using sibling context_common or standalone regex fallback."""
    if _COMMON_REDACT is not None:
        result = _COMMON_REDACT(text)
        return result[0] if isinstance(result, tuple) else str(result)
    redacted = text
    for name, rx in _FALLBACK_SECRET_PATTERNS:
        redacted = rx.sub(f"«REDACTED:{name}»", redacted)
    return redacted


def normalize_pattern(raw: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", raw.strip().lower()).strip("-")


def sanitize_cell(text: str) -> str:
    collapsed = re.sub(r"\s+", " ", text.strip())
    return collapsed.replace("|", r"\|")


def unescape_cell(text: str) -> str:
    return text.strip().replace(r"\|", "|")


def split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]
    return [unescape_cell(cell) for cell in re.split(r"(?<!\\)\|", stripped)]


@dataclass
class MistakeRow:
    id: str
    date: str
    pattern: str
    what: str
    caught_by: str
    check: str
    count: int
    status: str

    def is_open(self) -> bool:
        return self.status.startswith("open")

    def is_automated(self) -> bool:
        return self.status.startswith("automated")

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "date": self.date,
            "pattern": self.pattern,
            "what": self.what,
            "caught_by": self.caught_by,
            "check": self.check,
            "count": self.count,
            "status": self.status,
        }

    def to_markdown_row(self) -> str:
        cells = [
            sanitize_cell(self.id),
            sanitize_cell(self.date),
            sanitize_cell(self.pattern),
            sanitize_cell(self.what),
            sanitize_cell(self.caught_by),
            sanitize_cell(self.check),
            str(self.count),
            sanitize_cell(self.status),
        ]
        return "| " + " | ".join(cells) + " |"


def ledger_path(repo: str) -> Path:
    return Path(repo).resolve() / LEDGER_REL


def load_rows(path: Path) -> list[MistakeRow]:
    if not path.is_file():
        return []
    rows: list[MistakeRow] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = split_table_row(line)
        if len(cells) != 8 or not _ID_RE.match(cells[0]):
            continue
        try:
            count = int(cells[6])
        except ValueError:
            count = 1
        rows.append(
            MistakeRow(
                id=cells[0],
                date=cells[1],
                pattern=cells[2],
                what=cells[3],
                caught_by=cells[4],
                check=cells[5],
                count=count,
                status=cells[7],
            )
        )
    return rows


def next_mistake_id(rows: list[MistakeRow]) -> str:
    highest = 0
    for row in rows:
        match = _ID_RE.match(row.id)
        if match:
            highest = max(highest, int(match.group(1)))
    return f"M-{highest + 1:02d}"


def trim_rows_to_cap(rows: list[MistakeRow], max_rows: int) -> list[MistakeRow]:
    kept = list(rows)
    while len(kept) > max_rows:
        drop_idx = next((i for i, r in enumerate(kept) if r.is_automated()), None)
        if drop_idx is None:
            drop_idx = next((i for i, r in enumerate(kept) if r.is_open() and r.count < 2), None)
        if drop_idx is None:
            drop_idx = 0
        kept.pop(drop_idx)
    return kept


def save_rows(path: Path, rows: list[MistakeRow]) -> None:
    max_rows = MAX_LINES - len(HEADER_LINES)
    trimmed = trim_rows_to_cap(rows, max_rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = list(HEADER_LINES) + [row.to_markdown_row() for row in trimmed]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_add(args: argparse.Namespace) -> int:
    pattern = normalize_pattern(args.pattern)
    if not pattern:
        print("Error: --pattern must contain alphanumeric characters.", file=sys.stderr)
        return 2

    date_str = args.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if not _DATE_RE.match(date_str):
        print(f"Error: invalid --date '{date_str}' (expected YYYY-MM-DD).", file=sys.stderr)
        return 2

    what = redact(args.what).strip()
    check = redact(args.check).strip()
    path = ledger_path(args.repo)
    rows = load_rows(path)

    existing = next((r for r in rows if r.is_open() and normalize_pattern(r.pattern) == pattern), None)
    if existing is not None:
        existing.count += 1
        existing.date = date_str
        if what:
            existing.what = what
        if check:
            existing.check = check
        if args.caught_by:
            existing.caught_by = args.caught_by
        if existing.count >= 2:
            existing.status = "open (PROMOTE)"
        save_rows(path, rows)
        if existing.count >= 2:
            print(
                f"[PROMOTE TO CHECK] Pattern '{existing.pattern}' occurred "
                f"{existing.count} times -> automate: {existing.check}"
            )
        else:
            print(f"Updated {existing.id} ({existing.pattern}, count={existing.count})")
        return 0

    new_row = MistakeRow(
        id=next_mistake_id(rows),
        date=date_str,
        pattern=pattern,
        what=what,
        caught_by=args.caught_by,
        check=check,
        count=1,
        status="open",
    )
    rows.append(new_row)
    save_rows(path, rows)
    print(f"Logged {new_row.id} ({new_row.pattern})")
    return 0


def cmd_resolve(args: argparse.Namespace) -> int:
    path = ledger_path(args.repo)
    rows = load_rows(path)
    target_id = args.id.strip().upper()
    match = next((r for r in rows if r.id.upper() == target_id), None)
    if match is None:
        print(f"Error: mistake ID '{args.id}' not found in {LEDGER_REL}.", file=sys.stderr)
        return 1

    check_ref = redact(args.check_ref).strip()
    match.status = f"automated ({check_ref})"
    save_rows(path, rows)
    print(f"Resolved {match.id} -> {match.status}")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    path = ledger_path(args.repo)
    rows = load_rows(path)
    if args.open:
        rows = [r for r in rows if r.is_open()]
    if args.promote:
        rows = [r for r in rows if r.is_open() and r.count >= 2]

    if args.json:
        print(json.dumps([r.to_dict() for r in rows], indent=2))
        return 0
    if not rows:
        print("No mistakes logged.")
        return 0

    print(HEADER_LINES[4])
    print(HEADER_LINES[5])
    for row in rows:
        print(row.to_markdown_row())
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage the context/memory/mistakes.md rolling ledger.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    add_p = subparsers.add_parser("add", help="Log a new mistake or increment an existing open pattern.")
    add_p.add_argument("--pattern", required=True, help="Short normalized pattern slug.")
    add_p.add_argument("--what", required=True, help="Concise description of what happened.")
    add_p.add_argument("--caught-by", required=True, choices=CAUGHT_BY_CHOICES, help="Who caught the mistake.")
    add_p.add_argument("--check", required=True, help="Deterministic prevention check to apply.")
    add_p.add_argument("--repo", default=".", help="Repository root directory (default: .).")
    add_p.add_argument("--date", default=None, help="Date in YYYY-MM-DD format (default: today UTC).")
    add_p.set_defaults(func=cmd_add)

    res_p = subparsers.add_parser("resolve", help="Mark a mistake row as automated.")
    res_p.add_argument("--id", required=True, help="Mistake ID (e.g. M-01).")
    res_p.add_argument("--check-ref", required=True, help="Path or rule name implementing the automated check.")
    res_p.add_argument("--repo", default=".", help="Repository root directory (default: .).")
    res_p.set_defaults(func=cmd_resolve)

    list_p = subparsers.add_parser("list", help="List logged mistakes.")
    list_p.add_argument("--open", action="store_true", help="Show only open rows.")
    list_p.add_argument("--promote", action="store_true", help="Show only open rows with Count >= 2.")
    list_p.add_argument("--json", action="store_true", help="Output rows as JSON.")
    list_p.add_argument("--repo", default=".", help="Repository root directory (default: .).")
    list_p.set_defaults(func=cmd_list)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
