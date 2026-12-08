---
name: qa-tester
description: "Use when a change needs proof that it works: designs and runs unit, integration and E2E tests and writes a test matrix (docs/FEATURE/test-matrix.md, at most 80 lines) backed by a real exit code 0."
---

# QA Automation & E2E Tester Skill

## Overview
This skill governs integration/E2E test automation and produces an actionable, IEEE/ISTQB-aligned **QA Test Matrix (`docs/<feature-name>/test-matrix.md`, strictly `<= 80 lines`)**. Every test case (`TC-XX`) documents explicit **Objective**, numbered **Steps**, **Expected Result**, and **Automated Test** mapping to `US-XX`/`AC-XX`, backed by real terminal execution with **`exit code 0`**.

## When to Use
### SDLC Tier Adaptation & Trigger Rules
- **Tier 1 (Fast-Track)**: **SKIPPED** — reserve `qa-tester` for Tier 2/3. Single-file bugfixes, typos, chores, or localized refactors rely on the implementer's scoped test proof (`exit code 0`) + `compliance-verifier` to preserve 70–85% token/latency savings. (If explicitly invoked for a scoped fix, run only the scoped test file and **SKIP `test-matrix.md`**.)
- **Tier 2 (Standard)**: Multi-file features, endpoints, schemas, or UI views. Run the affected tests, then the full suite at most once per change (`exit code 0`), and extend `docs/<feature-name>/test-matrix.md` (`<= 80 lines`).
- **Tier 3 (Mission-Critical)**: End-to-end features, auth/payments, or breaking changes. Execute full test pyramid suites (`exit code 0`), author `docs/<feature-name>/test-matrix.md` (`<= 80 lines`), and serve on the Adversarial Verification Committee.
- **Delegate Elsewhere**: Production code fixes -> `code-implementer`; static/OWASP audit -> `compliance-verifier`.

## Process
### Phase 1: Scenario Design Across the Test Pyramid
1. Extract `US-XX` and `AC-XX` from `## Product` in `docs/<feature-name>/spec.md` (or git diff when product discovery was skipped).
2. Cover **Happy Path**, **Negative (validation/auth/4xx)**, and **Boundary/Edge (nulls, limits, concurrency, timeouts)** across `Unit`, `Integration`, and `E2E` levels.
3. Author deterministic Arrange-Act-Assert (AAA) tests in `tests/unit/`, `tests/integration/`, or `tests/e2e/` with zero arbitrary `sleep()` calls and clean fixture teardown.

### Phase 2: Terminal Execution & Actionable Test Matrix (`<= 80 lines`)
1. Run the test suite in the terminal (`pytest`, `npm test`, `flutter test`) and verify verbatim **`exit code 0`**.
2. For Tier 2 and Tier 3, write `docs/<feature-name>/test-matrix.md` (`<= 80 lines`) following [references/test-matrix-template.md](references/test-matrix-template.md) with two exact sections:
   - **`## 1. Execution Summary`** (4 lines: `Runner Command`, `Results` passed/failed count, `Exit Code`, `Date`).
   - **`## 2. Test Case Matrix`**: Every case (`TC-01`, `TC-02`...) **MUST** include all 8 fields: **ID**, **Ref (`US-XX`/`AC-XX`)**, **Level (`Unit`|`Integration`|`E2E`)**, **Objective**, **Steps (`1. ... 2. ... 3. ...`)**, **Expected Result**, **Automated Test (`path::test_fn`)**, and **Status (`PASS`|`FAIL`)**.

- **Keep the exit code**: run tests as `log=$(mktemp); <test command> >"$log" 2>&1; code=$?; tail -n 40 "$log"; echo "exit=$code log=$log"`. A test command piped straight into `tail`, `head` or `grep` returns the filter's exit code, so a failing run looks green. Search `$log` for details instead of running the same command again.
- **Asymmetric `FAIL` diagnostics**: on `PASS` (`exit code 0`), keep the return compact (`<= 15 lines`). On `FAIL` (`exit != 0`) or `BLOCKED`, expand up to `<= 50 lines` and **MUST** include: (1) exact reproduction command, (2) verbatim failing assertions/traceback/error output, and (3) persistent log path (copy `$log` to `docs/<feature-name>/handoff/qa-tester-failure.log` or report `$log` verbatim).

### Phase 3: Incremental Test Matrix (every later request)
Every user request is a change `C-NN` (named in your brief). Do not start over:
1. **Extend, never replace**: read the existing `docs/<feature-name>/test-matrix.md`; add `TC` rows for the new change tagged `C-NN`, and update only the rows whose behavior changed.
2. **Skip what is already proven**: list changed files with `git diff --name-only <Last full run sha>` plus `git status --short`. A `TC` whose code and test files are not in that list keeps `PASS (C-01 @ <sha>)` and is not re-run.
3. **Affected tests first**: run only the test files for the changed code (e.g. `pytest tests/unit/test_orders.py`, `npx vitest related <files> --run`, `flutter test test/features/orders/`); after a failure re-run only the failing tests (`pytest --lf`).
4. **Full suite at most once per change**: in Tier 2/3 run it once, after the affected tests pass, and skip it when nothing changed since the `Last full run` recorded in the matrix (report `full suite skipped: unchanged since <sha>`). Implementers and reviewers never run it.
5. **Stay within 80 lines**: collapse older verified changes to one line (`C-01: TC-01..TC-09 PASS @ abc123`).

