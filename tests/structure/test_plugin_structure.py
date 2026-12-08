import filecmp
import glob
import json
import os
import re

import pytest
import yaml

import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts"))
from claude_sync_config import CLAUDE_AGENT_OVERRIDES, CLAUDE_PLUGIN_DEPENDENCIES  # noqa: E402

# Template/checklist-driven roles run on Antigravity's cheaper 'flash' tier; pure memory
# sync runs on 'flash_lite'; orchestrators, implementers and reviewers inherit the main model.
AGY_FLASH_AGENTS = {
    "product-analyst", "ui-ux-designer", "qa-tester", "e2e-blackbox-tester",
    "flutter-release-engineer",
}
AGY_FLASH_LITE_AGENTS = {"context-keeper"}


def _expected_agy_model(agent_name: str) -> str:
    if agent_name in AGY_FLASH_LITE_AGENTS:
        return "flash_lite"
    if agent_name in AGY_FLASH_AGENTS:
        return "flash"
    return "inherit"


def _discover_plugins(workspace_root):
    plugins_dir = os.path.join(workspace_root, "plugins", "antigravity")
    return sorted(
        name for name in os.listdir(plugins_dir)
        if os.path.isdir(os.path.join(plugins_dir, name)) and not name.startswith(".")
    )


# Native Claude Code tools an agent may list in `tools:` (plus any MCP tool, `mcp__<server>__<tool>`).
CLAUDE_CODE_TOOLS = {
    "Bash", "Read", "Write", "Edit", "Glob", "Grep", "Agent", "WebSearch", "WebFetch",
    "Skill", "AskUserQuestion", "SendMessage",
}


def _is_claude_tool(name):
    return name in CLAUDE_CODE_TOOLS or re.fullmatch(r"mcp__[\w-]+__\w+", name) is not None


# Least-privilege tool profiles by agent role across Antigravity and Claude Code.
READ_ONLY_REVIEWER_AGENTS = {"critic", "compliance-verifier", "flutter-reviewer"}
DOC_ONLY_WRITER_AGENTS = {"product-analyst"}

AGY_REQUIRED_TOOLS_BY_ROLE = {
    "read_only": ("run_command", "view_file"),
    "doc_only": ("view_file", "write_to_file", "replace_file_content"),
    "default": ("run_command", "view_file", "write_to_file", "replace_file_content"),
}
AGY_FORBIDDEN_TOOLS_BY_ROLE = {
    "read_only": ("write_to_file", "replace_file_content"),
    "doc_only": ("run_command",),
    "default": (),
}
CLAUDE_REQUIRED_TOOLS_BY_ROLE = {
    "read_only": ("Bash", "Read", "Glob", "Grep"),
    "doc_only": ("Read", "Write", "Edit"),
    "default": ("Bash", "Read", "Write", "Edit"),
}
CLAUDE_FORBIDDEN_TOOLS_BY_ROLE = {
    "read_only": ("Write", "Edit"),
    "doc_only": ("Bash",),
    "default": (),
}


def _agent_tool_role(agent_name: str) -> str:
    if agent_name in READ_ONLY_REVIEWER_AGENTS:
        return "read_only"
    if agent_name in DOC_ONLY_WRITER_AGENTS:
        return "doc_only"
    return "default"


@pytest.fixture
def plugin_dirs(workspace_root):
    return _discover_plugins(workspace_root)


def test_plugin_manifest_locations(workspace_root, plugin_dirs):
    """Verifies every plugin ships a manifest at BOTH locations, since the
    two hosts require different paths: Antigravity reads 'plugin.json' at
    the plugin root; Claude Code requires it at '.claude-plugin/plugin.json'
    specifically (a root-level plugin.json alone is not recognized) —
    verified against antigravity.google/docs/cli/plugins and
    code.claude.com/docs/en/plugins. Both must declare the same 'name'
    matching the plugin's directory name."""
    errors = []

    for plugin in plugin_dirs:
        plugin_path = os.path.join(workspace_root, "plugins", "antigravity", plugin)

        antigravity_manifest = os.path.join(plugin_path, "plugin.json")
        claude_manifest = os.path.join(plugin_path, ".claude-plugin", "plugin.json")

        if not os.path.isfile(antigravity_manifest):
            errors.append(f"{plugin}: missing plugin.json at the plugin root (required by Antigravity)")
        if not os.path.isfile(claude_manifest):
            errors.append(f"{plugin}: missing .claude-plugin/plugin.json (required by Claude Code)")
        if not os.path.isfile(antigravity_manifest) or not os.path.isfile(claude_manifest):
            continue

        with open(antigravity_manifest, "r", encoding="utf-8") as f:
            antigravity_data = json.load(f)
        with open(claude_manifest, "r", encoding="utf-8") as f:
            claude_data = json.load(f)

        if antigravity_data.get("name") != plugin:
            errors.append(f"{plugin}: plugin.json 'name' is '{antigravity_data.get('name')}', expected '{plugin}'")
        if claude_data.get("name") != plugin:
            errors.append(f"{plugin}: .claude-plugin/plugin.json 'name' is '{claude_data.get('name')}', expected '{plugin}'")

    assert not errors, "\n".join(errors)


