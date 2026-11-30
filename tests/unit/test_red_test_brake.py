"""Tests for the senior-dev red-test brake (Claude Code PostToolUse / PostToolUseFailure on Bash).

Measured runs showed implementers re-running failing tests 5+ times (flutter-implementer: 13.5 test
runs and 4.7 failures per run). The brake counts consecutive failed test commands per agent and, from
the third one, tells the agent to stop, report the failing test and what blocks it. A passing test
run resets the count. It never blocks a tool call.
"""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HOOK = os.path.join(ROOT, "plugins", "claude", "senior-dev", "hooks", "red-test-brake.js")
HOOKS_JSON = os.path.join(ROOT, "plugins", "claude", "senior-dev", "hooks.json")

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is required")


def _run(tmp_path, command, failed, agent_id="impl-1", session="s1"):
    payload = {"session_id": session, "cwd": str(tmp_path), "tool_name": "Bash",
               "tool_input": {"command": command}}
    if agent_id:
        payload.update(agent_id=agent_id, agent_type="senior-dev-flutter:flutter-implementer")
    if failed:
        payload.update(hook_event_name="PostToolUseFailure", is_interrupt=False,
                       error="Exit code 1\n2 tests failed")
    else:
        payload.update(hook_event_name="PostToolUse", tool_response={"stdout": "All tests passed", "stderr": ""})
    env = dict(os.environ, TMPDIR=str(tmp_path))
    return subprocess.run(["node", HOOK], input=json.dumps(payload), capture_output=True, text=True,
                          timeout=15, env=env)


def _context(result):
    return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"] if result.stdout.strip() else ""


def test_two_failing_test_runs_say_nothing(tmp_path):
    # Arrange
    _run(tmp_path, "flutter test test/cart_test.dart", failed=True)
    # Act
    result = _run(tmp_path, "flutter test test/cart_test.dart", failed=True)
    # Assert
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""


@pytest.mark.parametrize("command", [
    "flutter test", "uv run pytest tests/unit -q", "npm test", "npx vitest run", "go test ./...",
    "cd app && python -m pytest -x", "dart test", "cargo test",
])
def test_the_third_failing_test_run_tells_the_agent_to_stop(tmp_path, command):
    # Arrange
    _run(tmp_path, command, failed=True)
    _run(tmp_path, command, failed=True)
    # Act
    result = _run(tmp_path, command, failed=True)
    # Assert
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["hookSpecificOutput"]["hookEventName"] == "PostToolUseFailure"
    assert "3 test runs in a row failed" in _context(result)
    assert "stop" in _context(result).lower()


def test_a_passing_run_resets_the_count(tmp_path):
    # Arrange
    _run(tmp_path, "pytest", failed=True)
    _run(tmp_path, "pytest", failed=True)
    _run(tmp_path, "pytest", failed=False)
    # Act
    result = _run(tmp_path, "pytest", failed=True)
    # Assert
    assert result.stdout.strip() == ""


def test_each_agent_has_its_own_count(tmp_path):
    # Arrange
    _run(tmp_path, "pytest", failed=True, agent_id="a")
    _run(tmp_path, "pytest", failed=True, agent_id="a")
    # Act
    result = _run(tmp_path, "pytest", failed=True, agent_id="b")
    # Assert
    assert "in a row failed" not in _context(result)


def test_the_main_session_is_counted_too(tmp_path):
    # Arrange
    for _ in range(2):
        _run(tmp_path, "npm test", failed=True, agent_id=None)
    # Act
    result = _run(tmp_path, "npm test", failed=True, agent_id=None)
    # Assert
    assert "3 test runs in a row failed" in _context(result)


@pytest.mark.parametrize("command", ["git status", "ls tests/", "cat test_results.txt", "echo pytest"])
def test_commands_that_are_not_test_runs_are_ignored(tmp_path, command):
    # Arrange
    for _ in range(3):
        result = _run(tmp_path, command, failed=True)
    # Assert
    assert result.stdout.strip() == ""


def test_an_interrupted_run_does_not_count(tmp_path):
    # Arrange
    payload = {"session_id": "s1", "agent_id": "x", "hook_event_name": "PostToolUseFailure", "tool_name": "Bash",
               "tool_input": {"command": "pytest"}, "is_interrupt": True, "error": "Interrupted"}
    env = dict(os.environ, TMPDIR=str(tmp_path))
    for _ in range(3):
        result = subprocess.run(["node", HOOK], input=json.dumps(payload), capture_output=True, text=True,
                                timeout=15, env=env)
    # Assert
    assert result.returncode == 0
    assert result.stdout.strip() == ""


def test_a_broken_payload_never_fails_the_tool(tmp_path):
    # Act
    result = subprocess.run(["node", HOOK], input="not json", capture_output=True, text=True, timeout=15,
                            env=dict(os.environ, TMPDIR=str(tmp_path)))
    # Assert
    assert result.returncode == 0


