# Loop Engineering & Multi-Agent Orchestration Reference

Loop Engineering is the design and implementation of iterative, self-correcting agent execution loops. This document outlines the architectural patterns for running parallel feature development using manager-worker topologies, workspace isolation (Git Worktrees), and automated code review loops.

---

## 1. Multi-Agent Topology

The architecture divides responsibilities into three specialized roles:

```mermaid
graph TD
    Manager[Manager Agent] -->|1. Delegate tasks| Worker1[Worker Agent 1]
    Manager -->|1. Delegate tasks| Worker2[Worker Agent 2]
    Worker1 -->|2. Create Worktree & Branch| Git1[Git feature/branch-1]
    Worker2 -->|2. Create Worktree & Branch| Git2[Git feature/branch-2]
    Git1 -->|3. Commit & Push| PR1[Pull Request 1]
    Git2 -->|3. Commit & Push| PR2[Pull Request 2]
    Cron[Review Trigger / Cron] -->|4. Periodic Trigger| Reviewer[Reviewer Agent]
    Reviewer -->|5. Audit PR Diff & Run Gates| PR1
    Reviewer -->|5. Audit PR Diff & Run Gates| PR2
```

### 1.1 The Manager Agent (Orchestrator)
- Receives high-level user requests.
- Splits the request into independent, parallelizable subtasks.
- Spawns and manages the lifecycle of Worker subagents.

### 1.2 The Worker Agent (Executor)
- Receives a specific, bounded task.
- Works in an isolated workspace — a dedicated `git worktree` (see §2).
- Creates a dedicated branch (`feature/task-*`).
- Implements the feature, creates unit tests, and commits/pushes the changes to a Pull Request.

### 1.3 The Reviewer Agent (Quality Checker)
- Triggered periodically, however your host schedules recurring work (e.g. Antigravity sidecars, or a manually re-run `/schedule` routine on Claude Code).
- Fetches open PRs, pulls diffs, and runs automated validations (formatters, linter gates, and test suites).
- Generates review comments and posts feedback directly back to the developer or PR thread.

---

## 2. Workspace Isolation (Git Worktree)

When running agents in parallel, concurrent file writes to the same workspace will cause conflict and corruption. `git worktree` resolves this without any host-specific feature:

- Each worker runs in its own directory linked to the primary `.git` folder:
  ```bash
  git worktree add ../worktree-feature-1 feature/add-oauth-flow
  ```
- This ensures file systems are completely isolated, allowing compilers and build processes to run concurrently without interference.
- `scripts/run_parallel_agents.py` automates this step: it provisions one worktree + branch per task and prints the prompt to hand each subagent.

If your host offers its own workspace-isolation feature beyond `git worktree` (naming and behavior vary by host and aren't covered here), use it — but `git worktree` is the one mechanism guaranteed to work everywhere.

---

## 3. Automated Review Loops (Feedback Cron)

A key pattern in Loop Engineering is the **Automated Auditor Loop**:
- **Triggers**: Re-run on whatever cadence your host supports (e.g. hourly, per the `pr-reviewer-cron` sidecar in this repo).
- **Diff Analysis**: Uses git diff commands to locate additions:
  ```bash
  git diff origin/main...feature/add-oauth-flow
  ```
- **Self-Repair Loop**: If the Reviewer detects compile errors or test failures, it notifies the Manager. The Manager instructs the Worker to check out the branch, fix the issues, and update the PR. This cycle repeats until all quality gates pass.

---

## 4. Pod Verifier Ratio & Native Public Board Coordination

When scaling parallel execution beyond a single implementer, apply three lightweight coordination rules (zero extra scripts or hooks required):

- **Verifier Ratio (1 per 2–4 authors)**: On `>= 2` substantial parallel tracks (split into pods at `>= 4`), pair 1 read-only/QA verifier per 2–4 authors so verification runs continuously alongside implementation instead of queuing behind a single end-of-phase bottleneck.
- **Cite by Reference, Never Copy-Paste**: Point workers and verifiers to `#seq` (on a native board) or `docs/<feature-name>/handoff/<track>.md` instead of pasting or re-summarizing another worker's report into prompts or replies.
- **Public Native Board & Direct Verifier -> Author `[fix]` Loop**:
  - When the host provides a live board or team messaging runtime (Antigravity `/swarm` or Claude Code Agent Teams), keep assignments, cross-worker questions, diff summaries, and test results public with `@name`/`@group`/`@all`.
  - Verifiers send `[fix]` findings directly to `@<author>` (max 3 rounds; verifiers stay strictly read-only and never edit code), notifying the coordinator only on final verdict or an unresolvable blocker.
  - Outside reactive runtimes, keep lightweight file handoffs in `docs/<feature-name>/handoff/<track>.md` without extra board scripts.
