"""Unit tests for skills/compliance-verifier/scripts/check_scope.py."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "skills" / "compliance-verifier" / "scripts" / "check_scope.py"


def run_git(repo: Path, *args: str) -> None:
    res = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=False)
    assert res.returncode == 0, f"git {args} failed: {res.stderr}"


def init_repo(repo: Path) -> None:
    run_git(repo, "init", "-b", "main")
    run_git(repo, "config", "user.email", "test@example.com")
    run_git(repo, "config", "user.name", "Test User")
    (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
    run_git(repo, "add", "README.md")
    run_git(repo, "commit", "-m", "chore: init")
    run_git(repo, "checkout", "-b", "feat/demo")


def write_file(repo: Path, rel: str, content: str = "ok\n") -> Path:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def run_scope(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def test_all_files_in_scope_passes(tmp_path: Path) -> None:
    init_repo(tmp_path)
    write_file(
        tmp_path,
        "docs/demo/PLAN.md",
        "# Plan\n- Owned: `src/app.py`, `tests/test_app.py`\n",
    )
    write_file(tmp_path, "src/app.py", "def run(): return 1\n")
    run_git(tmp_path, "add", "docs/demo/PLAN.md", "src/app.py")
    run_git(tmp_path, "commit", "-m", "feat: add app")

    # Working tree files: declared test file + auto-allowed docs/<feature>/** and context/memory/**
    write_file(tmp_path, "tests/test_app.py", "def test_run(): assert True\n")
    write_file(tmp_path, "docs/demo/spec.md", "## Product\n")
    write_file(tmp_path, "context/memory/MEMORY.md", "# Memory\n")

    res = run_scope("--repo", str(tmp_path), "--base", "main")
    assert res.returncode == 0, res.stderr
    assert "PASS:" in res.stdout
    assert "docs/demo/PLAN.md" in res.stdout


def test_brace_glob_and_dir_prefix_matching(tmp_path: Path) -> None:
    init_repo(tmp_path)
    write_file(
        tmp_path,
        "docs/demo/PLAN.md",
        "\n".join([
            "# Plan",
            "- `plugins/{antigravity,claude}/agent.md`",
            "- `src/utils/*.py`",
            "- `lib/core/`",
            "- `pkg/**`",
        ]) + "\n",
    )
    write_file(tmp_path, "plugins/antigravity/agent.md")
    write_file(tmp_path, "plugins/claude/agent.md")
    write_file(tmp_path, "src/utils/helper.py")
    write_file(tmp_path, "lib/core/sub/mod.py")
    write_file(tmp_path, "pkg/a/b/c.txt")

    res_ok = run_scope("--repo", str(tmp_path), "--base", "main", "--strict")
    assert res_ok.returncode == 0, res_ok.stdout + res_ok.stderr
    assert "PASS:" in res_ok.stdout

    # Now add out-of-scope files that violate single-star and brace constraints
    write_file(tmp_path, "src/utils/nested/deep.py")
    write_file(tmp_path, "plugins/other/agent.md")

    res_fail = run_scope("--repo", str(tmp_path), "--base", "main", "--strict")
    assert res_fail.returncode == 1
    assert "FAIL out-of-scope: src/utils/nested/deep.py" in res_fail.stdout
    assert "FAIL out-of-scope: plugins/other/agent.md" in res_fail.stdout


def test_out_of_scope_default_advisory_mode_exits_zero(tmp_path: Path) -> None:
    init_repo(tmp_path)
    write_file(tmp_path, "docs/demo/PLAN.md", "# Plan\n- `src/app.py`\n")
    write_file(tmp_path, "src/app.py")
    write_file(tmp_path, "src/unrelated.py")

    res = run_scope("--repo", str(tmp_path), "--base", "main")
    assert res.returncode == 0
    assert (
        "WARN out-of-scope: src/unrelated.py is not declared in docs/demo/PLAN.md or handoff/*.md."
        in res.stdout
    )
    assert (
        "Fix: revert unrelated edits (`git checkout -- src/unrelated.py`) "
        "or declare it in docs/demo/PLAN.md before marking DONE."
        in res.stdout
    )


def test_out_of_scope_strict_mode_exits_one(tmp_path: Path) -> None:
    init_repo(tmp_path)
    write_file(tmp_path, "docs/demo/PLAN.md", "# Plan\n- `src/app.py`\n")
    write_file(tmp_path, "src/app.py")
    write_file(tmp_path, "src/unrelated.py")

    res = run_scope("--repo", str(tmp_path), "--base", "main", "--strict")
    assert res.returncode == 1
    assert (
        "FAIL out-of-scope: src/unrelated.py is not declared in docs/demo/PLAN.md or handoff/*.md."
        in res.stdout
    )
    assert (
        "Fix: revert unrelated edits (`git checkout -- src/unrelated.py`) "
        "or declare it in docs/demo/PLAN.md before marking DONE."
        in res.stdout
    )


def test_missing_plan_skips_with_exit_zero(tmp_path: Path) -> None:
    init_repo(tmp_path)
    write_file(tmp_path, "src/quick_fix.py")

    res = run_scope("--repo", str(tmp_path), "--base", "main", "--strict")
    assert res.returncode == 0
    assert "SKIP: no PLAN.md found (Tier 1)" in res.stdout


def test_handoff_declared_files_are_allowed(tmp_path: Path) -> None:
    init_repo(tmp_path)
    write_file(tmp_path, "docs/demo/PLAN.md", "# Plan\n- `src/a.py`\n")
    write_file(tmp_path, "docs/demo/handoff/track-1.md", "# Handoff\n- Changed: `src/b.py`\n")
    write_file(tmp_path, "src/a.py")
    write_file(tmp_path, "src/b.py")

    res = run_scope("--repo", str(tmp_path), "--base", "main", "--strict")
    assert res.returncode == 0, res.stdout + res.stderr
    assert "PASS:" in res.stdout


def test_auto_discovers_newest_plan_and_respects_explicit_plan(tmp_path: Path) -> None:
    run_git(tmp_path, "init", "-b", "main")
    run_git(tmp_path, "config", "user.email", "test@example.com")
    run_git(tmp_path, "config", "user.name", "Test User")
    old_plan = write_file(tmp_path, "docs/old-feat/PLAN.md", "# Plan\n- `src/old.py`\n")
    run_git(tmp_path, "add", "docs/old-feat/PLAN.md")
    run_git(tmp_path, "commit", "-m", "chore: old feature plan")
    run_git(tmp_path, "checkout", "-b", "feat/new-feat")

    new_plan = write_file(tmp_path, "docs/new-feat/PLAN.md", "# Plan\n- `src/new.py`\n")
    os.utime(old_plan, (1_700_000_000, 1_700_000_000))
    os.utime(new_plan, (1_800_000_000, 1_800_000_000))

    write_file(tmp_path, "src/new.py")

    auto_res = run_scope("--repo", str(tmp_path), "--base", "main", "--strict")
    assert auto_res.returncode == 0, auto_res.stdout + auto_res.stderr
    assert "docs/new-feat/PLAN.md" in auto_res.stdout

    explicit_res = run_scope(
        "--repo", str(tmp_path), "--base", "main", "--plan", "docs/old-feat/PLAN.md", "--strict"
    )
    assert explicit_res.returncode == 1
    assert "FAIL out-of-scope: src/new.py" in explicit_res.stdout


def test_forbidden_lines_in_plan_not_treated_as_declared_scope(tmp_path: Path) -> None:
    init_repo(tmp_path)
    write_file(
        tmp_path,
        "docs/demo/PLAN.md",
        "# Plan\n- Owned: `src/app.py`\n- Forbidden: `plugins/**`\n",
    )
    write_file(tmp_path, "src/app.py")
    write_file(tmp_path, "plugins/foo.md")

    res = run_scope("--repo", str(tmp_path), "--base", "main", "--strict")
    assert res.returncode == 1
    assert "FAIL out-of-scope: plugins/foo.md" in res.stdout