def test_the_hook_is_registered_on_both_bash_events():
    # Arrange
    with open(HOOKS_JSON, encoding="utf-8") as handle:
        hooks = json.load(handle)["hooks"]
    # Act / Assert
    for event in ("PostToolUse", "PostToolUseFailure"):
        entries = [entry for entry in hooks.get(event, []) if entry.get("matcher") == "Bash"]
        assert any("red-test-brake.js" in hook["command"] for entry in entries for hook in entry["hooks"]), event


WRAPPED = 'log=$(mktemp); {cmd} >"$log" 2>&1; code=$?; tail -n 40 "$log"; echo "exit=$code log=$log"'
IMPLEMENTER = "senior-dev:code-implementer"


def _post(cwd, command, stdout, agent_type=IMPLEMENTER, agent_id="impl-1", tmp=None):
    payload = {"session_id": "s1", "cwd": str(cwd), "tool_name": "Bash", "hook_event_name": "PostToolUse",
               "tool_input": {"command": command}, "tool_response": {"stdout": stdout, "stderr": ""}}
    if agent_id:
        payload.update(agent_id=agent_id, agent_type=agent_type)
    env = dict(os.environ, TMPDIR=str(tmp or cwd))
    return subprocess.run(["node", HOOK], input=json.dumps(payload), capture_output=True, text=True,
                          timeout=15, env=env)


def test_a_failing_run_behind_the_logging_wrapper_counts_as_a_failure(tmp_path):
    # Arrange
    command = WRAPPED.format(cmd="pytest tests/unit/test_cart.py")
    for _ in range(2):
        _post(tmp_path, command, "E   assert 1 == 2\nexit=1 log=/tmp/x")
    # Act
    result = _post(tmp_path, command, "E   assert 1 == 2\nexit=1 log=/tmp/x")
    # Assert
    assert "3 test runs in a row failed" in _context(result)


def test_an_implementer_is_asked_to_hand_back_after_its_test_budget(tmp_path):
    # Arrange
    for _ in range(6):
        quiet = _post(tmp_path, "pytest tests/unit/test_cart.py", "1 passed")
        assert _context(quiet) == ""
    # Act
    result = _post(tmp_path, "pytest tests/unit/test_cart.py", "1 passed")
    # Assert
    assert "7 test runs" in _context(result)
    assert "hand back" in _context(result)


def test_a_qa_tester_has_no_test_budget(tmp_path):
    # Arrange
    for _ in range(7):
        result = _post(tmp_path, "pytest tests/unit/test_cart.py", "1 passed", agent_type="senior-dev:qa-tester")
    # Assert
    assert _context(result) == ""


def test_an_implementer_running_the_full_suite_is_pointed_to_its_scoped_tests(tmp_path):
    # Act
    result = _post(tmp_path, "uv run pytest -q", "120 passed")
    # Assert
    assert "qa-tester" in _context(result)
    assert "scoped" in _context(result)


def _git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


GATE_PROBE = """
const g = require(process.env.GATE_LIB);
const gate = g.createStopGate({ gateId: process.env.GATE_ID, payload: { cwd: process.env.REPO, hook_event_name: 'Stop' } });
const skip = gate.begin();
if (!skip) gate.abandon();
process.stdout.write(String(skip));
"""


def _probe(repo, gate_id="python-tests"):
    lib = os.path.join(ROOT, "plugins", "claude", "senior-dev", "hooks", "shared", "gate-utils.js")
    env = dict(os.environ, GATE_LIB=lib, GATE_ID=gate_id, REPO=str(repo))
    return subprocess.run(["node", "-e", GATE_PROBE], capture_output=True, text=True, env=env, timeout=15).stdout


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "t")
    (repo / "app.py").write_text("x = 1\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "init")
    (repo / "app.py").write_text("x = 2\n")
    return repo


def test_a_green_full_suite_run_spares_the_stop_gate_the_same_run(repo, tmp_path):
    # Act
    _post(repo, WRAPPED.format(cmd="uv run pytest -q"), "42 passed\nexit=0 log=/tmp/x",
          agent_type="senior-dev:qa-tester", tmp=tmp_path)
    # Assert
    assert _probe(repo) == "unchanged since last green run"


def test_an_edit_after_the_green_run_makes_the_gate_run_again(repo, tmp_path):
    # Arrange
    _post(repo, "uv run pytest -q", "42 passed", agent_type="senior-dev:qa-tester", tmp=tmp_path)
    # Act
    (repo / "app.py").write_text("x = 3\n")
    # Assert
    assert _probe(repo) == "null"


@pytest.mark.parametrize("command,stdout", [
    (WRAPPED.format(cmd="uv run pytest -q"), "1 failed\nexit=1 log=/tmp/x"),
    ("uv run pytest tests/unit/test_app.py", "1 passed"),
    ("uv run pytest -q | tail -3", "1 passed"),
])
def test_a_scoped_failing_or_piped_run_records_nothing(repo, tmp_path, command, stdout):
    # Act
    _post(repo, command, stdout, agent_type="senior-dev:qa-tester", tmp=tmp_path)
    # Assert
    assert _probe(repo) == "null"
