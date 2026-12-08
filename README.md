# Senior AI Dev Kit

> Plugins, subagents and skills that make AI coding agents work like a senior engineering team: plan first, test-driven, verified with evidence.

[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-plugin%20marketplace-D97757.svg)](docs/claude-code-installation.md)
[![Google Antigravity](https://img.shields.io/badge/Google%20Antigravity-plugins-4285F4.svg)](plugins/README.md)
[![Agent Skills](https://img.shields.io/badge/skills-agentskills.io-6E40C9.svg)](skills/README.md)

**Browse the catalog in English or Spanish: [senior-ai-dev-kit.web.app](https://senior-ai-dev-kit.web.app)**

Senior AI Dev Kit ships the same engineering workflow for two hosts, **Claude Code** and **Google Antigravity**. An orchestrator agent triages each task by risk, delegates to specialist subagents (product, design, architecture, implementation, QA, review), and only ships when tests pass and reviewers approve. Lifecycle hooks enforce the rules, so they do not depend on the model remembering them.

## What's inside

| Part | What it gives you | Count | Catalog |
| :--- | :--- | :---: | :--- |
| **Plugins** | Installable bundles of agents, skills, hooks and MCP servers, for each host | 10 | [Plugins](#plugins) |
| **Subagents** | Specialists that an orchestrator delegates to | 19 | [Subagents](#subagents) |
| **Skills** | Expert instructions in the open Agent Skills format | 40 | [Skills](#skills) |
| **Standalone tools** | A pull request reviewer and a cost meter that need no plugin | 2 | [Standalone tools](#standalone-tools) |
| **Rules** | Short, strict rules that agents must follow | 11 | [rules/](rules/README.md) |
| **Workflows** | Step-by-step playbooks, such as `/spec`, `/plan`, `/review`, `/pr-fix` and `/ship` | 17 | [workflows/](workflows/README.md) |
| **Sidecars** | Background and scheduled tasks for Antigravity | 3 | [sidecars/](sidecars/README.md) |

## Contents

- [What's inside](#whats-inside)
- [Features](#features)
- [Quick start](#quick-start)
- [Plugins](#plugins)
- [Subagents](#subagents)
- [Skills](#skills)
- [Standalone tools](#standalone-tools)
- [Rules, workflows and sidecars](#rules-workflows-and-sidecars)
- [How it works](#how-it-works)
- [Repository layout](#repository-layout)
- [Documentation](#documentation)
- [Development](#development)
- [Contributing](#contributing)
- [License](#license)

## Features

- **Risk-based workflow & Tier 3 Plan Audit.** Tasks are triaged into three tiers: Tier 1 small fixes skip discovery and redundant `qa-tester` runs (relying on the implementer's scoped test proof + `compliance-verifier`/`flutter-reviewer`, reserving `qa-tester` for Tier 2/3); risky changes get full discovery, a read-only `critic` plan audit before user sign-off, and adversarial review. Every new request is triaged again on its own.
- **Incremental testing.** The QA matrix grows with each change, only affected tests run, and the full suite runs at most once per change.
- **Specialist subagents with least-privilege tools.** Orchestrators delegate to 19 agents with routing-oriented `description:` frontmatter and role-scoped tools: read-only + shell reviewers (`critic`, `compliance-verifier`, `flutter-reviewer` have no write tools), doc-only `product-analyst` (no shell tool), and non-interactive workers without interactive prompt tools.
- **Structured `Return Contract` & asymmetric `FAIL` diagnostics.** Workers and reviewers return literal structured keys—including `Obstacles / Quirks` (persisted in `docs/<feature-name>/handoff/<track>.md`)—staying compact (`<= 15`/`<= 20` lines) on `PASS` and expanding up to `<= 50` lines on `FAIL` with the exact reproduction command, verbatim traceback/error, and persistent log path.
- **Pod-verifier ratio & native board fix loops.** Parallel builds pair 1 read-only/QA verifier per 2–4 authors (splitting into pods at `>= 4` tracks), cite `#seq` or `docs/<feature-name>/handoff/<track>.md` instead of copy-pasting summaries, and run direct verifier -> `@<author> [fix]` loops (max 3 rounds; verifiers never edit code) on host-native live boards (Antigravity `/swarm`, Claude Code Agent Teams).
- **Dynamic model routing & visual agent colors.** Orchestrators pick rolling model tiers per task slice (`Quality > Savings`, auto-escalating on retries) with no hardcoded model IDs, and Claude Code subagents ship with role-based terminal badge colors.
- **Self-fixing hooks & guardrails.** Hooks block code edits without a `PLAN.md`, block commits to protected branches, and run the test suite before a turn can end—with denials that explain *what failed*, *why*, and the exact `Fix:`.
- **Diff-Truth & scope checks.** `check_scope.py` compares the real git diff against `PLAN.md` and handoffs; Completion Proof records `Scope`, `Decisions`, and explicit lifecycle states (`verified-local`, `committed`, `pr-draft`, `merged`, `deployed`).
- **Safe Draft PRs & `/pr-fix`.** `open_draft_pr.py` enforces short Draft PRs (`20–30` files with an automatic module Split Plan), `fetch_pr_comments.py` + `/pr-fix` treat PR comments as untrusted input against prompt injection, and hooks block `git push --force` and `gh pr merge` (humans always merge).
- **Mistake-to-Check flywheel.** `context/memory/mistakes.md` logs recurring mistakes (`log_mistake.py`); at `Count >= 2` (Rule of 2) the pattern is promoted into an automated check or rule.
- **Cost-aware sessions.** In Claude Code, a hook warns when a session's context passes 200k tokens (save context, start a new session), and an agent whose tests fail 3 times in a row is told to stop and report the blocker.
- **Honest verification.** The E2E tester starts the app and uses it in a real browser, against the real backend. Hooks reject fake data, network stubs and any `PASSED` verdict without fresh proof. Flutter web is included; mobile-only apps are not run.
- **Shared memory.** A `context/memory/` directory lets Claude Code and Antigravity sessions hand work to each other.
- **Portable skills.** 40 skills follow the open [Agent Skills](https://agentskills.io) format and install on their own in any project.
- **Pull request review.** A GitHub Action comments on security, performance, design and cost, in any repository.
- **Cost visibility.** A CLI reports tokens, cost and latency per session, task and subagent.

## Quick start

### Claude Code

```bash
claude plugin marketplace add jggomez/expert-ai-developer-skills
claude plugin install senior-dev@expert-ai-developer-skills
```

Dependencies install automatically: `senior-dev-flutter` and `python-backend` pull in `senior-dev`. Run an orchestrator as the main session:

```bash
claude --agent senior-dev:senior-dev-orchestrator
```

Scopes, updates and team setup: [docs/claude-code-installation.md](docs/claude-code-installation.md).

### Google Antigravity

```bash
git clone https://github.com/jggomez/expert-ai-developer-skills.git
cd expert-ai-developer-skills
agy plugin install ./plugins/antigravity/senior-dev
```

See [plugins/README.md](plugins/README.md) to install the full suite. To run parallel work with `/swarm`, start `/swarm` from a normal Antigravity session with your plugins installed—plugin hooks, rules, skills, and `context/memory/` stay active automatically without conflicting orchestrators.

### Standalone skills

Install individual skills into any repository with the [`skills`](https://github.com/vercel-labs/skills) CLI:

```bash
npx skills add jggomez/expert-ai-developer-skills --list
npx skills add jggomez/expert-ai-developer-skills --skill python-expert
```

## Plugins

| Plugin | What it does | MCP servers | Docs |
| :--- | :--- | :--- | :--- |
| `senior-dev` | SDLC orchestrator and the specialist subagents shared by the other orchestrators. | Cloud Run, Firebase, Playwright (Claude Code) | [Claude](plugins/claude/senior-dev/README.md) · [Antigravity](plugins/antigravity/senior-dev/README.md) |
| `senior-dev-flutter` | Flutter and Dart layer on top of the official Flutter/Dart skill packs: architecture decisions, profiling, release engineering. | Dart | [Claude](plugins/claude/senior-dev-flutter/README.md) · [Antigravity](plugins/antigravity/senior-dev-flutter/README.md) |
| `python-backend` | FastAPI/Django backends, zero-downtime migrations, CI/CD gates. | Cloud Run, Firebase | [Claude](plugins/claude/python-backend/README.md) · [Antigravity](plugins/antigravity/python-backend/README.md) |
| `senior-data-engineer` | Google Cloud lakehouse: Datastream CDC, Dataform, BigQuery SCD modeling, cost controls. | BigQuery, Datastream, Dataform, Pub/Sub | [Claude](plugins/claude/senior-data-engineer/README.md) · [Antigravity](plugins/antigravity/senior-data-engineer/README.md) |
| `sql-query-optimizer` | Diagnoses slow queries from real execution plans and rewrites them. | BigQuery, Cloud SQL | [Claude](plugins/claude/sql-query-optimizer/README.md) · [Antigravity](plugins/antigravity/sql-query-optimizer/README.md) |
| `shared-context` | Working memory shared across AI sessions and hosts. | shared-context | [Claude](plugins/claude/shared-context/README.md) · [Antigravity](plugins/antigravity/shared-context/README.md) |
| `git-workflow` | Branch protection, scope-drift checks, Conventional Commits. | — | [Claude](plugins/claude/git-workflow/README.md) · [Antigravity](plugins/antigravity/git-workflow/README.md) |
| `docs-and-quality` | Documentation standards, TDD, anti-placeholder code gate. | — | [Claude](plugins/claude/docs-and-quality/README.md) · [Antigravity](plugins/antigravity/docs-and-quality/README.md) |
| `multi-agent-ops` | Loop engineering for parallel agents and repository research. | — | [Claude](plugins/claude/multi-agent-ops/README.md) · [Antigravity](plugins/antigravity/multi-agent-ops/README.md) |
| `agent-metrics` *(optional)* | Hooks that record sessions for `agent-meter`. | — | [Claude](plugins/claude/agent-metrics/README.md) · [Antigravity](plugins/antigravity/agent-metrics/README.md) |

## Subagents

| Role | Claude color | Default tier (`Antigravity / Claude`) | Subagents |
| :--- | :--- | :--- | :--- |
| Orchestrators | `purple` | `inherit` / `inherit` | `senior-dev-orchestrator`, `flutter-feature-orchestrator`, `python-backend-orchestrator` |
| Product & UI/UX | `cyan` | `flash` / `sonnet` | `product-analyst`, `ui-ux-designer` |
| Architecture & Data | `blue` | `inherit` / `inherit` | `architect-engineer`, `flutter-architect`, `senior-data-engineer`, `sql-query-optimizer` |
| Implementation | `green` | `inherit` / `inherit` | `code-implementer`, `flutter-implementer` |
| QA & E2E | `yellow` | `flash` / `sonnet` | `qa-tester`, `e2e-blackbox-tester` |
| Code review | `orange` | `inherit` / `inherit` | `critic`, `flutter-reviewer` |
| Release | `orange` | `flash` / `sonnet` | `flutter-release-engineer` |
| Adversarial | `red` | `inherit` / `inherit` | `challenger` |
| Compliance | `red` | `inherit` / `sonnet` | `compliance-verifier` |
| Memory | `pink` | `flash_lite` / `haiku` | `context-keeper` |

All 19 agents declare specific, routing-oriented `description:` frontmatter and least-privilege tool profiles (`critic`, `compliance-verifier` and `flutter-reviewer` are read-only + shell with no write tools; `product-analyst` is doc-only with no shell tool; non-interactive workers omit prompt tools).

## Skills

| Area | Skills |
| :--- | :--- |
| Engineering roles | `senior-dev-orchestrator`, `product-analyst`, `ui-ux-designer`, `senior-architect-engineering`, `code-implementer`, `qa-tester`, `code-critic`, `adversarial-challenger`, `blackbox-tester`, `compliance-verifier` |
| Code quality | `code-smells-expert`, `refactoring-code-expert`, `guidelines-karpathy`, `performance-scalability`, `security-audit`, `design-spec-expert` |
| Testing and docs | `test-driven-development`, `testing-expert`, `documentation-expert` |
| Git and delivery | `commit-expert`, `pull-request-expert`, `build-and-ci-gates`, `database-migration-expert` |
| Python | `python-expert` |
| Flutter | `flutter-senior-orchestration`, `flutter-architecture-decisions`, `flutter-review-checklist`, `flutter-test-strategy`, `flutter-performance-profiling`, `flutter-release-engineering`, `flutter-upgrade-migration` |
| Data | `gcp-data-engineering`, `cdc-scd-patterns`, `bigquery-query-optimization`, `sql-query-optimization` |
| Agent operations | `context-capture`, `context-restore`, `loop-engineering`, `repo-research`, `agent-metrics` |

Details and the skills in each plugin: [skills/README.md](skills/README.md).

## Standalone tools

These work without installing any plugin.

### pr-reviewer

[`pr-reviewer`](tools/pr-reviewer/README.md) is a GitHub Action that reviews pull requests for security, performance, scalability, design, best practices and cost. It emits PR Health & Diff-Truth warnings (oversized PRs `>30` files / `>800` lines, sensitive areas omitted from the PR description, UI screenshot hints), native GitHub ```` ```suggestion ```` blocks for high-confidence fixes, generic `prevent_with` checks, and incremental `Since last review` tracking. It only comments and never blocks a merge, and works with Gemini, a Claude Pro or Max plan, or an Anthropic API key. To install it, follow its [quick start](tools/pr-reviewer/README.md#quick-start).

### agent-meter

[`agent-meter`](tools/agent-meter/README.md) reports tokens, cost and latency per session, task and subagent for both hosts, along with deterministic `rework_rate` and `model_routing_roi` insights, `agent-meter readiness` (`pair` / `supervised` / `delegate`), and enriched before/after `Changes` comparisons. It ships as a CLI and an optional desktop app in English or Spanish:

```bash
uv tool install --python 3.12 "git+https://github.com/jggomez/expert-ai-developer-skills#subdirectory=tools/agent-meter"
agent-meter setup --local
```

![agent-meter desktop app showing spending history with demo data](tools/agent-meter/docs/images/app-history.png)

## Rules, workflows and sidecars

- **[Rules](rules/README.md)** set limits for agents on clean code, secrets, commits, testing, pull requests and deployment.
- **[Workflows](workflows/README.md)** are playbooks for each stage of the work: define, plan, build, test, review and ship.
- **[Sidecars](sidecars/README.md)** run alongside Antigravity: an hourly pull request check, a 30-minute review alert and a file watcher.

## How it works

```mermaid
flowchart LR
    A[Triage<br/>PLAN.md + tier] --> B{Tier}
    B -->|1: small fix| D[Build<br/>code-implementer]
    B -->|2-3: feature| C[Discovery<br/>spec.md + ADRs] --> G[User approval] --> D
    D --> E[Verify<br/>tests exit 0 + reviewers]
    E -->|rejected, max 3 loops| D
    E -->|approved| F[Ship<br/>commit + memory update]
```

Every task starts with a `PLAN.md`. Tier 1 skips discovery and redundant `qa-tester` runs (implementer scoped test proof + `compliance-verifier`/`flutter-reviewer`; `qa-tester` is reserved for Tier 2/3). Discovery writes a single `docs/<feature-name>/spec.md`; implementers work on disjoint files or, when they must share files, separate git worktrees (in Claude Code set `"worktree": {"baseRef": "head"}`, see [docs/claude-code-installation.md](docs/claude-code-installation.md#parallel-workers-in-their-own-worktree)) and record handoffs (including `Obstacles / Quirks`) in `docs/<feature-name>/handoff/<track>.md`. Parallel builds pair 1 read-only/QA verifier per 2–4 authors (pods at `>= 4` tracks), cite `#seq` or handoff paths instead of copy-pasting summaries, and on native boards (`/swarm`, Agent Teams) route `[fix]` loops directly from verifier to `@<author>` (max 3 rounds; verifiers never edit code). Reviewers return structured verdicts (`<= 20` lines on clean pass; up to `<= 50` lines with repro command, verbatim error/traceback, and log path on `FAIL`) instead of writing report files. Full description: [docs/architecture.md](docs/architecture.md). Operating rules for agents: [AGENTS.md](AGENTS.md).

### Dynamic model routing

Orchestrators choose a rolling model band per task slice under a **Quality > Savings** policy and escalate automatically on retries:

```mermaid
flowchart LR
    T["Task Slice<br/>(Quality > Savings)"] -->|"Architecture, complex build, review"| D["Deep<br/>Antigravity: inherit / pro<br/>Claude: inherit / opus"]
    T -->|"Specs, UI, QA, E2E, scoped fix"| B["Balanced<br/>Antigravity: flash<br/>Claude: sonnet"]
    T -->|"Memory sync & boilerplate"| L["Light<br/>Antigravity: flash_lite<br/>Claude: haiku"]
    L -->|"Retry escalation"| B
    B -->|"Retry escalation"| D
```

Rolling family aliases keep plugins up to date automatically as new models ship, without editing hardcoded model IDs.

## Repository layout

```text
.
├── plugins/
│   ├── claude/          # Claude Code plugins (generated from the Antigravity sources)
│   └── antigravity/     # Google Antigravity plugins (source of truth for agents)
├── skills/              # Canonical skills, copied into each plugin
├── scripts/             # Sync and validation scripts
├── tools/agent-meter/   # Metrics CLI (standalone Python package)
├── tools/pr-reviewer/   # AI pull request review (GitHub Action)
├── rules/ workflows/    # Reusable agent rules and task workflows
├── sidecars/            # Background and scheduled tasks for Antigravity
├── docs/                # Installation, architecture and feature docs
└── tests/               # Structure, unit and behavioral tests
```

## Documentation

| Topic | Link |
| :--- | :--- |
| Install and update Claude Code plugins | [docs/claude-code-installation.md](docs/claude-code-installation.md) |
| Plugin catalog for both hosts | [plugins/README.md](plugins/README.md) |
| Architecture of the multi-agent workflow | [docs/architecture.md](docs/architecture.md) |
| Skills catalog | [skills/README.md](skills/README.md) |
| Agent operating rules | [AGENTS.md](AGENTS.md) |
| Rules catalog | [rules/README.md](rules/README.md) |
| Workflows catalog | [workflows/README.md](workflows/README.md) |
| Sidecars catalog | [sidecars/README.md](sidecars/README.md) |
| Test suite | [tests/README.md](tests/README.md) |
| Metrics CLI | [tools/agent-meter/README.md](tools/agent-meter/README.md) |
| Pull request reviewer | [tools/pr-reviewer/README.md](tools/pr-reviewer/README.md) |

## Development

Requirements: Python 3 with `pytest` and `pyyaml`, Node.js (hooks), and the `claude` CLI for manifest validation.

```bash
# Regenerate the Claude Code plugins after editing skills/ or plugins/antigravity/
python3 scripts/sync_plugin_skills.py
python3 scripts/sync_agents.py

# Validate
pytest tests/
claude plugin validate .
```

Edit canonical sources only: `skills/` and `plugins/antigravity/`. Agents, skills and manifests under `plugins/claude/` are generated; each Claude plugin's `README.md`, `hooks.json` and Claude-specific hooks are maintained by hand.

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for the workflow, commit conventions and checks a pull request must pass.

## License

[Apache License 2.0](LICENSE).