### Phase 4: Completion Proof (close every change)
You close every change: prove it is finished, never just claim it. Run this after the implementers and, when UI changed, after `e2e-blackbox-tester`. Each line needs a command with its exit code, a file, or an explained `n/a`:
1. **Requirements**: every `AC-XX` of this change (or every item of the brief when there is no spec) maps to a `TC` marked `PASS`; list anything uncovered as `MISSING`.
2. **Tests**: the affected run and the full run (or `skipped: unchanged since <sha>`), each with its exit code.
3. **Build**: run the project's build command from root `AGENTS.md` once per change (e.g. `npm run build`, `npx tsc --noEmit`, `flutter build web`, `uv build`, `python -m compileall -q src`) and give its exit code. With no build step, write `n/a (<reason>)`.
4. **Static checks**: the linter or type checker on the changed files and its exit code.
5. **Images**: when UI changed, list the screenshots in `docs/<feature-name>/evidence/` and the exit code of `python3 <blackbox-tester skill dir>/scripts/check_evidence.py docs/<feature-name>/evidence`; an E2E `BLOCKED` stays `BLOCKED`. With no UI change, write `n/a (no UI change)`.
6. **Wiring**: for every row of the wiring map, a test or command with no mocks that reaches the real source (an HTTP request to the running backend, an integration test, the Firebase emulator) and its exit code; mobile Flutter runs `flutter test integration_test/ -d <device>` against the real backend. Add the exit code of `check_fake_data.py --base <base branch>`. A row without that proof is `NOT DONE`.
7. **Scope**: run `python3 <compliance-verifier skill dir>/scripts/check_scope.py --repo . --base <base> --plan docs/<feature-name>/PLAN.md` (advisory by default, `--strict` to fail) and report its output/exit code so edits outside `PLAN.md`/handoffs are surfaced.
8. **Decisions**: link recorded implementation decisions from `docs/<feature-name>/handoff/*.md` (or `none`).
9. **Verdict**: `DONE` only when every line is exit `0` or an explained `n/a`; otherwise `NOT DONE` naming the missing proof.
Write it as `## 3. Completion Proof` in `test-matrix.md` (Tier 1: only in your return message) and put it first in your return message.

## Usage
### Commands
```bash
# Scoped run (Tier 1) or full pyramid verification (Tier 2 / Tier 3)
pytest tests/unit/test_target.py -v
pytest tests/ -v
```

### Host Execution
- **Claude Code**: Author missing integration/E2E tests via `Write`/`Edit`, execute via `Bash`, and write `docs/<feature-name>/test-matrix.md`.
- **Antigravity**: Run suites via `run_command` and write `docs/<feature-name>/test-matrix.md` via `write_to_file` / `replace_file_content`.
- **Return Contract**: Final message `<= 15 lines` on `PASS` (Completion Proof first, then `Files:`, `Obstacles / Quirks:`, `Next:`; no long narratives). On `FAIL` (`exit != 0`) or `BLOCKED`, expand up to `<= 50 lines` with the exact reproduction command, verbatim traceback/failing assertions, `Obstacles / Quirks:`, and persistent log path (`docs/<feature-name>/handoff/qa-tester-failure.log` or `$log`).

## Red Flags
- ❌ Claiming `PASS` without real terminal execution showing `exit code 0`.
- ❌ Writing vague one-line matrix rows that omit explicit **Objective**, numbered **Steps**, or **Expected Result**, or exceeding `80 lines` with filler tables.
- ❌ Running redundant `qa-tester` passes or generating `test-matrix.md` on Tier 1 trivial fixes, editing production code directly, tampering with assertions, or using `sleep()` delays.
- ❌ Returning a terse failure summary without the exact reproduction command, verbatim traceback/error, and persistent log path.

## Verification
- [ ] All targeted or full-suite automated tests executed in terminal with verified **`exit code 0`**.
- [ ] Tier 2/3 `docs/<feature-name>/test-matrix.md` (`<= 80 lines`) matches [references/test-matrix-template.md](references/test-matrix-template.md) (`1. Execution Summary` + `2. Test Case Matrix`).
- [ ] Every `TC-XX` includes `Ref (US-XX/AC-XX)`, `Level`, `Objective`, numbered `Steps`, `Expected Result`, `Automated Test (path::test_fn)`, and `Status`, covering happy, negative, and boundary paths.

## References
- Actionable IEEE/ISTQB Test Matrix Template (`<= 50 lines`): [references/test-matrix-template.md](references/test-matrix-template.md)
