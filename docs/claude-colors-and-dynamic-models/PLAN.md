# Plan: Claude Plugin Colors & Dynamic Runtime Model Routing

## Goal
1. Assign role-based `color:` frontmatter to all 19 Claude Code plugin subagents via `scripts/claude_sync_config.py` and `scripts/sync_agents.py`.
2. Add quality-first, version-agnostic dynamic runtime model routing (`Deep` / `Balanced` / `Light` + retry escalation) across both Google Antigravity (`invoke_subagent(..., Model=...)`) and Claude Code (`Agent(..., model=...)`).
3. Align Antigravity `context-keeper` fallback to `flash_lite` (mirroring Claude `haiku`) while keeping all judgment/code defaults on `inherit`.

## Changes
| ID | Request | Tier | product | design | arch | e2e | critic/challenger |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| C-01 | Claude subagent colors + quality-first dynamic runtime model routing | Tier 2 | SKIP: clear approved plan | SKIP: no UI | SKIP: sync config & prompt contracts only | SKIP: no web UI | SKIP: small sync/prompt delta |

## Execution Tracks
- [x] **Track 1 (TDD Red)**: Add tests in `tests/structure/test_claude_optimization.py` and update `tests/structure/test_plugin_structure.py` (`AGY_FLASH_LITE_AGENTS`) + `tests/structure/test_shared_context_plugin.py`.
- [x] **Track 2 (Sync & Colors)**: Update `scripts/claude_sync_config.py` (`CLAUDE_VALID_COLORS`, 19 agent colors, runtime model translation, orchestrator appendix) and `scripts/sync_agents.py` (`format_claude_agent` color validation & emission).
- [x] **Track 3 (Routing & Fallbacks)**: Update `plugins/antigravity/shared-context/agents/context-keeper.md` (`flash_lite`), the 3 orchestrators (`senior-dev`, `senior-dev-flutter`, `python-backend`), and canonical skills (`loop-engineering`, `senior-dev-orchestrator`, `flutter-senior-orchestration`).
- [x] **Track 4 (Sync & Verify)**: Run `python3 scripts/sync_plugin_skills.py && python3 scripts/sync_agents.py`, `pytest tests/`, `node --check`, `claude plugin validate .`, and `agy plugin validate`.

## Verification Criteria
- `pytest tests/` exits `0` (all new and existing tests pass).
- All 19 Claude agents declare a valid `color` from `CLAUDE_VALID_COLORS`; zero Antigravity agents declare `color`.
- Zero hardcoded versioned model IDs in any plugin agent frontmatter.
- `claude plugin validate .` and `agy plugin validate plugins/antigravity/*` exit `0`.
