# QA Test Matrix: delegation-mistakes-and-done-proof

## 1. Execution Summary
- **Change**: `C-01` (Phase 1: 6 delegation/proof pillars, short Draft PRs, `/pr-fix`, CLI validators)
- **Affected run**: `pytest` 8 unit + 6 structure files, `npm --prefix portal test`, `node --check`, CLI validators -> exit `0`
- **Last full run**: `b8f34cc`, exit `0` (`180` unit + `111` structure + `27` portal tests passed)
- **Runner Command**: `pytest tests/unit/... -q && pytest tests/structure/... -q && npm --prefix portal test`
- **Results**: `318 passed, 0 failed` (`180` unit, `111` structure, `27` portal); `10/10` plugin manifests valid
- **Exit Code**: `0` (verified via terminal execution)
- **Date**: `2026-12-04`

## 2. Test Case Matrix

| ID | Ref (`US-XX`/`AC-XX`) | Level | Objective | Steps | Expected Result | Automated Test (`path::test_fn`) | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **TC-01** | `C-01` / `Pillar-1` | `Unit` | Verify Mistake Ledger CRUD, secret redaction, Rule-of-2 promotion, and 80-line cap | 1. Run `log_mistake.py add` twice on same pattern with secret token. 2. Run `list --promote` and `resolve`. 3. Exceed 80-line cap and inspect pruned rows. | Secret redacted; count increments to `2` (`PROMOTE`); oldest `automated` rows trimmed first; exit `0`. | `tests/unit/test_log_mistake.py::test_add_duplicate_pattern_increments_count_and_promotes` | `PASS` |
| **TC-02** | `C-01` / `Pillar-2` | `Unit` | Verify `check_scope.py` advisory vs `--strict` modes, brace globs, and handoff parsing | 1. Declare files in `PLAN.md` and `handoff/*.md` with brace globs. 2. Introduce an undeclared file. 3. Run default advisory mode, then `--strict`. | Default returns `WARN` exit `0`; `--strict` returns `FAIL` exit `1`; `Forbidden:` lines ignored. | `tests/unit/test_check_scope.py::test_out_of_scope_strict_mode_exits_one` | `PASS` |
| **TC-03** | `C-01` / `Pillar-3` | `Unit` | Verify Hardened Done, Diff-Truth PR validation, and UI reality gates | 1. Validate PR bodies with short/long prefixes and `22` / `35` changed files. 2. Run UI gate checks with stale vs fresh evidence. | Warns at `20-30` files, fails at `>30`; blocks missing/stale UI proof and allows fresh proof. | `tests/unit/test_skills_scripts.py::test_validate_pr_content_warns_at_22_files_and_fails_at_35_files` | `PASS` |
| **TC-04** | `C-01` / `Pillar-4` | `Integration` | Verify Evidence-vs-Ask, 80/20 clarification cap, Tier 3 plan audit, and agent sync parity | 1. Run structure suites across Antigravity/Claude plugins and lean orchestrators. 2. Check workflow frontmatter and canonical parity. | All `111` structure tests pass; zero Claude tool bleed; bundled agents match canonical sources. | `tests/structure/test_plugin_structure.py::test_bundled_specialist_agents_match_canonical` | `PASS` |
| **TC-05** | `C-01` / `Pillar-5` | `Unit` | Verify `open_draft_pr.py` enforces 20–30 file slice, split plan (`>30`), `<=40`-line body, and `gh` fail-honest guard | 1. Run `--dry-run` on protected branch, zero changes, and `>30` files. 2. Test `--allow-oversized` and `--create` with missing `gh`. | Rejects protected/empty branches; emits `<=25`-file split plan when `>30`; exits `2` (`BLOCKED`) without `gh`. | `tests/unit/test_pr_automation.py::test_open_draft_pr_blocks_oversized_with_split_plan_and_allows_override` | `PASS` |
| **TC-06** | `C-01` / `Pillar-6` | `Integration` | Verify git `--force`/`gh pr merge` guards and ArchUnit `Why:`/`Fix:` self-fixing hook messages | 1. Pipe `git push --force`, `gh pr merge`, and safe commands to `gitflow-branch-gate.js` on both hosts. 2. Inspect deny text from quality/role gates. | Blocks force-push, `gh pr merge`, and protected commits; allows safe PRs; `node --check` passes all JS hooks. | `tests/unit/test_plugin_hooks_contract.py::test_gitflow_gate_denies_force_push_on_feature_branch` | `PASS` |
| **TC-07** | `C-01` / `/pr-fix` | `Integration` | Verify `fetch_pr_comments.py` untrusted sanitization, workflow mirror parity, and portal catalog/i18n tests | 1. Parse GraphQL threads filtering resolved items and stripping AI prompt blocks. 2. Diff `pr-fix-workflow.md` mirror. 3. Run `npm --prefix portal test`. | Strips `<details>` AI blocks, flags injections (`untrusted: true`); `diff -q` exit `0`; `27` portal tests pass. | `tests/unit/test_pr_automation.py::test_fetch_pr_comments_sanitize_flags_suspicious_instructions` | `PASS` |
| **TC-08** | `C-01` / `Validators` | `E2E` | Verify official Claude & Antigravity CLI plugin validators and JS hook syntax end-to-end | 1. Run `node --check` over all plugin hooks. 2. Run `claude plugin validate .`. 3. Run `agy plugin validate` across all 10 Antigravity plugins. | All JS hooks pass syntax check (`exit 0`); Claude marketplace passes (`exit 0`); `10/10` Antigravity plugins pass (`exit 0`). | `claude plugin validate . && agy plugin validate plugins/antigravity/*` | `PASS` |

## 3. Completion Proof
- **Requirements**: `C-01` (6 pillars + `/pr-fix` + CLI validators) -> `TC-01..TC-08` `PASS`; missing: none
- **Tests**: unit `180 passed` (`exit 0`); structure `111 passed` (`exit 0`); portal `27 passed` (`exit 0`); `diff -q` workflow mirror (`exit 0`)
- **Build**: `npm --prefix portal run build` (`252` pages, `exit 0`); `python3 -m compileall -q skills scripts tests` (`exit 0`)
- **Static checks**: `mypy` on 8 changed Python files (`exit 0`); `node --check` on all plugin JS hooks (`exit 0`); `claude plugin validate .` (`exit 0`); `agy plugin validate` `10/10` (`exit 0`)
- **Images**: `n/a (no UI change)`
- **Wiring**: `python3 skills/compliance-verifier/scripts/check_fake_data.py --base main` (`PASS`, `exit 0`)
- **Scope**: `check_scope.py --repo . --base main --plan docs/delegation-mistakes-and-done-proof/PLAN.md` (`exit 0`; `49` advisory warnings: `48` synced `plugins/` mirrors + `1` unrelated doc asset)
- **Decisions**: `handoff/track-{1a-scripts,1b-pr-scripts,1c-hooks,2a-skills-prfix,2b-agents}.md`
- **Verdict**: `DONE`
