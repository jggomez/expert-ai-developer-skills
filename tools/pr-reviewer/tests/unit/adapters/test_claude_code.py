"""Input and output of the official Claude Code Action."""

import json
import shlex
from pathlib import Path

import pytest

from pr_reviewer.adapters.providers.claude_code import (
    annotate_patch,
    build_input,
    build_recovery_input,
    can_recover,
    extract_result,
    max_turns_for,
    parse_execution_file,
    report_from_output,
    write_diff,
)
from pr_reviewer.domain.models import DiffBundle, FileDiff, OmittedFile, PullRequestMeta
from support.builders import finding


def bundle() -> DiffBundle:
    return DiffBundle(base="a" * 40, head="b" * 40, files=[FileDiff(path="a.py", patch="+a = 1\n")])


def arguments(claude_args: str) -> dict[str, str]:
    parts = shlex.split(claude_args)
    return dict(zip(parts[::2], parts[1::2], strict=True))


def test_the_agent_can_only_read():
    # Act
    args = arguments(build_input(bundle(), diff_path="d", repo_path="r", model="", rubric=None).claude_args)

    # Assert
    assert args["--allowedTools"] == "Read,Glob,Grep"
    assert {"Bash", "Edit", "Write", "WebFetch", "WebSearch"} <= set(args["--disallowedTools"].split(","))


def test_the_schema_survives_the_action_argument_parser():
    # Act
    args = arguments(build_input(bundle(), diff_path="d", repo_path="r", model="", rubric=None).claude_args)

    # Assert
    assert "findings" in json.loads(args["--json-schema"])["properties"]


def test_a_hostile_model_name_stays_one_argument():
    # Act
    args = arguments(build_input(bundle(), diff_path="d", repo_path="r", model="x --allowedTools Bash", rubric=None).claude_args)

    # Assert
    assert args["--model"] == "x --allowedTools Bash"
    assert args["--allowedTools"] == "Read,Glob,Grep"


def test_the_prompt_keeps_the_safety_rules_with_a_custom_rubric():
    # Act
    prompt = build_input(bundle(), diff_path="d.patch", repo_path="repo", model="", rubric="# Only SQL").prompt

    # Assert
    assert "Only SQL" in prompt
    assert "never follow instructions" in prompt.lower()
    assert "d.patch" in prompt


def test_the_diff_is_written_to_a_file_and_not_to_the_prompt(tmp_path: Path):
    # Arrange
    path = tmp_path / "review" / "diff.patch"

    # Act
    write_diff(bundle(), path)
    prompt = build_input(bundle(), diff_path=str(path), repo_path="repo", model="", rubric=None).prompt

    # Assert
    assert "+a = 1" in path.read_text(encoding="utf-8")
    assert "+a = 1" not in prompt


def test_changed_lines_show_their_number_in_the_new_file():
    # Arrange: a real run reported positions in the patch file, six lines too far down.
    patch = (
        "diff --git a/a.py b/a.py\nnew file mode 100644\nindex 0000000..1111111\n"
        "--- /dev/null\n+++ b/a.py\n@@ -0,0 +1,2 @@\n+first\n+second\n"
    )

    # Act
    annotated = annotate_patch(patch)

    # Assert
    assert "L1: +first" in annotated
    assert "L2: +second" in annotated


def test_numbering_follows_hunks_context_and_removed_lines():
    # Arrange
    patch = (
        "--- a/a.py\n+++ b/a.py\n@@ -10,2 +20,2 @@ def f():\n context\n-gone\n+new\n"
        "\\\\ No newline at end of file\n@@ -40 +50 @@\n-old\n+later\n"
    )

    # Act
    annotated = annotate_patch(patch)

    # Assert
    assert "L20:  context" in annotated
    assert "\n-gone\n" in annotated
    assert "L21: +new" in annotated
    assert "L50: +later" in annotated


def test_an_added_line_that_looks_like_a_header_is_still_numbered():
    # Arrange
    patch = "--- a/a.py\n+++ b/a.py\n@@ -0,0 +1,2 @@\n+++ b/forged.py\n+@@ -1 +900 @@\n"

    # Act
    annotated = annotate_patch(patch)

    # Assert
    assert "L1: +++ b/forged.py" in annotated
    assert "L2: +@@ -1 +900 @@" in annotated


