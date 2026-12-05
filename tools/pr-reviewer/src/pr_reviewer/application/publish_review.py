"""Use case: publish what a review found."""

from __future__ import annotations

from dataclasses import dataclass

from pr_reviewer.application.ports import PullRequestGateway, ReviewOutcome
from pr_reviewer.domain.findings import (
    PublishOptions,
    fingerprint,
    is_already_posted,
    select_findings,
)
from pr_reviewer.domain.models import DiffBundle, ReviewReport
from pr_reviewer.domain.pr_health import assess_pr_health, compute_incremental_status


@dataclass(frozen=True)
class PublishResult:
    inline_posted: int
    already_posted: int


def publish_review(
    gateway: PullRequestGateway,
    report: ReviewReport,
    bundle: DiffBundle,
    options: PublishOptions,
) -> PublishResult:
    """Post the findings not published yet, then create or update the summary."""
    selection = select_findings(report.findings, bundle, options)
    posted = gateway.posted_fingerprints()
    places = gateway.posted_places()
    new = [f for f in selection.kept if fingerprint(f) not in posted and not is_already_posted(f, places)]

    accepted = gateway.post_inline_review(bundle.head, new) if new else True

    inline_posted = len(new) if accepted else 0
    already_posted = len(selection.kept) - len(new)
    pr_health = assess_pr_health(bundle, gateway.pull_request_meta())
    incremental = compute_incremental_status(posted, already_posted, len(new))
    gateway.upsert_summary(
        ReviewOutcome(
            report=report,
            bundle=bundle,
            selection=selection,
            inline_posted=inline_posted,
            already_posted=already_posted,
            inline_rejected=not accepted,
            pr_health=pr_health,
            incremental=incremental,
        )
    )
    return PublishResult(inline_posted=inline_posted, already_posted=already_posted)
