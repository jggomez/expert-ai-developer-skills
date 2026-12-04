# Handoff: Track 1 (Plugin READMEs)

- **Status**: DONE
- **Files changed (11)**:
  - `plugins/README.md`: added `Agent colors` and `Dynamic model routing` rows to `## Differences between hosts`.
  - `plugins/claude/{senior-dev,senior-dev-flutter,python-backend,senior-data-engineer,sql-query-optimizer,shared-context}/README.md`: added `Color` column matching `CLAUDE_AGENT_OVERRIDES` (exact 19 agent colors); added `Dynamic model routing (Quality > Savings)` note on the 3 orchestrator plugins with zero Antigravity tokens.
  - `plugins/antigravity/{senior-dev,senior-dev-flutter,python-backend}/README.md`: added `Dynamic model routing (Quality > Savings)` note with `invoke_subagent(..., Model="inherit"|"pro"|"flash"|"flash_lite")` and retry `>= 2` escalation.
  - `plugins/antigravity/shared-context/README.md`: corrected `context-keeper` model from `flash` to `flash_lite`.
- **Unchanged (verified accurate)**: `plugins/antigravity/{senior-data-engineer,sql-query-optimizer}/README.md` already list `model: inherit`.
- **Decisions**: Preserved all `claude plugin install ...` commands and `Bundled Skills` tables verbatim; escaped `\|` in `plugins/README.md` table cells.
- **Test**: `pytest tests/structure/test_claude_optimization.py tests/structure/test_claude_copies_host_labels.py tests/structure/test_plugin_structure.py -k "readme or antigravity_tokens or host_labels or bundled_skills" -q` -> `exit=0` (8 passed, 43 deselected).
- **Open issues**: None.
