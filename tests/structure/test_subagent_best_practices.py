"""Structural contracts for subagent best practices across Antigravity and Claude Code.

Enforces:
1. Least-privilege tool profiles by role (read-only reviewers, doc-only writers, non-interactive workers).
2. Literal fixed-key Return Contract with `Obstacles / Quirks` across all 19 canonical agents.
3. Asymmetric FAIL diagnostics (reproduction command + verbatim error/traceback + log path) on test/adversarial runners.
4. Substantive, trigger-oriented `description:` frontmatter (no boilerplate filler).
5. Tier 1 lean flow skipping redundant `qa-tester` in orchestrators, `AGENTS.md`, and `loop-engineering`.
6. Pod verifier ratio (1 per 2–4 authors), `#seq`/handoff citation (no copy-paste), and direct verifier-to-author public board `[fix]` loop in `loop-engineering` and all 3 orchestrators across both hosts.
"""
from __future__ import annotations

import glob
import os
import re

import pytest
import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HOSTS = ("antigravity", "claude")

CANONICAL_AGENTS: list[tuple[str, str]] = [
    ("senior-dev", "senior-dev-orchestrator"),
    ("senior-dev", "product-analyst"),
    ("senior-dev", "ui-ux-designer"),
    ("senior-dev", "architect-engineer"),
    ("senior-dev", "code-implementer"),
    ("senior-dev", "qa-tester"),
    ("senior-dev", "compliance-verifier"),
    ("senior-dev", "critic"),
    ("senior-dev", "challenger"),
    ("senior-dev", "e2e-blackbox-tester"),
    ("senior-dev-flutter", "flutter-feature-orchestrator"),
    ("senior-dev-flutter", "flutter-architect"),
    ("senior-dev-flutter", "flutter-implementer"),
    ("senior-dev-flutter", "flutter-reviewer"),
    ("senior-dev-flutter", "flutter-release-engineer"),
    ("python-backend", "python-backend-orchestrator"),
    ("senior-data-engineer", "senior-data-engineer"),
    ("sql-query-optimizer", "sql-query-optimizer"),
    ("shared-context", "context-keeper"),
]

ORCHESTRATORS = [
    ("senior-dev", "senior-dev-orchestrator"),
    ("senior-dev-flutter", "flutter-feature-orchestrator"),
    ("python-backend", "python-backend-orchestrator"),
]

READ_ONLY_REVIEWERS = {"critic", "compliance-verifier", "flutter-reviewer"}
DOC_ONLY_WRITERS = {"product-analyst"}
NON_INTERACTIVE_WORKERS = {
    "code-implementer",
    "flutter-implementer",
    "qa-tester",
    "flutter-release-engineer",
}

REVIEWER_TEMPLATE_AGENTS = {
    "critic",
    "compliance-verifier",
    "challenger",
    "e2e-blackbox-tester",
    "flutter-reviewer",
}
WORKER_TEMPLATE_AGENTS = {
    "product-analyst",
    "ui-ux-designer",
    "architect-engineer",
    "code-implementer",
    "flutter-architect",
    "flutter-implementer",
    "flutter-release-engineer",
    "context-keeper",
    "senior-data-engineer",
    "sql-query-optimizer",
}
ASYMMETRIC_FAIL_AGENTS = [
    ("senior-dev", "qa-tester"),
    ("senior-dev", "challenger"),
    ("senior-dev", "e2e-blackbox-tester"),
]

WORKER_LITERAL_KEYS = ("Status:", "Files:", "Verification:", "Obstacles / Quirks:", "Next:")
REVIEWER_LITERAL_KEYS = ("Verdict:", "Findings:", "Required Fixes:", "Obstacles / Quirks:", "Checklist:")
QA_PROOF_KEYS = ("**Requirements**", "**Tests**", "**Verdict**", "Obstacles / Quirks:")