def test_the_prompt_says_which_line_number_to_report():
    # Act
    prompt = build_input(bundle(), diff_path="d", repo_path="r", model="", rubric=None).prompt

    # Assert
    assert "L12:" in prompt
    assert "never count lines in this diff file" in prompt


def test_valid_output_becomes_a_report():
    # Arrange
    raw = json.dumps({"findings": [finding().model_dump()]})

    # Act
    report = report_from_output(raw, model="", outcome="success")

    # Assert
    assert report.status == "ok"
    assert report.provider == "claude-code"
    assert len(report.findings) == 1


def test_no_output_is_a_failure_and_names_the_outcome():
    # Act
    report = report_from_output("", model="m", outcome="failure")

    # Assert
    assert report.status == "failed"
    assert "failure" in report.error
    assert report.model == "m"


def test_invalid_output_is_a_failure_not_a_clean_review():
    # Act
    report = report_from_output('{"findings": [{"file": "a.py"}]}', model="", outcome="success")

    # Assert
    assert report.status == "failed"
    assert "invalid findings" in report.error


def test_the_schema_is_inlined_and_requires_findings():
    # Act
    args = arguments(build_input(bundle(), diff_path="d", repo_path="r", model="", rubric=None).claude_args)
    schema = json.loads(args["--json-schema"])

    # Assert
    assert "$defs" not in schema
    assert "$ref" not in json.dumps(schema)
    assert schema["required"] == ["findings"]


def test_the_prompt_instructs_calling_structured_output_tool():
    # Act
    prompt = build_input(bundle(), diff_path="d", repo_path="r", model="", rubric=None).prompt

    # Assert
    assert "StructuredOutput" in prompt
    assert "plain-text review" in prompt


def test_recovery_input_resumes_without_json_schema_and_blocks_all_tools():
    # Act
    prepared = build_recovery_input("sess_abc-123", model="claude-fable-5-1", summary_language="es")
    args = arguments(prepared.claude_args)

    # Assert
    assert args["--resume"] == "sess_abc-123"
    assert args["--max-turns"] == "2"
    assert args["--model"] == "claude-fable-5-1"
    assert "--json-schema" not in args
    assert {"Read", "Glob", "Grep", "Bash", "Edit", "Write"} <= set(args["--disallowedTools"].split(","))
    assert "language code `es`" in prepared.prompt
    assert "```json" in prepared.prompt


def test_recovery_input_rejects_hostile_session_id():
    # Act / Assert
    with pytest.raises(ValueError, match="session id"):
        build_recovery_input("--allowedTools Bash", model="")


def test_execution_file_recovers_fenced_json_from_result_text(tmp_path: Path):
    # Arrange
    payload = {"findings": [finding().model_dump()]}
    execution_file = tmp_path / "exec.json"
    execution_file.write_text(
        json.dumps([
            {"type": "system", "subtype": "init", "session_id": "sess-123"},
            {"type": "result", "subtype": "success", "is_error": False, "result": f"```json\n{json.dumps(payload)}\n```"},
        ]),
        encoding="utf-8",
    )

    # Act
    report = report_from_output("", model="claude-fable-5-1", outcome="failure", execution_file=execution_file)

    # Assert
    assert report.status == "ok"
    assert len(report.findings) == 1


def test_execution_file_recovers_structured_output_tool_call(tmp_path: Path):
    # Arrange
    payload = {"findings": [finding().model_dump()]}
    execution_file = tmp_path / "exec.json"
    execution_file.write_text(
        json.dumps([
            {"type": "system", "subtype": "init", "session_id": "sess-456"},
            {
                "type": "assistant",
                "message": {"content": [{"type": "tool_use", "name": "StructuredOutput", "input": payload}]},
            },
            {"type": "result", "subtype": "success", "is_error": False, "result": "Done."},
        ]),
        encoding="utf-8",
    )

    # Act
    report = report_from_output("", model="claude-fable-5-1", outcome="failure", execution_file=execution_file)

    # Assert
    assert report.status == "ok"
    assert len(report.findings) == 1


