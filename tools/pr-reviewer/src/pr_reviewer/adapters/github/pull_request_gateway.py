"""Implements the pull request port on the GitHub REST API."""

from __future__ import annotations

from typing import Any

from pr_reviewer.adapters.github.client import GitHubClient, GitHubError
from pr_reviewer.adapters.github.markdown import (
    CATEGORY_PATTERN,
    FINGERPRINT_PATTERN,
    SUMMARY_MARKER,
    format_inline_comment,
    format_summary,
)
from pr_reviewer.application.ports import ReviewOutcome
from pr_reviewer.domain.models import Finding, PullRequestMeta

_UNPROCESSABLE = 422
_NOT_OURS = (403, 404)


def _is_bot(comment: dict[str, Any]) -> bool:
    return (comment.get("user") or {}).get("type") == "Bot"


def _review_comment(finding: Finding) -> dict[str, Any]:
    comment: dict[str, Any] = {
        "path": finding.file,
        "line": finding.end_line if finding.end_line and finding.end_line > finding.line else finding.line,
        "side": "RIGHT",
        "body": format_inline_comment(finding),
    }
    if finding.end_line and finding.end_line > finding.line:
        comment["start_line"] = finding.line
        comment["start_side"] = "RIGHT"
    return comment


class GitHubPullRequestGateway:
    def __init__(self, client: GitHubClient, repo: str, number: int):
        self._client = client
        self._repo = repo
        self._number = number
        self._review_comments: list[dict[str, Any]] | None = None

    def _list_review_comments(self) -> list[dict[str, Any]]:
        if self._review_comments is None:
            self._review_comments = self._client.list_all(f"/repos/{self._repo}/pulls/{self._number}/comments")
        return self._review_comments

    def posted_fingerprints(self) -> set[str]:
        comments = self._list_review_comments()
        return {match for c in comments if _is_bot(c) for match in FINGERPRINT_PATTERN.findall(c.get("body", ""))}

    def posted_places(self) -> set[tuple[str, int, str]]:
        """Path, line and category of each comment this bot already posted."""
        comments = self._list_review_comments()
        places = set()
        for comment in comments:
            line = comment.get("start_line") or comment.get("line") or comment.get("original_line")
            category = CATEGORY_PATTERN.search(comment.get("body", ""))
            if _is_bot(comment) and line and category:
                places.add((comment.get("path", ""), line, category[1]))
        return places

    def pull_request_meta(self) -> PullRequestMeta | None:
        try:
            data = self._client.pull_request(self._repo, self._number)
        except GitHubError:
            return None
        return PullRequestMeta(title=str(data.get("title") or ""), body=str(data.get("body") or ""))

    def _post_batch(self, commit: str, findings: list[Finding]) -> bool:
        payload = {
            "commit_id": commit,
            "event": "COMMENT",
            "body": f"Found {len(findings)} issue(s).",
            "comments": [_review_comment(finding) for finding in findings],
        }
        try:
            self._client.request("POST", f"/repos/{self._repo}/pulls/{self._number}/reviews", json=payload)
        except GitHubError as error:
            if error.status != _UNPROCESSABLE:
                raise
            return False
        return True

    def post_inline_review(self, commit: str, findings: list[Finding]) -> int:
        if not findings:
            return 0
        if self._post_batch(commit, findings):
            return len(findings)
        if len(findings) == 1:
            return 0
        # One bad line rejects the whole batch with 422; post individually so valid findings still attach inline.
        return sum(1 for item in findings if self._post_batch(commit, [item]))

    def upsert_summary(self, outcome: ReviewOutcome) -> None:
        body = format_summary(outcome)
        comments = self._client.list_all(f"/repos/{self._repo}/issues/{self._number}/comments")
        for comment in comments:
            if SUMMARY_MARKER in comment.get("body", "") and _is_bot(comment):
                try:
                    self._client.request(
                        "PATCH", f"/repos/{self._repo}/issues/comments/{comment['id']}", json={"body": body}
                    )
                except GitHubError as error:
                    if error.status not in _NOT_OURS:
                        raise
                    continue  # Another app wrote this comment, so this token cannot edit it.
                return
        self._client.request("POST", f"/repos/{self._repo}/issues/{self._number}/comments", json={"body": body})