BOILERPLATE_DESC_RE = re.compile(
    r"^\s*specialized\s+(?:adversarial\s+)?(?:sub)?agent\s+for\b",
    re.IGNORECASE,
)
REPRO_CMD_RE = re.compile(
    r"\brepro(?:duction)?\s+command\b|\bexact\s+(?:repro(?:duction)?\s+)?command\b",
    re.IGNORECASE,
)
VERBATIM_ERR_RE = re.compile(
    r"\bverbatim\b[^\n.]*(?:error|traceback|assertion|output|failure)"
    r"|(?:traceback|assertion|error)[^\n.]*\bverbatim\b",
    re.IGNORECASE,
)
LOG_PATH_RE = re.compile(r"failure\.log|\blog\s+path\b|\$log", re.IGNORECASE)
TIER1_SKIPS_QA_RE = re.compile(
    r"(?:skip(?:s|ping)?\s+(?:redundant\s+)?`?qa-tester`?"
    r"|reserve(?:d|s)?\s+`?qa-tester`?\s+for\s+Tier\s*2\s*/\s*3"
    r"|`?qa-tester`?\s+(?:is\s+)?reserved\s+for\s+Tier\s*2\s*/\s*3"
    r"|Tier\s*1[^\n]*(?:skip|omit|without|no\s+redundant)[^\n]*`?qa-tester`?)",
    re.IGNORECASE,
)
LEGACY_TIER1_QA_RE = re.compile(r"Tier\s*1[^\n]*scoped\s+`?qa-tester`?", re.IGNORECASE)
VERIFIER_RATIO_RE = re.compile(
    r"1\s*(?:read-only/QA\s+)?(?:verifier\s+per|per|:)\s*2[–-]4\s*authors",
    re.IGNORECASE,
)
CITE_NO_COPY_PASTE_RE = re.compile(r"(?:never|no)\s+copy[- ]paste", re.IGNORECASE)
DIRECT_FIX_LOOP_RE = re.compile(
    r"`?\[fix\]`?[^\n]*@<author>|verifier[^\n]*->[^\n]*author[^\n]*`?\[fix\]`?",
    re.IGNORECASE,
)
READ_ONLY_VERIFIER_RE = re.compile(r"never\s+edits?\s+code", re.IGNORECASE)


