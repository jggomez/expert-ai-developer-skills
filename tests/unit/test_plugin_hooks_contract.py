"""Contract and behavioral tests for plugin lifecycle hooks across both hosts.

Verifies that hooks output the exact expected JSON schema on Google Antigravity
(top-level `{"decision": "allow"|"deny"|"ask"}`) and Claude Code
(`hookSpecificOutput` with `permissionDecision` or clean empty output).
Skipped when `node` is unavailable.
"""
import json
import os
import shutil
import re
import subprocess

import pytest

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not available")

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GIT_GATE = os.path.join(REPO_ROOT, "plugins", "antigravity", "git-workflow", "hooks", "gitflow-branch-gate.js")
PYTHON_PRE_GATE = os.path.join(REPO_ROOT, "plugins", "antigravity", "python-backend", "hooks", "pre-tool-gate.js")
PYTHON_STOP_GATE = os.path.join(REPO_ROOT, "plugins", "antigravity", "python-backend", "hooks", "stop-gate.js")
FLUTTER_PRE_GATE = os.path.join(REPO_ROOT, "plugins", "antigravity", "senior-dev-flutter", "hooks", "flutter-pre-tool-gate.js")
FLUTTER_STOP_GATE = os.path.join(REPO_ROOT, "plugins", "antigravity", "senior-dev-flutter", "hooks", "flutter-stop-gate.js")

HOST_VARS = ("CLAUDE_PLUGIN_ROOT", "CLAUDE_PROJECT_DIR", "CLAUDECODE", "ANTIGRAVITY", "AGY_PLUGIN_ROOT")


def run_hook(script_path, payload, env_extra=None, cwd=None):
    env = {k: v for k, v in os.environ.items() if k not in HOST_VARS}
    if env_extra:
        env.update(env_extra)
    return subprocess.run(
        ["node", script_path],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
        cwd=cwd or REPO_ROOT,
    )


