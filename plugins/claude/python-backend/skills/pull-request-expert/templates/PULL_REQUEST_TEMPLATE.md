## Summary
- Why: <concise problem or user need>
- What: <2–4 bullets covering key changes>
- Issue: <Closes #123 or N/A>

## Decisions
- <Key architectural/scope decision or trade-off; link `docs/<feature-name>/adr-*.md` if applicable>
- Oversized rationale (> 30 files): <N/A — or module split plan / justification>

## Verification & Evidence
- **Diff-Truth (`git diff --stat`)**: `<N files changed, +X/-Y>` (target `<= 20` files, cap `30`)
- **Test Matrix**: `docs/<feature-name>/test-matrix.md` (or `N/A` for Tier 1)
- **Commands Executed**:
  - `<test command>` -> `exit 0`
  - `<lint/typecheck command>` -> `exit 0`
- **Gate Status (Fail-Honest)**:
  - Unit / Integration: `PASSED` | `BLOCKED (<reason>)` | `SKIPPED (<reason>)`
  - E2E / Visual: `PASSED` | `BLOCKED (<reason>)` | `SKIPPED (<reason>)`
  - Security / Compliance: `PASSED` | `BLOCKED (<reason>)` | `SKIPPED (<reason>)`

## Status
Status: pr-draft (human merge required)
