# multi-agent-ops

> Parallel agent loops, repository research and a context guard for Google Antigravity.

[![License](https://img.shields.io/badge/license-Apache--2.0-blue?style=flat-square)](../../../LICENSE)
[![Platform](https://img.shields.io/badge/platform-Antigravity-4285F4?style=flat-square)](.)

`multi-agent-ops` helps one session coordinate several workers safely. `loop-engineering` covers 3-tier
triage (with lean Tier 1 skipping redundant `qa-tester`), parallel builds on disjoint files (Mode A,
`Workspace: "inherit"`) or git worktrees (Mode B, `Workspace: "branch"`), pod-verifier pairing (1 per
2–4 parallel authors, splitting into pods at `>= 4`), `#seq` / `docs/<feature-name>/handoff/<track>.md`
reference citations, direct verifier -> `@<author> [fix]` loops on Antigravity `/swarm`, structured
`Return Contract` handoffs with asymmetric `FAIL` diagnostics, and a 3-iteration self-correction cap.
`repo-research` maps a codebase into a short context file. A `PreToolUse` hook stops `view_file` calls
that would flood the context window.

## Requirements

- Google Antigravity with the `agy` CLI.
- `node` on `PATH` (the hook is a Node.js script).
- Python 3 and `git` for the skill scripts (worktree provisioning, branch audit, repo analysis).

## Installation

```bash
agy plugin install ./plugins/antigravity/multi-agent-ops
```

## Quick start

```text
Analyze this repository and generate a project context document.
I have 3 independent features: provision one git worktree per feature and give me a prompt for each worker.
Audit the open feature branches for quality gate failures.
```

## What's included

## Bundled Skills

| Skill | Purpose |
| :--- | :--- |
| **`loop-engineering`** | 3-tier SDLC triage (lean Tier 1 skipping redundant `qa-tester`), root `AGENTS.md` bootstrap, Mode A / Mode B parallel workers, pod-verifier ratio (1 per 2–4 authors, pods at `>= 4`), `#seq`/handoff citations, native `/swarm` `[fix]` loops, literal `Return Contract` with `Obstacles / Quirks` and asymmetric `FAIL` diagnostics (`<= 50` lines with repro command, verbatim traceback, log path), and 3-loop self-correction. Scripts: `run_parallel_agents.py` (one `../worktree-<task>` per task, optional `tasks.json`), `pr_cron_reviewer.py` (feature branch audit). |
| **`repo-research`** | Maps structure, stack, commands and invariants into `.agents/rules/project-context.md` (`<= 80` lines) and syncs root `AGENTS.md` and `context/memory/MEMORY.md`. Script: `repo_analyzer.py`. |

### Hooks

| Event | Script | Behavior |
| :--- | :--- | :--- |
| `PreToolUse` (`view_file`) | `hooks/context-guard-gate.js` | Denies reading a file over 500 KB when neither `StartLine` nor `EndLine` is given. |

### Rules

| File | Purpose |
| :--- | :--- |
| `rules/multi-agent-ops-rules.md` | `model_decision` rule, loaded when dispatching parallel subagents or running a multi-phase plan: lean defaults, collision-free parallelism, bounded loops, Fail-Honest checks. |

## How it works

### Parallel coordination & return contracts
- **Verifier ratio (1 per 2–4 authors):** On `>= 2` substantial parallel tracks (split into pods at `>= 4`), pair 1 read-only/QA verifier per 2–4 authors instead of queuing behind one end-of-phase bottleneck.
- **Cite by reference:** Point workers and verifiers to `#seq` on `/swarm` or `docs/<feature-name>/handoff/<track>.md` (including `Obstacles / Quirks`) instead of copy-pasting summaries.
- **Native `/swarm` `[fix]` loop & asymmetric `FAIL` diagnostics:** Keep assignments and results public on `/swarm`, route `[fix]` findings directly from verifier to `@<author>` (max 3 rounds; verifier never edits code), and keep `PASS` returns compact (`<= 15`/`<= 20` lines) while expanding `FAIL` up to `<= 50` lines with exact repro command, verbatim error/traceback, and persistent log path.

### Context guard hook
1. Every `view_file` call passes through `context-guard-gate.js` (10 s timeout).
2. The hook reads the file size from `AbsolutePath`. Missing files are allowed.
3. Over 500 KB without a line range, it returns `{ "decision": "deny", "reason": ... }`.
4. All other calls return `{ "decision": "allow" }`.

## Troubleshooting

| Symptom | Cause | Fix |
| :--- | :--- | :--- |
| `[CONTEXT GUARD BLOCKED]` on `view_file` | File is over 500 KB and no line range was given. | Locate the section with `grep_search`, then pass `StartLine` and `EndLine`. |
| `git worktree add` fails in `run_parallel_agents.py` | The branch is already checked out in another worktree. | Pick a new branch name or `git worktree remove` the old worktree. |
| Guard never fires | `node` is missing or the plugin is not installed. | Install Node.js and rerun the install command. |
| A worker's `git merge-base --is-ancestor` check fails | The `branch` workspace did not start from your feature branch. | Create the worktrees from `HEAD` with `run_parallel_agents.py tasks.json`, or run the tracks one after another. |

## Related plugins

- [senior-dev](../senior-dev/README.md): orchestrator and specialist agents that run these loops.
- [git-workflow](../git-workflow/README.md): branch safety and Conventional Commits gates.
- [shared-context](../shared-context/README.md): cross-session memory in `context/`.

## Maintenance

`skills/` is a copy of the root `/skills` catalog. After editing a skill there, run
`python3 scripts/sync_plugin_skills.py` from the repo root.

## License

Apache-2.0. See [LICENSE](../../../LICENSE).
