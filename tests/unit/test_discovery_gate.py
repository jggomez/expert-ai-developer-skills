"""Tests for the senior-dev discovery gate (Claude Code PreToolUse on Agent).

Measured usage showed the orchestrator dispatching implementers straight away: of 151 tasks with an
implementer, 6 had the architect and 2 the UI/UX designer, even for new pages. The gate reads the
current change row of the feature's PLAN.md when an implementer is dispatched and denies the brief
once when it builds UI while design is SKIP, or spans UI and backend (or touches schemas and
migrations) while architecture is SKIP, and spec.md has no matching section.
"""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HOOK = os.path.join(ROOT, "plugins", "claude", "senior-dev", "hooks", "discovery-gate.js")
HOOKS_JSON = os.path.join(ROOT, "plugins", "claude", "senior-dev", "hooks.json")

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is required")

HEADER = "| Change | Request | Tier | product | design | arch | e2e | critic/challenger |\n| --- | --- | --- | --- | --- | --- | --- | --- |\n"


def _plan(root, design="SKIP: no new screen", arch="SKIP: one layer, no new data", spec=None, feature="clients"):
    folder = root / "docs" / feature
    folder.mkdir(parents=True, exist_ok=True)
    row = f"| C-01 | Clients to Review page | 2 | SKIP: clear | {design} | {arch} | INVOKE | SKIP |\n"
    (folder / "PLAN.md").write_text(f"# Plan\n\n## Changes\n{HEADER}{row}")
    if spec is not None:
        (folder / "spec.md").write_text(spec)
    return folder


def _dispatch(root, prompt, subagent="senior-dev:code-implementer", session="s1"):
    payload = {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(root), "tool_name": "Agent",
               "tool_input": {"subagent_type": subagent, "description": "build", "prompt": prompt}}
    env = dict(os.environ, TMPDIR=str(root))
    return subprocess.run(["node", HOOK], input=json.dumps(payload), capture_output=True, text=True,
                          timeout=15, env=env)


def _decision(result):
    if not result.stdout.strip():
        return "allow", ""
    out = json.loads(result.stdout)["hookSpecificOutput"]
    return out["permissionDecision"], out.get("permissionDecisionReason", "")


UI_BRIEF = "Owned Files: web/src/pages/ClientsToReview.tsx, web/src/pages/ClientsToReview.test.tsx. Feature docs/clients/."
FULL_BRIEF = "Owned Files: web/src/pages/Clients.tsx, api/routes/clients.py. Feature docs/clients/."


def test_a_ui_brief_while_design_is_skipped_is_denied_once(tmp_path):
    # Arrange
    _plan(tmp_path)
    # Act
    first = _dispatch(tmp_path, UI_BRIEF)
    second = _dispatch(tmp_path, UI_BRIEF)
    # Assert
    decision, reason = _decision(first)
    assert decision == "deny"
    assert "ui-ux-designer" in reason and "covered by DESIGN.md" in reason
    assert _decision(second)[0] == "allow"


def test_a_design_section_in_the_spec_lets_the_ui_brief_through(tmp_path):
    # Arrange
    _plan(tmp_path, spec="## Product\n\n## Design\nC-01: list with empty and error states.\n\n## Architecture\n")
    # Act
    result = _dispatch(tmp_path, UI_BRIEF)
    # Assert
    assert _decision(result)[0] == "allow"


def test_an_empty_design_heading_does_not_count(tmp_path):
    # Arrange
    _plan(tmp_path, spec="## Product\nUS-01\n\n## Design\n\n## Architecture\n")
    # Act
    result = _dispatch(tmp_path, UI_BRIEF)
    # Assert
    assert _decision(result)[0] == "deny"


@pytest.mark.parametrize("design", ["INVOKE", "SKIP: covered by DESIGN.md §Lists"])
def test_design_invoked_or_covered_lets_the_ui_brief_through(tmp_path, design):
    # Arrange
    _plan(tmp_path, design=design)
    # Act
    result = _dispatch(tmp_path, UI_BRIEF)
    # Assert
    assert _decision(result)[0] == "allow"


def test_a_brief_spanning_ui_and_backend_needs_the_architect(tmp_path):
    # Arrange
    _plan(tmp_path, design="INVOKE")
    # Act
    decision, reason = _decision(_dispatch(tmp_path, FULL_BRIEF))
    # Assert
    assert decision == "deny"
    assert "architect-engineer" in reason


def test_a_migration_needs_the_architect(tmp_path):
    # Arrange
    _plan(tmp_path)
    # Act
    decision, _ = _decision(_dispatch(tmp_path, "Owned Files: migrations/0007_add_reviewed.sql"))
    # Assert
    assert decision == "deny"


def test_an_architecture_section_lets_the_full_brief_through(tmp_path):
    # Arrange
    _plan(tmp_path, design="INVOKE", spec="## Design\nC-01 list\n\n## Architecture\nGET /clients reads Firestore clients.\n")
    # Act
    result = _dispatch(tmp_path, FULL_BRIEF)
    # Assert
    assert _decision(result)[0] == "allow"


def test_a_backend_bug_fix_in_one_layer_passes(tmp_path):
    # Arrange
    _plan(tmp_path)
    # Act
    result = _dispatch(tmp_path, "Fix the off-by-one in api/routes/clients.py. Owned Files: api/routes/clients.py")
    # Assert
    assert _decision(result)[0] == "allow"


@pytest.mark.parametrize("subagent", ["senior-dev:qa-tester", "senior-dev:ui-ux-designer", "Explore"])
def test_other_agents_are_never_checked(tmp_path, subagent):
    # Arrange
    _plan(tmp_path)
    # Act
    result = _dispatch(tmp_path, UI_BRIEF, subagent=subagent)
    # Assert
    assert _decision(result)[0] == "allow"


def test_no_plan_never_blocks(tmp_path):
    # Act
    result = _dispatch(tmp_path, UI_BRIEF)
    # Assert
    assert result.returncode == 0
    assert _decision(result)[0] == "allow"


def test_the_plan_named_in_the_brief_is_the_one_read(tmp_path):
    # Arrange: another feature's plan says SKIP; this one invokes design
    _plan(tmp_path, feature="aaa-old")
    _plan(tmp_path, design="INVOKE", feature="clients")
    # Act
    result = _dispatch(tmp_path, UI_BRIEF)
    # Assert
    assert _decision(result)[0] == "allow"


def test_a_broken_payload_never_blocks(tmp_path):
    # Act
    result = subprocess.run(["node", HOOK], input="not json", capture_output=True, text=True, timeout=15,
                            env=dict(os.environ, TMPDIR=str(tmp_path)))
    # Assert
    assert result.returncode == 0
    assert result.stdout.strip() == ""


def test_the_hook_is_registered_before_agent_dispatch():
    # Arrange
    with open(HOOKS_JSON, encoding="utf-8") as handle:
        hooks = json.load(handle)["hooks"]
    # Act
    entries = [entry for entry in hooks.get("PreToolUse", []) if entry.get("matcher") == "Agent"]
    # Assert
    assert any("discovery-gate.js" in hook["command"] for entry in entries for hook in entry["hooks"])
