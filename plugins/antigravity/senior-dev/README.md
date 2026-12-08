# senior-dev

> A senior-developer orchestrator and nine specialist subagents that plan, build, test and audit code with TDD.

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](../../../LICENSE)
![Platform: Google Antigravity](https://img.shields.io/badge/platform-Google%20Antigravity-4285F4.svg)

`senior-dev` is a Google Antigravity plugin for teams that want a repeatable SDLC loop: triage, discovery, TDD build, QA, and a compliance audit before shipping.
The orchestrator writes `docs/<feature-name>/PLAN.md`, delegates work to specialist subagents, and never edits application code itself.
Hooks enforce plan-first, branch safety and passing tests before the agent stops.

## Requirements

- Antigravity CLI (`agy`).
- Node.js on `PATH`: every hook runs with `node`.
- `npx`: starts the bundled MCP servers (Cloud Run, Firebase).
- `git`, plus the test tools your project uses (`pytest`, `npm`, `dart`, `cargo`, `go`), for the Stop gate.

## Installation

```bash
agy plugin install ./plugins/antigravity/senior-dev
```

## Quick start

Run the full pipeline through the orchestrator:

```text
Use the senior-dev-orchestrator agent to build a password-reset feature end to end — requirements, design, implementation, tests, and a final audit.
```

```text
Orchestrate a fix for this bug report using senior engineering best practices.
```

Invoke a single specialist directly:

```text
Have the architect-engineer agent draft an ADR comparing sync vs. async processing for this endpoint.
Use the code-implementer agent to build the new endpoint with TDD.
Ask the compliance-verifier agent for a release-readiness verdict on this branch.
```

To run parallel swarm work in Antigravity, start `/swarm` from a normal session with `senior-dev` installed—plugin hooks, rules, skills, and `context/memory/` stay active automatically without conflicting orchestrators.

## What's included

### Agents

`product-analyst`, `ui-ux-designer`, `qa-tester` and `e2e-blackbox-tester` run on `model: flash` (template-driven work); the rest use `model: inherit`. All agents use `commandExecutionPolicy: auto`.

| Agent | Role |
| :--- | :--- |
| `senior-dev-orchestrator` | Main agent: triages the task, writes `docs/<feature-name>/PLAN.md`, dispatches subagents via `invoke_subagent` |
| `product-analyst` | Clarifies business rules; writes `## Product` in `docs/<feature-name>/spec.md` |
| `ui-ux-designer` | Maintains root `DESIGN.md` and `## Design`; WCAG AA |
| `architect-engineer` | Module boundaries, API/DB contracts, MADR records, `## Architecture` |
| `code-implementer` | Writes production code with Red-Green-Refactor TDD |
| `qa-tester` | Runs affected tests, full suite once per change; extends `test-matrix.md` and emits Completion Proof (`Scope`, `Decisions`, Diff-Truth) |
| `critic` | Independent review (complexity, DRY, SOLID) and Tier 3 Pre-Build Plan Audit (read-only before approval) |
| `challenger` | Stress tests, fuzzing, boundary and concurrency probes |
| `e2e-blackbox-tester` | Browser journeys with `.png` evidence in `docs/<feature-name>/evidence/`, proven by `skills/blackbox-tester/scripts/check_evidence.py` |
| `compliance-verifier` | Static analysis, `check_scope.py` Diff-Truth audit, security and NFR audit; issues `APPROVED` |

**Dynamic model routing (`Quality > Savings`):** The orchestrator can override a subagent's default model at dispatch time via `invoke_subagent(..., Model="inherit"|"pro"|"flash"|"flash_lite")` — `inherit` tracks your active flagship model for architecture, code, and reviews; `flash` handles bounded low-risk slices and checklist/QA work; `flash_lite` handles memory and docs bookkeeping. Any subagent on a lighter tier auto-escalates to `inherit` on retry `>= 2`.

- **Least-privilege tools & routing descriptions:** Every agent carries specific, routing-oriented `description:` frontmatter and role-scoped tools—`critic` and `compliance-verifier` are read-only + `run_command` (no `write_to_file`/`replace_file_content` or `ask_question`), `product-analyst` is doc-only (no `run_command`), and non-interactive workers (`code-implementer`, `qa-tester`) omit `ask_question`.
- **Structured `Return Contract` & asymmetric `FAIL` diagnostics:** Workers return `<= 15` lines on `PASS` with literal keys (`Status:`, `Files:`, `Verification:`, `Obstacles / Quirks:`, `Next:`) and persist track handoffs in `docs/<feature-name>/handoff/<track>.md`. Reviewers return `<= 20` lines on clean pass (`<= 50` max) using literal keys (`Verdict:`, `Findings:`, `Required Fixes:`, `Obstacles / Quirks:`, `Checklist:`) instead of report files. On `FAIL`/`BLOCKED`, workers and test/adversarial runners expand up to `<= 50` lines with the exact reproduction command, verbatim traceback/error, and persistent log path.

### Rules

`rules/senior-dev-rules.md` (`trigger: always_on`, ~400 tokens) holds only invariants: branch safety, scope discipline, plan-first, test proof, fail-honest reporting. The state machine lives in the orchestrator agent and the `loop-engineering` skill.

## Bundled Skills

| Skill | Purpose |
| :--- | :--- |
| **`senior-dev-orchestrator`** | SDLC orchestration: tier routing, gated dispatch, parallel TDD, memory |
| **`loop-engineering`** | Tier state machine (lean Tier 1 skipping redundant `qa-tester`), worker isolation, pod-verifier ratio (1 per 2–4 authors), `#seq`/handoff citations, native `/swarm` `[fix]` loops |
| **`product-analyst`** | `## Product` section with user stories and acceptance criteria |
| **`ui-ux-designer`** | `DESIGN.md` contracts, design tokens, `## Design` deltas |
| **`senior-architect-engineering`** | MADR decision records and `## Architecture` section |
| **`code-implementer`** | TDD and clean-code implementation |
| **`code-smells-expert`** | Code smell and technical debt diagnosis |
| **`refactoring-code-expert`** | Behavior-preserving refactoring |
| **`qa-tester`** | Tier 2/3 test suites, QA test matrix, asymmetric `FAIL` diagnostics, and Completion Proof (`Scope`, `Decisions`, exit-code proof) |
| **`compliance-verifier`** | NFR, `check_scope.py` (advisory default, `--strict`), static analysis, coverage and security checks |
| **`code-critic`** | Independent code review and Tier 3 Pre-Build Plan Audit |
| **`adversarial-challenger`** | Fuzzing, worst-case inputs, failure-path probes |
| **`blackbox-tester`** | Browser verification with 4-viewport screenshot evidence |
| **`context-capture`** | Writes milestone memory and `mistakes.md` (`log_mistake.py`, Rule of 2) to `context/memory/` |
| **`context-restore`** | Restores `context/memory/MEMORY.md` and `mistakes.md` at session start |

`skills/` is a copy of the root `/skills` catalog. Edit the root copy, then run `python3 scripts/sync_plugin_skills.py`; `tests/structure/test_plugin_structure.py` fails if they drift.

### Hooks

| Event | Script | Behavior |
| :--- | :--- | :--- |
| `PreToolUse` (`write_to_file\|replace_file_content\|multi_replace_file_content`) | `hooks/orchestrator-role-gate.js` | Allows docs and plans (`*.md`, `*.txt`, `docs/`, `.agents/`, `context/`, `.gemini/`). For code: denies edits on `main`/`master`/`develop`/`dev`, denies edits without a `docs/<feature-name>/PLAN.md` (edits of 10 lines or fewer are exempt), and denies edits from the main orchestrator session. |
| `Stop` | `hooks/universal-quality-gate.js` | On `model_stop`, runs `scripts/verify.sh`, `dart analyze`, `npm test`, `pytest -q` (through the project's `uv` / `.venv` / `poetry` environment, never a global pytest), `cargo test` or `go test ./...` when they apply, from the git root and within a 180 s budget, and asks the agent to continue if one fails. A changed web UI must also pass the fake-data scan and carry fresh E2E evidence; that gate blocks only the turn that changed the UI and otherwise reports it as unverified. Evidence stays valid until the UI changes again, and after 3 blocked turns in one conversation the gate only reports a notice. |

Stop gates share one library (`hooks/shared/gate-utils.js`): they act only on `terminationReason: model_stop`, cache a green result until the code changes, never run the same suite twice across plugins, and stop asking to continue after 3 blocks per user message. Hook denials use self-fixing messages (*what failed*, *why*, and the exact `Fix:`).

### MCP servers

Declared in `mcp_config.json`:

| Server | Command | Purpose |
| :--- | :--- | :--- |
| `cloudrun` | `npx -y @google-cloud/cloud-run-mcp` | Google Cloud Run deployments and logs |
| `firebase-mcp-server` | `npx -y firebase-tools@latest mcp` | Firebase projects, Firestore, Auth, deploys |

The Claude Code build of this plugin also ships the Playwright MCP. The Antigravity build does not, because the docs do not say whether subagents can reach plugin MCP servers: `e2e-blackbox-tester` drives Chromium with scripted Playwright, and `check_evidence.py` must exit 0 before a `PASSED` verdict is accepted.

## How it works

```mermaid
flowchart LR
    T[Triage + PLAN.md] --> D[Discovery: Tier 2/3 only]
    D --> G[ask_question approval]
    G --> B[Build: 1..N code-implementer]
    T -->|Tier 1| B
    B --> V[QA + compliance + risk-gated reviewers]
    V -->|fail, max 3 loops| B
    V --> S[Ship + memory update]
```

The orchestrator classifies each task as Tier 1 (fast-track), Tier 2 (standard) or Tier 3 (mission-critical) and invokes only the specialists the task needs. Tier 1 skips discovery and redundant `qa-tester` runs (`code-implementer` scoped test proof + `compliance-verifier`; `qa-tester` is reserved for Tier 2/3).
Each new message is a new change (`C-02`, `C-03`…) with its own triage, so product, design and architecture are reconsidered every time.
Under **Evidence-vs-Ask** (with an 80/20 clarification cap), agents decide from code/spec evidence and record choices under `Decisions` instead of over-asking; Tier 3 also runs a read-only `critic` **Pre-Build Plan Audit** before user sign-off.
Well-specified work stays light: scale alone never makes a task Tier 3, the orchestrator never adds unrequested features, and a multi-phase request runs discovery, review and E2E once for the whole request, with one commit per phase. Parallel workers own disjoint files (shared files change first in one committed step), pair 1 read-only/QA verifier per 2–4 authors (splitting into pods at `>= 4` tracks), and cite `#seq` or `docs/<feature-name>/handoff/<track>.md` instead of copy-pasting summaries. On Antigravity `/swarm`, verifiers send `[fix]` findings directly to `@<author>` (max 3 rounds; verifiers never edit code).
Discovery specialists run in sequence on one shared `docs/<feature-name>/spec.md`, each editing only its own section.
Verification checks **Diff-Truth** with `check_scope.py` (advisory by default; `--strict` fails on out-of-scope edits) and closes with a Completion Proof (`Scope`, `Decisions`, test exit codes); `context-capture` logs recurring mistakes in `context/memory/mistakes.md` (`log_mistake.py`, Rule of 2).
The full state machine is documented in [AGENTS.md](../../../AGENTS.md) and the [root README](../../../README.md).

**Worktrees in Antigravity.** No setting is needed: when two tracks must edit the same files, the orchestrator runs each worker with subagent workspace `branch`. The docs do not say which commit that branch starts from, so each worker first runs `git merge-base --is-ancestor <feature HEAD> HEAD` and stops if your feature commits are missing; the orchestrator then sequences the tracks or creates the worktrees from your current `HEAD` with `run_parallel_agents.py` (loop-engineering skill). A worktree is a fresh checkout, so the worker installs dependencies inside it before testing.

## Configuration

`hooks.json` groups both gates under `senior-dev-gates` with `"enabled": true`.

## Troubleshooting

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| `PLAN FIRST` denial on a code edit | No `PLAN.md` in `docs/<feature-name>/` (or the legacy root, `docs/`, `.agents/` locations) | Create `docs/<feature-name>/PLAN.md` before editing code |
| `PROTECTED BRANCH` denial | Working on `main`, `master`, `develop` or `dev` | Run `git checkout -b feat/<slug>` |
| `ORCHESTRATOR CODE PROHIBITION` denial | The main orchestrator session tried to edit code | Expected: delegate to `code-implementer` via `invoke_subagent` |
| Agent keeps working; `UNIVERSAL QUALITY GATE VIOLATION` | A detected test suite or linter fails | Fix the failures shown in the gate output |

## Related plugins

- [senior-dev-flutter](../senior-dev-flutter/README.md): Flutter layer.
- [python-backend](../python-backend/README.md): Python backend layer.
- [shared-context](../shared-context/README.md), [git-workflow](../git-workflow/README.md), [docs-and-quality](../docs-and-quality/README.md), [multi-agent-ops](../multi-agent-ops/README.md).

## License

Apache-2.0. See [LICENSE](../../../LICENSE).
