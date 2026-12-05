# QA Test Matrix: delegation-readmes-and-portal

## 1. Execution Summary
- **Change**: `C-01` (sync READMEs, metrics overview docs, bilingual portal copy)
- **Affected / Suite**: `npm --prefix portal test && npm --prefix portal run build` (exit `0`), `pytest tests/structure/ -q` (exit `0`)
- **Results**: Portal `27 passed, 0 failed` (`252` Astro pages built); Structure `349 passed, 1 skipped`
- **Last full run**: `d82eec5` (`2026-12-05`)

## 2. Test Case Matrix

| ID | Ref (`US-XX`/`AC-XX`) | Level (`Unit`\|`Integration`\|`E2E`) | Objective | Steps | Expected Result | Automated Test (`path::test_fn`) | Status (`PASS`\|`FAIL`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **TC-01** | `C-01` / `README-Sync` | `Unit` | Validate links, heading hierarchy, and workflow counts (`17`, `/pr-fix`) in 15 edited READMEs | 1. Run `DocValidator.check_file` on 13 Track A and 2 metrics overview READMEs. 2. Grep workflow counts and `/pr-fix`. 3. Inspect errors. | Zero broken relative links, zero hierarchy skips, `17` workflows documented cleanly. | `skills/documentation-expert/scripts/validate_docs.py::DocValidator.check_file` | `PASS` |
| **TC-02** | `C-01` / `Portal-Catalog` | `Unit` | Verify portal catalog counts, IDs, and bilingual `en`/`es` parity across all items | 1. Run `npm --prefix portal test`. 2. Validate 124 catalog items (`17` workflows, `40` skills, `10` plugins). 3. Assert `en`/`es` key parity. | All `27` Vitest specs pass with `0` stale or missing translation keys. | `portal/tests/unit/catalog.test.mjs`, `portal/tests/unit/i18n.test.mjs` | `PASS` |
| **TC-03** | `C-01` / `Portal-Boundary` | `Unit` | Reject missing translation keys rather than rendering blank UI strings | 1. Query `itemText('es', 'skill/does-not-exist')`. 2. Assert exception thrown. 3. Check `stale` key list is empty. | Throws `Missing es translation` error; zero orphaned keys remain. | `portal/tests/unit/i18n.test.mjs::throws on a missing translation` | `PASS` |
| **TC-04** | `C-01` / `Portal-Build` | `Integration` | Build static bilingual Astro portal cleanly with updated catalog and copy | 1. Run `npm --prefix portal run build`. 2. Regenerate `catalog.json`. 3. Build static pages for `/en/` and `/es/`. | Vite and Astro complete with `252` pages built and exit code `0`. | `portal/package.json::build` (`astro build`) | `PASS` |
| **TC-05** | `C-01` / `Decoupling-Structure` | `Integration` | Enforce plugin parity, manifest validity, and standalone metrics tool decoupling | 1. Run `pytest tests/structure/ -q`. 2. Verify host labels, schemas, and `DC-01..DC-04` decoupling rules. 3. Check working tree. | `349 passed, 1 skipped` (`DC-03` opt-in clean-venv skip); zero decoupling violations. | `tests/structure/` (full structure & decoupling suite) | `PASS` |
| **TC-06** | `C-01` / `Portal-E2E` | `E2E` | Verify live portal Playwright evidence across 4 viewports (`375`, `768`, `1280`, `1920`) | 1. Inspect 4 PNGs and `run-*.json` in `docs/delegation-readmes-and-portal/evidence/`. 2. Run `check_evidence.py`. 3. Verify exit code. | 4 valid PNGs (`375`, `768`, `1280`, `1920`) plus manifest pass `check_evidence.py` with exit `0`. | `blackbox-tester/scripts/check_evidence.py` | `PASS` |

## 3. Completion Proof
- **Requirements**: `README-Sync`, `Portal-Catalog`, `Portal-Boundary`, `Portal-Build`, `Decoupling-Structure`, `Portal-E2E` -> `TC-01..TC-06` `PASS`; missing: none
- **Tests**: `npm --prefix portal test` (`27/27`, exit `0`); `pytest tests/structure/ -q` (`349 passed, 1 skipped`, exit `0`)
- **Build**: `npm --prefix portal run build` (`252` pages, exit `0`)
- **Static checks**: `DocValidator.check_file` on 15 READMEs (`0` errors, exit `0`); `node --check` on portal `.mjs` files (exit `0`)
- **Images**: 4 PNGs (`desktop-1280-es-home.png`, `mobile-375-pr-fix.png`, `tablet-768-plugin-git.png`, `wide-1920-en-home.png`) + `run-28ce18f7-cda7-468b-980b-6a7a3bda2e8e.json`; `check_evidence.py` exit `0`
- **Wiring**: `n/a` (static docs & static Astro portal built from `catalog.json`; `check_fake_data.py --base main` exit `0`)
- **Scope**: `check_scope.py --repo . --base main --plan docs/delegation-readmes-and-portal/PLAN.md` (`28` files, exit `0`)
- **Decisions**: `handoff/track-a.md` (CLI flags/hook tags), `handoff/track-c.md` (plain-text summaries), `track-docs-sync.md` (ES command table parity)
- **Verdict**: `DONE`
