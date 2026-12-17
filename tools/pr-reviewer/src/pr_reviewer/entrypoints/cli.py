"""Command line used by the GitHub Action, one subcommand per step."""

from __future__ import annotations

import argparse
import json
import logging
import os
import secrets
import shutil
import sys
import traceback
from collections.abc import Sequence
from pathlib import Path
from typing import cast, get_args

from pr_reviewer.adapters.filesystem.clean_workspace import build_clean_workspace
from pr_reviewer.adapters.git.diff_reader import GitDiffReader
from pr_reviewer.adapters.providers.claude_code import (
    build_input,
    build_recovery_input,
    can_recover,
    extract_result,
    parse_execution_file,
    report_from_output,
    write_diff,
)
from pr_reviewer.application.ports import DEFAULT_BUDGET_USD, DEFAULT_MAX_TOKENS
from pr_reviewer.application.prepare_diff import prepare_diff
from pr_reviewer.application.prompt import compose_rubric, summary_language
from pr_reviewer.application.publish_review import publish_review
from pr_reviewer.application.run_review import ReviewSettings, merge_reports, run_review
from pr_reviewer.domain.file_selection import DEFAULT_MAX_CHARS
from pr_reviewer.domain.findings import DEFAULT_MAX_FINDINGS, PublishOptions
from pr_reviewer.domain.models import (
    DiffBundle,
    PullRequestMeta,
    ReviewReport,
    Severity,
)
from pr_reviewer.domain.sharding import DEFAULT_MAX_SHARDS, split_into_shards
from pr_reviewer.domain.triggers import ReviewContext, resolve_context
from pr_reviewer.entrypoints.composition import (
    github_client,
    load_provider,
    pull_request_gateway,
    setup_claude,
)
from pr_reviewer.entrypoints.parallel_review import ShardJob, review_shards


def _setting(name: str, default: str | int = "") -> str | int:
    """Settings fall back to PR_REVIEW_* variables. Empty means unset, as with `${{ vars.X }}`."""
    return os.environ.get(f"PR_REVIEW_{name}") or default


def _write_output(context: ReviewContext) -> None:
    values = {
        "should_run": str(context.should_run).lower(),
        "repo": context.repo,
        "pr_number": str(context.pr_number),
        "base_sha": context.base_sha,
        "head_sha": context.head_sha,
    }
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        for key, value in values.items():
            output.write(f"{key}={value}\n")


def run_context(args: argparse.Namespace) -> int:
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))

    def fetch_pr(repo: str, number: int) -> dict[str, object]:
        return github_client().pull_request(repo, number)

    context = resolve_context(os.environ["GITHUB_EVENT_NAME"], event, fetch_pr)
    if not context.should_run:
        print(f"::notice title=pr-reviewer skipped::{context.reason}")
    elif args.meta_output is not None:
        meta = PullRequestMeta(title=context.pr_title, body=context.pr_body)
        args.meta_output.parent.mkdir(parents=True, exist_ok=True)
        args.meta_output.write_text(meta.model_dump_json(indent=2), encoding="utf-8")
    _write_output(context)
    return 0


def run_diff(args: argparse.Namespace) -> int:
    patterns = [p.strip() for p in args.exclude.replace(",", "\n").splitlines() if p.strip()]
    bundle = prepare_diff(
        GitDiffReader(args.repo),
        base=args.base,
        head=args.head,
        exclude=patterns,
        max_chars=args.max_chars,
    )
    if args.meta is not None and args.meta.is_file():
        meta = PullRequestMeta.model_validate_json(args.meta.read_text(encoding="utf-8"))
        bundle = bundle.model_copy(update={"pr_meta": meta})
    args.output.write_text(bundle.model_dump_json(indent=2), encoding="utf-8")
    print(f"Reviewing {len(bundle.files)} file(s), omitting {len(bundle.omitted)}")
    return 0


def _load_rubric(args: argparse.Namespace) -> str | None:
    """Read a custom rubric from the base commit, so that a pull request cannot rewrite its own review."""
    if not args.rubric_file:
        return compose_rubric(extra=args.instructions) if args.instructions else None
    if not args.base:
        raise ValueError("--rubric-file needs --base")
    return compose_rubric(GitDiffReader(args.repo).read_file(args.base, args.rubric_file), args.instructions)


def run_review_command(args: argparse.Namespace) -> int:
    bundle = DiffBundle.model_validate_json(args.bundle.read_text(encoding="utf-8"))
    settings = ReviewSettings(
        provider=args.provider,
        model=args.model or None,
        max_tokens=args.max_tokens,
        budget_usd=args.budget_usd,
        fallback_model=args.fallback_model or None,
        summary_language=summary_language(args.language, args.summary),
    )
    shards = split_into_shards(bundle, args.max_shards)
    if len(shards) > 1:
        print(f"Reviewing {len(bundle.files)} file(s) in {len(shards)} parallel groups")
        report = _review_large_diff(args, settings, shards)
    else:
        report = run_review(
            bundle,
            settings,
            load_provider=lambda: load_provider(args.provider),
            build_workspace=lambda: build_clean_workspace(args.repo, args.workspace),
            load_rubric=lambda: _load_rubric(args),
        )
    args.output.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    print(f"Review {report.status}: {len(report.findings)} finding(s)")
    return 0


