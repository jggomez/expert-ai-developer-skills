# Handoff: Track 3A (Core Analytics)

- **Status**: DONE
- **Files changed**:
  - `tools/agent-meter/src/agent_meter/insights.py` (`rework_rate`, `model_routing_roi`, `Thresholds`)
  - `tools/agent-meter/src/agent_meter/readiness.py` (new module)
  - `tools/agent-meter/src/agent_meter/i18n.py` (Spanish `INSIGHT_TEXT`, `_SINGULAR_TITLES`, field maps)
  - `tools/agent-meter/tests/unit/{test_insights,test_i18n,test_readiness}.py`
- **Interfaces for Slice 3B**:
  - `agent_meter.readiness`: `DelegationReadiness`, `ReadinessReport`, `ReadinessThresholds`, `build_readiness(store, *, as_of, project_id=None, limits=None)`, `readiness_document(report)`, `render_readiness(report)`
  - `agent_meter.insights`: rules `"rework_rate"` and `"model_routing_roi"` registered in `_RULES`
- **Decisions**: Single CTE query over `v_tasks` + `v_agent_runs`; `total_cost_usd` quantized to `0.01` in `readiness_document`; `tested_edit_pct=None` when `edit_runs==0` passes delegate gate.
- **Verification**: `(cd tools/agent-meter && uv run pytest tests/unit/test_insights.py tests/unit/test_i18n.py tests/unit/test_readiness.py -q)` -> `exit=0` (62 passed); `ruff check` + `mypy` (src + `test_readiness.py`) -> `exit=0`.
- **Open issues**: None (note: pre-existing mypy strict diagnostics in `tests/unit/test_i18n.py:171` and `tests/unit/test_insights.py:59,62`).