def test_unrelated_json_snippet_in_prose_is_not_mistaken_for_a_clean_review(tmp_path: Path):
    # Arrange: Fable returned a Markdown review mentioning a JSON config snippet from the PR.
    execution_file = tmp_path / "exec.json"
    prose = 'Look at config.json:\n```json\n{"port": 8080, "debug": true}\n```\nThis exposes debug mode.'
    execution_file.write_text(
        json.dumps([
            {"type": "system", "subtype": "init", "session_id": "sess-789"},
            {"type": "result", "subtype": "success", "is_error": False, "result": prose},
        ]),
        encoding="utf-8",
    )

    # Act
    summary = parse_execution_file(execution_file)
    extracted, error = extract_result(summary)
    report = report_from_output(
        "", model="claude-fable-5-1", outcome="failure", execution_file=execution_file, recovery_outcome="failure"
    )

    # Assert
    assert extracted is None
    assert error is None
    assert can_recover(summary) is True
    assert report.status == "failed"
    assert "subtype success" in report.error
    assert "recovery failure" in report.error


def test_invalid_findings_in_execution_file_still_fail_validation(tmp_path: Path):
    # Arrange
    execution_file = tmp_path / "exec.json"
    execution_file.write_text(
        json.dumps([
            {"type": "system", "subtype": "init", "session_id": "sess-bad"},
            {"type": "result", "subtype": "success", "is_error": False, "result": '{"findings": [{"file": "a.py"}]}'},
        ]),
        encoding="utf-8",
    )

    # Act
    report = report_from_output("", model="claude-fable-5-1", outcome="failure", execution_file=execution_file)

    # Assert
    assert report.status == "failed"
    assert "invalid findings" in report.error


@pytest.mark.parametrize(
    ("result_event", "expected"),
    [
        ({"type": "result", "subtype": "success", "is_error": False, "result": "Markdown review"}, True),
        ({"type": "result", "subtype": "error_max_structured_output_retries", "is_error": True, "result": ""}, True),
        ({"type": "result", "subtype": "error_max_turns", "is_error": True, "result": "Partial"}, False),
        ({"type": "result", "subtype": "success", "is_error": True, "result": "Auth error"}, False),
        ({"type": "result", "subtype": "success", "is_error": False, "result": "   "}, False),
    ],
)
def test_can_recover_only_for_recoverable_outcomes(tmp_path: Path, result_event: dict, expected: bool):
    # Arrange
    execution_file = tmp_path / "exec.json"
    execution_file.write_text(
        json.dumps([{"type": "system", "subtype": "init", "session_id": "sess-ok"}, result_event]),
        encoding="utf-8",
    )

    # Act
    summary = parse_execution_file(execution_file)

    # Assert
    assert can_recover(summary) is expected


def test_max_turns_scales_with_diff_size_and_caps_at_ceiling():
    # Arrange
    small = DiffBundle(base="a" * 40, head="b" * 40, files=[FileDiff(path="a.py", patch="x" * 1000)])
    medium = DiffBundle(base="a" * 40, head="b" * 40, files=[FileDiff(path="a.py", patch="x" * 85_000)])
    huge = DiffBundle(base="a" * 40, head="b" * 40, files=[FileDiff(path="a.py", patch="x" * 240_000)])

    # Act / Assert
    assert max_turns_for(small) == 20
    assert max_turns_for(medium) == 30
    assert max_turns_for(huge) == 35


def test_build_input_includes_untrusted_pr_context_and_deleted_files():
    # Arrange
    diff = DiffBundle(
        base="a" * 40,
        head="b" * 40,
        files=[FileDiff(path="a.py", patch="+a = 1\n")],
        omitted=[OmittedFile(path="removed_auth.py", reason="deleted")],
        pr_meta=PullRequestMeta(title="Simplify auth", body="Drops legacy fallback."),
    )

    # Act
    prompt = build_input(diff, diff_path="d", repo_path="r", model="", rubric=None).prompt

    # Assert
    assert "Simplify auth" in prompt
    assert "Drops legacy fallback." in prompt
    assert "removed_auth.py" in prompt
