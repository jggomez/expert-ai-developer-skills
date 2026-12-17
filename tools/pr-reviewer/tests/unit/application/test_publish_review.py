"""Publishing rules, with the pull request port replaced by an in-memory double."""

from pr_reviewer.application.ports import ReviewOutcome
from pr_reviewer.application.publish_review import publish_review
from pr_reviewer.domain.findings import PublishOptions, fingerprint
from pr_reviewer.domain.models import Finding, PullRequestMeta
from pr_reviewer.domain.pr_health import IncrementalStatus
from support.builders import HEAD, bundle, finding, report


class FakeGateway:
    def __init__(
        self,
        posted: set[str] | None = None,
        accept_inline: bool = True,
        accepted_count: int | None = None,
        meta: PullRequestMeta | None = None,
    ):
        self.posted = posted or set()
        self.accept_inline = accept_inline
        self.accepted_count = accepted_count
        self.meta = meta
        self.inline_calls: list[tuple[str, list[Finding]]] = []
        self.summaries: list[ReviewOutcome] = []

    places: set[tuple[str, int, str]] = frozenset()

    def posted_places(self) -> set[tuple[str, int, str]]:
        return self.places

    def posted_fingerprints(self) -> set[str]:
        return self.posted

    def pull_request_meta(self) -> PullRequestMeta | None:
        return self.meta

    def post_inline_review(self, commit: str, findings: list[Finding]) -> int:
        self.inline_calls.append((commit, findings))
        if self.accepted_count is not None:
            return self.accepted_count
        return len(findings) if self.accept_inline else 0

    def upsert_summary(self, outcome: ReviewOutcome) -> None:
        self.summaries.append(outcome)


def test_new_findings_are_posted_for_the_reviewed_commit():
    # Arrange
    gateway = FakeGateway()

    # Act
    result = publish_review(gateway, report(), bundle(), PublishOptions())

    # Assert
    assert result.inline_posted == 1
    assert gateway.inline_calls[0][0] == HEAD
    assert gateway.summaries[0].inline_posted == 1


def test_published_findings_are_not_posted_again():
    # Arrange
    gateway = FakeGateway(posted={fingerprint(finding())})

    # Act
    result = publish_review(gateway, report(), bundle(), PublishOptions())

    # Assert
    assert (result.inline_posted, result.already_posted) == (0, 1)
    assert gateway.inline_calls == []


def test_rejected_inline_review_is_reported_in_the_outcome():
    # Arrange
    gateway = FakeGateway(accept_inline=False)

    # Act
    result = publish_review(gateway, report(), bundle(), PublishOptions())

    # Assert
    assert result.inline_posted == 0
    assert gateway.summaries[0].inline_rejected is True


def test_summary_is_always_updated_even_with_no_findings():
    # Arrange
    gateway = FakeGateway()

    # Act
    publish_review(gateway, report([]), bundle(), PublishOptions())

    # Assert
    assert gateway.inline_calls == []
    assert len(gateway.summaries) == 1


def test_a_reworded_finding_in_the_same_place_is_not_posted_twice():
    # Arrange
    gateway = FakeGateway()
    item = finding(line=12, category="performance", title="Reworded by the model")
    gateway.places = {("app.py", 10, "performance")}

    # Act
    result = publish_review(gateway, report([item]), bundle(), PublishOptions())

    # Assert
    assert result.inline_posted == 0


def test_another_problem_nearby_is_still_posted():
    # Arrange
    gateway = FakeGateway()
    item = finding(line=12, category="security", title="A different problem")
    gateway.places = {("app.py", 12, "performance")}

    # Act
    result = publish_review(gateway, report([item]), bundle(), PublishOptions())

    # Assert
    assert result.inline_posted == 1


def test_outcome_includes_pr_health_and_incremental_status_on_repeat_run():
    # Arrange
    kept_existing = finding(line=10, title="Existing issue")
    new_issue = finding(line=12, category="security", title="New issue")
    gateway = FakeGateway(
        posted={fingerprint(kept_existing), "resolved-previous-fp"},
        meta=PullRequestMeta(title="Refactor orders", body="Cleans up queries."),
    )

    # Act
    publish_review(gateway, report([kept_existing, new_issue]), bundle(), PublishOptions())

    # Assert
    outcome = gateway.summaries[0]
    assert outcome.pr_health is not None
    assert outcome.pr_health.total_files == 1
    assert outcome.incremental == IncrementalStatus(resolved=1, still_open=1, new=1)


def test_outcome_incremental_is_none_on_first_run_and_counts_new_even_when_inline_rejected():
    # Arrange
    first_gateway = FakeGateway()
    repeat_rejected = FakeGateway(posted={"old-fp"}, accept_inline=False)

    # Act
    publish_review(first_gateway, report(), bundle(), PublishOptions())
    publish_review(repeat_rejected, report(), bundle(), PublishOptions())

    # Assert
    assert first_gateway.summaries[0].incremental is None
    assert repeat_rejected.summaries[0].inline_rejected is True
    assert repeat_rejected.summaries[0].incremental == IncrementalStatus(resolved=1, still_open=0, new=1)


def test_partial_inline_acceptance_marks_inline_rejected_while_keeping_posted_count():
    # Arrange
    gateway = FakeGateway(accepted_count=1)
    items = [finding(line=10, title="First"), finding(line=12, category="correctness", title="Second")]

    # Act
    result = publish_review(gateway, report(items), bundle(), PublishOptions())

    # Assert
    assert result.inline_posted == 1
    assert gateway.summaries[0].inline_posted == 1
    assert gateway.summaries[0].inline_rejected is True


def test_partial_report_suppresses_incremental_resolved_count():
    # Arrange
    gateway = FakeGateway(posted={"old-fp"})
    partial = report().model_copy(update={"status": "partial", "unreviewed": ["other.py"]})

    # Act
    publish_review(gateway, partial, bundle(), PublishOptions())

    # Assert
    assert gateway.summaries[0].incremental is None
