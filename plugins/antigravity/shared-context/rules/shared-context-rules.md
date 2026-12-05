---
trigger: model_decision
description: Load when reading, restoring or saving project memory in context/ (context/memory/MEMORY.md or archived context/sessions/), or when the user asks to save, hand off or catch up.
---

# Shared Context Rules

- **Read lightly**: read only `context/memory/MEMORY.md` (~500 tokens) at the start of work; if `context/memory/mistakes.md` exists, check `python3 ./skills/context-capture/scripts/log_mistake.py list --promote` (`Count >= 2`); open `architecture.md`, `conventions.md` or `log/YYYY-MM-DD.md` only when the task needs them.
- **Archived sessions**: if `python3 ./skills/context-restore/scripts/context_list.py --json` reports `exists: true`, summarize the sessions and ask the user which ones to load (Full / Light / Just list / Skip) before loading any; honor `restore.askBeforeLoad` in `context/.contextrc.json`.
- **Save only at milestones**: when a task ships (tests exit `0`) or the user asks to save or hand off. Never on intermediate turns or simple Q&A.
- **What goes where**: feature specs stay in `docs/<feature-name>/`, UI tokens in root `DESIGN.md`, commands in root `AGENTS.md` (`<= 90` lines); `context/memory/` keeps durable decisions: `MEMORY.md` (`<= 100` lines, updated in place: active branch and task, key decisions, pointers), `architecture.md` / `conventions.md` (in place), and a 5-8 line entry appended to `log/YYYY-MM-DD.md`.
- **Mistake-to-Check ledger (Rule of 2)**: track recurring QA/review/CI catches in `context/memory/mistakes.md` (`<= 80` lines) via `python3 ./skills/context-capture/scripts/log_mistake.py add --pattern <slug> --what "..." --caught-by <source> --check "<hook|test|lint|rule>"` and close automated patterns with `resolve --id <M-NN> --check-ref <path>`. At `Count >= 2` (`[PROMOTE TO CHECK]`), promote into a deterministic check (hook, lint rule, or test) instead of adding prompt prose.
- **Secrets**: never write credentials or tokens into `context/`; never pass `--no-redact` unless the content is verified clean; never hand-edit `context/INDEX.md`.
