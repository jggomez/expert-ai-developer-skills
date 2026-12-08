# multi-agent-ops

> Parallel agent loops, repository research and a context guard for Google Antigravity.

[![License](https://img.shields.io/badge/license-Apache--2.0-blue?style=flat-square)](../../../LICENSE)
[![Platform](https://img.shields.io/badge/platform-Antigravity-4285F4?style=flat-square)](.)

`multi-agent-ops` helps one session coordinate several workers safely. `loop-engineering` covers
risk-based triage with fast-track small fixes, parallel builds on separate files (`Workspace: "inherit"`)
or isolated git worktrees (`Workspace: "branch"`), dedicated verifier pairing for parallel teams,
concise handoffs with full failure details, and a 3-round fix cap on Antigravity `/swarm`. `repo-research`
maps a codebase into a short context file, and a `PreToolUse` hook stops `view_file` calls that would
flood the context window.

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
| **`loop-engineering`** | Risk-based triage with fast small fixes, root `AGENTS.md` bootstrap, parallel file or worktree isolation, dedicated verifier pairing, `/swarm` fix loops, and clear pass/fail handoffs with a 3-round cap. Scripts: `run_parallel_agents.py` and `pr_cron_reviewer.py`. |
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

### Parallel teamwork & handoffs
- **Dedicated verifier pairing:** Pair one read-only verifier with every 2–4 parallel workers so reviews happen continuously instead of piling up at the end.
- **Reference prior notes:** Point teammates to earlier `/swarm` messages or track handoff files instead of repeating long summaries.
- **Direct fix loops & clear failure output:** On Antigravity `/swarm`, verifiers send fix requests straight back to the author for up to 3 rounds without editing code themselves. Passing checks stay brief, while failures include exact reproduction commands, full errors, and log paths.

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
