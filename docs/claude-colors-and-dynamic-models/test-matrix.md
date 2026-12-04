# QA Test Matrix: claude-colors-and-dynamic-models

## 1. Execution Summary
- **Change**: `C-02` (plugins + `README.md` + `portal/`); earlier: `C-01: TC-01..TC-03 PASS @ eb50cde`
- **Affected Runs**: `npm --prefix portal test` (`23/23`, exit `0`); `pytest tests/structure/test_plugin_structure.py tests/structure/test_claude_optimization.py tests/structure/test_shared_context_plugin.py -q` (`57/57`, exit `0`); `npm --prefix portal run e2e` (`13/13`, exit `0` by `e2e-blackbox-tester`)
- **Full Suite Note**: `test_agent_meter_decoupling.py` skipped while uncommitted (post-commit gate); `Last full run`: pending commit
- **Build & Date**: `npm --prefix portal run build` (`250 pages`, exit `0`) | Date: `2026-12-03`

## 2. Test Case Matrix

| ID | Ref (`C-NN` / Area) | Level | Objective | Steps | Expected Result | Automated Test (`path::test_fn`) | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **TC-01** | `C-01` / Colors | `Unit` | Verify Claude agents define valid colors and Antigravity omits `color` | 1. Scan `plugins/claude/*/agents/*.md`. 2. Scan `plugins/antigravity/*/agents/*.md`. 3. Validate color allowlist. | All Claude agents use 1 of 8 colors; zero Antigravity agents set Claude `color`. | `tests/structure/test_claude_optimization.py::test_every_claude_agent_has_valid_color` | `PASS` |
| **TC-02** | `C-01` / Boundary | `Unit` | Reject invalid Claude agent color during sync generation | 1. Patch invalid color value in sync config. 2. Run `sync_agents`. 3. Assert error raised. | Raises validation error instead of emitting invalid frontmatter. | `tests/structure/test_claude_optimization.py::test_sync_agents_rejects_invalid_claude_color` | `PASS` |
| **TC-03** | `C-01` / Routing | `Unit` | Enforce dynamic model routing in orchestrators with no versioned IDs | 1. Inspect orchestrator prompts. 2. Scan plugin files for pinned model IDs. 3. Assert tier rules present. | Orchestrators document `Deep`/`Balanced`/`Light` routing; zero pinned model IDs. | `tests/structure/test_claude_optimization.py::test_orchestrators_document_dynamic_model_routing` | `PASS` |
| **TC-04** | `C-02` / `README.md` | `Integration` | Verify root `README.md` reflects 19 subagents, colors, and routing | 1. Run structure README checks. 2. Verify Mermaid routing and subagent table alignment. 3. Confirm exit `0`. | `README.md` passes structure validation without missing bundled skills or drift. | `tests/structure/test_plugin_structure.py::test_plugin_readme_bundled_skills_exist` | `PASS` |
| **TC-05** | `C-02` / Catalog | `Unit` | Verify catalog extracts `color`, `model`, `antigravityModel` for agents | 1. Run `build-catalog.mjs`. 2. Inspect generated 19 agent entries. 3. Check dual-host merge fields. | Every agent exposes real Claude color/model and Antigravity default model. | `portal/tests/unit/catalog.test.mjs::merges Claude color/model and Antigravity model for dual-host agents` | `PASS` |
| **TC-06** | `C-02` / Negative | `Unit` | Reject malformed frontmatter loudly in catalog builder | 1. Feed broken YAML frontmatter to catalog parser. 2. Invoke builder. 3. Assert thrown error. | Throws explicit parse error instead of emitting partial/empty catalog JSON. | `portal/tests/unit/catalog.test.mjs::fails loudly on broken frontmatter` | `PASS` |
| **TC-07** | `C-02` / i18n+UI | `Unit` | Verify ES/EN routing bands, 8 WCAG badge colors, and missing-key guard | 1. Load `es.json` and `en.json`. 2. Assert 3 routing tiers and 8 color labels exist. 3. Query missing key. | Both locales match 1:1 for all bands/colors; missing key throws error. | `portal/tests/unit/i18n.test.mjs::defines labels for all eight agent badge colors in both languages` | `PASS` |
| **TC-08** | `C-02` / Portal E2E | `E2E` | Verify Astro build and live UI across 4 viewports with zero errors | 1. Build 250 pages. 2. Run Playwright at 375/768/1280/1920px + agent detail. 3. Run `check_evidence.py`. | Zero console/network errors, zero overflow, 5 real PNGs verified (`13/13`). | `portal/tests/e2e/portal.spec.mjs::evidence screenshots at 375px..1920px without horizontal scroll` | `PASS` |

## 3. Completion Proof
- **Requirements**: `C-01` (`TC-01..TC-03`) & `C-02` (`TC-04..TC-08`) -> all `PASS`; missing: none
- **Tests**: `npm --prefix portal test` exit `0` (`23/23`); `pytest tests/structure/{test_plugin_structure,test_claude_optimization,test_shared_context_plugin}.py -q` exit `0` (`57/57`); `npm --prefix portal run e2e` exit `0` (`13/13`, `e2e-blackbox-tester`); `test_agent_meter_decoupling.py` skipped pre-commit
- **Build**: `npm --prefix portal run build` exit `0` (`250 page(s) built`)
- **Static checks**: `node --check portal/scripts/build-catalog.mjs && node --check portal/src/lib/site.mjs` exit `0`; `check_fake_data.py --base main` exit `0`
- **Images**: `docs/claude-colors-and-dynamic-models/evidence/{mobile-375x812,tablet-768x1024,desktop-1280x800,widescreen-1920x1080,agent-orchestrator-es-1280x800}.png`; `check_evidence.py` exit `0`
- **Wiring**: `build-catalog.mjs` reads real `plugins/{claude,antigravity}/*/agents/*.md` (`123 items`, exit `0`); Playwright renders built `dist/` (`13/13`, exit `0`); `check_fake_data.py --base main` exit `0`
- **Verdict**: `DONE`
