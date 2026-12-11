"""Tests for the UI reality gate in universal-quality-gate.js (Stop, Claude Code and Antigravity).

A changed UI must carry no fake data and fresh proof that the real app was opened and used.
"""
import json
import os
import shutil
import struct
import subprocess
import time

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HOOKS = [os.path.join(ROOT, "plugins", host, "senior-dev", "hooks", "universal-quality-gate.js")
         for host in ("claude", "antigravity")]
VIEWPORT_WIDTHS = (375, 768, 1280, 1920)

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is required")


def _git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t.co", *args], cwd=repo, check=True,
                   capture_output=True)


@pytest.fixture
def repo(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    _git(project, "init", "-q")
    (project / "README.md").write_text("base\n")
    _git(project, "add", ".")
    _git(project, "commit", "-qm", "base")
    return project


def _write(repo, rel, text="x\n"):
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _evidence(repo):
    evidence = repo / "docs" / "items" / "evidence"
    evidence.mkdir(parents=True)
    for width in VIEWPORT_WIDTHS:
        header = struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", width, 10)
        (evidence / f"home-{width}.png").write_bytes(b"\x89PNG\r\n\x1a\n" + header + b"\x00" * 200)
    (evidence / "run-a.json").write_text(json.dumps({
        "version": 1, "pages": ["http://localhost:3000/"],
        "requests": [{"method": "GET", "url": "http://localhost:3000/api/items", "status": 200,
                      "resourceType": "fetch", "remote": True}],
        "dataChecks": [{"kind": "source-on-screen", "detail": "item 42"}]}))
    return evidence


def _run(repo, hook=HOOKS[0], active=False, session="s1"):
    payload = {"hook_event_name": "Stop", "cwd": str(repo), "session_id": session, "stop_hook_active": active}
    env = dict(os.environ, TMPDIR=str(repo.parent))
    return subprocess.run(["node", hook], input=json.dumps(payload), capture_output=True, text=True, timeout=60,
                          env=env)


def _blocked(result):
    return result.returncode == 2 or '"block"' in result.stdout


@pytest.mark.parametrize("hook", HOOKS)
def test_changed_ui_without_evidence_is_blocked(repo, hook):
    # Arrange
    _write(repo, "src/Items.tsx", "export const Items = () => null;\n")
    # Act
    result = _run(repo, hook)
    # Assert
    assert _blocked(result), result.stdout + result.stderr
    assert "UI REALITY GATE" in result.stdout + result.stderr


def test_changed_ui_with_fresh_evidence_is_allowed(repo):
    # Arrange
    _write(repo, "src/Items.tsx", "export const Items = () => null;\n")
    old = time.time() - 30
    os.utime(repo / "src" / "Items.tsx", (old, old))
    _evidence(repo)
    # Act
    result = _run(repo)
    # Assert
    assert not _blocked(result), result.stdout + result.stderr


def test_evidence_older_than_the_ui_change_is_blocked(repo):
    # Arrange
    evidence = _evidence(repo)
    old = time.time() - 300
    for item in evidence.iterdir():
        os.utime(item, (old, old))
    _write(repo, "src/Items.tsx", "export const Items = () => null;\n")
    # Act
    result = _run(repo)
    # Assert
    assert _blocked(result), result.stdout + result.stderr
    assert "before the last change" in result.stdout + result.stderr


@pytest.mark.parametrize("hook", HOOKS)
def test_evidence_taken_earlier_in_the_same_second_as_the_ui_change_is_blocked(repo, hook):
    # Arrange: screenshots at .2 s, then the UI edit at .7 s of the same second
    evidence = _evidence(repo)
    second = int(time.time()) - 60
    for item in evidence.iterdir():
        os.utime(item, (second + 0.2, second + 0.2))
    ui_file = _write(repo, "src/Items.tsx", "export const Items = () => null;\n")
    os.utime(ui_file, (second + 0.7, second + 0.7))
    # Act
    result = _run(repo, hook)
    # Assert
    assert _blocked(result), result.stdout + result.stderr
    assert "before the last change" in result.stdout + result.stderr


def test_fake_data_is_blocked_even_with_evidence(repo):
    # Arrange
    _write(repo, "src/Items.tsx", "const items = mockItems;\n")
    old = time.time() - 30
    os.utime(repo / "src" / "Items.tsx", (old, old))
    _evidence(repo)
    # Act
    result = _run(repo)
    # Assert
    assert _blocked(result), result.stdout + result.stderr
    assert "fake data" in result.stdout + result.stderr


@pytest.mark.parametrize("rel", ["src/api/items.py", "src/Items.test.tsx", "tests/e2e/items.spec.ts"])
def test_changes_outside_the_ui_are_not_gated(repo, rel):
    # Arrange
    _write(repo, rel)
    # Act
    result = _run(repo)
    # Assert
    assert "UI REALITY GATE" not in result.stdout + result.stderr


def test_a_mobile_only_flutter_change_is_out_of_scope(repo):
    # Arrange
    _write(repo, "lib/main.dart")
    # Act
    result = _run(repo)
    # Assert
    assert "UI REALITY GATE" not in result.stdout + result.stderr


def test_a_flutter_web_change_is_gated(repo):
    # Arrange
    _write(repo, "lib/main.dart")
    _write(repo, "web/index.html")
    # Act
    result = _run(repo)
    # Assert
    assert "UI REALITY GATE" in result.stdout + result.stderr


def test_the_retry_limit_says_the_ui_is_not_verified(repo):
    # Arrange
    _write(repo, "src/Items.tsx", "export const Items = () => null;\n")
    # Act
    for _ in range(3):
        _run(repo, active=True)
    result = _run(repo, active=True)
    # Assert
    assert "UI NOT verified" in result.stdout + result.stderr


def _give_up_on_unverified_ui(repo):
    """One turn changes the UI and the gate blocks it 3 times, then lets the turn end."""
    _write(repo, "src/Items.tsx", "export const Items = () => null;\n")
    for _ in range(3):
        _run(repo, active=True)
    _run(repo, active=True)


@pytest.mark.parametrize("hook", HOOKS)
def test_a_later_turn_that_leaves_the_ui_untouched_is_told_not_blocked(repo, hook):
    # Arrange: the UI stayed unverified in an earlier turn (the user has been told)
    _give_up_on_unverified_ui(repo)
    # Act: a new turn (a plain answer, or edits elsewhere) ends with the same UI files
    _write(repo, "src/api/items.py")
    result = _run(repo, hook, active=False)
    # Assert
    assert not _blocked(result), result.stdout + result.stderr
    assert "still NOT verified" in result.stdout + result.stderr


def test_a_later_turn_that_changes_the_ui_again_is_gated_again(repo):
    # Arrange
    _give_up_on_unverified_ui(repo)
    # Act: the new turn edits the UI
    _write(repo, "src/Items.tsx", "export const Items = () => <div />;\n")
    result = _run(repo, active=False)
    # Assert
    assert _blocked(result), result.stdout + result.stderr
    assert "block 1/3" in result.stdout + result.stderr


def test_fresh_evidence_in_a_later_turn_clears_the_notice(repo):
    # Arrange
    _give_up_on_unverified_ui(repo)
    old = time.time() - 30
    os.utime(repo / "src" / "Items.tsx", (old, old))
    _evidence(repo)
    # Act
    result = _run(repo, active=False)
    # Assert
    assert not _blocked(result), result.stdout + result.stderr
    assert "NOT verified" not in result.stdout + result.stderr


def test_the_gate_scans_from_the_git_root_when_the_shell_sits_in_a_subfolder(repo):
    # Arrange: the UI file lives at the root while the agent's cwd is a subfolder
    _write(repo, "src/Items.tsx", "export const Items = () => null;\n")
    sub = repo / "apps" / "api"
    sub.mkdir(parents=True)
    payload = {"hook_event_name": "Stop", "cwd": str(sub), "session_id": "s1", "stop_hook_active": False}
    # Act
    result = subprocess.run(["node", HOOKS[0]], input=json.dumps(payload), capture_output=True, text=True,
                            timeout=60, env=dict(os.environ, TMPDIR=str(repo.parent)))
    # Assert
    assert _blocked(result), result.stdout + result.stderr
    assert "UI REALITY GATE" in result.stdout + result.stderr


@pytest.mark.parametrize("hook", HOOKS)
def test_a_folder_that_is_not_a_git_repository_is_not_gated(tmp_path, hook):
    # Arrange: Claude runs from a parent folder holding several repos (no .git of its own)
    workdir = tmp_path / "clients"
    workdir.mkdir()
    (workdir / "page.tsx").write_text("export const Page = () => null;\n")
    payload = {"hook_event_name": "Stop", "cwd": str(workdir), "session_id": "s1", "stop_hook_active": False}
    # Act
    result = subprocess.run(["node", hook], input=json.dumps(payload), capture_output=True, text=True, timeout=60,
                            env=dict(os.environ, TMPDIR=str(tmp_path)))
    # Assert: a clean allow, no crash trace
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Command failed" not in result.stderr and "UI REALITY GATE" not in result.stdout + result.stderr


def test_evidence_older_than_two_hours_but_newer_than_the_ui_change_is_allowed(repo):
    # Arrange: the UI was last touched 4 h ago and the app was run 3 h ago
    _write(repo, "src/Items.tsx", "export const Items = () => null;\n")
    four_hours = time.time() - 4 * 3600
    os.utime(repo / "src" / "Items.tsx", (four_hours, four_hours))
    three_hours = time.time() - 3 * 3600
    for item in _evidence(repo).iterdir():
        os.utime(item, (three_hours, three_hours))
    # Act
    result = _run(repo)
    # Assert
    assert not _blocked(result), result.stdout + result.stderr


def _unverified_turn(repo, n, session="s1"):
    """A turn that edits the UI, gets blocked to the turn limit and ends unverified."""
    _write(repo, "src/Items.tsx", f"export const Items = () => {n};\n")
    first = _run(repo, active=False, session=session)
    for _ in range(3):
        _run(repo, active=True, session=session)
    return first


@pytest.mark.parametrize("hook", HOOKS)
def test_after_three_unverified_turns_the_session_gets_notices_not_blocks(repo, hook):
    # Arrange
    for n in range(3):
        assert _blocked(_unverified_turn(repo, n))
    # Act: a fourth turn edits the UI again
    _write(repo, "src/Items.tsx", "export const Items = () => 99;\n")
    result = _run(repo, hook, active=False)
    # Assert
    assert not _blocked(result), result.stdout + result.stderr
    assert "NOT verified" in result.stdout + result.stderr


def test_a_new_session_is_gated_again(repo):
    # Arrange
    for n in range(3):
        _unverified_turn(repo, n)
    # Act
    _write(repo, "src/Items.tsx", "export const Items = () => 99;\n")
    result = _run(repo, active=False, session="s2")
    # Assert
    assert _blocked(result), result.stdout + result.stderr


def test_fresh_evidence_resets_the_session_limit(repo):
    # Arrange: three unverified turns, then a real run that passes
    for n in range(3):
        _unverified_turn(repo, n)
    old = time.time() - 30
    os.utime(repo / "src" / "Items.tsx", (old, old))
    _evidence(repo)
    assert not _blocked(_run(repo, active=False))
    # Act: the next UI change has no proof
    _write(repo, "src/Items.tsx", "export const Items = () => 100;\n")
    result = _run(repo, active=False)
    # Assert
    assert _blocked(result), result.stdout + result.stderr
