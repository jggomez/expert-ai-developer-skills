# senior-dev-flutter

> Senior Flutter orchestration, architecture decisions, review, profiling and release engineering for Claude Code.

[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](../../../LICENSE)
[![Platform](https://img.shields.io/badge/platform-Claude%20Code-orange)](../../../docs/claude-code-installation.md)

The Flutter and Dart teams publish official agent skills and an MCP server that cover *how* to build layouts, routing, serialization, tests and analysis.
This plugin does not duplicate the official packs. It installs on top of them and adds the senior layer: planning, deciding, reviewing and shipping.
For any "how-to" step, its agents call the official `flutter-*` / `dart-*` skills.

## Requirements

| Requirement | Why |
| :--- | :--- |
| Claude Code | Plugin host |
| `node` on `PATH` | Runs the hook scripts |
| Dart / Flutter SDK (`dart` on `PATH`) | `dart mcp-server` and the `dart analyze` stop gate |
| Official Flutter and Dart skill packs | Required companion; this plugin routes to them |
| `senior-dev` plugin | Declared dependency; installed automatically |

## Installation

```bash
claude plugin marketplace add jggomez/expert-ai-developer-skills
claude plugin install senior-dev-flutter@expert-ai-developer-skills
```

`.claude-plugin/plugin.json` declares `"dependencies": ["senior-dev"]`, so Claude Code installs `senior-dev` too.
This plugin does not ship copies of the `senior-dev` agents or skills.

Install the required official packs. The Dart MCP server ships with the Dart SDK:

```bash
npx skills add flutter/agent-plugins --skill '*' --agent universal --yes
npx skills add dart-lang/skills      --skill '*' --agent universal --yes
dart --version   # `dart mcp-server` comes with the SDK
```

Updates, per-project settings, local development and limitations: [Claude Code installation guide](../../../docs/claude-code-installation.md).
Official docs: [agent skills](https://docs.flutter.dev/ai/agent-skills) · [MCP server](https://docs.flutter.dev/ai/mcp-server).

## Quick start

Run the orchestrator as the main thread so it can ask you for approval at the alignment gate:

```bash
claude --agent senior-dev-flutter:flutter-feature-orchestrator
```

Example prompts:

- "Build a profile-edit feature end to end."
- "Have the flutter-architect agent choose state management for this app and write the ADR."
- "Ask the flutter-reviewer agent to review this PR for rebuild scope, leaks and accessibility."

## What's included

### Agents

| Agent | Role | Model | Color |
| :--- | :--- | :--- | :--- |
| `flutter-feature-orchestrator` | Sizes the request, writes `docs/<feature-name>/PLAN.md`, sequences official skills and delegates to subagents | `inherit` | `purple` |
| `flutter-architect` | State management choice, module boundaries, MADR ADRs | `inherit` | `blue` |
| `flutter-implementer` | Flutter/Dart changes with TDD and `DESIGN.md` token fidelity | `inherit` | `green` |
| `flutter-reviewer` | Rebuild scope, `const`, keys, dispose/leaks, async `BuildContext`, ADR conformance | `inherit` | `orange` |
| `flutter-release-engineer` | Flavors, `--dart-define-from-file`, signing, build matrix, versioning, Shorebird OTA, upgrades | `sonnet` | `orange` |

**Dynamic model routing (`Quality > Savings`):** The orchestrator can override a subagent's default model at dispatch time via `Agent(..., model=...)` using rolling family aliases — `inherit` / `opus` (Deep) for architecture, code, and deep reviews; `sonnet` (Balanced) for specs, checklists, release prep, and QA; `haiku` (Light) for memory sync and bounded housekeeping. Any subagent on a cheaper tier auto-escalates to `inherit` / `opus` on retry `>= 2`.

- **Role-based permissions:** Reviewers (`flutter-reviewer` and `senior-dev:critic`) are read-only and cannot edit code, `senior-dev:product-analyst` writes specs without shell access, and implementation, release, and QA workers run without pausing for interactive prompts.
- **Clear failure output:** Workers and reviewers return brief summaries when checks pass—without writing extra report files—and expand with full error details, reproduction commands, and log paths when something fails so fixes happen fast.

The orchestrator also dispatches `senior-dev` specialists by their namespaced type, for example `senior-dev:product-analyst`, `senior-dev:qa-tester` and `senior-dev:critic`.
The full list is in the *Claude Code Runtime Notes* of [`agents/flutter-feature-orchestrator.md`](agents/flutter-feature-orchestrator.md).

## Bundled Skills

| Skill | Purpose |
| :--- | :--- |
| **`flutter-senior-orchestration`** | Run a feature or fix end to end: context restore, tier routing, gated dispatch via `docs/<feature-name>/PLAN.md` |
| **`flutter-architecture-decisions`** | Choose state management (Riverpod, Bloc, signals, setState), module boundaries, ADRs |
| **`flutter-review-checklist`** | Senior review checklist and a file-only project audit script |
| **`flutter-test-strategy`** | What to test at unit, widget, golden and integration level; coverage gates |
| **`flutter-performance-profiling`** | Diagnose jank and slow startup with DevTools, profile mode and startup tracing |
| **`flutter-release-engineering`** | Flavors, environment config, signing, build matrix, versioning, store metadata |
| **`flutter-upgrade-migration`** | SDK upgrades, major dependency bumps and deprecation sweeps |
| **`context-capture`** | Write cross-session memory and `mistakes.md` (`log_mistake.py`, Rule of 2) to `context/memory/` at the end of a milestone |
| **`context-restore`** | Read `context/memory/MEMORY.md` and `mistakes.md` at session start |
| **`loop-engineering`** | Fast-track tier routing, parallel worker isolation, dedicated verifier pairing, and Agent Teams fix loops |

Specialist skills (product, design, QA, critic, challenger, black-box) come from `senior-dev`.

### Hooks

| Event | Script | Behavior |
| :--- | :--- | :--- |
| `PreToolUse` (`Write`, `Edit`) | `hooks/flutter-pre-tool-gate.js` | Denies `.dart` / `pubspec.yaml` edits on `main`, `master`, `develop` or `dev`. Denies `.dart` edits without a `PLAN.md` unless the edit is small |
| `PreToolUse` (`Bash`) | `hooks/flutter-pre-tool-gate.js` | In a Flutter repo on a protected branch, denies `flutter build appbundle\|aab\|ipa` and `pub upgrade --major-versions` |
| `Stop` | `hooks/flutter-stop-gate.js` | If `pubspec.yaml` exists and `dart` is available, runs `dart analyze` and blocks finishing on findings |

### MCP servers

| Server | Command | Purpose |
| :--- | :--- | :--- |
| `dart` | `dart mcp-server` | Official Dart and Flutter MCP server (analyzer, symbols, tests, runtime inspection) |

## How it works

1. The orchestrator restores `context/memory/MEMORY.md` (and `mistakes.md`) and writes a short `docs/<feature-name>/PLAN.md` with a tier (1 fast-track, 2 standard, 3 mission-critical).
2. Tier 2 and 3 run only the discovery specialists the plan justifies, then pause for your approval. Under Evidence-vs-Ask, agents decide from code/spec evidence and record choices under `Decisions` instead of over-asking; each new message is triaged again as a new change.
3. Shared files (`pubspec.yaml`, router, DI, generated code) change first in one committed step; parallel `flutter-implementer` tracks then edit separate files without git writes or `build_runner`. Large parallel runs pair one read-only verifier with every 2–4 workers, reference prior notes instead of repeating summaries, and route fix requests directly back to the author in Claude Code Agent Teams for up to 3 rounds. Worktrees are a last resort.
4. Trivial single-file fixes skip redundant QA steps—`flutter-implementer` verifies its scoped tests before `flutter-reviewer` signs off—while multi-file and critical changes run `flutter-reviewer`, `qa-tester`, and, when needed, `flutter-release-engineer` and adversarial reviewers. Verification checks Diff-Truth (`check_scope.py`) and emits a completion proof; only affected tests run, and the full suite runs once per change.
5. The milestone is saved to `context/memory/`, logging recurring mistakes in `mistakes.md` via `log_mistake.py` (Rule of 2).

The full lifecycle is described in the root [README](../../../README.md) and [AGENTS.md](../../../AGENTS.md).

## Configuration

To make the orchestrator the default agent for a project, add this to `.claude/settings.json`:

```json
{
  "agent": "senior-dev-flutter:flutter-feature-orchestrator"
}
```

**Parallel workers in their own worktree.** When two tracks must edit the same files, the orchestrator gives each worker its own git worktree. Claude Code branches those from `main` unless the project's `.claude/settings.json` has:

```json
{ "worktree": { "baseRef": "head" } }
```

Without it the orchestrator asks you to add it or runs those tracks one after another. Gitignored files (`.env`, `android/key.properties`) need a `.worktreeinclude`; see [docs/claude-code-installation.md](../../../docs/claude-code-installation.md#parallel-workers-in-their-own-worktree).

## Troubleshooting

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| Edit to a `.dart` file is denied with `PLAN-FIRST VIOLATION` | No `PLAN.md` in `docs/<feature-name>/` (or the legacy root, `docs/`, `.agents/`, `.claude/` locations) | Create `docs/<feature-name>/PLAN.md`. Small `Edit` calls (10 lines or fewer per side) are allowed without it |
| Dart edit denied on `main` | Protected branch (`main`, `master`, `develop`, `dev`) | `git checkout -b feat/<slug>` |
| `flutter build ipa` or `pub upgrade --major-versions` denied | Store builds and major bumps are blocked on protected branches | Run them from a release or chore branch, or in CI |
| Agent cannot finish: "`dart analyze` is not clean" | Stop gate found analyzer issues | Fix the findings. The gate blocks at most 3 times per turn and skips if code is unchanged since the last pass |
| Stop gate never runs | No `pubspec.yaml` in the workspace or `dart` not on `PATH` | Install the Dart SDK and run from the Flutter project root |
| Orchestrator does not ask for approval | It was started as a subagent, where it cannot prompt you | Start it with `claude --agent senior-dev-flutter:flutter-feature-orchestrator` |

## Related plugins

- [senior-dev](../senior-dev/README.md): general SDLC orchestrator and specialists (required dependency).
- [shared-context](../shared-context/README.md): cross-agent memory in a committed `context/` directory.
- [git-workflow](../git-workflow/README.md): branch and commit workflow.
- [Antigravity variant](../../antigravity/senior-dev-flutter/README.md) of this plugin.

## License

Apache-2.0. See [LICENSE](../../../LICENSE).
