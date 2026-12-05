"""Unit tests for skills/context-capture/scripts/log_mistake.py."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "skills" / "context-capture" / "scripts" / "log_mistake.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_list_when_ledger_missing_exits_zero(tmp_path: Path) -> None:
    res = run_cli("list", "--repo", str(tmp_path))
    assert res.returncode == 0
    assert "No mistakes logged." in res.stdout

    res_json = run_cli("list", "--json", "--repo", str(tmp_path))
    assert res_json.returncode == 0
    assert json.loads(res_json.stdout) == []


def test_add_new_mistake_creates_ledger(tmp_path: Path) -> None:
    res = run_cli(
        "add",
        "--pattern", "skipped-tdd",
        "--what", "Implemented code before writing a failing test",
        "--caught-by", "qa",
        "--check", "Verify red test run before green edit",
        "--date", "2026-12-05",
        "--repo", str(tmp_path),
    )
    assert res.returncode == 0, res.stderr
    assert "[PROMOTE TO CHECK]" not in res.stdout

    ledger = tmp_path / "context" / "memory" / "mistakes.md"
    assert ledger.exists()
    text = ledger.read_text(encoding="utf-8")
    assert "| ID | Date | Pattern | What happened | Caught by | Prevention check | Count | Status |" in text
    assert "| M-01 | 2026-12-05 | skipped-tdd |" in text
    assert "| 1 | open |" in text


def test_add_duplicate_pattern_increments_count_and_promotes(tmp_path: Path) -> None:
    first = run_cli(
        "add",
        "--pattern", "skipped-tdd",
        "--what", "First miss",
        "--caught-by", "qa",
        "--check", "Run red test first",
        "--date", "2026-12-01",
        "--repo", str(tmp_path),
    )
    assert first.returncode == 0

    second = run_cli(
        "add",
        "--pattern", "Skipped TDD",
        "--what", "Second miss",
        "--caught-by", "compliance",
        "--check", "Add pre-commit test check",
        "--date", "2026-12-05",
        "--repo", str(tmp_path),
    )
    assert second.returncode == 0, second.stderr
    assert "[PROMOTE TO CHECK] Pattern 'skipped-tdd' occurred 2 times -> automate: Add pre-commit test check" in second.stdout

    rows = json.loads(run_cli("list", "--json", "--repo", str(tmp_path)).stdout)
    assert len(rows) == 1
    row = rows[0]
    assert row["id"] == "M-01"
    assert row["date"] == "2026-12-05"
    assert row["pattern"] == "skipped-tdd"
    assert row["what"] == "Second miss"
    assert row["check"] == "Add pre-commit test check"
    assert row["count"] == 2
    assert row["status"] == "open (PROMOTE)"

    third = run_cli(
        "add",
        "--pattern", "skipped_tdd",
        "--what", "Third miss",
        "--caught-by", "ci",
        "--check", "Add pre-commit test check",
        "--date", "2026-12-06",
        "--repo", str(tmp_path),
    )
    assert third.returncode == 0
    assert "[PROMOTE TO CHECK] Pattern 'skipped-tdd' occurred 3 times -> automate: Add pre-commit test check" in third.stdout


def test_add_redacts_secrets(tmp_path: Path) -> None:
    fake_openai = "sk-" + "A" * 48
    fake_aws = "AKIA" + "B" * 16
    res = run_cli(
        "add",
        "--pattern", "leaked-secret",
        "--what", f"Logged key {fake_openai} in error output",
        "--caught-by", "hook",
        "--check", f"Block {fake_aws} via scanner",
        "--date", "2026-12-05",
        "--repo", str(tmp_path),
    )
    assert res.returncode == 0, res.stderr

    ledger_text = (tmp_path / "context" / "memory" / "mistakes.md").read_text(encoding="utf-8")
    assert fake_openai not in ledger_text
    assert fake_aws not in ledger_text
    assert "REDACTED:" in ledger_text


def test_resolve_updates_status_and_errors_on_unknown_id(tmp_path: Path) -> None:
    missing_ledger = run_cli("resolve", "--id", "M-01", "--check-ref", "scripts/check.py", "--repo", str(tmp_path))
    assert missing_ledger.returncode == 1

    run_cli(
        "add",
        "--pattern", "scope-creep",
        "--what", "Edited unowned file",
        "--caught-by", "pr-review",
        "--check", "Run check_scope.py",
        "--date", "2026-12-05",
        "--repo", str(tmp_path),
    )

    bad_id = run_cli("resolve", "--id", "M-99", "--check-ref", "scripts/check.py", "--repo", str(tmp_path))
    assert bad_id.returncode == 1

    ok = run_cli(
        "resolve",
        "--id", "M-01",
        "--check-ref", "skills/compliance-verifier/scripts/check_scope.py",
        "--repo", str(tmp_path),
    )
    assert ok.returncode == 0, ok.stderr

    rows = json.loads(run_cli("list", "--json", "--repo", str(tmp_path)).stdout)
    assert rows[0]["status"] == "automated (skills/compliance-verifier/scripts/check_scope.py)"

    # Adding same pattern after automation creates a new open row M-02
    recur = run_cli(
        "add",
        "--pattern", "scope-creep",
        "--what", "Regressed scope check",
        "--caught-by", "human",
        "--check", "Tighten check_scope.py",
        "--date", "2026-12-06",
        "--repo", str(tmp_path),
    )
    assert recur.returncode == 0
    rows_after = json.loads(run_cli("list", "--json", "--repo", str(tmp_path)).stdout)
    assert [r["id"] for r in rows_after] == ["M-01", "M-02"]
    assert rows_after[1]["count"] == 1
    assert rows_after[1]["status"] == "open"


def test_list_filters_open_promote_and_json(tmp_path: Path) -> None:
    run_cli("add", "--pattern", "p-one", "--what", "w1", "--caught-by", "qa", "--check", "c1", "--repo", str(tmp_path))
    run_cli("add", "--pattern", "p-two", "--what", "w2a", "--caught-by", "qa", "--check", "c2", "--repo", str(tmp_path))
    run_cli("add", "--pattern", "p-two", "--what", "w2b", "--caught-by", "critic", "--check", "c2", "--repo", str(tmp_path))
    run_cli("add", "--pattern", "p-three", "--what", "w3", "--caught-by", "ci", "--check", "c3", "--repo", str(tmp_path))
    run_cli("resolve", "--id", "M-03", "--check-ref", "ci/lint.yml", "--repo", str(tmp_path))

    all_rows = json.loads(run_cli("list", "--json", "--repo", str(tmp_path)).stdout)
    assert len(all_rows) == 3

    open_rows = json.loads(run_cli("list", "--open", "--json", "--repo", str(tmp_path)).stdout)
    assert [r["id"] for r in open_rows] == ["M-01", "M-02"]

    promote_rows = json.loads(run_cli("list", "--promote", "--json", "--repo", str(tmp_path)).stdout)
    assert [r["id"] for r in promote_rows] == ["M-02"]
    assert promote_rows[0]["count"] == 2

    plain_promote = run_cli("list", "--promote", "--repo", str(tmp_path))
    assert plain_promote.returncode == 0
    assert "M-02" in plain_promote.stdout
    assert "M-01" not in plain_promote.stdout


def test_ledger_enforces_80_line_cap_dropping_oldest_automated_first(tmp_path: Path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("log_mistake", SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["log_mistake"] = mod
    spec.loader.exec_module(mod)

    for idx in range(1, 16):
        assert mod.main([
            "add",
            "--pattern", f"auto-pat-{idx:02d}",
            "--what", f"Old automated mistake {idx}",
            "--caught-by", "ci",
            "--check", f"check-{idx}",
            "--date", "2026-11-01",
            "--repo", str(tmp_path),
        ]) == 0
        assert mod.main([
            "resolve",
            "--id", f"M-{idx:02d}",
            "--check-ref", f"rule-{idx}",
            "--repo", str(tmp_path),
        ]) == 0

    for idx in range(16, 86):
        assert mod.main([
            "add",
            "--pattern", f"open-pat-{idx:02d}",
            "--what", f"Open mistake {idx}",
            "--caught-by", "qa",
            "--check", f"open-check-{idx}",
            "--date", "2026-12-05",
            "--repo", str(tmp_path),
        ]) == 0

    ledger = tmp_path / "context" / "memory" / "mistakes.md"
    lines = ledger.read_text(encoding="utf-8").splitlines()
    assert len(lines) <= 80

    rows = json.loads(run_cli("list", "--json", "--repo", str(tmp_path)).stdout)
    ids = {r["id"] for r in rows}
    # Oldest automated rows must have been evicted first before newer open rows.
    assert "M-01" not in ids
    assert "M-05" not in ids
    assert "M-85" in ids
