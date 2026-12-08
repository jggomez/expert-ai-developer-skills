# python-backend

> Production Python backend engineering for Claude Code: FastAPI/Django/Flask orchestration, TDD, migrations, CI gates and Cloud Run / Firebase guardrails.

[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](../../../LICENSE)
[![Platform](https://img.shields.io/badge/platform-Claude%20Code-orange)](../../../docs/claude-code-installation.md)

`python-backend` adds a Python backend orchestrator, backend skills and quality gates on top of `senior-dev`.
Its hooks require a plan before Python edits, block git writes on protected branches, ask before deployments, and run the test suite before a turn ends.
It also registers the Cloud Run and Firebase MCP servers.

## Requirements

| Requirement | Why |
| :--- | :--- |
| Claude Code | Plugin host |
| `node` and `npx` on `PATH` | Hook scripts and MCP servers |
| Python 3 (`pytest` recommended) | The stop gate runs `pytest`, or `unittest` as a fallback |
| `senior-dev` plugin | Declared dependency; installed automatically |

## Installation

```bash
claude plugin marketplace add jggomez/expert-ai-developer-skills
claude plugin install python-backend@expert-ai-developer-skills
```

`.claude-plugin/plugin.json` declares `"dependencies": ["senior-dev"]`, so Claude Code installs `senior-dev` too.
This plugin does not ship copies of the `senior-dev` agents or skills.

Updates, per-project settings, local development and limitations: [Claude Code installation guide](../../../docs/claude-code-installation.md).

## Quick start

Run the orchestrator as the main thread so it can ask you for approval at the alignment gate:

```bash
claude --agent python-backend:python-backend-orchestrator
```

Example prompts:

- "Add a `GET /orders/{id}` endpoint, test-first, with a zero-downtime Alembic migration."
- "Run a security audit on this service for hardcoded secrets and OWASP Top 10 issues."
- "Profile this endpoint for N+1 queries and memory usage."

The gates apply in any session once the plugin is installed. Try "commit this directly to main" to see the branch gate deny it.

## What's included

### Agents

| Agent | Role | Model | Color |
| :--- | :--- | :--- | :--- |
| `python-backend-orchestrator` | Plans and governs FastAPI, Django and Flask work; writes `PLAN.md` and delegates to specialists | `inherit` | `purple` |

**Dynamic model routing (`Quality > Savings`):** The orchestrator can override a subagent's default model at dispatch time via `Agent(..., model=...)` using rolling family aliases — `inherit` / `opus` (Deep) for architecture, code, and deep reviews; `sonnet` (Balanced) for specs, checklists, and QA; `haiku` (Light) for memory sync and bounded housekeeping. Any subagent on a cheaper tier auto-escalates to `inherit` / `opus` on retry `>= 2`.

- **Least-privilege tools & routing descriptions:** Both the orchestrator and the dispatched `senior-dev` specialists declare specific, routing-oriented `description:` frontmatter and role-scoped tools—`critic` and `compliance-verifier` are read-only + `Bash` (`Read`/`Glob`/`Grep`/`Bash`; no `Write`/`Edit`/`AskUserQuestion`), `product-analyst` is doc-only (no `Bash`), and non-interactive workers (`code-implementer`, `qa-tester`) omit `AskUserQuestion`.
- **Structured `Return Contract` & asymmetric `FAIL` diagnostics:** Workers return `<= 15` lines on `PASS` with literal keys (including `Obstacles / Quirks:`) and write `docs/<feature-name>/handoff/<track>.md`; reviewers return `<= 20` lines on clean pass (`<= 50` max) with literal keys. On `FAIL`/`BLOCKED`, workers and test/adversarial runners expand up to `<= 50` lines with the exact reproduction command, verbatim error/traceback, and persistent log path.

The orchestrator dispatches `senior-dev` specialists by their namespaced type: `senior-dev:product-analyst`, `senior-dev:ui-ux-designer`, `senior-dev:architect-engineer`, `senior-dev:code-implementer`, `senior-dev:qa-tester`, `senior-dev:compliance-verifier`, `senior-dev:critic`, `senior-dev:challenger` and `senior-dev:e2e-blackbox-tester`.

## Bundled Skills

| Skill | Purpose |
| :--- | :--- |
| **`python-expert`** | PEP 8, modern type hints, generators, `__slots__`/dataclasses, `asyncio` TaskGroup |
| **`test-driven-development`** | Red-Green-Refactor cycles, mocks and testable design |
| **`database-migration-expert`** | Schema migrations, seed data and table versioning (Alembic, SQL) |
| **`design-spec-expert`** | Concise API specs and design documents before coding new endpoints or services |
| **`security-audit`** | Security review of code, IaC and designs (injection, access control, secrets) |
| **`performance-scalability`** | Slow queries, caching, memory leaks and scaling limits |
| **`build-and-ci-gates`** | Linters, formatters and CI pipelines that stop failing builds |
| **`pull-request-expert`** | Short Draft PRs (`20–30` files + Split Plan) via `open_draft_pr.py`, safe `/pr-fix` comment triage via `fetch_pr_comments.py`, and Conventional Commits validation (`validate_pr_content.py`) |
| **`context-capture`** | Write cross-session memory and `mistakes.md` (`log_mistake.py`, Rule of 2) to `context/memory/` at the end of a milestone |
| **`context-restore`** | Read `context/memory/MEMORY.md` and `mistakes.md` at session start |
| **`loop-engineering`** | Tier routing (lean Tier 1 skipping redundant `qa-tester`), parallel isolation, pod-verifier ratio (1 per 2–4 authors), `#seq`/handoff citations, Agent Teams `[fix]` loops |

Architecture, refactoring, code-smell and specialist skills come from `senior-dev`.

### Hooks

| Event | Script | Behavior |
| :--- | :--- | :--- |
| `SessionStart` | `hooks/python-backend-activate.js` | Injects `rules/python-backend-rules.md` (branch safety, TDD, static checks, migrations, deploy and secret guards) as session context |
| `PreToolUse` (`Write`, `Edit`) | `hooks/pre-tool-gate.js` | Denies `.py` edits on `main`, `master`, `develop` or `dev`. Denies `.py` edits without `PLAN.md` unless the edit is small |
| `PreToolUse` (`Bash`) | `hooks/pre-tool-gate.js` | Asks before deploy commands (`deploy`, `apply -f`). Denies `git add/commit/push/merge` on protected branches |
| `PreToolUse` (MCP) | `hooks/pre-tool-gate.js` | Asks before Cloud Run `deploy_*` tools and Firebase add/update/delete/set tools |
| `Stop` | `hooks/stop-gate.js` | If tests exist, runs `pytest` (or `unittest`) and blocks finishing on failures |

### MCP servers

| Server | Command | Purpose |
| :--- | :--- | :--- |
| `cloudrun` | `npx -y @google-cloud/cloud-run-mcp` | List, inspect, deploy and read logs of Cloud Run services |
| `firebase-mcp-server` | `npx -y firebase-tools@latest mcp` | Firebase projects, Firestore, Auth and related tools |

## How it works

1. The orchestrator restores `context/memory/MEMORY.md` (and `mistakes.md`) and writes a short `PLAN.md` with a tier and an API / migration triage table.
2. Tier 2 and 3 run only the discovery specialists the plan justifies, then pause for your approval. Under Evidence-vs-Ask, agents decide from code/spec evidence and record choices under `Decisions` instead of over-asking; each new message is triaged again as a new change.
3. Migrations and shared settings change first in one committed step; parallel vertical slices (router, service, repository, tests) own disjoint files, pair 1 read-only/QA verifier per 2–4 authors (splitting into pods at `>= 4` tracks), and cite `#seq` or `docs/<feature-name>/handoff/<track>.md` instead of copy-pasting summaries. In Claude Code Agent Teams, verifiers send `[fix]` findings directly to `@<author>` (max 3 rounds; verifiers never edit code). Worktrees are a last resort.
4. Tier 1 skips redundant `qa-tester` (`code-implementer` scoped test proof + `compliance-verifier`; `qa-tester` is reserved for Tier 2/3). Tier 2/3 run QA, compliance, and, for high-risk changes, adversarial reviewers—checking Diff-Truth (`check_scope.py`) and emitting Completion Proof (`Scope`, `Decisions`). Only affected tests run; the full suite runs once per change.
5. The milestone is saved to `context/memory/`, logging recurring mistakes in `mistakes.md` via `log_mistake.py` (Rule of 2).

The full lifecycle is described in the root [README](../../../README.md) and [AGENTS.md](../../../AGENTS.md).

## Configuration

To make the orchestrator the default agent for a project, add this to `.claude/settings.json`:

```json
{
  "agent": "python-backend:python-backend-orchestrator"
}
```

**Parallel workers in their own worktree.** When two tracks must edit the same files, the orchestrator gives each worker its own git worktree. Claude Code branches those from `main` unless the project's `.claude/settings.json` has:

```json
{ "worktree": { "baseRef": "head" } }
```

Without it the orchestrator asks you to add it or runs those tracks one after another. Gitignored files (`.env`, `.env.local`) need a `.worktreeinclude`; see [docs/claude-code-installation.md](../../../docs/claude-code-installation.md#parallel-workers-in-their-own-worktree).

## Troubleshooting

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| `.py` edit denied with `PLAN-FIRST VIOLATION` | No `PLAN.md` at the repo root, `docs/`, `.agents/` or `.claude/` | Create `PLAN.md`. Small `Edit` calls (10 lines or fewer per side) are allowed without it |
| `git commit` denied with `Gitflow Safety Blocked` | Protected branch (`main`, `master`, `develop`, `dev`) | Work on a `feature/` or `bugfix/` branch and merge via pull request |
| A command containing `deploy` asks for approval | Deployment guardrail | Approve it if the deployment is intended |
| Agent cannot finish: `PYTHON QUALITY GATE FAILURE` | Stop gate ran the tests and they failed | Fix the tests or code. The gate blocks at most 3 times per turn and skips if code is unchanged since the last pass |
| Stop gate never runs tests | No `tests/`, `test/`, `pytest.ini`, `setup.cfg` or `test_*.py` at the workspace root | Add a test suite at the project root |

## Related plugins

- [senior-dev](../senior-dev/README.md): general SDLC orchestrator and specialists (required dependency).
- [sql-query-optimizer](../sql-query-optimizer/README.md): diagnose and rewrite slow SQL queries.
- [git-workflow](../git-workflow/README.md): branch and pull request workflow.
- [shared-context](../shared-context/README.md): cross-agent memory in a committed `context/` directory.
- [Antigravity variant](../../antigravity/python-backend/README.md) of this plugin.

## License

Apache-2.0. See [LICENSE](../../../LICENSE).