def git_init(path, branch="main"):
    subprocess.run(["git", "init", "-q", "-b", branch], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "ci@test.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "CI"], cwd=path, check=True)
    (path / "README.md").write_text("hello")
    subprocess.run(["git", "add", "-A"], cwd=path, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=path, check=True)


# ==============================================================================
# 1. Gitflow Branch Gate (plugins/git-workflow)
# ==============================================================================

def test_gitflow_gate_antigravity_allows_safe_command(tmp_path):
    git_init(tmp_path, "main")
    payload = {
        "toolCall": {
            "name": "run_command",
            "args": {"CommandLine": "git status", "Cwd": str(tmp_path)},
        },
        "workspacePaths": [str(tmp_path)],
    }
    r = run_hook(GIT_GATE, payload, cwd=str(tmp_path))
    assert r.returncode == 0
    out = json.loads(r.stdout.strip())
    assert out == {"decision": "allow"}


def test_gitflow_gate_antigravity_denies_commit_on_protected_branch(tmp_path):
    git_init(tmp_path, "main")
    payload = {
        "toolCall": {
            "name": "run_command",
            "args": {"CommandLine": "git commit -m 'feat: test'", "Cwd": str(tmp_path)},
        },
        "workspacePaths": [str(tmp_path)],
    }
    r = run_hook(GIT_GATE, payload, cwd=str(tmp_path))
    assert r.returncode == 0
    out = json.loads(r.stdout.strip())
    assert out["decision"] == "deny"
    assert "Gitflow Safety Blocked" in out["reason"]


def test_gitflow_gate_claude_allows_safe_command(tmp_path):
    git_init(tmp_path, "main")
    payload = {
        "tool_name": "Bash",
        "tool_input": {"command": "git status"},
        "cwd": str(tmp_path),
    }
    r = run_hook(GIT_GATE, payload, env_extra={"CLAUDE_PLUGIN_ROOT": "x"}, cwd=str(tmp_path))
    assert r.returncode == 0
    assert r.stdout.strip() == ""


def test_gitflow_gate_claude_denies_commit_on_protected_branch(tmp_path):
    git_init(tmp_path, "main")
    payload = {
        "tool_name": "Bash",
        "tool_input": {"command": "git commit -m 'feat: test'"},
        "cwd": str(tmp_path),
    }
    r = run_hook(GIT_GATE, payload, env_extra={"CLAUDE_PLUGIN_ROOT": "x"}, cwd=str(tmp_path))
    assert r.returncode == 0
    out = json.loads(r.stdout.strip())
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "Gitflow Safety Blocked" in out["hookSpecificOutput"]["permissionDecisionReason"]


# ==============================================================================
# 2. Python Backend PreTool Gate (plugins/python-backend)
# ==============================================================================

def test_python_pre_gate_antigravity_allows_safe_command(tmp_path):
    payload = {
        "toolCall": {
            "name": "run_command",
            "args": {"CommandLine": "pytest tests/unit", "Cwd": str(tmp_path)},
        },
        "workspacePaths": [str(tmp_path)],
    }
    r = run_hook(PYTHON_PRE_GATE, payload, cwd=str(tmp_path))
    assert r.returncode == 0
    out = json.loads(r.stdout.strip())
    assert out == {"decision": "allow"}


def test_python_pre_gate_antigravity_asks_on_deploy(tmp_path):
    payload = {
        "toolCall": {
            "name": "run_command",
            "args": {"CommandLine": "gcloud run deploy my-service", "Cwd": str(tmp_path)},
        },
        "workspacePaths": [str(tmp_path)],
    }
    r = run_hook(PYTHON_PRE_GATE, payload, cwd=str(tmp_path))
    assert r.returncode == 0
    out = json.loads(r.stdout.strip())
    assert out["decision"] == "ask"
    assert "Deployment operation" in out["reason"]


def test_python_pre_gate_antigravity_asks_on_mcp_cloudrun(tmp_path):
    payload = {
        "toolCall": {
            "name": "call_mcp_tool",
            "args": {"ServerName": "cloudrun", "ToolName": "deploy_local_folder"},
        },
        "workspacePaths": [str(tmp_path)],
    }
    r = run_hook(PYTHON_PRE_GATE, payload, cwd=str(tmp_path))
    assert r.returncode == 0
    out = json.loads(r.stdout.strip())
    assert out["decision"] == "ask"
    assert "Cloud Run deployment via MCP" in out["reason"]


def test_python_pre_gate_claude_asks_on_mcp_cloudrun(tmp_path):
    payload = {
        "tool_name": "mcp__cloudrun__deploy_local_folder",
        "tool_input": {},
        "cwd": str(tmp_path),
    }
    r = run_hook(PYTHON_PRE_GATE, payload, env_extra={"CLAUDE_PLUGIN_ROOT": "x"}, cwd=str(tmp_path))
    assert r.returncode == 0
    out = json.loads(r.stdout.strip())
    assert out["hookSpecificOutput"]["permissionDecision"] == "ask"


# ==============================================================================
# 3. Flutter PreTool Gate (plugins/senior-dev-flutter)
# ==============================================================================

def test_flutter_pre_gate_antigravity_allows_safe_command(tmp_path):
    git_init(tmp_path, "main")
    (tmp_path / "pubspec.yaml").write_text("name: demo\n")
    payload = {
        "toolCall": {
            "name": "run_command",
            "args": {"CommandLine": "flutter test", "Cwd": str(tmp_path)},
        },
        "workspacePaths": [str(tmp_path)],
    }
    r = run_hook(FLUTTER_PRE_GATE, payload, cwd=str(tmp_path))
    assert r.returncode == 0
    out = json.loads(r.stdout.strip())
    assert out == {"decision": "allow"}


def test_flutter_pre_gate_claude_allows_safe_command(tmp_path):
    git_init(tmp_path, "main")
    (tmp_path / "pubspec.yaml").write_text("name: demo\n")
    payload = {
        "tool_name": "Bash",
        "tool_input": {"command": "flutter test"},
        "cwd": str(tmp_path),
    }
    r = run_hook(FLUTTER_PRE_GATE, payload, env_extra={"CLAUDE_PLUGIN_ROOT": "x"}, cwd=str(tmp_path))
    assert r.returncode == 0
    assert r.stdout.strip() == ""


# ==============================================================================
# 4. Stop Gates (python-backend & senior-dev-flutter)
# ==============================================================================

def test_python_stop_gate_antigravity_clean_allows(tmp_path):
    payload = {"workspacePaths": [str(tmp_path)]}
    r = run_hook(PYTHON_STOP_GATE, payload, cwd=str(tmp_path))
    assert r.returncode == 0
    out = json.loads(r.stdout.strip())
    assert out == {"decision": "allow"}


def test_flutter_stop_gate_antigravity_non_flutter_allows(tmp_path):
    payload = {"workspacePaths": [str(tmp_path)]}
    r = run_hook(FLUTTER_STOP_GATE, payload, cwd=str(tmp_path))
    assert r.returncode == 0
    out = json.loads(r.stdout.strip())
    assert out == {"decision": "allow"}


# ==============================================================================
# 5. MCP deploy guard with plugin-provided servers (Claude names them mcp__plugin_<plugin>_<server>__<tool>)
# ==============================================================================

CLAUDE_PYTHON_PRE_GATE = os.path.join(REPO_ROOT, "plugins", "claude", "python-backend", "hooks", "pre-tool-gate.js")
CLAUDE_PYTHON_HOOKS_JSON = os.path.join(REPO_ROOT, "plugins", "claude", "python-backend", "hooks.json")


@pytest.mark.parametrize("script", [PYTHON_PRE_GATE, CLAUDE_PYTHON_PRE_GATE])
@pytest.mark.parametrize(
    "tool_name, reason",
    [
        ("mcp__plugin_senior-dev_cloudrun__deploy_local_folder", "Cloud Run deployment via MCP"),
        ("mcp__plugin_senior-dev_firebase-mcp-server__firestore_update_document", "Firestore mutation via MCP"),
        ("mcp__cloudrun__deploy_container_image", "Cloud Run deployment via MCP"),
    ],
)
def test_python_pre_gate_claude_asks_on_plugin_mcp_writes(tmp_path, script, tool_name, reason):
    # Arrange
    payload = {"tool_name": tool_name, "tool_input": {}, "cwd": str(tmp_path)}
    # Act
    r = run_hook(script, payload, env_extra={"CLAUDE_PLUGIN_ROOT": "x"}, cwd=str(tmp_path))
    # Assert
    assert r.returncode == 0
    out = json.loads(r.stdout.strip())
    assert out["hookSpecificOutput"]["permissionDecision"] == "ask"
    assert reason in out["hookSpecificOutput"]["permissionDecisionReason"]


@pytest.mark.parametrize("script", [PYTHON_PRE_GATE, CLAUDE_PYTHON_PRE_GATE])
def test_python_pre_gate_allows_plugin_mcp_reads(tmp_path, script):
    payload = {"tool_name": "mcp__plugin_senior-dev_cloudrun__list_services", "tool_input": {}, "cwd": str(tmp_path)}
    r = run_hook(script, payload, env_extra={"CLAUDE_PLUGIN_ROOT": "x"}, cwd=str(tmp_path))
    # Allow = exit 0 with no ask/deny decision printed.
    assert r.returncode == 0
    assert '"ask"' not in r.stdout and '"deny"' not in r.stdout


def test_python_backend_hooks_json_matcher_reaches_plugin_mcp_tools():
    # Claude Code only calls the hook when the matcher regex matches the full tool name.
    with open(CLAUDE_PYTHON_HOOKS_JSON, encoding="utf-8") as fh:
        hooks = json.load(fh)["hooks"]["PreToolUse"]
    matchers = [h["matcher"] for h in hooks if "pre-tool-gate.js" in json.dumps(h)]
    names = [
        "mcp__plugin_senior-dev_cloudrun__deploy_local_folder",
        "mcp__plugin_senior-dev_firebase-mcp-server__firestore_add_document",
        "mcp__cloudrun__deploy_container_image",
    ]
    for name in names:
        assert any(re.fullmatch(m, name) for m in matchers), name


# ==============================================================================
# 6. Plan-first gates also cover Jupyter notebooks edited with NotebookEdit
# ==============================================================================

CLAUDE_ORCH_GATE = os.path.join(REPO_ROOT, "plugins", "claude", "senior-dev", "hooks", "orchestrator-role-gate.js")


def test_python_pre_gate_denies_notebook_edit_without_plan(tmp_path):
    # Arrange: a project with no PLAN.md, editing a notebook cell
    notebook = tmp_path / "analysis.ipynb"
    payload = {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": str(notebook), "new_source": "x = 1"}, "cwd": str(tmp_path)}
    # Act
    r = run_hook(CLAUDE_PYTHON_PRE_GATE, payload, env_extra={"CLAUDE_PLUGIN_ROOT": "x"}, cwd=str(tmp_path))
    # Assert
    out = json.loads(r.stdout.strip())
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "PLAN-FIRST" in out["hookSpecificOutput"]["permissionDecisionReason"]


@pytest.mark.parametrize("hooks_json", [
    CLAUDE_PYTHON_HOOKS_JSON,
    os.path.join(REPO_ROOT, "plugins", "claude", "senior-dev", "hooks.json"),
])
def test_plan_gate_matchers_include_notebook_edit(hooks_json):
    with open(hooks_json, encoding="utf-8") as fh:
        matchers = [h["matcher"] for h in json.load(fh)["hooks"]["PreToolUse"]]
    assert any(re.fullmatch(m, "NotebookEdit") for m in matchers)


# ==============================================================================
# 7. Force-Push & Human-Merge-Only Guards (plugins/*/git-workflow)
# ==============================================================================

CLAUDE_GIT_GATE = os.path.join(REPO_ROOT, "plugins", "claude", "git-workflow", "hooks", "gitflow-branch-gate.js")
AGY_ORCH_GATE = os.path.join(REPO_ROOT, "plugins", "antigravity", "senior-dev", "hooks", "orchestrator-role-gate.js")
CLAUDE_QUALITY_GATE = os.path.join(REPO_ROOT, "plugins", "claude", "senior-dev", "hooks", "universal-quality-gate.js")
AGY_QUALITY_GATE = os.path.join(REPO_ROOT, "plugins", "antigravity", "senior-dev", "hooks", "universal-quality-gate.js")


def _run_git_gate(host, command, cwd):
    if host == "claude":
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
        r = run_hook(CLAUDE_GIT_GATE, payload, env_extra={"CLAUDE_PLUGIN_ROOT": "x"}, cwd=str(cwd))
        assert r.returncode == 0
        if not r.stdout.strip():
            return "allow", ""
        out = json.loads(r.stdout.strip())["hookSpecificOutput"]
        return out["permissionDecision"], out.get("permissionDecisionReason", "")
    payload = {
        "toolCall": {"name": "run_command", "args": {"CommandLine": command, "Cwd": str(cwd)}},
        "workspacePaths": [str(cwd)],
    }
    r = run_hook(GIT_GATE, payload, cwd=str(cwd))
    assert r.returncode == 0
    out = json.loads(r.stdout.strip())
    return out["decision"], out.get("reason", "")


@pytest.mark.parametrize("host", ["claude", "antigravity"])
@pytest.mark.parametrize(
    "command",
    [
        "git push --force origin feat/x",
        "git push -f origin feat/x",
        "git push --force-with-lease origin feat/x",
        "git push -uf origin feat/x",
    ],
)
def test_gitflow_gate_denies_force_push_on_feature_branch(tmp_path, host, command):
    # Arrange
    git_init(tmp_path, "feat/x")
    # Act
    decision, reason = _run_git_gate(host, command, tmp_path)
    # Assert
    assert decision == "deny"
    assert "Fix:" in reason
    assert "git push -u origin" in reason


@pytest.mark.parametrize("host", ["claude", "antigravity"])
@pytest.mark.parametrize(
    "command",
    [
        "git push -u origin feat/x",
        'git commit -m "fix(cli): handle -f flag cleanly"',
        "gh pr create --draft --title \"feat(x): y\"",
    ],
)
def test_gitflow_gate_allows_safe_push_commit_and_draft_pr(tmp_path, host, command):
    # Arrange
    git_init(tmp_path, "feat/x")
    # Act
    decision, reason = _run_git_gate(host, command, tmp_path)
    # Assert
    assert decision == "allow", reason


@pytest.mark.parametrize("host", ["claude", "antigravity"])
@pytest.mark.parametrize(
    "command",
    [
        "gh pr merge 42 --squash",
        "gh pr merge --auto --rebase",
    ],
)
def test_gitflow_gate_denies_gh_pr_merge_with_draft_guidance(tmp_path, host, command):
    # Arrange
    git_init(tmp_path, "feat/x")
    # Act
    decision, reason = _run_git_gate(host, command, tmp_path)
    # Assert
    assert decision == "deny"
    assert "Fix:" in reason
    assert "gh pr create --draft" in reason
    assert "pr-draft" in reason


# ==============================================================================
# 8. Self-Fixing Messages (ArchUnit Pattern) in Quality & Orchestrator Gates
# ==============================================================================

@pytest.mark.parametrize("hook", [CLAUDE_QUALITY_GATE, AGY_QUALITY_GATE])
def test_universal_quality_gate_messages_include_actionable_fix(hook):
    # Arrange / Act
    with open(hook, encoding="utf-8") as fh:
        source = fh.read()
    messages = re.findall(r"message:\s*(.*?)(?:,\n\s*(?:limitNotice|\}))", source, re.DOTALL)
    # Assert
    assert len(messages) >= 7
    for msg in messages:
        assert "Why:" in msg, msg
        assert "Fix:" in msg, msg


@pytest.mark.parametrize("host,hook", [("claude", CLAUDE_ORCH_GATE), ("antigravity", AGY_ORCH_GATE)])
def test_orchestrator_role_gate_protected_branch_and_plan_messages_are_self_fixing(tmp_path, host, hook):
    # Arrange: protected branch blocks first
    git_init(tmp_path, "main")
    target = str(tmp_path / "src" / "app.py")
    if host == "claude":
        payload = {"tool_name": "Write", "tool_input": {"file_path": target, "content": "x = 1\n"}, "cwd": str(tmp_path)}
        env = {"CLAUDE_PLUGIN_ROOT": "x"}
    else:
        payload = {
            "toolCall": {"name": "write_to_file", "args": {"TargetFile": target, "CodeContent": "x = 1\n"}},
            "workspacePaths": [str(tmp_path)],
        }
        env = None
    # Act 1: protected branch
    r1 = run_hook(hook, payload, env_extra=env, cwd=str(tmp_path))
    assert r1.returncode == 0
    out1 = json.loads(r1.stdout.strip())
    reason1 = out1["hookSpecificOutput"]["permissionDecisionReason"] if host == "claude" else out1["reason"]
    # Assert 1
    assert "[GRAPH GATE ERROR - PROTECTED BRANCH]" in reason1
    assert "Why:" in reason1 and "Fix:" in reason1
    assert "git checkout -b feat/<slug>" in reason1

    # Arrange 2: feature branch without PLAN.md
    subprocess.run(["git", "checkout", "-qb", "feat/x"], cwd=tmp_path, check=True)
    # Act 2: plan first
    r2 = run_hook(hook, payload, env_extra=env, cwd=str(tmp_path))
    assert r2.returncode == 0
    out2 = json.loads(r2.stdout.strip())
    reason2 = out2["hookSpecificOutput"]["permissionDecisionReason"] if host == "claude" else out2["reason"]
    # Assert 2
    assert "[GRAPH GATE ERROR - PLAN FIRST]" in reason2
    assert "Why:" in reason2 and "Fix:" in reason2
    assert "docs/<feature-name>/PLAN.md" in reason2
