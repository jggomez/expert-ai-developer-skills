import os
import sys
import subprocess
import pytest

def test_validate_commit_msg_script(tmp_path):
    """Tests validate_commit_msg.py with valid and invalid commit messages."""
    script_path = os.path.abspath("skills/commit-expert/scripts/validate_commit_msg.py")
    assert os.path.exists(script_path), "validate_commit_msg.py missing!"
    
    # 1. Valid Conventional Commit message
    valid_file = tmp_path / "valid_commit.txt"
    valid_file.write_text("feat(auth): add google sign in support\n\nDetailed body description.", encoding="utf-8")
    
    res_valid = subprocess.run([sys.executable, script_path, str(valid_file)], capture_output=True, text=True)
    assert res_valid.returncode == 0, f"Expected 0 for valid commit, got {res_valid.returncode}. Output:\n{res_valid.stdout}\n{res_valid.stderr}"
    
    # 2. Invalid commit message (no conventional prefix)
    invalid_file = tmp_path / "invalid_commit.txt"
    invalid_file.write_text("added google sign in support", encoding="utf-8")
    
    res_invalid = subprocess.run([sys.executable, script_path, str(invalid_file)], capture_output=True, text=True)
    assert res_invalid.returncode != 0, "Expected non-zero return code for invalid commit message format!"

def test_secret_scanner_script(tmp_path):
    """Tests secret_scanner.py detection of fake API secrets."""
    script_path = os.path.abspath("skills/security-audit/scripts/secret_scanner.py")
    assert os.path.exists(script_path), "secret_scanner.py missing!"
    
    # Create clean directory
    clean_dir = tmp_path / "clean_proj"
    clean_dir.mkdir()
    (clean_dir / "app.py").write_text("def hello(): return 'world'", encoding="utf-8")
    
    res_clean = subprocess.run([sys.executable, script_path, str(clean_dir)], capture_output=True, text=True)
    assert res_clean.returncode == 0, "Expected exit code 0 for clean codebase"
    
    # Create leaked secret file
    dirty_dir = tmp_path / "dirty_proj"
    dirty_dir.mkdir()
    (dirty_dir / "config.py").write_text("AWS_SECRET_ACCESS_KEY = 'AKIA1234567890123456'", encoding="utf-8")
    
    res_dirty = subprocess.run([sys.executable, script_path, str(dirty_dir)], capture_output=True, text=True)
    assert res_dirty.returncode != 0, "Expected non-zero exit code when secrets are detected!"

def test_run_tests_script_detection(tmp_path):
    """Tests run_tests.py test suite auto-detection logic."""
    script_path = os.path.abspath("skills/refactoring-code-expert/scripts/run_tests.py")
    assert os.path.exists(script_path), "run_tests.py missing!"
    
    # 1. Project with no test setup -> should exit with code 1
    empty_dir = tmp_path / "empty_proj"
    empty_dir.mkdir()
    
    res_empty = subprocess.run([sys.executable, script_path], cwd=str(empty_dir), capture_output=True, text=True)
    assert res_empty.returncode != 0, "Expected non-zero exit code when no test framework detected"


def _init_git_repo_with_files(repo_dir, branch_name: str, file_paths: list[str], commit_msg: str = "feat(core): add files"):
    """Helper to create a temporary git repository branched from main with given files."""
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test User",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test User",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    subprocess.run(["git", "init", "-b", "main"], cwd=str(repo_dir), check=True, capture_output=True, env=env)
    (repo_dir / "README.md").write_text("# Base\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=str(repo_dir), check=True, capture_output=True, env=env)
    subprocess.run(["git", "commit", "-m", "chore: initial commit"], cwd=str(repo_dir), check=True, capture_output=True, env=env)

    subprocess.run(["git", "checkout", "-b", branch_name], cwd=str(repo_dir), check=True, capture_output=True, env=env)
    for rel_path in file_paths:
        target = repo_dir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"# {rel_path}\n", encoding="utf-8")
    if file_paths:
        subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True, capture_output=True, env=env)
        subprocess.run(["git", "commit", "-m", commit_msg], cwd=str(repo_dir), check=True, capture_output=True, env=env)


def test_validate_pr_content_accepts_short_and_long_prefixes(tmp_path):
    """validate_pr_content.py accepts short (feat/, fix/) and long (feature/, bugfix/) prefixes."""
    script_path = os.path.abspath("skills/pull-request-expert/scripts/validate_pr_content.py")
    assert os.path.exists(script_path), "validate_pr_content.py missing!"

    for branch in ("feat/foo", "fix/bar", "feature/baz", "docs/readme-update"):
        repo_dir = tmp_path / branch.replace("/", "_")
        repo_dir.mkdir()
        _init_git_repo_with_files(repo_dir, branch, ["src/app.py"])
        res = subprocess.run(
            [sys.executable, script_path, "--repo", str(repo_dir), "--base", "main"],
            capture_output=True,
            text=True,
        )
        assert res.returncode == 0, f"Expected 0 for branch {branch}, got {res.returncode}:\n{res.stdout}\n{res.stderr}"


def test_validate_pr_content_warns_at_22_files_and_fails_at_35_files(tmp_path):
    """validate_pr_content.py warns in (20, 30] and fails with module split suggestion above 30."""
    script_path = os.path.abspath("skills/pull-request-expert/scripts/validate_pr_content.py")

    warn_repo = tmp_path / "warn_repo"
    warn_repo.mkdir()
    files_22 = [f"mod_a/file_{i}.py" for i in range(11)] + [f"mod_b/file_{i}.py" for i in range(11)]
    _init_git_repo_with_files(warn_repo, "feat/warn-case", files_22)
    res_warn = subprocess.run(
        [sys.executable, script_path, "--repo", str(warn_repo), "--base", "main"],
        capture_output=True,
        text=True,
    )
    assert res_warn.returncode == 0, f"Expected exit 0 at 22 files, got {res_warn.returncode}:\n{res_warn.stdout}"
    assert "WARN: 22 files changed (target window 20-30)." in res_warn.stdout

    fail_repo = tmp_path / "fail_repo"
    fail_repo.mkdir()
    files_35 = (
        [f"alpha/file_{i}.py" for i in range(15)]
        + [f"beta/file_{i}.py" for i in range(12)]
        + [f"gamma/file_{i}.py" for i in range(8)]
    )
    _init_git_repo_with_files(fail_repo, "feat/too-many-files", files_35)
    res_fail = subprocess.run(
        [sys.executable, script_path, "--repo", str(fail_repo), "--base", "main"],
        capture_output=True,
        text=True,
    )
    assert res_fail.returncode == 1, f"Expected exit 1 at 35 files, got {res_fail.returncode}:\n{res_fail.stdout}"
    assert "Split into <= 25-file PRs:" in res_fail.stdout
    assert "alpha" in res_fail.stdout and "beta" in res_fail.stdout


def test_validate_pr_content_default_no_args_passes_without_git(tmp_path):
    """Default invocation with no args passes cleanly when no base ref or git repo exists."""
    script_path = os.path.abspath("skills/pull-request-expert/scripts/validate_pr_content.py")
    empty_dir = tmp_path / "no_git"
    empty_dir.mkdir()
    res = subprocess.run([sys.executable, script_path], cwd=str(empty_dir), capture_output=True, text=True)
    assert res.returncode == 0, f"Expected exit 0 with no args outside git, got {res.returncode}:\n{res.stdout}"
