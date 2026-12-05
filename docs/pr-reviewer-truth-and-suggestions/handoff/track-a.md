# Track A Handoff — Domain & Application Contracts
- **Status**: DONE
- **Files**: `domain/models.py`, `domain/pr_health.py` (new), `application/ports.py`, `application/publish_review.py`, `application/rubric.md`, `tests/unit/domain/test_pr_health.py` (new), `tests/unit/application/test_publish_review.py`, `tests/unit/application/test_prompt.py` (all under `tools/pr-reviewer/`).
- **Models (`domain/models.py`)**: `Finding.suggested_code: str = ""`, `Finding.prevent_with: str = ""`; `PullRequestMeta(BaseModel, frozen=True)` with `title: str = ""`, `body: str = ""`.
- **Health (`domain/pr_health.py`)**: `DEFAULT_MAX_FILES=30`, `DEFAULT_MAX_CHANGED_LINES=800`, `PrHealthReport(total_files, added_lines, deleted_lines, warnings=())`, `IncrementalStatus(resolved, still_open, new)`, `assess_pr_health(bundle, meta=None, *, max_files=30, max_lines=800) -> PrHealthReport`, `compute_incremental_status(previous_fingerprints, already_posted, newly_posted) -> IncrementalStatus | None`.
- **Ports (`application/ports.py`)**: `ReviewOutcome` adds `pr_health: PrHealthReport | None = None`, `incremental: IncrementalStatus | None = None`; `PullRequestGateway` adds `pull_request_meta(self) -> PullRequestMeta | None`.
- **Use case (`application/publish_review.py`)**: calls `gateway.pull_request_meta()`, passes `pr_health` and `incremental` (`newly_posted=len(new)`) into `ReviewOutcome`.
- **Rubric (`application/rubric.md`)**: added 2 rules for `suggested_code` (high confidence, <=5 lines, no backticks) and `prevent_with` (critical/high only).
- **Tests**: `(cd tools/pr-reviewer && uv run pytest tests/architecture/ tests/unit/domain/test_pr_health.py tests/unit/application/ -q)` -> exit 0 (77 passed); `ruff check` + `mypy` strict on changed files -> exit 0.
- **Open issues**: Adapters implementing `PullRequestGateway` (Slice 2B) must implement `pull_request_meta()` and render `pr_health`/`incremental`/`suggested_code`/`prevent_with`.