def _review_large_diff(
    args: argparse.Namespace, settings: ReviewSettings, shards: list[DiffBundle]
) -> ReviewReport:
    try:
        workspace = build_clean_workspace(args.repo, args.workspace)
        rubric = _load_rubric(args)
    except Exception as error:
        return ReviewReport(status="failed", provider=settings.provider, error=f"{type(error).__name__}: {error}"[:300])
    jobs = [ShardJob(shard, settings, workspace, rubric) for shard in shards]
    return merge_reports(review_shards(jobs), shards)


def _write_multiline_outputs(values: dict[str, str]) -> None:
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        for key, value in values.items():
            delimiter = f"pr_reviewer_{secrets.token_hex(16)}"
            output.write(f"{key}<<{delimiter}\n{value}\n{delimiter}\n")


def run_prepare_claude_code(args: argparse.Namespace) -> int:
    """Leave the agent a clean copy and remove the raw checkout, which holds instruction files."""
    bundle = DiffBundle.model_validate_json(args.bundle.read_text(encoding="utf-8"))
    if not bundle.files:
        return 0
    rubric = _load_rubric(args)
    root = args.review_dir
    build_clean_workspace(args.repo, root / "repo")
    shutil.rmtree(args.repo)
    write_diff(bundle, root / "diff.patch")
    prepared = build_input(
        bundle,
        diff_path=str(args.relative_dir / "diff.patch"),
        repo_path=str(args.relative_dir / "repo"),
        model=args.model,
        rubric=rubric,
        summary_language=summary_language(args.language, args.summary),
    )
    _write_multiline_outputs({"prompt": prepared.prompt, "claude_args": prepared.claude_args, "ready": "true"})
    return 0


def run_prepare_claude_code_recovery(args: argparse.Namespace) -> int:
    """Decide whether a Claude Code run without structured_output needs a --resume JSON formatting turn."""
    raw_path = args.execution_file or os.environ.get("PR_REVIEW_EXECUTION_FILE", "")
    summary = parse_execution_file(Path(raw_path) if raw_path else None)
    recovered, _ = extract_result(summary)
    if recovered is not None or not can_recover(summary):
        _write_multiline_outputs({"needs_recovery": "false"})
        return 0
    prepared = build_recovery_input(
        summary.session_id,
        model=args.model,
        summary_language=summary_language(args.language, args.summary),
    )
    _write_multiline_outputs(
        {"needs_recovery": "true", "prompt": prepared.prompt, "claude_args": prepared.claude_args}
    )
    return 0


def run_collect_claude_code(args: argparse.Namespace) -> int:
    bundle = DiffBundle.model_validate_json(args.bundle.read_text(encoding="utf-8"))
    if bundle.files:
        raw = os.environ.get("PR_REVIEW_STRUCTURED_OUTPUT", "")
        raw_path = args.execution_file or os.environ.get("PR_REVIEW_EXECUTION_FILE", "")
        execution_file = Path(raw_path) if raw_path else None
        recovery_outcome = args.recovery_outcome or os.environ.get("PR_REVIEW_RECOVERY_OUTCOME", "")
        report = report_from_output(
            raw,
            model=args.model,
            outcome=args.outcome,
            execution_file=execution_file,
            recovery_outcome=recovery_outcome,
        )
    else:
        report = ReviewReport(status="ok", provider="claude-code")
    args.output.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    print(f"Review {report.status}: {len(report.findings)} finding(s)")
    return 0


def run_publish(args: argparse.Namespace) -> int:
    bundle = DiffBundle.model_validate_json(args.bundle.read_text(encoding="utf-8"))
    report = ReviewReport.model_validate_json(args.report.read_text(encoding="utf-8"))
    options = PublishOptions(max_findings=args.max_findings, min_severity=cast(Severity, args.min_severity))
    result = publish_review(pull_request_gateway(args.repo_name, args.pr), report, bundle, options)
    print(f"Posted {result.inline_posted} inline comment(s); {result.already_posted} already posted")
    return 0


