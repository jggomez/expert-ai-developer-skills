# senior-dev

> A senior-developer orchestrator and nine specialist subagents that plan, build, test and audit code with TDD.

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](../../../LICENSE)
![Platform: Claude Code](https://img.shields.io/badge/platform-Claude%20Code-orange.svg)

`senior-dev` is a Claude Code plugin for teams that want a repeatable SDLC loop: triage, discovery, TDD build, QA, and a compliance audit before shipping.
The orchestrator writes `docs/<feature-name>/PLAN.md`, delegates work to specialist subagents, and never edits application code itself.
Hooks enforce plan-first, branch safety and passing tests; a Playwright MCP server lets the black-box tester verify real browser flows.
`senior-dev-flutter` and `python-backend` depend on this plugin and install it automatically.

## Requirements

- Claude Code with plugin marketplace support (the one-step `--marketplace` install needs 2.1.292+).
- Node.js on `PATH`: every hook runs with `node`.
- `npx`: starts the bundled MCP servers (Playwright, Cloud Run, Firebase).
- Google Chrome for browser E2E runs (the Playwright MCP default browser).
- `git`, plus the test tools your project uses (`pytest`, `npm`, `dart`, `cargo`, `go`), for the Stop gate.

## Installation

```bash
claude plugin marketplace add jggomez/expert-ai-developer-skills
claude plugin install senior-dev@expert-ai-developer-skills
```

Updates, install scopes, per-project settings and branch pinning: [docs/claude-code-installation.md](../../../docs/claude-code-installation.md).

## Quick start

Run the orchestrator as the main thread so its alignment gate can ask you questions (`AskUserQuestion` is not available inside subagents):

```bash
claude --agent senior-dev:senior-dev-orchestrator
```

Then describe the work:

```text
Build a password-reset feature end to end: requirements, implementation with tests, and a final audit.
```

Call a single specialist from any session by its `subagent_type`:

```text
Use the senior-dev:code-implementer agent to add the /health endpoint with TDD.
Ask the senior-dev:compliance-verifier agent for a release-readiness verdict on this branch.
```

## What's included

### Agents

| Agent | Role | Model | Color |
| :--- | :--- | :--- | :--- |
| `senior-dev-orchestrator` | Triages the task, writes `docs/<feature-name>/PLAN.md`, dispatches and coordinates subagents | `inherit` | `purple` |
| `product-analyst` | Clarifies business rules; writes user stories and acceptance criteria | `sonnet` | `cyan` |
| `ui-ux-designer` | Maintains `DESIGN.md` and feature UI deltas; WCAG AA | `sonnet` | `cyan` |
| `architect-engineer` | Module boundaries, API/DB contracts, MADR records | `inherit` | `blue` |
| `code-implementer` | Writes production code with Red-Green-Refactor TDD | `inherit` | `green` |
| `qa-tester` | Runs affected tests, full suite once per change; extends `test-matrix.md` and emits Completion Proof (`Scope`, `Decisions`, Diff-Truth) | `sonnet` | `yellow` |
| `critic` | Independent review (complexity, DRY, SOLID) and Tier 3 Pre-Build Plan Audit (read-only before approval) | `inherit` | `orange` |
| `challenger` | Stress tests, fuzzing, boundary and concurrency probes | `inherit` | `red` |
| `e2e-blackbox-tester` | Browser journeys via Playwright MCP with screenshot evidence | `sonnet` | `yellow` |
| `compliance-verifier` | Static analysis, `check_scope.py` Diff-Truth audit, security and NFR verdict | `sonnet` | `red` |

**Dynamic model routing (`Quality > Savings`):** The orchestrator can override a subagent's default model at dispatch time via `Agent(..., model=...)` using rolling family aliases — `inherit` / `opus` (Deep) for architecture, code, and deep reviews; `sonnet` (Balanced) for specs, checklists, and QA; `haiku` (Light) for memory sync and bounded housekeeping. Any subagent on a cheaper tier auto-escalates to `inherit` / `opus` on retry `>= 2`.

- **Least-privilege tools & routing descriptions:** Every agent carries specific, routing-oriented `description:` frontmatter and role-scoped tools—`critic` and `compliance-verifier` are read-only + `Bash` (`Read`/`Glob`/`Grep`/`Bash`; no `Write`/`Edit`/`AskUserQuestion`), `product-analyst` is doc-only (no `Bash`), and non-interactive workers (`code-implementer`, `qa-tester`) omit `AskUserQuestion`.
- **Structured `Return Contract` & asymmetric `FAIL` diagnostics:** Workers return `<= 15` lines on `PASS` with literal keys (`Status:`, `Files:`, `Verification:`, `Obstacles / Quirks:`, `Next:`) and persist track handoffs in `docs/<feature-name>/handoff/<track>.md`. Reviewers return `<= 20` lines on clean pass (`<= 50` max) using literal keys (`Verdict:`, `Findings:`, `Required Fixes:`, `Obstacles / Quirks:`, `Checklist:`) instead of report files. On `FAIL`/`BLOCKED`, workers and test/adversarial runners expand up to `<= 50` lines with the exact reproduction command, verbatim traceback/error, and persistent log path.

## Bundled Skills

| Skill | Purpose |
| :--- | :--- |
| **`senior-dev-orchestrator`** | SDLC orchestration: tier routing, gated dispatch, parallel TDD, memory |
| **`loop-engineering`** | Tier state machine (lean Tier 1 skipping redundant `qa-tester`), worker isolation, pod-verifier ratio (1 per 2–4 authors), `#seq`/handoff citations, Agent Teams `[fix]` loops |
| **`product-analyst`** | User stories and acceptance criteria for ambiguous requests |
| **`ui-ux-designer`** | `DESIGN.md` contracts, design tokens, responsive and accessible components |
| **`senior-architect-engineering`** | MADR decision records and architecture sections |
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

Each agent preloads only its core skills; others load on demand through the `Skill` tool.

### Hooks

| Event | Script | Behavior |
| :--- | :--- | :--- |
| `PreToolUse` (`Write\|Edit`) | `hooks/orchestrator-role-gate.js` | Allows docs and plans (`*.md`, `*.txt`, `docs/`, `.agents/`, `context/`, `.claude/`). For code: denies edits on `main`/`master`/`develop`/`dev`, denies edits without a `docs/<feature-name>/PLAN.md` (Edits of 10 lines or fewer are exempt), and denies edits when the running agent is an orchestrator. |
| `PreToolUse` (`Agent`) | `hooks/discovery-gate.js` | Checks an implementer brief against the current change in `PLAN.md`. Denies it once per change when the brief builds UI while design is `SKIP` (no `## Design` in `spec.md` and no `covered by DESIGN.md §<section>`), or spans UI and backend or touches schemas or migrations while architecture is `SKIP` (no `## Architecture`). A missing plan never blocks. |
| `Stop` | `hooks/universal-quality-gate.js` | Runs `scripts/verify.sh`, `dart analyze`, `npm test`, `pytest -q` (through the project's `uv` / `.venv` / `poetry` environment, never a global pytest), `cargo test` or `go test ./...` when they apply, from the git root even when the shell sits in a subfolder. Skips when no code changed or the same code state already passed, including a full-suite run by an agent that passed on the same files. Blocks at most 3 times per turn. A changed web UI must also pass the fake-data scan and carry fresh E2E evidence; that gate blocks only the turn that changed the UI and otherwise reports it as unverified. Evidence stays valid until the UI changes again, and after 3 blocked turns in one session the gate only reports a notice. |
| `UserPromptSubmit` | `hooks/context-budget.js` | Never blocks. The first time a session's context passes 200k and 300k tokens, it tells the user and the agent to save context (`context-capture`) and start a new session. |
| `PostToolUse`, `PostToolUseFailure` (`Bash`) | `hooks/red-test-brake.js` | Never blocks. Counts failing test commands (`pytest`, `flutter test`, `npm test`, `go test` and more) in a row per agent; from the third it tells the agent to stop, report the failing test and what blocks it. A passing run resets the count. Reads the real exit code behind the `echo "exit=$code"` logging wrapper. Implementers get a test budget (a reminder to hand back from the 7th run) and a note when they run the whole suite. A passing whole-suite run is recorded so the `Stop` gate does not repeat it on the same files. |
| `SubagentStop` | `hooks/e2e-evidence-gate.js` | Rejects an `e2e-blackbox-tester` `PASSED`/`REJECTED` verdict unless its transcript shows a successful navigate + screenshot (or a `playwright` run) and real PNG files exist. `BLOCKED`/`SKIPPED` always pass. |

Stop-gate caching, retry limits and cross-plugin de-duplication live in `hooks/shared/gate-utils.js`. Gate ids are shared with `python-backend` and `senior-dev-flutter`, so a suite runs once per code state. Hook denials use self-fixing messages (*what failed*, *why*, and the exact `Fix:`).

### MCP servers

| Server | Command | Purpose |
| :--- | :--- | :--- |
| `playwright` | `npx -y @playwright/mcp@latest --isolated` | Headed, isolated browser for `e2e-blackbox-tester` |
| `cloudrun` | `npx -y @google-cloud/cloud-run-mcp` | Google Cloud Run deployments and logs |
| `firebase-mcp-server` | `npx -y firebase-tools@latest mcp` | Firebase projects, Firestore, Auth, deploys |

## How it works

```mermaid
flowchart LR
    T[Triage + PLAN.md] --> D[Discovery: Tier 2/3 only]
    D --> B[Build: 1..N code-implementer]
    T -->|Tier 1| B
    B --> V[QA + compliance + risk-gated reviewers]
    V -->|fail, max 3 loops| B
    V --> S[Ship + memory update]
```

The orchestrator classifies each task as Tier 1 (fast-track), Tier 2 (standard) or Tier 3 (mission-critical) and invokes only the specialists the task needs. Tier 1 skips discovery and redundant `qa-tester` runs (`code-implementer` scoped test proof + `compliance-verifier`; `qa-tester` is reserved for Tier 2/3).
Each new message is a new change (`C-02`, `C-03`…) with its own triage, so product, design and architecture are reconsidered every time.
Under **Evidence-vs-Ask** (with an 80/20 clarification cap), agents decide from code/spec evidence and record choices under `Decisions` instead of over-asking; Tier 3 also runs a read-only `critic` **Pre-Build Plan Audit** before user sign-off.
Parallel workers run in one message on disjoint files (shared files change first in one committed step), pairing 1 read-only/QA verifier per 2–4 authors (splitting into pods at `>= 4` tracks) and citing `#seq` or `docs/<feature-name>/handoff/<track>.md` instead of copy-pasting summaries. In Claude Code Agent Teams, verifiers send `[fix]` findings directly to `@<author>` (max 3 rounds; verifiers never edit code). Worktree isolation (`isolation: "worktree"`) is a last resort and needs `"worktree": {"baseRef": "head"}` in `.claude/settings.json`, because Claude Code otherwise branches worktrees from the default branch.
Verification checks **Diff-Truth** with `check_scope.py` (advisory by default; `--strict` fails on out-of-scope edits) and closes with a Completion Proof (`Scope`, `Decisions`, test exit codes); `context-capture` logs recurring mistakes in `context/memory/mistakes.md` (`log_mistake.py`, Rule of 2).
Well-specified work stays light: scale alone never makes a task Tier 3, the orchestrator never adds unrequested features, and a multi-phase request runs discovery, review and E2E once for the whole request, with one commit per phase.
The full state machine is documented in [AGENTS.md](../../../AGENTS.md) and the [root README](../../../README.md).

## Configuration

| Setting | How |
| :--- | :--- |
| Orchestrator as default agent | Add `{ "agent": "senior-dev:senior-dev-orchestrator" }` to `.claude/settings.json` |
| Headless browser (CI, no display) | Add `--headless` to the `playwright` args in `.mcp.json` |
| Model per agent (maintainers) | Edit `CLAUDE_AGENT_OVERRIDES` in [scripts/claude_sync_config.py](../../../scripts/claude_sync_config.py), then run `python3 scripts/sync_agents.py` |
| Parallel workers in their own worktree | Add `{ "worktree": { "baseRef": "head" } }` to `.claude/settings.json`; without it worktrees start from `main`. Details and `.worktreeinclude`: [docs/claude-code-installation.md](../../../docs/claude-code-installation.md#parallel-workers-in-their-own-worktree) |

## Troubleshooting

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| `PLAN FIRST` denial on a code edit | No `PLAN.md` in `docs/<feature-name>/` (or the legacy root, `docs/`, `.agents/` locations) | Create `docs/<feature-name>/PLAN.md`, or keep the change to a small Edit (10 lines or fewer) |
| `PROTECTED BRANCH` denial | Working on `main`, `master`, `develop` or `dev` | Run `git checkout -b feat/<slug>` |
| `ORCHESTRATOR CODE PROHIBITION` denial | The orchestrator tried to edit code | Expected: it must delegate to `code-implementer` |
| Turn will not end; `UNIVERSAL QUALITY GATE VIOLATION` | A detected test suite or linter fails | Fix the failures. After 3 blocks in one turn the gate lets the turn end with a notice |
| `E2E EVIDENCE GATE - UNPROVEN VERDICT` | Tester claimed `PASSED`/`REJECTED` without browser evidence | Make sure `npx` can start Playwright MCP and the app is running; otherwise the tester must report `BLOCKED`. After 3 blocks the result is shown as `UNVERIFIED` |
| Orchestrator cannot ask for approval | It runs as a subagent, where `AskUserQuestion` is removed | Start it with `claude --agent senior-dev:senior-dev-orchestrator` |

## Related plugins

- [senior-dev-flutter](../senior-dev-flutter/README.md): Flutter layer; depends on `senior-dev`.
- [python-backend](../python-backend/README.md): Python backend layer; depends on `senior-dev`.
- [shared-context](../shared-context/README.md), [git-workflow](../git-workflow/README.md), [docs-and-quality](../docs-and-quality/README.md), [multi-agent-ops](../multi-agent-ops/README.md).

## License

Apache-2.0. See [LICENSE](../../../LICENSE).
