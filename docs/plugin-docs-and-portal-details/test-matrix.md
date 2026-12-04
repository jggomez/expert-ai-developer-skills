# QA Test Matrix — `plugin-docs-and-portal-details`

## 1. Execution Summary
- **Runner Command**: `npm --prefix portal test && npm --prefix portal run build && pytest tests/structure/test_claude_optimization.py tests/structure/test_claude_copies_host_labels.py tests/structure/test_plugin_structure.py -q`
- **Results**: Portal 27 passed (2 files); Build 250 pages; Structure 51 passed; Integration+Behavioral 7 passed (`Last full run` sha `89845d8`)
- **Exit Code**: `0`
- **Date**: `2026-12-04`

## 2. Test Case Matrix
| ID | Ref | Level | Objective | Steps | Expected Result | Automated Test | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| TC-01 | C-01 Track 1 | Integration | Verify Claude plugin READMEs list valid agent colors and zero Antigravity tokens | 1. Inspect `plugins/README.md` and 6 Claude READMEs. 2. Run Claude optimization and host-label suites. 3. Verify 19 colors match overrides. | All 19 agent colors valid; 0 Antigravity tokens in Claude docs. | `tests/structure/test_claude_optimization.py::test_every_claude_agent_has_valid_color` | PASS |
| TC-02 | C-01 Track 1 | Integration | Verify dynamic routing notes and bundled skills accuracy across host READMEs | 1. Inspect 3 orchestrator README pairs and `shared-context`. 2. Check `flash_lite` and `Bundled Skills`. 3. Run structure suite. | Routing rules documented; `shared-context` uses `flash_lite`; skills exist. | `tests/structure/test_claude_optimization.py::test_orchestrators_document_dynamic_model_routing` | PASS |
| TC-03 | C-01 Track 2 | Unit | Verify `catalog.json` extracts real agent color and dual-host default models | 1. Run `build-catalog.mjs`. 2. Parse 19 agents across hosts. 3. Assert `color`, `model`, `antigravityModel` and broken frontmatter rejection. | All agents expose accurate colors/models; invalid frontmatter throws. | `portal/tests/unit/catalog.test.mjs::extracts agent color, Claude default model, and Antigravity default model for every agent` | PASS |
| TC-04 | C-01 Track 2 | Unit | Verify portal i18n routing bands, 8 color labels, and model formatter | 1. Load `site.mjs` in `es`/`en`. 2. Check `MODEL_ROUTING`, `AGENT_COLORS`, `MODEL_ROUTING_PLUGINS`. 3. Call `formatAgentModels`. | Both locales cover 3 routing bands, 8 colors, and compact model strings. | `portal/tests/unit/i18n.test.mjs::defines all three dynamic model routing bands in both languages` | PASS |
| TC-05 | C-01 Track 2 | Unit | Verify Firebase short HTML cache header and immutable/media overrides | 1. Load `portal/firebase.json`. 2. Inspect `**` rule order and headers. 3. Check `/_astro/**` and `/media/**`. | `**` sets `max-age=60, must-revalidate`; asset rules preserve long cache. | `portal/tests/unit/catalog.test.mjs::applies a short max-age=60 Cache-Control and security headers on ** for clean URLs` | PASS |
| TC-06 | C-01 Track 2 | E2E | Verify built `/plugin/<slug>/` renders color pills, models, and routing across 4 viewports | 1. Build Astro site (`250` pages). 2. Render `/es/plugin/senior-dev/` and `/en/plugin/senior-dev/`. 3. Audit `375/768/1280/1920px` PNGs. | `10` `.agent-color` pills, `10` `.links__models`, `#routing-title` present; 0 errors. | `docs/plugin-docs-and-portal-details/evidence/run-c9f3cfb4-55e9-48d6-81b4-247fb8161204.json` | PASS |

## 3. Completion Proof
- **Requirements**: C-01 READMEs (colors + routing), `/plugin/<slug>/` UI, and `firebase.json` cache headers covered by `TC-01..TC-06` (`PASS`).
- **Tests**: `npm --prefix portal test` (`exit=0`, 27/27); `pytest tests/structure/test_claude_optimization.py tests/structure/test_claude_copies_host_labels.py tests/structure/test_plugin_structure.py -q` (`exit=0`, 51/51); `pytest tests/integration tests/behavioral -q` (`exit=0`, 7/7).
- **Build**: `npm --prefix portal run build` (`exit=0`, 250 pages).
- **Static checks**: `node --check portal/src/lib/site.mjs portal/tests/unit/catalog.test.mjs portal/tests/unit/i18n.test.mjs` (`exit=0`).
- **Images**: `mobile-375x812.png`, `tablet-768x1024.png`, `desktop-1280x800.png`, `widescreen-1920x1080.png` in `docs/plugin-docs-and-portal-details/evidence/`; `check_evidence.py` (`exit=0`).
- **Wiring**: `build-catalog.mjs` -> `portal/dist/es/plugin/senior-dev/index.html` (`10` `data-agent-color`, `1` `#routing-title`, `exit=0`); `check_fake_data.py --base main` (`exit=0`).
- **Verdict**: `DONE`