def _read_agent(host: str, plugin: str, agent: str) -> tuple[dict, str]:
    path = os.path.join(ROOT, "plugins", host, plugin, "agents", f"{agent}.md")
    assert os.path.isfile(path), f"Missing agent file: {path}"
    with open(path, encoding="utf-8") as f:
        content = f.read()
    match = re.search(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
    assert match, f"{path}: missing YAML frontmatter"
    fm = yaml.safe_load(match.group(1))
    assert isinstance(fm, dict), f"{path}: frontmatter must be a mapping"
    return fm, content


def _all_agent_paths(host: str) -> list[str]:
    return sorted(glob.glob(os.path.join(ROOT, "plugins", host, "*", "agents", "*.md")))


def test_canonical_agent_inventory_is_complete() -> None:
    # Arrange / Act
    claude_agents = _all_agent_paths("claude")
    # Assert
    assert len(CANONICAL_AGENTS) == 19
    assert len(claude_agents) == 19
    categorized = (
        {name for _, name in ORCHESTRATORS}
        | WORKER_TEMPLATE_AGENTS
        | REVIEWER_TEMPLATE_AGENTS
        | {"qa-tester"}
    )
    assert categorized == {name for _, name in CANONICAL_AGENTS}


@pytest.mark.parametrize("host", HOSTS)
def test_least_privilege_tool_profiles_across_hosts(host: str) -> None:
    # Arrange
    paths = _all_agent_paths(host)
    assert paths, f"No agent files found for host {host}"
    errors: list[str] = []

    # Act
    for path in paths:
        rel = os.path.relpath(path, ROOT)
        agent_name = os.path.basename(path)[:-3]
        with open(path, encoding="utf-8") as f:
            content = f.read()
        match = re.search(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
        if not match:
            errors.append(f"{rel}: missing YAML frontmatter")
            continue
        tools = set(yaml.safe_load(match.group(1)).get("tools") or [])

        if host == "antigravity":
            if agent_name in READ_ONLY_REVIEWERS:
                missing = {"run_command", "view_file"} - tools
                forbidden = tools & {"write_to_file", "replace_file_content", "ask_question"}
            elif agent_name in DOC_ONLY_WRITERS:
                missing = {"view_file", "write_to_file", "replace_file_content"} - tools
                forbidden = tools & {"run_command"}
            else:
                missing = {"run_command", "view_file", "write_to_file", "replace_file_content"} - tools
                forbidden = (tools & {"ask_question"}) if agent_name in NON_INTERACTIVE_WORKERS else set()
        else:
            if agent_name in READ_ONLY_REVIEWERS:
                missing = {"Bash", "Read", "Glob", "Grep"} - tools
                forbidden = tools & {"Write", "Edit", "AskUserQuestion"}
            elif agent_name in DOC_ONLY_WRITERS:
                missing = {"Read", "Write", "Edit"} - tools
                forbidden = tools & {"Bash"}
            else:
                missing = {"Bash", "Read", "Write", "Edit"} - tools
                forbidden = (tools & {"AskUserQuestion"}) if agent_name in NON_INTERACTIVE_WORKERS else set()

        if missing:
            errors.append(f"{rel}: missing required tools {sorted(missing)}")
        if forbidden:
            errors.append(f"{rel}: contains forbidden tools {sorted(forbidden)}")

    # Assert
    assert not errors, "\n".join(errors)


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("plugin,agent", CANONICAL_AGENTS)
def test_canonical_agents_declare_return_contract_with_obstacles_and_keys(
    host: str, plugin: str, agent: str
) -> None:
    # Arrange
    _, content = _read_agent(host, plugin, agent)

    # Act / Assert
    assert "Return Contract" in content, f"{host}/{plugin}/{agent}.md missing 'Return Contract'"
    assert "Obstacles / Quirks" in content, f"{host}/{plugin}/{agent}.md missing 'Obstacles / Quirks'"

    if agent in WORKER_TEMPLATE_AGENTS:
        missing = [key for key in WORKER_LITERAL_KEYS if key not in content]
        assert not missing, f"{host}/{plugin}/{agent}.md missing worker literal keys: {missing}"
    elif agent in REVIEWER_TEMPLATE_AGENTS:
        missing = [key for key in REVIEWER_LITERAL_KEYS if key not in content]
        assert not missing, f"{host}/{plugin}/{agent}.md missing reviewer literal keys: {missing}"
    elif agent == "qa-tester":
        missing = [key for key in QA_PROOF_KEYS if key not in content]
        assert not missing, f"{host}/{plugin}/{agent}.md missing qa-tester proof keys: {missing}"


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("plugin,agent", ASYMMETRIC_FAIL_AGENTS)
def test_testing_and_adversarial_agents_define_asymmetric_fail_diagnostics(
    host: str, plugin: str, agent: str
) -> None:
    # Arrange
    _, content = _read_agent(host, plugin, agent)
    label = f"{host}/{plugin}/{agent}.md"

    # Act / Assert
    assert "<= 50" in content, f"{label} missing <= 50 line FAIL budget"
    assert REPRO_CMD_RE.search(content), f"{label} missing exact reproduction command requirement on FAIL"
    assert VERBATIM_ERR_RE.search(content), f"{label} missing verbatim error/traceback requirement on FAIL"
    assert LOG_PATH_RE.search(content), f"{label} missing persistent log path requirement on FAIL"


def test_qa_tester_skill_defines_asymmetric_fail_diagnostics() -> None:
    # Arrange
    path = os.path.join(ROOT, "skills", "qa-tester", "SKILL.md")
    with open(path, encoding="utf-8") as f:
        content = f.read()

    # Act / Assert
    assert "Obstacles / Quirks" in content
    assert "<= 50" in content
    assert REPRO_CMD_RE.search(content), "skills/qa-tester/SKILL.md missing reproduction command on FAIL"
    assert VERBATIM_ERR_RE.search(content), "skills/qa-tester/SKILL.md missing verbatim traceback/error on FAIL"
    assert LOG_PATH_RE.search(content), "skills/qa-tester/SKILL.md missing persistent log path on FAIL"


@pytest.mark.parametrize("host", HOSTS)
def test_agent_descriptions_are_substantive_and_free_of_boilerplate(host: str) -> None:
    # Arrange
    paths = _all_agent_paths(host)
    assert paths, f"No agent files found for host {host}"
    errors: list[str] = []

    # Act
    for path in paths:
        rel = os.path.relpath(path, ROOT)
        with open(path, encoding="utf-8") as f:
            content = f.read()
        match = re.search(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
        if not match:
            errors.append(f"{rel}: missing YAML frontmatter")
            continue
        desc = yaml.safe_load(match.group(1)).get("description")
        if not isinstance(desc, str) or len(desc.strip()) <= 40:
            errors.append(f"{rel}: description must be a substantive string > 40 chars (got {desc!r})")
        elif BOILERPLATE_DESC_RE.match(desc):
            errors.append(f"{rel}: description starts with forbidden boilerplate filler: {desc!r}")

    # Assert
    assert not errors, "\n".join(errors)


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("plugin,agent", ORCHESTRATORS)
def test_orchestrators_skip_redundant_qa_tester_in_tier1(host: str, plugin: str, agent: str) -> None:
    # Arrange
    _, content = _read_agent(host, plugin, agent)
    label = f"{host}/{plugin}/{agent}.md"

    # Act / Assert
    assert not LEGACY_TIER1_QA_RE.search(content), (
        f"{label} still dispatches scoped qa-tester in Tier 1"
    )
    assert TIER1_SKIPS_QA_RE.search(content), (
        f"{label} must explicitly skip redundant qa-tester in Tier 1 (reserve qa-tester for Tier 2/3)"
    )


@pytest.mark.parametrize(
    "rel_path",
    [
        "AGENTS.md",
        os.path.join("skills", "loop-engineering", "SKILL.md"),
    ],
)
def test_governance_and_loop_skill_sync_tier1_and_return_contract(rel_path: str) -> None:
    # Arrange
    with open(os.path.join(ROOT, rel_path), encoding="utf-8") as f:
        content = f.read()

    # Act / Assert
    assert not LEGACY_TIER1_QA_RE.search(content), f"{rel_path} still references scoped qa-tester in Tier 1"
    assert TIER1_SKIPS_QA_RE.search(content), f"{rel_path} must state Tier 1 skips redundant qa-tester"
    assert "Obstacles / Quirks" in content, f"{rel_path} missing 'Obstacles / Quirks'"
    assert REPRO_CMD_RE.search(content), f"{rel_path} missing reproduction command on FAIL"
    assert VERBATIM_ERR_RE.search(content), f"{rel_path} missing verbatim error/traceback on FAIL"
    assert LOG_PATH_RE.search(content), f"{rel_path} missing persistent log path on FAIL"


def _assert_pod_verifier_and_board_rules(content: str, label: str) -> None:
    assert VERIFIER_RATIO_RE.search(content), f"{label} missing 1:2-4 verifier ratio rule"
    assert "#seq" in content, f"{label} missing #seq native board citation rule"
    assert "docs/<feature-name>/handoff/<track>.md" in content, f"{label} missing handoff path citation rule"
    assert CITE_NO_COPY_PASTE_RE.search(content), f"{label} missing no copy-paste citation rule"
    assert DIRECT_FIX_LOOP_RE.search(content), f"{label} missing direct verifier->author [fix] loop rule"
    assert "@name" in content and "@all" in content, f"{label} missing public board @name/@all addressing rule"
    assert READ_ONLY_VERIFIER_RE.search(content), f"{label} missing read-only verifier (never edits code) rule"


@pytest.mark.parametrize(
    "rel_path",
    [
        os.path.join("skills", "loop-engineering", "SKILL.md"),
        os.path.join("skills", "loop-engineering", "references", "loop-architecture.md"),
    ],
)
def test_loop_engineering_declares_pod_verifier_and_board_rules(rel_path: str) -> None:
    # Arrange
    with open(os.path.join(ROOT, rel_path), encoding="utf-8") as f:
        content = f.read()

    # Act / Assert
    _assert_pod_verifier_and_board_rules(content, rel_path)


@pytest.mark.parametrize("host", HOSTS)
@pytest.mark.parametrize("plugin,agent", ORCHESTRATORS)
def test_orchestrators_declare_pod_verifier_and_board_rules(host: str, plugin: str, agent: str) -> None:
    # Arrange
    _, content = _read_agent(host, plugin, agent)
    label = f"{host}/{plugin}/{agent}.md"

    # Act / Assert
    _assert_pod_verifier_and_board_rules(content, label)