def test_plugin_hooks_json_schema(workspace_root, plugin_dirs):
    """Verifies every Antigravity hooks.json only holds named hook groups
    ({"enabled": bool, EventName: [...]}) with documented events. Antigravity
    reads EVERY top-level key as a hook group: a stray string such as
    "description" makes the loader skip the whole file, and a Claude Code
    "hooks" block runs as an extra group with unresolved paths
    (antigravity.google/docs/hooks, confirmed with `agy plugin validate`).
    Claude Code hooks live in plugins/claude/<plugin>/hooks.json."""
    antigravity_events = {"SessionStart", "PreToolUse", "PostToolUse", "PreInvocation", "PostInvocation", "Stop"}
    errors = []

    for plugin in plugin_dirs:
        hooks_path = os.path.join(workspace_root, "plugins", "antigravity", plugin, "hooks.json")
        if not os.path.isfile(hooks_path):
            continue

        with open(hooks_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        for key, value in data.items():
            if not isinstance(value, dict):
                errors.append(f"{plugin}: top-level '{key}' must be a named hook group object")
                continue
            if key == "hooks":
                errors.append(f"{plugin}: Claude Code 'hooks' block does not belong in the Antigravity hooks.json")
            event_keys = [k for k in value.keys() if k != "enabled"]
            if not event_keys:
                errors.append(f"{plugin}: hook group '{key}' declares no events")
            for event_name in event_keys:
                if event_name not in antigravity_events:
                    errors.append(f"{plugin}: unknown Antigravity hook event '{event_name}' in group '{key}'")

    assert not errors, "\n".join(errors)


def test_plugin_mcp_json_schema(workspace_root, plugin_dirs):
    """Verifies each plugin's MCP config files. A plugin may ship both:
    '.mcp.json' (Claude Code — top-level 'mcpServers', each entry declaring
    a 'type' of stdio/http/sse) and/or 'mcp_config.json' (Antigravity —
    top-level 'mcpServers', each entry needing either 'command' (stdio) or
    'serverUrl' (remote)) — verified against antigravity.google/docs/mcp."""
    valid_claude_types = {"stdio", "http", "sse"}
    errors = []

    for plugin in plugin_dirs:
        plugin_path = os.path.join(workspace_root, "plugins", "antigravity", plugin)

        claude_mcp_path = os.path.join(workspace_root, "plugins", "claude", plugin, ".mcp.json")
        if os.path.isfile(claude_mcp_path):
            with open(claude_mcp_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if "mcpServers" not in data:
                errors.append(f"{plugin}: .mcp.json must have a top-level 'mcpServers' key")
            else:
                for server_name, config in data["mcpServers"].items():
                    if config.get("type") not in valid_claude_types:
                        errors.append(
                            f"{plugin}: .mcp.json server '{server_name}' is missing a valid 'type' "
                            f"(one of {sorted(valid_claude_types)})"
                        )

        antigravity_mcp_path = os.path.join(plugin_path, "mcp_config.json")
        if os.path.isfile(antigravity_mcp_path):
            with open(antigravity_mcp_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if "mcpServers" not in data:
                errors.append(f"{plugin}: mcp_config.json must have a top-level 'mcpServers' key")
            else:
                for server_name, config in data["mcpServers"].items():
                    if "command" not in config and "serverUrl" not in config:
                        errors.append(
                            f"{plugin}: mcp_config.json server '{server_name}' needs either "
                            "'command' (stdio) or 'serverUrl' (remote)"
                        )

    assert not errors, "\n".join(errors)


def test_plugin_agents_frontmatter(workspace_root, plugin_dirs):
    """Verifies every plugin-bundled subagent .md file (when present) has
    valid frontmatter with 'name' matching its filename, a 'description', and
    the explicit 'subagent'/'mainAgent' booleans Antigravity CLI requires to
    register the agent at all (it does not fall back to their documented
    defaults). The frontmatter is kept host-neutral so the same file loads in
    both Claude Code and Antigravity: no 'tools' key (its values are
    host-specific). 'model' uses Antigravity's documented tiers (template-driven
    roles run on 'flash', everything else inherits) and 'skills' lists the
    documented 'skills/<name>' paths, each bundled in the same plugin. The Claude
    copies get their own model and bare skill names from scripts/sync_agents.py."""
    errors = []

    for plugin in plugin_dirs:
        agents_dir = os.path.join(workspace_root, "plugins", "antigravity", plugin, "agents")
        if not os.path.isdir(agents_dir):
            continue

        for fname in os.listdir(agents_dir):
            if not fname.endswith(".md"):
                continue
            agent_name = fname[:-3]
            agent_path = os.path.join(agents_dir, fname)

            with open(agent_path, "r", encoding="utf-8") as f:
                content = f.read()

            match = re.search(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
            if not match:
                errors.append(f"{plugin}/agents/{fname}: missing or invalid YAML frontmatter")
                continue

            try:
                data = yaml.safe_load(match.group(1))
            except Exception as e:
                errors.append(f"{plugin}/agents/{fname}: invalid YAML frontmatter ({e})")
                continue

            if not data.get("description"):
                errors.append(f"{plugin}/agents/{fname}: 'description' field is missing or empty")
            if data.get("name") != agent_name:
                errors.append(
                    f"{plugin}/agents/{fname}: frontmatter 'name' is '{data.get('name')}' "
                    f"but the file is '{fname}' (they must match)"
                )
            for key in ("subagent", "mainAgent"):
                if not isinstance(data.get(key), bool):
                    errors.append(
                        f"{plugin}/agents/{fname}: '{key}' must be an explicit boolean "
                        "(Antigravity CLI does not register the agent without it)"
                    )
            tools = data.get("tools")
            role = _agent_tool_role(agent_name)
            if not isinstance(tools, list) or not tools:
                errors.append(f"{plugin}/agents/{fname}: must declare explicit 'tools' list matching its least-privilege role")
            else:
                for required_tool in AGY_REQUIRED_TOOLS_BY_ROLE[role]:
                    if required_tool not in tools:
                        errors.append(
                            f"{plugin}/agents/{fname}: 'tools' list missing required {role} capability '{required_tool}'"
                        )
                for forbidden_tool in AGY_FORBIDDEN_TOOLS_BY_ROLE[role]:
                    if forbidden_tool in tools:
                        errors.append(
                            f"{plugin}/agents/{fname}: {role} agent must NOT declare '{forbidden_tool}'"
                        )
                if agent_name in ("senior-dev-orchestrator", "flutter-feature-orchestrator"):
                    for orch_tool in ("invoke_subagent", "manage_subagents", "send_message"):
                        if orch_tool not in tools:
                            errors.append(f"{plugin}/agents/{fname}: orchestrator 'tools' missing '{orch_tool}'")
            expected_model = _expected_agy_model(agent_name)
            if data.get("model") != expected_model:
                errors.append(
                    f"{plugin}/agents/{fname}: 'model' is '{data.get('model')}' — expected "
                    f"'{expected_model}' (Antigravity tiers: inherit, flash_lite, flash, pro)"
                )
            for skill in data.get("skills") or []:
                if not str(skill).startswith("skills/"):
                    errors.append(
                        f"{plugin}/agents/{fname}: skill '{skill}' must be a 'skills/<name>' path "
                        "(antigravity.google/docs/subagents)"
                    )
                elif not os.path.isfile(os.path.join(workspace_root, "plugins", "antigravity", plugin, skill, "SKILL.md")):
                    errors.append(f"{plugin}/agents/{fname}: skill path '{skill}' is not bundled in the plugin")
            cep = data.get("commandExecutionPolicy")
            if cep == "sandbox":
                errors.append(
                    f"{plugin}/agents/{fname}: 'commandExecutionPolicy' cannot be 'sandbox' "
                    "(no container sandbox is assumed; use 'auto' or 'off')"
                )
            elif cep is not None and cep not in ("off", "auto", "eager"):
                errors.append(
                    f"{plugin}/agents/{fname}: 'commandExecutionPolicy' is {cep!r} — must be "
                    'one of off/auto/eager as a string (quote "off", or YAML parses '
                    "it as the boolean false)"
                )
            if cep != "auto":
                errors.append(f"{plugin}/agents/{fname}: agent must have commandExecutionPolicy: 'auto', got {cep!r}")

    assert not errors, "\n".join(errors)





def test_plugin_skills_match_root_skills(workspace_root, plugin_dirs):
    """Verifies skills bundled inside any plugins/<name>/skills stay in sync
    with the canonical copy in /skills, since each plugin ships a physical
    duplicate rather than a reference."""
    root_skills = os.path.join(workspace_root, "skills")
    errors = []

    for plugin in plugin_dirs:
        plugin_skills = os.path.join(workspace_root, "plugins", "antigravity", plugin, "skills")
        if not os.path.isdir(plugin_skills):
            continue

        for skill_name in os.listdir(plugin_skills):
            plugin_skill_dir = os.path.join(plugin_skills, skill_name)
            root_skill_dir = os.path.join(root_skills, skill_name)

            if not os.path.isdir(plugin_skill_dir):
                continue
            if not os.path.exists(root_skill_dir):
                errors.append(f"{plugin}/{skill_name}: bundled in the plugin but missing from /skills")
                continue

            comparison = filecmp.dircmp(root_skill_dir, plugin_skill_dir)
            diffs = _collect_dircmp_diffs(comparison)
            if diffs:
                errors.append(f"{plugin}/{skill_name}: out of sync with /skills -> {diffs}")

    assert not errors, "\n".join(errors)


def _collect_dircmp_diffs(comparison):
    diffs = []
    diffs.extend(comparison.diff_files)
    diffs.extend(f"missing in plugin: {f}" for f in comparison.left_only if f != ".DS_Store")
    diffs.extend(f"missing in root: {f}" for f in comparison.right_only if f != ".DS_Store")
    for subdir, sub_comparison in comparison.subdirs.items():
        diffs.extend(_collect_dircmp_diffs(sub_comparison))
    return diffs


def test_plugin_readme_bundled_skills_exist(workspace_root, plugin_dirs):
    """Verifies every skill referenced in each plugin README's bundled-skills
    list actually exists in that plugin's skills/ dir (catches dangling
    references like a removed or renamed skill)."""
    errors = []

    for plugin in plugin_dirs:
        plugin_skills = os.path.join(workspace_root, "plugins", "antigravity", plugin, "skills")
        if not os.path.isdir(plugin_skills):
            continue

        readme_path = os.path.join(workspace_root, "plugins", "antigravity", plugin, "README.md")
        if not os.path.isfile(readme_path):
            continue

        with open(readme_path, "r", encoding="utf-8") as f:
            content = f.read()

        section_match = re.search(r"## (?:\d+\. )?Bundled Skills.*?(?=\n## |\Z)", content, re.DOTALL)
        if not section_match:
            errors.append(f"{plugin}: could not find a 'Bundled Skills' section in the README")
            continue

        referenced = re.findall(r"\*\*`([a-z0-9-]+)`\*\*", section_match.group(0))
        if not referenced:
            errors.append(f"{plugin}: no skills parsed from the 'Bundled Skills' section")
            continue

        for name in referenced:
            if not os.path.isdir(os.path.join(plugin_skills, name)):
                errors.append(f"{plugin}: README references skill '{name}' not bundled in the plugin")

    assert not errors, "\n".join(errors)


def test_all_agents_have_canonical_sections(workspace_root, plugin_dirs):
    """Verifies all agent definition files in plugins/<name>/agents/
    strictly contain the 7 canonical architecture sections:
    1. # Role & Objective
    2. # When to Use & Routing Triggers
    3. # Operating Guidelines & Workflow
    4. # Tooling & Environment Protocol
    5. # Inputs, Outputs & Hand-off Protocol
    6. # Quality Standards & Anti-Patterns (Red Flags)
    7. # Verification & Completion Checklist"""
    required_sections = [
        "# Role & Objective",
        "# When to Use & Routing Triggers",
        "# Operating Guidelines & Workflow",
        "# Tooling & Environment Protocol",
        "# Inputs, Outputs & Hand-off Protocol",
        "# Quality Standards & Anti-Patterns (Red Flags)",
        "# Verification & Completion Checklist",
    ]
    errors = []

    # Check plugin agents (Antigravity canonical plugins)
    for plugin in plugin_dirs:
        plugin_agents_dir = os.path.join(workspace_root, "plugins", "antigravity", plugin, "agents")
        if not os.path.isdir(plugin_agents_dir):
            continue
        for fname in os.listdir(plugin_agents_dir):
            if not fname.endswith(".md"):
                continue
            agent_path = os.path.join(plugin_agents_dir, fname)
            with open(agent_path, "r", encoding="utf-8") as f:
                content = f.read()
            for section in required_sections:
                if section not in content:
                    errors.append(f"plugins/{plugin}/agents/{fname}: missing required section '{section}'")

    assert not errors, "\n".join(errors)


def test_plugin_rules_validity(workspace_root, plugin_dirs):
    """Verifies that plugins with rules directories (senior-dev, senior-dev-flutter,
    senior-data-engineer, python-backend, shared-context) contain valid markdown rules
    with non-empty content and valid frontmatter when present."""
    expected_rule_plugins = {
        "senior-dev": "senior-dev-rules.md",
        "senior-dev-flutter": "flutter-rules.md",
        "senior-data-engineer": "data-engineer-rules.md",
        "python-backend": "python-backend-rules.md",
        "shared-context": "shared-context-rules.md",
    }
    errors = []

    for plugin, rule_file in expected_rule_plugins.items():
        rule_path = os.path.join(workspace_root, "plugins", "antigravity", plugin, "rules", rule_file)
        if not os.path.isfile(rule_path):
            errors.append(f"plugins/{plugin}/rules/{rule_file}: rule file does not exist")
            continue

        with open(rule_path, "r", encoding="utf-8") as f:
            content = f.read()

        if len(content.strip()) < 50:
            errors.append(f"plugins/{plugin}/rules/{rule_file}: rule file is suspiciously short or empty")

        match = re.search(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
        if match:
            try:
                data = yaml.safe_load(match.group(1))
                if not isinstance(data, dict):
                    errors.append(f"plugins/{plugin}/rules/{rule_file}: frontmatter must be a YAML mapping")
            except Exception as e:
                errors.append(f"plugins/{plugin}/rules/{rule_file}: invalid YAML frontmatter ({e})")

    assert not errors, "\n".join(errors)


def test_command_workflows_exist_and_mirrored(workspace_root):
    """Verifies all 9 core command workflows exist in workflows/ and are mirrored
    to .agents/workflows/ so Antigravity registers them as slash commands."""
    core_commands = {
        "spec-workflow.md": "/spec",
        "plan-workflow.md": "/plan",
        "build-workflow.md": "/build",
        "test-workflow.md": "/test",
        "constraints-workflow.md": "/constraints",
        "review-workflow.md": "/review",
        "perf-workflow.md": "/perf",
        "code-simplify-workflow.md": "/code-simplify",
        "ship-workflow.md": "/ship",
    }
    errors = []

    for wf_file, cmd in core_commands.items():
        root_wf = os.path.join(workspace_root, "workflows", wf_file)
        agent_wf = os.path.join(workspace_root, ".agents", "workflows", wf_file)

        if not os.path.isfile(root_wf):
            errors.append(f"workflows/{wf_file}: missing core workflow file")
            continue
        if not os.path.isfile(agent_wf):
            errors.append(f".agents/workflows/{wf_file}: missing mirrored workflow file in .agents/workflows")
            continue

        with open(root_wf, "r", encoding="utf-8") as f:
            content = f.read()

        if cmd not in content:
            errors.append(f"workflows/{wf_file}: does not mention command '{cmd}'")

    assert not errors, "\n".join(errors)


def test_agents_execution_policy_and_tools(workspace_root, plugin_dirs):
    """Verifies that no agent definition in plugins/*/agents/
    has commandExecutionPolicy: 'off' (which revokes run_command and paralyzes Antigravity),
    and enforces least-privilege tool profiles by role:
    - Read-only reviewers (critic, compliance-verifier, flutter-reviewer): require run_command & view_file,
      forbid write_to_file & replace_file_content.
    - Doc-only writers (product-analyst): require view_file, write_to_file & replace_file_content,
      forbid run_command.
    - All other agents: require run_command, view_file, write_to_file & replace_file_content."""
    search_dirs = []
    for p in plugin_dirs:
        plugin_agents = os.path.join(workspace_root, "plugins", "antigravity", p, "agents")
        if os.path.isdir(plugin_agents):
            search_dirs.append(plugin_agents)

    errors = []
    for s_dir in search_dirs:
        if not os.path.isdir(s_dir):
            continue
        for fname in os.listdir(s_dir):
            if not fname.endswith(".md") or fname == "README.md":
                continue
            agent_name = fname[:-3]
            role = _agent_tool_role(agent_name)
            path = os.path.join(s_dir, fname)
            rel_path = os.path.relpath(path, workspace_root)
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()

            match = re.search(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
            if not match:
                errors.append(f"{rel_path}: missing YAML frontmatter")
                continue

            try:
                fm = yaml.safe_load(match.group(1))
            except Exception as e:
                errors.append(f"{rel_path}: YAML parsing error: {e}")
                continue

            policy = fm.get("commandExecutionPolicy")
            if policy == "off":
                errors.append(f"{rel_path}: commandExecutionPolicy cannot be 'off' (must be 'auto')")

            tools = fm.get("tools")
            if tools is not None:
                missing_req = [t for t in AGY_REQUIRED_TOOLS_BY_ROLE[role] if t not in tools]
                if missing_req:
                    errors.append(
                        f"{rel_path}: {role} 'tools' list missing required tools {missing_req}"
                    )
                present_forb = [t for t in AGY_FORBIDDEN_TOOLS_BY_ROLE[role] if t in tools]
                if present_forb:
                    errors.append(
                        f"{rel_path}: {role} 'tools' list contains forbidden tools {present_forb}"
                    )

    assert not errors, "\n".join(errors)


def test_claude_plugins_manifest_and_tools(workspace_root):
    """Verifies all Claude Code specialized plugins in plugins/claude/
    declare valid .claude-plugin/plugin.json manifests and pure Claude Code tools
    (Bash, Read, Write, Edit, Glob, Grep, Agent) with zero Antigravity tool leakage
    across frontmatter, markdown bodies, and hooks.json."""
    claude_plugins_dir = os.path.join(workspace_root, "plugins", "claude")
    assert os.path.isdir(claude_plugins_dir), "plugins/claude directory does not exist"

    valid_claude_tools = CLAUDE_CODE_TOOLS
    antigravity_only_tools = {
        "run_command",
        "view_file",
        "write_to_file",
        "replace_file_content",
        "invoke_subagent",
        "manage_subagents",
        "call_mcp_tool",
    }
    errors = []

    for plugin_name in os.listdir(claude_plugins_dir):
        plugin_path = os.path.join(claude_plugins_dir, plugin_name)
        if not os.path.isdir(plugin_path) or plugin_name == ".DS_Store":
            continue

        manifest_path = os.path.join(plugin_path, ".claude-plugin", "plugin.json")
        if not os.path.isfile(manifest_path):
            errors.append(f"plugins/claude/{plugin_name}: missing .claude-plugin/plugin.json")
            continue

        with open(manifest_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("name") != plugin_name:
            errors.append(f"plugins/claude/{plugin_name}: manifest name '{data.get('name')}' != '{plugin_name}'")

        hooks_json_path = os.path.join(plugin_path, "hooks.json")
        if os.path.isfile(hooks_json_path):
            with open(hooks_json_path, "r", encoding="utf-8") as f:
                hooks_raw = f.read()
            hooks_data = json.loads(hooks_raw)
            if "hooks" not in hooks_data:
                errors.append(f"plugins/claude/{plugin_name}/hooks.json: missing top-level 'hooks' key")
            for forbidden in antigravity_only_tools:
                if forbidden in hooks_raw:
                    errors.append(
                        f"plugins/claude/{plugin_name}/hooks.json: leaked Antigravity tool '{forbidden}'"
                    )

        agents_dir = os.path.join(plugin_path, "agents")
        if os.path.isdir(agents_dir):
            for fname in os.listdir(agents_dir):
                if not fname.endswith(".md"):
                    continue
                fpath = os.path.join(agents_dir, fname)
                with open(fpath, "r", encoding="utf-8") as f:
                    content = f.read()
                match = re.search(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
                if not match:
                    errors.append(f"plugins/claude/{plugin_name}/agents/{fname}: missing YAML frontmatter")
                    continue
                fm = yaml.safe_load(match.group(1))
                tools = fm.get("tools", [])
                role = _agent_tool_role(fname[:-3])
                for t in tools:
                    if not _is_claude_tool(t):
                        errors.append(f"plugins/claude/{plugin_name}/agents/{fname}: non-Claude tool '{t}'")
                    if t in antigravity_only_tools:
                        errors.append(f"plugins/claude/{plugin_name}/agents/{fname}: leaked Antigravity tool '{t}'")
                for req in CLAUDE_REQUIRED_TOOLS_BY_ROLE[role]:
                    if req not in tools:
                        errors.append(
                            f"plugins/claude/{plugin_name}/agents/{fname}: {role} agent missing Claude tool '{req}'"
                        )
                for forb in CLAUDE_FORBIDDEN_TOOLS_BY_ROLE[role]:
                    if forb in tools:
                        errors.append(
                            f"plugins/claude/{plugin_name}/agents/{fname}: {role} agent must NOT declare '{forb}'"
                        )
                for key in ("subagent", "mainAgent", "commandExecutionPolicy"):
                    if key in fm:
                        errors.append(f"plugins/claude/{plugin_name}/agents/{fname}: leaked Antigravity key '{key}'")
                for forbidden in antigravity_only_tools:
                    if forbidden in content:
                        errors.append(
                            f"plugins/claude/{plugin_name}/agents/{fname}: leaked Antigravity tool '{forbidden}' in body"
                        )

    assert not errors, "\n".join(errors)





def test_claude_marketplace_manifest(workspace_root):
    """Verifies .claude-plugin/marketplace.json exists, is valid JSON,
    and all declared plugin sources exist on disk."""
    market_path = os.path.join(workspace_root, ".claude-plugin", "marketplace.json")
    assert os.path.isfile(market_path), ".claude-plugin/marketplace.json does not exist"

    with open(market_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data.get("name") == "expert-ai-developer-skills"
    assert "plugins" in data and len(data["plugins"]) >= 5

    errors = []
    for p in data["plugins"]:
        source = p.get("source")
        if not source:
            errors.append(f"Plugin '{p.get('name')}' missing 'source'")
            continue
        full_path = os.path.normpath(os.path.join(workspace_root, source))
        if not os.path.isdir(full_path):
            errors.append(f"Plugin '{p.get('name')}' source path does not exist: {source}")

    assert not errors, "\n".join(errors)


def test_senior_dev_llm_wiki_triage_and_parallel_dag(workspace_root):
    """Verifies that senior-dev bundles context-capture, context-restore, and
    loop-engineering across both ecosystems, configures the Mandatory Discovery
    Triage Gate and Parallel Fan-Out/Worktree DAG in senior-dev-orchestrator.md,
    and allows context/memory/ writes in orchestrator-role-gate.js."""
    required_new_skills = ("context-capture", "context-restore", "loop-engineering")

    for ecosystem in ("antigravity", "claude"):
        skills_dir = os.path.join(workspace_root, "plugins", ecosystem, "senior-dev", "skills")
        for skill in required_new_skills:
            skill_md = os.path.join(skills_dir, skill, "SKILL.md")
            assert os.path.isfile(skill_md), (
                f"plugins/{ecosystem}/senior-dev/skills/{skill}/SKILL.md is missing"
            )

    orchestrator_path = os.path.join(
        workspace_root, "plugins", "antigravity", "senior-dev", "agents", "senior-dev-orchestrator.md"
    )
    with open(orchestrator_path, "r", encoding="utf-8") as f:
        orch_content = f.read()

    match = re.search(r"^---\s*\n(.*?)\n---\s*\n", orch_content, re.DOTALL)
    assert match, "senior-dev-orchestrator.md missing YAML frontmatter"
    fm = yaml.safe_load(match.group(1))
    orch_skills = fm.get("skills", [])
    for skill in required_new_skills:
        assert f"skills/{skill}" in orch_skills, (
            f"senior-dev-orchestrator.md frontmatter 'skills' missing '{skill}'"
        )

    for expected_phrase in (
        "Discovery & Architecture Triage",
        "product-analyst",
        "architect-engineer",
        "context/memory/MEMORY.md",
        "Disjoint File",
        "Worktree",
    ):
        assert expected_phrase in orch_content, (
            f"senior-dev-orchestrator.md missing required DAG phrase: '{expected_phrase}'"
        )

    hook_path = os.path.join(
        workspace_root, "plugins", "antigravity", "senior-dev", "hooks", "orchestrator-role-gate.js"
    )
    with open(hook_path, "r", encoding="utf-8") as f:
        hook_content = f.read()
    assert "/context/memory/" in hook_content, (
        "orchestrator-role-gate.js must explicitly allow '/context/memory/' paths"
    )


def test_ecosystem_plugins_llm_wiki_and_parallel_upgrades(workspace_root):
    """Verifies that senior-dev-flutter, python-backend, senior-data-engineer,
    and sql-query-optimizer bundle context-capture and context-restore in both
    ecosystems (plus loop-engineering in senior-dev-flutter and python-backend),
    and that flutter-feature-orchestrator.md, senior-data-engineer.md, and
    sql-query-optimizer.md reference context/memory/MEMORY.md in both ecosystems."""
    expected_bundled = {
        "senior-dev-flutter": ("context-capture", "context-restore", "loop-engineering"),
        "python-backend": ("context-capture", "context-restore", "loop-engineering"),
        "senior-data-engineer": ("context-capture", "context-restore"),
        "sql-query-optimizer": ("context-capture", "context-restore"),
    }

    for ecosystem in ("antigravity", "claude"):
        for plugin, skills in expected_bundled.items():
            for skill in skills:
                skill_md = os.path.join(
                    workspace_root, "plugins", ecosystem, plugin, "skills", skill, "SKILL.md"
                )
                assert os.path.isfile(skill_md), (
                    f"plugins/{ecosystem}/{plugin}/skills/{skill}/SKILL.md is missing"
                )

    expected_agents = (
        ("senior-dev-flutter", "flutter-feature-orchestrator.md"),
        ("senior-data-engineer", "senior-data-engineer.md"),
        ("sql-query-optimizer", "sql-query-optimizer.md"),
    )

    for ecosystem in ("antigravity", "claude"):
        for plugin, agent_fname in expected_agents:
            agent_path = os.path.join(
                workspace_root, "plugins", ecosystem, plugin, "agents", agent_fname
            )
            assert os.path.isfile(agent_path), f"Missing {agent_path}"
            with open(agent_path, "r", encoding="utf-8") as f:
                content = f.read()
            assert "context/memory/MEMORY.md" in content, (
                f"plugins/{ecosystem}/{plugin}/agents/{agent_fname} missing 'context/memory/MEMORY.md'"
            )


def test_ui_ux_designer_agent_and_skill_parity(workspace_root):
    """Verifies that ui-ux-designer skill and agent exist with complete parity across ecosystems:
    1. skills/ui-ux-designer/SKILL.md exists and contains required sections.
    2. skills/ui-ux-designer/references/design-md-template.md exists.
    3. plugins/antigravity/senior-dev/agents/ui-ux-designer.md exists with frontmatter
       name: ui-ux-designer, commandExecutionPolicy: auto, model: inherit,
       Antigravity tools (run_command, view_file, write_to_file, replace_file_content,
       list_dir, grep_search, find_by_name, ask_question), and references root DESIGN.md
       plus the `## Design` section of docs/<feature-name>/spec.md.
    4. plugins/claude/senior-dev/agents/ui-ux-designer.md exists with pure Claude tools
       (Bash, Read, Write, Edit, Glob, Grep) and zero Antigravity tool bleed.
    5. In both ecosystems (antigravity, claude),
       plugins/<ecosystem>/senior-dev/skills/ui-ux-designer/SKILL.md exists.
    6. senior-dev-orchestrator.md references ui-ux-designer, DESIGN.md and the spec.md `## Design` section.
    """
    # 1. Canonical skill and required sections
    skill_path = os.path.join(workspace_root, "skills", "ui-ux-designer", "SKILL.md")
    assert os.path.isfile(skill_path), f"Missing canonical skill {skill_path}"
    with open(skill_path, "r", encoding="utf-8") as f:
        skill_content = f.read()

    required_sections = (
        "## Overview",
        "## When to Use",
        "## Process: The Standard `design.md` Lifecycle",
        "## Multi-Platform Guidelines",
        "## Usage & Tooling Integration",
        "## Hand-off Protocol",
        "## Anti-Patterns & Red Flags",
        "## Verification & Quality Gates",
    )
    for section in required_sections:
        assert section in skill_content, f"skills/ui-ux-designer/SKILL.md missing section '{section}'"

    # 2. Design template reference
    template_path = os.path.join(
        workspace_root, "skills", "ui-ux-designer", "references", "design-md-template.md"
    )
    assert os.path.isfile(template_path), f"Missing design template {template_path}"

    # 3. Antigravity agent definition
    agy_agent_path = os.path.join(
        workspace_root, "plugins", "antigravity", "senior-dev", "agents", "ui-ux-designer.md"
    )
    assert os.path.isfile(agy_agent_path), f"Missing {agy_agent_path}"
    with open(agy_agent_path, "r", encoding="utf-8") as f:
        agy_content = f.read()

    match_agy = re.search(r"^---\s*\n(.*?)\n---\s*\n", agy_content, re.DOTALL)
    assert match_agy, f"{agy_agent_path} missing YAML frontmatter"
    agy_fm = yaml.safe_load(match_agy.group(1))

    assert agy_fm.get("name") == "ui-ux-designer", f"Expected name 'ui-ux-designer', got {agy_fm.get('name')}"
    assert agy_fm.get("commandExecutionPolicy") == "auto", (
        f"Expected commandExecutionPolicy 'auto', got {agy_fm.get('commandExecutionPolicy')}"
    )
    assert agy_fm.get("model") == "flash", f"Expected model 'flash', got {agy_fm.get('model')}"

    expected_agy_tools = [
        "run_command",
        "view_file",
        "write_to_file",
        "replace_file_content",
        "list_dir",
        "grep_search",
        "find_by_name",
        "ask_question",
    ]
    agy_tools = agy_fm.get("tools", [])
    for tool in expected_agy_tools:
        assert tool in agy_tools, f"Antigravity agent ui-ux-designer missing tool '{tool}'"

    assert "DESIGN.md" in agy_content, f"{agy_agent_path} must reference root 'DESIGN.md'"
    assert "docs/<feature-name>/spec.md" in agy_content and "## Design" in agy_content, (
        f"{agy_agent_path} must reference the '## Design' section of docs/<feature-name>/spec.md"
    )

    # 4. Claude Code agent definition and zero Antigravity tool bleed
    claude_agent_path = os.path.join(
        workspace_root, "plugins", "claude", "senior-dev", "agents", "ui-ux-designer.md"
    )
    assert os.path.isfile(claude_agent_path), f"Missing {claude_agent_path}"
    with open(claude_agent_path, "r", encoding="utf-8") as f:
        claude_content = f.read()

    match_claude = re.search(r"^---\s*\n(.*?)\n---\s*\n", claude_content, re.DOTALL)
    assert match_claude, f"{claude_agent_path} missing YAML frontmatter"
    claude_fm = yaml.safe_load(match_claude.group(1))

    valid_claude_tools = CLAUDE_CODE_TOOLS
    antigravity_only_tools = {
        "run_command",
        "view_file",
        "write_to_file",
        "replace_file_content",
        "invoke_subagent",
        "manage_subagents",
        "call_mcp_tool",
    }
    claude_tools = claude_fm.get("tools", [])
    assert claude_tools, f"{claude_agent_path} must declare tools"
    for tool in claude_tools:
        assert _is_claude_tool(tool), f"Invalid Claude tool '{tool}' in {claude_agent_path}"
        assert tool not in antigravity_only_tools, f"Leaked Antigravity tool '{tool}' in {claude_agent_path}"

    for forbidden in antigravity_only_tools:
        assert forbidden not in claude_content, (
            f"{claude_agent_path} body leaked Antigravity tool '{forbidden}'"
        )

    # 5. Bundled skills in both ecosystems
    for ecosystem in ("antigravity", "claude"):
        bundled_skill_path = os.path.join(
            workspace_root, "plugins", ecosystem, "senior-dev", "skills", "ui-ux-designer", "SKILL.md"
        )
        assert os.path.isfile(bundled_skill_path), f"Missing {bundled_skill_path}"

    # 6. senior-dev-orchestrator.md references ui-ux-designer, DESIGN.md and spec.md ## Design
    for ecosystem in ("antigravity", "claude"):
        orch_path = os.path.join(
            workspace_root, "plugins", ecosystem, "senior-dev", "agents", "senior-dev-orchestrator.md"
        )
        assert os.path.isfile(orch_path), f"Missing {orch_path}"
        with open(orch_path, "r", encoding="utf-8") as f:
            orch_text = f.read()
        assert "ui-ux-designer" in orch_text, f"{orch_path} missing reference to 'ui-ux-designer'"
        assert "DESIGN.md" in orch_text, f"{orch_path} missing reference to 'DESIGN.md'"
        assert "## Design" in orch_text, f"{orch_path} missing reference to spec.md '## Design'"


def test_senior_dev_git_branch_governance_and_scope_drift(workspace_root):
    """Verifies that senior-dev enforces automated Git Branch Governance (auto-creation of
    feat/<slug> from base branches) and Scope Drift detection across both ecosystems."""
    # 1. Check orchestrator markdown in both ecosystems
    for ecosystem in ("antigravity", "claude"):
        orch_path = os.path.join(
            workspace_root, "plugins", ecosystem, "senior-dev", "agents", "senior-dev-orchestrator.md"
        )
        assert os.path.isfile(orch_path), f"Missing {orch_path}"
        with open(orch_path, "r", encoding="utf-8") as f:
            orch_text = f.read()
        assert "Git Branch Governance" in orch_text, f"{orch_path} missing 'Git Branch Governance'"
        assert "Scope Drift" in orch_text, f"{orch_path} missing 'Scope Drift'"
        assert "feat/<" in orch_text or "feat/" in orch_text, f"{orch_path} missing Conventional branch prefix"

    # 2. Check rules in senior-dev
    for ecosystem in ("antigravity", "claude"):
        rules_path = os.path.join(
            workspace_root, "plugins", ecosystem, "senior-dev", "rules", "senior-dev-rules.md"
        )
        if os.path.isfile(rules_path):
            with open(rules_path, "r", encoding="utf-8") as f:
                rules_text = f.read()
            assert "Git Branch Governance" in rules_text, f"{rules_path} missing 'Git Branch Governance'"
            assert "Scope Drift" in rules_text, f"{rules_path} missing 'Scope Drift'"

    # 3. Check canonical skill
    skill_path = os.path.join(workspace_root, "skills", "senior-dev-orchestrator", "SKILL.md")
    assert os.path.isfile(skill_path), f"Missing {skill_path}"
    with open(skill_path, "r", encoding="utf-8") as f:
        skill_text = f.read()
    assert "Git Branch Governance" in skill_text, f"{skill_path} missing 'Git Branch Governance'"
    assert "Scope Drift" in skill_text, f"{skill_path} missing 'Scope Drift'"

    # 4. Check hook protected branch safety checks
    for ecosystem in ("antigravity", "claude"):
        hook_path = os.path.join(
            workspace_root, "plugins", ecosystem, "senior-dev", "hooks", "orchestrator-role-gate.js"
        )
        assert os.path.isfile(hook_path), f"Missing {hook_path}"
        with open(hook_path, "r", encoding="utf-8") as f:
            hook_text = f.read()
        assert "PROTECTED BRANCH" in hook_text, f"{hook_path} missing PROTECTED BRANCH check"


def test_ecosystem_wide_git_branch_governance_and_scope_drift(workspace_root):
    """Verifies that senior-dev-flutter, python-backend, and senior-data-engineer enforce
    automated Git Branch Governance (auto-creation of feat/<slug> from base branches)
    and Scope Drift detection across both ecosystems, and senior-dev-flutter includes UI/UX."""
    domain_plugins = [
        ("senior-dev-flutter", "flutter-feature-orchestrator.md", "flutter-pre-tool-gate.js", "flutter-rules.md"),
        ("python-backend", "python-backend-orchestrator.md", "pre-tool-gate.js", "python-backend-rules.md"),
        ("senior-data-engineer", "senior-data-engineer.md", "data-safety-gate.js", "data-engineer-rules.md"),
    ]

    for plugin, orch_file, hook_file, rules_file in domain_plugins:
        # 1. Orchestrators in both ecosystems
        for ecosystem in ("antigravity", "claude"):
            orch_path = os.path.join(workspace_root, "plugins", ecosystem, plugin, "agents", orch_file)
            assert os.path.isfile(orch_path), f"Missing {orch_path}"
            with open(orch_path, "r", encoding="utf-8") as f:
                orch_text = f.read()
            assert "Git Branch Governance" in orch_text, f"{orch_path} missing 'Git Branch Governance'"
            assert "Scope Drift" in orch_text, f"{orch_path} missing 'Scope Drift'"
            assert "feat/<" in orch_text or "feat/" in orch_text, f"{orch_path} missing Conventional branch prefix"

            # Flutter-specific checks for UI/UX integration
            if plugin == "senior-dev-flutter":
                assert "ui-ux-designer" in orch_text, f"{orch_path} missing 'ui-ux-designer'"
                assert "DESIGN.md" in orch_text, f"{orch_path} missing 'DESIGN.md'"
                assert "## Design" in orch_text, f"{orch_path} missing spec.md '## Design'"

        # 2. Rules in Antigravity
        rules_path = os.path.join(workspace_root, "plugins", "antigravity", plugin, "rules", rules_file)
        assert os.path.isfile(rules_path), f"Missing {rules_path}"
        with open(rules_path, "r", encoding="utf-8") as f:
            rules_text = f.read()
        assert "Git Branch Governance" in rules_text, f"{rules_path} missing 'Git Branch Governance'"
        assert "Scope Drift" in rules_text, f"{rules_path} missing 'Scope Drift'"

        # 3. Hooks in both ecosystems
        for ecosystem in ("antigravity", "claude"):
            hook_path = os.path.join(workspace_root, "plugins", ecosystem, plugin, "hooks", hook_file)
            assert os.path.isfile(hook_path), f"Missing {hook_path}"
            with open(hook_path, "r", encoding="utf-8") as f:
                hook_text = f.read()
            assert "PROTECTED" in hook_text, f"{hook_path} missing PROTECTED branch check"
            assert "BRANCH GOVERNANCE" in hook_text, f"{hook_path} missing BRANCH GOVERNANCE in denial reason"

    # 4. Canonical Flutter skill
    flutter_skill = os.path.join(workspace_root, "skills", "flutter-senior-orchestration", "SKILL.md")
    assert os.path.isfile(flutter_skill), f"Missing {flutter_skill}"
    with open(flutter_skill, "r", encoding="utf-8") as f:
        skill_text = f.read()
    assert "Git Branch Governance" in skill_text, f"{flutter_skill} missing 'Git Branch Governance'"
    assert "Scope Drift" in skill_text, f"{flutter_skill} missing 'Scope Drift'"
    assert "ui-ux-designer" in skill_text, f"{flutter_skill} missing 'ui-ux-designer'"
    assert "DESIGN.md" in skill_text, f"{flutter_skill} missing 'DESIGN.md'"
    assert "docs/<feature-name>/spec.md" in skill_text, f"{flutter_skill} missing 'docs/<feature-name>/spec.md'"


def test_track17_feature_artifacts_and_user_alignment_gate(workspace_root):
    """Verifies Track 17:
    1. Feature discovery centralized in ONE file docs/<feature-name>/spec.md with fixed sections
       (## Product, ## Design, ## Architecture), each owned by one specialist; the legacy
       per-feature prd.md / design.md / architecture.md files are no longer referenced.
    2. Interactive User Alignment Gate (State 1 -> State 2 transition with ask_question).
    3. Reinforced Parallel Collision Prevention Analysis & Scoped Test Isolation."""
    # 1. Check Discovery agents in both ecosystems: shared spec.md, one owned section each
    discovery_agents = (
        ("product-analyst.md", "## Product"),
        ("ui-ux-designer.md", "## Design"),
        ("architect-engineer.md", "## Architecture"),
    )
    legacy_discovery_files = (
        "docs/<feature-name>/prd.md",
        "docs/<feature-name>/design.md",
        "docs/<feature-name>/architecture.md",
    )
    for ecosystem in ("antigravity", "claude"):
        for agent_file, owned_section in discovery_agents:
            agent_path = os.path.join(workspace_root, "plugins", ecosystem, "senior-dev", "agents", agent_file)
            with open(agent_path, "r", encoding="utf-8") as f:
                agent_text = f.read()
            assert "docs/<feature-name>/spec.md" in agent_text, f"{agent_path} missing docs/<feature-name>/spec.md"
            assert owned_section in agent_text, f"{agent_path} missing its owned spec.md section '{owned_section}'"
            assert f"edit **ONLY** `{owned_section}`" in agent_text, (
                f"{agent_path} must state it edits ONLY its own spec.md section '{owned_section}'"
            )
            for legacy in legacy_discovery_files:
                assert legacy not in agent_text, f"{agent_path} still references removed artifact {legacy}"

    # 2. Check Orchestrators for User Alignment Gate and Collision Analysis
    for ecosystem in ("antigravity", "claude"):
        for orch_plugin, orch_name in (("senior-dev", "senior-dev-orchestrator.md"), ("senior-dev-flutter", "flutter-feature-orchestrator.md")):
            orch_path = os.path.join(workspace_root, "plugins", ecosystem, orch_plugin, "agents", orch_name)
            with open(orch_path, "r", encoding="utf-8") as f:
                orch_text = f.read()
            assert "Interactive User Alignment Gate" in orch_text or "Alignment Gate" in orch_text, f"{orch_path} missing Alignment Gate"
            assert "Collision" in orch_text, f"{orch_path} missing Collision Analysis"
            assert "docs/<feature-name>/" in orch_text, f"{orch_path} missing docs/<feature-name>/ convention"
            assert "docs/<feature-name>/spec.md" in orch_text, f"{orch_path} missing docs/<feature-name>/spec.md"
            assert "sequentially" in orch_text, f"{orch_path} must run discovery specialists sequentially"
            for section in ("## Product", "## Design", "## Architecture"):
                assert section in orch_text, f"{orch_path} missing spec.md section '{section}'"
            assert "Return Contract" in orch_text, f"{orch_path} missing Worker Return Contract"

    # 3. Check AGENTS.md (.agents/ is gitignored and local-only, so tests never read it)
    for governance_file in ("AGENTS.md",):
        gov_path = os.path.join(workspace_root, governance_file)
        with open(gov_path, "r", encoding="utf-8") as f:
            gov_text = f.read()
        assert "docs/<feature-name>/" in gov_text, f"{gov_path} missing docs/<feature-name>/"
        assert "docs/<feature-name>/spec.md" in gov_text, f"{gov_path} missing docs/<feature-name>/spec.md"
        for legacy in ("docs/<feature-name>/prd.md", "docs/<feature-name>/design.md", "docs/<feature-name>/architecture.md"):
            assert legacy not in gov_text, f"{gov_path} still references removed artifact {legacy}"
        assert "Alignment Gate" in gov_text or "INTERACTIVE USER ALIGNMENT GATE" in gov_text, f"{gov_path} missing Alignment Gate"
        assert "Collision" in gov_text, f"{gov_path} missing Collision Analysis"


def test_track18_track19_tiered_sdlc_and_qa_matrix(workspace_root):
    """Verifies Track 18 & Track 19:
    1. Asserts presence and definitions of Tier 1 (Fast-Track), Tier 2 (Standard),
       and Tier 3 (Mission-Critical) in skills/loop-engineering/SKILL.md, AGENTS.md,
       and orchestrators across both ecosystems.
    2. Asserts presence of docs/<feature-name>/test-matrix.md in skills/qa-tester/SKILL.md
       and qa-tester.md in both ecosystems."""
    # 1. 3-Tier SDLC definitions in governance and loop-engineering skill
    core_sdlc_files = [
        os.path.join(workspace_root, "skills", "loop-engineering", "SKILL.md"),
        os.path.join(workspace_root, "AGENTS.md"),
    ]
    for file_path in core_sdlc_files:
        assert os.path.isfile(file_path), f"Missing {file_path}"
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "Tier 1" in content and "Fast-Track" in content, f"{file_path} missing Tier 1 (Fast-Track)"
        assert "Tier 2" in content and "Standard" in content, f"{file_path} missing Tier 2 (Standard)"
        assert "Tier 3" in content and "Mission-Critical" in content, f"{file_path} missing Tier 3 (Mission-Critical)"

    # Orchestrators in both ecosystems
    for ecosystem in ("antigravity", "claude"):
        for plugin, orch_file in (("senior-dev", "senior-dev-orchestrator.md"), ("senior-dev-flutter", "flutter-feature-orchestrator.md")):
            orch_path = os.path.join(workspace_root, "plugins", ecosystem, plugin, "agents", orch_file)
            assert os.path.isfile(orch_path), f"Missing {orch_path}"
            with open(orch_path, "r", encoding="utf-8") as f:
                content = f.read()
            assert "Tier 1" in content and "Fast-Track" in content, f"{orch_path} missing Tier 1 (Fast-Track)"
            assert "Tier 2" in content and "Standard" in content, f"{orch_path} missing Tier 2 (Standard)"
            assert "Tier 3" in content and "Mission-Critical" in content, f"{orch_path} missing Tier 3 (Mission-Critical)"

    # 2. QA Test Matrix artifact (docs/<feature-name>/test-matrix.md)
    qa_files = [
        os.path.join(workspace_root, "skills", "qa-tester", "SKILL.md"),
        os.path.join(workspace_root, "plugins", "antigravity", "senior-dev", "agents", "qa-tester.md"),
        os.path.join(workspace_root, "plugins", "claude", "senior-dev", "agents", "qa-tester.md"),
    ]
    for qa_file in qa_files:
        assert os.path.isfile(qa_file), f"Missing {qa_file}"
        with open(qa_file, "r", encoding="utf-8") as f:
            qa_text = f.read()
        assert "docs/<feature-name>/test-matrix.md" in qa_text, f"{qa_file} missing docs/<feature-name>/test-matrix.md"


def test_track20_track22_adversarial_committee_and_sync_parity(workspace_root):
    """Verifies Track 20 & Track 22:
    1. Asserts presence and valid frontmatter of critic.md, challenger.md, e2e-blackbox-tester.md
       in plugins/antigravity/senior-dev/agents/ and plugins/claude/senior-dev/agents/.
    2. Asserts zero tool bleed in Claude agents (no run_command, invoke_subagent, write_to_file, etc.).
    3. Asserts presence and frontmatter of canonical skills code-critic, adversarial-challenger,
       blackbox-tester across root skills/ and both plugin copies.
    4. Asserts reviewers return their report in the final message (<= 50 lines) and never reference
       the removed report files critic-review.md, adversarial-report.md, blackbox-report.md."""
    adversarial_agents = [
        ("critic.md", "critic", "code-critic"),
        ("challenger.md", "challenger", "adversarial-challenger"),
        ("e2e-blackbox-tester.md", "e2e-blackbox-tester", "blackbox-tester"),
    ]
    antigravity_only_tools = {
        "run_command",
        "view_file",
        "write_to_file",
        "replace_file_content",
        "invoke_subagent",
        "manage_subagents",
        "call_mcp_tool",
    }
    valid_claude_tools = CLAUDE_CODE_TOOLS
    removed_report_files = ("critic-review.md", "adversarial-report.md", "blackbox-report.md")

    # 1 & 2. Agent definitions and tool bleed check
    for agent_file, agent_name, skill_name in adversarial_agents:
        # Antigravity agent check
        agy_path = os.path.join(workspace_root, "plugins", "antigravity", "senior-dev", "agents", agent_file)
        assert os.path.isfile(agy_path), f"Missing Antigravity agent {agy_path}"
        with open(agy_path, "r", encoding="utf-8") as f:
            agy_content = f.read()
        agy_match = re.search(r"^---\s*\n(.*?)\n---\s*\n", agy_content, re.DOTALL)
        assert agy_match, f"{agy_path} missing frontmatter"
        agy_fm = yaml.safe_load(agy_match.group(1))
        assert agy_fm.get("name") == agent_name, f"{agy_path} name expected {agent_name}, got {agy_fm.get('name')}"
        assert agy_fm.get("commandExecutionPolicy") == "auto"
        assert agy_fm.get("model") == _expected_agy_model(agent_name)
        assert agy_fm.get("subagent") is True
        assert agy_fm.get("mainAgent") is False
        assert f"skills/{skill_name}" in agy_fm.get("skills", []), f"{agy_path} missing skill '{skill_name}'"

        # Claude Code agent check and zero tool bleed
        claude_path = os.path.join(workspace_root, "plugins", "claude", "senior-dev", "agents", agent_file)
        assert os.path.isfile(claude_path), f"Missing Claude agent {claude_path}"
        with open(claude_path, "r", encoding="utf-8") as f:
            claude_content = f.read()
        claude_match = re.search(r"^---\s*\n(.*?)\n---\s*\n", claude_content, re.DOTALL)
        assert claude_match, f"{claude_path} missing frontmatter"
        claude_fm = yaml.safe_load(claude_match.group(1))
        assert claude_fm.get("name") == agent_name
        expected_model = CLAUDE_AGENT_OVERRIDES.get(agent_name, {}).get("model", "inherit")
        assert claude_fm.get("model") == expected_model
        assert claude_fm.get("permissionMode") == "default"
        assert "subagent" not in claude_fm
        assert "commandExecutionPolicy" not in claude_fm
        assert skill_name in claude_fm.get("skills", []), f"{claude_path} missing skill '{skill_name}'"
        assert not any(str(sk).startswith("skills/") for sk in claude_fm.get("skills", [])), (
            f"{claude_path}: Claude Code preloads skills by bare name, not 'skills/<name>' paths"
        )

        for tool in claude_fm.get("tools", []):
            assert _is_claude_tool(tool), f"Invalid Claude tool '{tool}' in {claude_path}"
            assert tool not in antigravity_only_tools, f"Antigravity tool '{tool}' leaked in {claude_path}"

        for forbidden in antigravity_only_tools:
            assert forbidden not in claude_content, f"Antigravity tool '{forbidden}' leaked in body of {claude_path}"

        # Reviewer return contract: verdict returned in final message, no report file
        for reviewer_path, reviewer_content in ((agy_path, agy_content), (claude_path, claude_content)):
            assert "Return Contract" in reviewer_content, f"{reviewer_path} missing Return Contract"
            assert "final message" in reviewer_content, f"{reviewer_path} must return its report in the final message"
            assert "<= 50 lines" in reviewer_content, f"{reviewer_path} must cap the returned report at <= 50 lines"
            for removed in removed_report_files:
                assert removed not in reviewer_content, f"{reviewer_path} still references removed report file '{removed}'"

    # 3 & 4. Canonical skills return their report in the final message across root and both plugins
    adversarial_skills = [
        ("code-critic", "critic-review.md"),
        ("adversarial-challenger", "adversarial-report.md"),
        ("blackbox-tester", "blackbox-report.md"),
    ]
    skill_locations = [
        os.path.join(workspace_root, "skills"),
        os.path.join(workspace_root, "plugins", "antigravity", "senior-dev", "skills"),
        os.path.join(workspace_root, "plugins", "claude", "senior-dev", "skills"),
    ]
    for skill_name, artifact_name in adversarial_skills:
        for loc in skill_locations:
            skill_md = os.path.join(loc, skill_name, "SKILL.md")
            assert os.path.isfile(skill_md), f"Missing {skill_md}"
            with open(skill_md, "r", encoding="utf-8") as f:
                content = f.read()
            fm_match = re.search(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
            assert fm_match, f"{skill_md} missing YAML frontmatter"
            fm = yaml.safe_load(fm_match.group(1))
            assert fm.get("name") == skill_name, f"{skill_md} expected name '{skill_name}', got '{fm.get('name')}'"
            assert fm.get("description"), f"{skill_md} has empty description"
            assert "final message" in content, f"{skill_md} must return its report in the final message"
            assert artifact_name not in content, f"{skill_md} still references removed report file '{artifact_name}'"


def test_track21_orchestrators_canonical_structure_and_adversarial_dispatch(workspace_root):
    """Verifies Track 21:
    Asserts that senior-dev-orchestrator.md and flutter-feature-orchestrator.md in both ecosystems
    feature the 3-Tier Dynamic Routing Rubric, the Adversarial Committee dispatch for Tier 3,
    and the canonical 7-section structure."""
    canonical_sections = [
        "# Role & Objective",
        "# When to Use & Routing Triggers",
        "# Operating Guidelines & Workflow",
        "# Tooling & Environment Protocol",
        "# Inputs, Outputs & Hand-off Protocol",
        "# Quality Standards & Anti-Patterns (Red Flags)",
        "# Verification & Completion Checklist",
    ]
    orchestrator_matrix = [
        (
            "senior-dev",
            "senior-dev-orchestrator.md",
            ["Adversarial Verification Committee", "critic", "challenger", "e2e-blackbox-tester", "compliance-verifier"],
        ),
        (
            "senior-dev-flutter",
            "flutter-feature-orchestrator.md",
            ["Adversarial Review Committee", "flutter-reviewer", "flutter-release-engineer", "qa-tester"],
        ),
    ]

    for plugin, orch_file, expected_adversarial_terms in orchestrator_matrix:
        for ecosystem in ("antigravity", "claude"):
            orch_path = os.path.join(workspace_root, "plugins", ecosystem, plugin, "agents", orch_file)
            assert os.path.isfile(orch_path), f"Missing orchestrator {orch_path}"
            with open(orch_path, "r", encoding="utf-8") as f:
                content = f.read()

            # 1. 7 Canonical sections
            for sec in canonical_sections:
                assert sec in content, f"{orch_path} missing canonical section '{sec}'"

            # 2. 3-Tier Dynamic Routing Rubric
            assert "Tier 1" in content and "Fast-Track" in content, f"{orch_path} missing Tier 1 (Fast-Track)"
            assert "Tier 2" in content and "Standard" in content, f"{orch_path} missing Tier 2 (Standard)"
            assert "Tier 3" in content and "Mission-Critical" in content, f"{orch_path} missing Tier 3 (Mission-Critical)"

            # 3. Adversarial Committee dispatch for Tier 3
            for term in expected_adversarial_terms:
                assert term in content, f"{orch_path} missing Adversarial Committee term '{term}'"


def test_all_agents_have_exactly_one_frontmatter(workspace_root):
    """Verifies that every agent markdown file in plugins/*/*/agents/*.md has
    exactly one YAML frontmatter block with the '---' delimiter appearing
    exactly twice (opening and closing) and no duplicate frontmatter blocks exist."""
    pattern = os.path.join(workspace_root, "plugins", "*", "*", "agents", "*.md")
    agent_files = sorted(glob.glob(pattern))
    # 19 own agents x 2 ecosystems + 15 senior-dev specialists copied into Antigravity only
    # (6 flutter, 9 python-backend); Claude Code gets them via plugin "dependencies".
    assert len(agent_files) == 53, f"Expected exactly 53 agent files matching {pattern}, got {len(agent_files)}"

    errors = []
    for agent_path in agent_files:
        rel_path = os.path.relpath(agent_path, workspace_root)
        with open(agent_path, "r", encoding="utf-8") as f:
            content = f.read()

        lines = content.splitlines()
        if not lines or lines[0].strip() != "---":
            errors.append(f"{rel_path}: file must start with frontmatter delimiter '---'")
            continue

        delimiters = re.findall(r"^---\s*$", content, re.MULTILINE)
        if len(delimiters) != 2:
            errors.append(
                f"{rel_path}: expected exactly 2 '---' delimiters (opening and closing), found {len(delimiters)}"
            )
            continue

        fm_match = re.search(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", content, re.DOTALL)
        if not fm_match:
            errors.append(f"{rel_path}: could not extract frontmatter block")
            continue

        try:
            fm = yaml.safe_load(fm_match.group(1))
            if not isinstance(fm, dict):
                errors.append(f"{rel_path}: frontmatter must parse to a dictionary, got {type(fm)}")
        except Exception as e:
            errors.append(f"{rel_path}: failed to parse YAML frontmatter: {e}")

    assert not errors, "\n".join(errors)


def test_track23_track26_universal_multi_plugin_standardization(workspace_root):
    """Verifies Tracks 23 through 26:
    1. Asserts all 3 orchestrators (senior-dev-orchestrator.md, flutter-feature-orchestrator.md,
       python-backend-orchestrator.md) in both antigravity and claude:
       - Contain the 3-Tier Dynamic SDLC / Routing Rubric (Tier 1, Tier 2, Tier 3).
       - Contain the Interactive User Alignment Gate (ask_question).
       - Reference feature artifacts centralization in docs/<feature-name>/.
    2. Asserts specialist agents (senior-data-engineer.md, sql-query-optimizer.md, context-keeper.md)
       in both ecosystems:
       - Feature the canonical 7 sections.
       - Reference docs/<feature-name>/ conventions.
       - Feature 3-Tier SDLC / Triage for data pipelines and SQL tuning.
    3. Asserts rules files (python-backend-rules.md, data-engineer-rules.md,
       sql-optimization-rules.md, shared-context-rules.md, gitflow-rules.md,
       docs-and-quality-rules.md, multi-agent-ops-rules.md):
       - Reference docs/<feature-name>/ (or documentation conventions).
       - Enforce branch governance or 3-Tier SDLC.
    4. Confirms exactly 38 agent definition files exist across both ecosystems."""
    # 1. Orchestrators in both ecosystems
    orchestrators = [
        ("senior-dev", "senior-dev-orchestrator.md"),
        ("senior-dev-flutter", "flutter-feature-orchestrator.md"),
        ("python-backend", "python-backend-orchestrator.md"),
    ]
    for eco in ("antigravity", "claude"):
        for plugin, orch_file in orchestrators:
            orch_path = os.path.join(workspace_root, "plugins", eco, plugin, "agents", orch_file)
            assert os.path.isfile(orch_path), f"Missing orchestrator {orch_path}"
            with open(orch_path, "r", encoding="utf-8") as f:
                content = f.read()

            for tier in ("Tier 1", "Tier 2", "Tier 3"):
                assert tier in content, f"{orch_path} missing '{tier}'"
            ask_tool = "ask_question" if eco == "antigravity" else "AskUserQuestion"
            assert ask_tool in content, f"{orch_path} missing '{ask_tool}'"
            assert "docs/<feature-name>/" in content, f"{orch_path} missing 'docs/<feature-name>/'"

    # 2. Specialist agents in both ecosystems
    specialists = [
        ("senior-data-engineer", "senior-data-engineer.md"),
        ("sql-query-optimizer", "sql-query-optimizer.md"),
        ("shared-context", "context-keeper.md"),
    ]
    canonical_sections = [
        "# Role & Objective",
        "# When to Use & Routing Triggers",
        "# Operating Guidelines & Workflow",
        "# Tooling & Environment Protocol",
        "# Inputs, Outputs & Hand-off Protocol",
        "# Quality Standards & Anti-Patterns (Red Flags)",
        "# Verification & Completion Checklist",
    ]
    for eco in ("antigravity", "claude"):
        for plugin, agent_file in specialists:
            agent_path = os.path.join(workspace_root, "plugins", eco, plugin, "agents", agent_file)
            assert os.path.isfile(agent_path), f"Missing specialist agent {agent_path}"
            with open(agent_path, "r", encoding="utf-8") as f:
                content = f.read()

            for sec in canonical_sections:
                assert sec in content, f"{agent_path} missing canonical section '{sec}'"
            assert "docs/<feature-name>/" in content, f"{agent_path} missing 'docs/<feature-name>/'"
            if agent_file in ("senior-data-engineer.md", "sql-query-optimizer.md"):
                for tier in ("Tier 1", "Tier 2", "Tier 3"):
                    assert tier in content, f"{agent_path} missing '{tier}'"

    # 3. Rules files in antigravity
    rules_map = {
        "python-backend": "python-backend-rules.md",
        "senior-data-engineer": "data-engineer-rules.md",
        "sql-query-optimizer": "sql-optimization-rules.md",
        "shared-context": "shared-context-rules.md",
        "git-workflow": "gitflow-rules.md",
        "docs-and-quality": "docs-and-quality-rules.md",
        "multi-agent-ops": "multi-agent-ops-rules.md",
    }
    for plugin, rfile in rules_map.items():
        rpath = os.path.join(workspace_root, "plugins", "antigravity", plugin, "rules", rfile)
        assert os.path.isfile(rpath), f"Missing rule file {rpath}"
        with open(rpath, "r", encoding="utf-8") as f:
            rcontent = f.read()

        assert "docs/<feature-name>/" in rcontent or "docs" in rcontent, f"{rpath} missing docs reference"
        has_bg = any(k in rcontent for k in ("Branch Protection", "Branch Governance", "branch", "feat/"))
        has_sdlc = any(k in rcontent for k in ("Tier 1", "3-Tier", "SDLC", "tiers"))
        assert has_bg or has_sdlc, f"{rpath} missing branch governance or 3-Tier SDLC"

    # 4. Total agent files count parity
    pattern = os.path.join(workspace_root, "plugins", "*", "*", "agents", "*.md")
    agent_files = sorted(glob.glob(pattern))
    assert len(agent_files) == 53, f"Expected exactly 53 agents across both ecosystems, got {len(agent_files)}"


def test_antigravity_subagents_strict_tool_registry_whitelist(workspace_root, plugin_dirs):
    """Verifies every Antigravity subagent YAML frontmatter declares only valid
    Antigravity static subagent registry tools and explicitly forbids 'call_mcp_tool'
    (preventing 'unknown component: tool \"call_mcp_tool\" not found in registry')."""
    valid_antigravity_subagent_tools = {
        "run_command",
        "view_file",
        "write_to_file",
        "replace_file_content",
        "list_dir",
        "grep_search",
        "find_by_name",
        "ask_question",
        "invoke_subagent",
        "manage_subagents",
        "send_message",
    }
    errors = []

    for plugin in plugin_dirs:
        agents_dir = os.path.join(workspace_root, "plugins", "antigravity", plugin, "agents")
        if not os.path.isdir(agents_dir):
            continue

        for fname in sorted(os.listdir(agents_dir)):
            if not fname.endswith(".md"):
                continue
            agent_path = os.path.join(agents_dir, fname)
            rel_path = os.path.relpath(agent_path, workspace_root)

            with open(agent_path, "r", encoding="utf-8") as f:
                content = f.read()

            match = re.search(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
            if not match:
                errors.append(f"{rel_path}: missing or invalid YAML frontmatter")
                continue

            fm = yaml.safe_load(match.group(1))
            tools = fm.get("tools", [])
            assert "call_mcp_tool" not in tools, (
                f"{rel_path}: forbidden 'call_mcp_tool' found in static subagent tools"
            )
            for tool in tools:
                if tool not in valid_antigravity_subagent_tools:
                    errors.append(
                        f"{rel_path}: tool '{tool}' is not in the Antigravity static subagent registry whitelist"
                    )

    assert not errors, "\n".join(errors)


def test_track28_concise_templates_google_design_md_and_fail_honest_e2e(workspace_root):
    """Verifies Track 28 concise artifact templates, official Google 2-layer DESIGN.md
    template, target-project AGENTS.md template, and fail-honest Playwright E2E contracts."""
    # 1. Google DESIGN.md template (<= 110 lines, YAML keys + 8 official sections)
    design_tpl_path = os.path.join(
        workspace_root, "skills", "ui-ux-designer", "references", "design-md-template.md"
    )
    assert os.path.isfile(design_tpl_path), f"Missing {design_tpl_path}"
    with open(design_tpl_path, "r", encoding="utf-8") as f:
        design_tpl = f.read()
    design_lines = design_tpl.splitlines()
    assert len(design_lines) <= 110, (
        f"design-md-template.md exceeds 110 lines ({len(design_lines)} lines)"
    )
    assert design_tpl.startswith("---\n"), "design-md-template.md must start with YAML frontmatter"
    fm_match = re.search(r"^---\s*\n(.*?)\n---\s*\n", design_tpl, re.DOTALL)
    assert fm_match, "design-md-template.md has invalid YAML frontmatter"
    design_fm = yaml.safe_load(fm_match.group(1))
    assert isinstance(design_fm, dict), "design-md-template.md frontmatter must be a mapping"
    for key in ("name", "version", "colors", "typography", "rounded", "spacing", "components"):
        assert key in design_fm, f"design-md-template.md frontmatter missing key '{key}'"
    for section in (
        "## Overview",
        "## Colors",
        "## Typography",
        "## Layout",
        "## Elevation & Depth",
        "## Shapes",
        "## Components",
        "## Do's and Don'ts",
    ):
        assert section in design_tpl, f"design-md-template.md missing official section '{section}'"

    # 2. Concise PRD template (<= 50 lines)
    prd_tpl_path = os.path.join(
        workspace_root, "skills", "product-analyst", "references", "prd-template.md"
    )
    assert os.path.isfile(prd_tpl_path), f"Missing {prd_tpl_path}"
    with open(prd_tpl_path, "r", encoding="utf-8") as f:
        prd_tpl = f.read()
    assert len(prd_tpl.splitlines()) <= 50, (
        f"prd-template.md exceeds 50 lines ({len(prd_tpl.splitlines())} lines)"
    )
    for token in ("Objective", "Scope", "User Stories", "As a", "Acceptance Criteria"):
        assert token in prd_tpl, f"prd-template.md missing '{token}'"

    # 3. Concise ADR template (<= 45 lines)
    adr_tpl_path = os.path.join(
        workspace_root, "skills", "senior-architect-engineering", "references", "adr-template.md"
    )
    assert os.path.isfile(adr_tpl_path), f"Missing {adr_tpl_path}"
    with open(adr_tpl_path, "r", encoding="utf-8") as f:
        adr_tpl = f.read()
    assert len(adr_tpl.splitlines()) <= 45, (
        f"adr-template.md exceeds 45 lines ({len(adr_tpl.splitlines())} lines)"
    )
    for token in ("Context", "Options Considered", "Decision & Justification", "Trade-offs"):
        assert token in adr_tpl, f"adr-template.md missing '{token}'"

    # 4. Concise QA Test Matrix template (<= 55 lines)
    qa_tpl_path = os.path.join(
        workspace_root, "skills", "qa-tester", "references", "test-matrix-template.md"
    )
    assert os.path.isfile(qa_tpl_path), f"Missing {qa_tpl_path}"
    with open(qa_tpl_path, "r", encoding="utf-8") as f:
        qa_tpl = f.read()
    assert len(qa_tpl.splitlines()) <= 55, (
        f"test-matrix-template.md exceeds 55 lines ({len(qa_tpl.splitlines())} lines)"
    )
    for token in ("Objective", "Steps", "Expected Result"):
        assert token in qa_tpl, f"test-matrix-template.md missing '{token}'"

    # 5. Target-project AGENTS.md template (<= 70 lines)
    agents_tpl_path = os.path.join(
        workspace_root, "skills", "loop-engineering", "references", "project-agents-template.md"
    )
    assert os.path.isfile(agents_tpl_path), f"Missing {agents_tpl_path}"
    with open(agents_tpl_path, "r", encoding="utf-8") as f:
        agents_tpl = f.read()
    assert len(agents_tpl.splitlines()) <= 70, (
        f"project-agents-template.md exceeds 70 lines ({len(agents_tpl.splitlines())} lines)"
    )
    for token in ("DESIGN.md", "context/memory/MEMORY.md"):
        assert token in agents_tpl, f"project-agents-template.md missing '{token}'"

    # 6. Adversarial & black-box report templates (each <= 50 lines)
    for rel_tpl in (
        os.path.join("skills", "blackbox-tester", "references", "blackbox-report-template.md"),
        os.path.join("skills", "code-critic", "references", "critic-review-template.md"),
        os.path.join("skills", "adversarial-challenger", "references", "adversarial-report-template.md"),
    ):
        tpl_path = os.path.join(workspace_root, rel_tpl)
        assert os.path.isfile(tpl_path), f"Missing {tpl_path}"
        with open(tpl_path, "r", encoding="utf-8") as f:
            tpl_content = f.read()
        assert len(tpl_content.splitlines()) <= 50, (
            f"{rel_tpl} exceeds 50 lines ({len(tpl_content.splitlines())} lines)"
        )

    # 7. Fail-honest Playwright E2E & physical evidence verification across both ecosystems
    e2e_targets = [
        os.path.join(workspace_root, "skills", "blackbox-tester", "SKILL.md"),
        os.path.join(workspace_root, "plugins", "antigravity", "senior-dev", "agents", "e2e-blackbox-tester.md"),
        os.path.join(workspace_root, "plugins", "claude", "senior-dev", "agents", "e2e-blackbox-tester.md"),
    ]
    for e2e_path in e2e_targets:
        assert os.path.isfile(e2e_path), f"Missing {e2e_path}"
        with open(e2e_path, "r", encoding="utf-8") as f:
            e2e_content = f.read()
        assert "playwright" in e2e_content.lower(), f"{e2e_path} missing 'playwright'"
        for token in ("BLOCKED", "SKIPPED", "docs/<feature-name>/evidence/"):
            assert token in e2e_content, f"{e2e_path} missing '{token}'"
        assert "call_mcp_tool" not in e2e_content, f"{e2e_path} must not reference 'call_mcp_tool'"

    for ecosystem in ("antigravity", "claude"):
        cv_path = os.path.join(
            workspace_root, "plugins", ecosystem, "senior-dev", "agents", "compliance-verifier.md"
        )
        assert os.path.isfile(cv_path), f"Missing {cv_path}"
        with open(cv_path, "r", encoding="utf-8") as f:
            cv_content = f.read()
        assert "docs/<feature-name>/evidence/" in cv_content, (
            f"{cv_path} missing 'docs/<feature-name>/evidence/'"
        )


def test_track29_ecosystem_wide_concise_standards_and_fail_honest_parity(workspace_root):
    """Verifies Track 29 ecosystem-wide concise reference templates, subagent line budgets
    and Fail-Honest / DESIGN.md / AGENTS.md contracts across both ecosystems, and
    Antigravity plugin rules conciseness and contract tokens."""
    errors = []

    # Arrange: 1. Concise reference templates
    template_specs = [
        (
            os.path.join("skills", "flutter-architecture-decisions", "references", "adr-template.md"),
            40,
            ("Context", "Options Considered", "Decision & Justification", "Trade-offs"),
        ),
        (
            os.path.join("skills", "design-spec-expert", "references", "sdd-template.md"),
            45,
            ("Objective", "Acceptance Criteria"),
        ),
        (
            os.path.join("skills", "repo-research", "references", "project-context-template.md"),
            50,
            ("Stack", "Commands"),
        ),
    ]

    # Arrange: 2. Ecosystem-wide agents across both ("antigravity", "claude")
    agent_specs = [
        ("senior-data-engineer", "senior-data-engineer.md", 125, ("BLOCKED",)),
        ("sql-query-optimizer", "sql-query-optimizer.md", 125, ("BLOCKED",)),
        ("senior-dev-flutter", "flutter-architect.md", 100, ("DESIGN.md",)),
        ("senior-dev-flutter", "flutter-implementer.md", 100, ("BLOCKED",)),
        ("senior-dev-flutter", "flutter-reviewer.md", 100, ("BLOCKED",)),
        ("senior-dev-flutter", "flutter-release-engineer.md", 100, ("BLOCKED",)),
        ("shared-context", "context-keeper.md", 100, ("AGENTS.md", "DESIGN.md")),
    ]

    # Arrange: 3. Antigravity rules conciseness and contract tokens
    rule_specs = [
        (
            os.path.join("plugins", "antigravity", "senior-data-engineer", "rules", "data-engineer-rules.md"),
            75,
            ("BLOCKED",),
        ),
        (
            os.path.join("plugins", "antigravity", "sql-query-optimizer", "rules", "sql-optimization-rules.md"),
            75,
            ("BLOCKED",),
        ),
        (
            os.path.join("plugins", "antigravity", "multi-agent-ops", "rules", "multi-agent-ops-rules.md"),
            75,
            ("BLOCKED", "AGENTS.md", "DESIGN.md"),
        ),
        (
            os.path.join("plugins", "antigravity", "docs-and-quality", "rules", "docs-and-quality-rules.md"),
            75,
            ("BLOCKED", "AGENTS.md", "DESIGN.md"),
        ),
        (
            os.path.join("plugins", "antigravity", "shared-context", "rules", "shared-context-rules.md"),
            75,
            ("AGENTS.md", "DESIGN.md"),
        ),
        (
            os.path.join("plugins", "antigravity", "git-workflow", "rules", "gitflow-rules.md"),
            75,
            ("BLOCKED", "test-matrix.md"),
        ),
    ]

    # Act: Validate reference templates
    for rel_path, max_lines, required_tokens in template_specs:
        full_path = os.path.join(workspace_root, rel_path)
        if not os.path.isfile(full_path):
            errors.append(f"Missing template: {rel_path}")
            continue
        with open(full_path, "r", encoding="utf-8") as f:
            content = f.read()
        line_count = len(content.splitlines())
        if line_count > max_lines:
            errors.append(f"{rel_path}: exceeds {max_lines} lines ({line_count} lines)")
        for token in required_tokens:
            if token not in content:
                errors.append(f"{rel_path}: missing required token '{token}'")

    # Act: Validate agents across both ecosystems
    for ecosystem in ("antigravity", "claude"):
        for plugin, agent_fname, max_lines, required_tokens in agent_specs:
            rel_path = os.path.join("plugins", ecosystem, plugin, "agents", agent_fname)
            full_path = os.path.join(workspace_root, rel_path)
            if not os.path.isfile(full_path):
                errors.append(f"Missing agent: {rel_path}")
                continue
            with open(full_path, "r", encoding="utf-8") as f:
                content = f.read()
            line_count = len(content.splitlines())
            if line_count > max_lines:
                errors.append(f"{rel_path}: exceeds {max_lines} lines ({line_count} lines)")
            for token in required_tokens:
                if token not in content:
                    errors.append(f"{rel_path}: missing required token '{token}'")

    # Act: Validate Antigravity rules
    for rel_path, max_lines, required_tokens in rule_specs:
        full_path = os.path.join(workspace_root, rel_path)
        if not os.path.isfile(full_path):
            errors.append(f"Missing rule file: {rel_path}")
            continue
        with open(full_path, "r", encoding="utf-8") as f:
            content = f.read()
        line_count = len(content.splitlines())
        if line_count > max_lines:
            errors.append(f"{rel_path}: exceeds {max_lines} lines ({line_count} lines)")
        for token in required_tokens:
            if token not in content:
                errors.append(f"{rel_path}: missing required token '{token}'")

    # Assert
    assert not errors, "\n".join(errors)



ORCHESTRATOR_DISPATCH_RE = re.compile(r"\*\*Subagent Dispatch\*\*:(.*)")


@pytest.mark.parametrize("ecosystem", ["antigravity", "claude"])
def test_orchestrator_dispatched_agents_are_bundled(workspace_root, ecosystem):
    """Every subagent an orchestrator dispatches must ship inside the same plugin
    (Antigravity) or in a plugin it declares as a dependency (Claude Code), so an
    installed plugin never routes to a non-existent agent."""
    # Arrange
    plugins_root = os.path.join(workspace_root, "plugins", ecosystem)
    orchestrators = glob.glob(os.path.join(plugins_root, "*", "agents", "*-orchestrator.md"))
    assert orchestrators, f"no orchestrator agents found under {plugins_root}"
    errors = []

    # Act
    for orch_path in orchestrators:
        agents_dir = os.path.dirname(orch_path)
        plugin = os.path.basename(os.path.dirname(agents_dir))
        bundled = {os.path.splitext(f)[0] for f in os.listdir(agents_dir) if f.endswith(".md")}
        if ecosystem == "claude":
            # Claude Code resolves plugin "dependencies" at install time.
            for dep in CLAUDE_PLUGIN_DEPENDENCIES.get(plugin, []):
                dep_dir = os.path.join(plugins_root, dep, "agents")
                bundled |= {os.path.splitext(f)[0] for f in os.listdir(dep_dir) if f.endswith(".md")}
        with open(orch_path, encoding="utf-8") as f:
            match = ORCHESTRATOR_DISPATCH_RE.search(f.read())
        if not match:
            errors.append(f"{ecosystem}/{plugin}: orchestrator has no '**Subagent Dispatch**:' line")
            continue
        dispatched = set(re.findall(r"`([a-z0-9]+(?:-[a-z0-9]+)*)`", match.group(1)))
        for name in sorted(dispatched - bundled):
            errors.append(f"{ecosystem}/{plugin}: orchestrator dispatches '{name}' but agents/{name}.md is not bundled")

    # Assert
    assert not errors, "\n".join(errors)


def test_bundled_specialist_agents_match_canonical(workspace_root):
    """Bundled specialist copies must be byte-identical to the canonical senior-dev
    agents (Antigravity) so edits only ever happen in one place."""
    # Arrange
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "sync_agents", os.path.join(workspace_root, "scripts", "sync_agents.py")
    )
    sync_agents = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sync_agents)
    agy_root = os.path.join(workspace_root, "plugins", "antigravity")
    errors = []

    # Act
    for plugin, (source, files) in sync_agents.BUNDLED_AGENTS.items():
        for fname in files:
            canonical = os.path.join(agy_root, source, "agents", fname)
            bundled = os.path.join(agy_root, plugin, "agents", fname)
            if not os.path.isfile(bundled):
                errors.append(f"antigravity/{plugin}/agents/{fname}: missing bundled copy")
            elif not filecmp.cmp(canonical, bundled, shallow=False):
                errors.append(f"antigravity/{plugin}/agents/{fname}: drifted from {source} — run scripts/sync_agents.py")

    # Assert
    assert not errors, "\n".join(errors)
