# Handoff: track-docs-sync

- **Status**: DONE
- **Files changed**:
  - `docs/agent-metrics/README.md` (added delegation readiness & rework rate metric row; added `insights` and `readiness` rows to `## Commands`; decoupling statement preserved)
  - `docs/agent-metrics/README.es.md` (mirrored metric row and added bilingual-parity `## Comandos` table with `insights` and `readiness` and relative link to `../../tools/agent-meter/README.es.md`)
- **Interfaces / Contracts**: CLI flags documented as `agent-meter insights|readiness [--project P] [--days 30] [--as-of D] [--json]`; tiers `pair` / `supervised` / `delegate`; rules `rework_rate`, `model_routing_roi` (matched to `tools/agent-meter/README.md` & `README.es.md`).
- **Decisions**: Added full `## Comandos` table to `README.es.md` so both language overviews stay in exact structural parity while linking to the package READMEs.
- **Verification**:
  - `DocValidator.check_file` + relative asset link check on both files: `exit=0` (2 files, 0 errors).
  - `pytest tests/structure/test_agent_meter_decoupling.py -q`: `exit=0` (4 passed, 1 skipped).
- **Open issues**: None.
