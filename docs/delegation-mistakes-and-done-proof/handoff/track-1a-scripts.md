# Track 1A Handoff — Mistake Ledger & Scope Check Scripts

- **Status**: DONE
- **Files created**:
  - `skills/context-capture/scripts/log_mistake.py` (stdlib-only CLI, executable)
  - `skills/compliance-verifier/scripts/check_scope.py` (stdlib-only CLI, executable)
  - `tests/unit/test_log_mistake.py`, `tests/unit/test_check_scope.py`
- **Interfaces**:
  - `log_mistake.py add --pattern <slug> --what <text> --caught-by <human|qa|compliance|critic|ci|hook|pr-review> --check <text> [--repo <dir>] [--date YYYY-MM-DD]`
  - `log_mistake.py resolve --id <M-NN> --check-ref <ref> [--repo <dir>]` | `list [--open] [--promote] [--json] [--repo <dir>]`
  - `check_scope.py [--repo <dir>] [--base <ref>] [--plan <path>] [--strict]` (advisory `WARN`/exit 0 by default; `FAIL`/exit 1 only with `--strict`; `SKIP` if no `PLAN.md`)
- **Decisions**: `log_mistake.py` imports sibling `context_common.redact_text` with standalone regex fallback and trims oldest `automated` rows first for the 80-line cap; `check_scope.py` ignores `Forbidden:`/`Out of scope:` lines, expands `{a,b}` braces, and uses regex globbing so `*` does not cross `/`.
- **Verification**: `pytest tests/unit/test_log_mistake.py tests/unit/test_check_scope.py -q` -> `15 passed` (`exit=0`); `mypy` on all 4 files (`exit=0`).
- **Open issues**: None.
