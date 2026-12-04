# Handoff: Track B1 (`README.md`) — C-02

- **Status**: DONE
- **Files changed**: `README.md`
- **Sections updated**:
  - `## Features`: added **Dynamic model routing & visual agent colors** bullet.
  - `## Subagents`: upgraded to 10-row table with Role, Claude color (`purple`, `cyan`, `blue`, `green`, `yellow`, `orange`, `red`, `pink`), Default tier (`Antigravity / Claude`, including `context-keeper` = `flash_lite` / `haiku`), and all 19 subagents matching `scripts/claude_sync_config.py` and Antigravity frontmatters.
  - `## How it works` -> `### Dynamic model routing`: added compact quoted-label `flowchart LR` Mermaid diagram (`Deep`, `Balanced`, `Light`, `Quality > Savings`, retry escalation `Light -> Balanced -> Deep`) + rolling alias note.
- **Verification**: `pytest tests/structure/test_plugin_structure.py -k "readme" -q` -> exit `0` (`1 passed, 28 deselected`).
- **Open issues**: None.
