# Handoff: Track 3B (CLI Readiness, AppApi & Docs)

- **Status**: DONE
- **Files changed**:
  - `tools/agent-meter/src/agent_meter/cli.py` (`readiness` subparser, lazy `_cmd_readiness`)
  - `tools/agent-meter/src/agent_meter/app/services.py` (`AppApi.readiness()`, enriched `_EFFECT_SQL` & `AppApi._effect()`)
  - `tools/agent-meter/tests/unit/test_cli.py`, `tools/agent-meter/tests/unit/test_app_services.py`
  - `tools/agent-meter/README.md`, `tools/agent-meter/README.es.md`
- **Interfaces**:
  - CLI: `agent-meter readiness [--project P] [--days N] [--as-of YYYY-MM-DD] [--json]` (validates `--days >= 1`)
  - `AppApi.readiness(days: int = 30, project_id: str | None = None) -> dict[str, Any]`
  - `AppApi._effect()`: preserves all existing keys; adds `window_days`, `cost_delta_pct` (`str | None`), `before.first_pass_pct`, `after.first_pass_pct`
- **Verification**:
  - `(cd tools/agent-meter && uv run pytest tests/unit/test_cli.py tests/unit/test_app_services.py tests/unit/test_readiness.py -q)` -> `exit=0` (62 passed)
  - `ruff check` + `mypy --strict` on all 4 changed Python files -> `exit=0`