def run_setup_claude(_: argparse.Namespace) -> int:
    # Run by hand, not by the Action, so a failure must exit nonzero.
    try:
        agent_id, environment_id = setup_claude()
    except Exception as error:
        print(f"setup-claude failed: {type(error).__name__}: {error}", file=sys.stderr)
        print("Check that ANTHROPIC_API_KEY is set and valid.", file=sys.stderr)
        return 1
    print("Save these as repository variables:")
    print(f"CLAUDE_AGENT_ID={agent_id}")
    print(f"CLAUDE_ENVIRONMENT_ID={environment_id}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pr-reviewer", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    context = commands.add_parser("context", help="decide from the GitHub event whether to review")
    context.add_argument("--meta-output", type=Path, default=None, help="optional path for PR title/body JSON")
    context.set_defaults(func=run_context)

    diff = commands.add_parser("diff", help="compute the diff to review")
    diff.add_argument("--repo", type=Path, required=True)
    diff.add_argument("--base", required=True)
    diff.add_argument("--head", required=True)
    diff.add_argument("--output", type=Path, required=True)
    diff.add_argument("--meta", type=Path, default=None, help="optional PR title/body JSON written by context")
    diff.add_argument("--exclude", default=_setting("EXCLUDE"), help="extra patterns, separated by commas or new lines")
    diff.add_argument("--max-chars", type=int, default=_setting("MAX_DIFF_CHARS", DEFAULT_MAX_CHARS))
    diff.set_defaults(func=run_diff)

    review = commands.add_parser("review", help="run the provider and write a report")
    review.add_argument("--provider", required=True, choices=["antigravity", "claude"])
    review.add_argument("--repo", type=Path, required=True)
    review.add_argument("--bundle", type=Path, required=True)
    review.add_argument("--output", type=Path, required=True)
    review.add_argument("--workspace", type=Path, required=True, help="where to create the clean copy")
    review.add_argument("--model", default=_setting("MODEL"))
    review.add_argument("--max-shards", type=int, default=_setting("MAX_SHARDS", DEFAULT_MAX_SHARDS), help="most parallel groups")
    review.add_argument("--fallback-model", default=_setting("FALLBACK_MODEL"), help="model for the last attempt")
    review.add_argument("--max-tokens", type=int, default=_setting("MAX_TOKENS", DEFAULT_MAX_TOKENS))
    review.add_argument(
        "--budget-usd", default=_setting("BUDGET_USD", DEFAULT_BUDGET_USD), help="spend limit for providers that enforce one"
    )
    review.add_argument("--base", default="", help="trusted commit to read --rubric-file from")
    review.add_argument("--rubric-file", default=_setting("RUBRIC_FILE"), help="repository path that replaces the rubric")
    review.add_argument("--instructions", default=_setting("INSTRUCTIONS"), help="text added to the rubric")
    review.add_argument("--language", default=_setting("LANGUAGE"), help="language code of the summary (default en)")
    review.add_argument("--summary", default=_setting("SUMMARY"), help="false skips the summary and its change map")
    review.set_defaults(func=run_review_command)

    prepare = commands.add_parser("prepare-claude-code", help="prepare the input of the official Claude Code Action")
    prepare.add_argument("--repo", type=Path, required=True)
    prepare.add_argument("--bundle", type=Path, required=True)
    prepare.add_argument("--review-dir", type=Path, required=True, help="absolute directory for the agent's files")
    prepare.add_argument("--relative-dir", type=Path, required=True, help="the same directory, relative to the agent")
    prepare.add_argument("--base", default="")
    prepare.add_argument("--model", default=_setting("MODEL"))
    prepare.add_argument("--rubric-file", default=_setting("RUBRIC_FILE"))
    prepare.add_argument("--instructions", default=_setting("INSTRUCTIONS"))
    prepare.add_argument("--language", default=_setting("LANGUAGE"))
    prepare.add_argument("--summary", default=_setting("SUMMARY"))
    prepare.set_defaults(func=run_prepare_claude_code)

    recover = commands.add_parser(
        "prepare-claude-code-recovery",
        help="prepare a --resume formatting turn when Claude Code skipped StructuredOutput",
    )
    recover.add_argument("--execution-file", default="")
    recover.add_argument("--model", default=_setting("MODEL"))
    recover.add_argument("--language", default=_setting("LANGUAGE"))
    recover.add_argument("--summary", default=_setting("SUMMARY"))
    recover.set_defaults(func=run_prepare_claude_code_recovery)

    collect = commands.add_parser("collect-claude-code", help="turn the Claude Code output into a report")
    collect.add_argument("--bundle", type=Path, required=True)
    collect.add_argument("--output", type=Path, required=True)
    collect.add_argument("--outcome", default="")
    collect.add_argument("--recovery-outcome", default="")
    collect.add_argument("--execution-file", default="")
    collect.add_argument("--model", default=_setting("MODEL"))
    collect.set_defaults(func=run_collect_claude_code)

    setup = commands.add_parser("setup-claude", help="create the Claude agent and environment, once")
    setup.set_defaults(func=run_setup_claude)

    post = commands.add_parser("publish", help="post the report to the pull request")
    post.add_argument("--bundle", type=Path, required=True)
    post.add_argument("--report", type=Path, required=True)
    post.add_argument("--repo-name", required=True)
    post.add_argument("--pr", type=int, required=True)
    post.add_argument("--max-findings", type=int, default=_setting("MAX_FINDINGS", DEFAULT_MAX_FINDINGS))
    post.add_argument("--min-severity", choices=get_args(Severity), default=_setting("MIN_SEVERITY", "low"))
    post.set_defaults(func=run_publish)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(format="%(levelname)s %(name)s: %(message)s")
    args = build_parser().parse_args(argv)
    try:
        code: int = args.func(args)
    except Exception as error:  # The review only comments, so it must never block a merge.
        traceback.print_exc()
        print(f"::warning title=pr-reviewer::{args.command} failed: {type(error).__name__}")
        return 0
    return code


if __name__ == "__main__":
    sys.exit(main())
