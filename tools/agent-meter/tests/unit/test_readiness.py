"""Deterministic delegation readiness scoring over §6 DuckDB views."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from agent_meter.model import UnitBatch
from agent_meter.paths import AppHome
from agent_meter.pricing import load_pricing
from agent_meter.project_resolver import ProjectsConfig
from agent_meter.readiness import (
    ReadinessThresholds,
    build_readiness,
    readiness_document,
    render_readiness,
)
from agent_meter.store import Store
from tests.fixtures.records import (
    make_agent_run,
    make_batch,
    make_call,
    make_project,
    make_session,
    make_task,
    make_unit,
    ts,
)

AS_OF = ts(0).date()
MODEL = "claude-sonnet-5-5"


@pytest.fixture()
def store(tmp_path: Path) -> Iterator[Store]:
    home = AppHome.resolve(str(tmp_path / "h"))
    with Store.open(home, read_only=False, lock_timeout_s=1.0) as opened:
        opened.migrate()
        opened.load_reference_data(
            pricing=load_pricing(None),
            host_defaults={},
            projects=ProjectsConfig(projects={}, path_aliases={}, ignore=(), merges={}),
            project_refs=[
                make_project(
                    project_id="proj:delegate",
                    display_name="alpha-delegate",
                    remote_url="github.com/example/alpha-delegate",
                ),
                make_project(
                    project_id="proj:supervised",
                    display_name="beta-supervised",
                    remote_url="github.com/example/beta-supervised",
                ),
                make_project(
                    project_id="proj:pair",
                    display_name="gamma-pair",
                    remote_url="github.com/example/gamma-pair",
                ),
                make_project(
                    project_id="proj:small",
                    display_name="delta-small",
                    remote_url="github.com/example/delta-small",
                ),
            ],
            settings={"timezone": "UTC"},
        )
        yield opened


def tokens(n: int, *, model: str = MODEL) -> dict[str, object]:
    """``n`` input tokens at Sonnet 5.5's $2/MTok => n * 0.000002 USD."""
    return {
        "input_tokens": n,
        "output_tokens": 0,
        "cache_read_tokens": 0,
        "cache_write_5m_tokens": 0,
        "cache_write_1h_tokens": 0,
        "model": model,
    }


def _seed_project(
    store: Store,
    *,
    project_id: str,
    unit_id: str,
    task_specs: list[tuple[int, int, int, int, int]],
    day_offset: int = 0,
    model: str = MODEL,
) -> None:
    """Seed one project batch.

    Each tuple in ``task_specs`` is ``(retries, files_touched, test_runs, test_failures, input_tokens)``.
    """
    base = ts(0) + timedelta(days=day_offset)
    session_id = f"s-{unit_id}"
    tasks = []
    runs = []
    calls = []
    for i, (retries, files_touched, test_runs, test_failures, n_tokens) in enumerate(task_specs):
        tid = f"{unit_id}:t{i}"
        rid = f"{tid}:r0"
        cid = f"{tid}:c0"
        started = base + timedelta(seconds=i * 10)
        ended = started + timedelta(seconds=5)
        tasks.append(
            make_task(
                task_id=tid,
                session_id=session_id,
                project_id=project_id,
                seq_in_session=i,
                started_at=started,
                ended_at=ended,
                retries=retries,
            )
        )
        runs.append(
            make_agent_run(
                agent_run_id=rid,
                task_id=tid,
                session_id=session_id,
                project_id=project_id,
                started_at=started,
                ended_at=ended,
                files_touched=files_touched,
                test_runs=test_runs,
                test_failures=test_failures,
            )
        )
        calls.append(
            make_call(
                call_id=cid,
                session_id=session_id,
                task_id=tid,
                agent_run_id=rid,
                project_id=project_id,
                ts=started + timedelta(seconds=1),
                **tokens(n_tokens, model=model),
            )
        )
    batch: UnitBatch = make_batch(
        unit=make_unit(unit_id=unit_id),
        sessions=(make_session(session_id=session_id, project_id=project_id, started_at=base, ended_at=base + timedelta(minutes=10)),),
        tasks=tuple(tasks),
        agent_runs=tuple(runs),
        calls=tuple(calls),
        tool_uses=(),
    )
    store.apply_batches([batch])


def test_readiness_classifies_all_four_levels_and_sorts_by_cost(store: Store) -> None:
    # Delegate: 5 tasks, 4/5 first-pass (80%), rework cost $2/$10 (20%), 5/5 tested edits (100%), total $10
    _seed_project(
        store,
        project_id="proj:delegate",
        unit_id="u-del",
        task_specs=[
            (0, 2, 1, 0, 1_000_000),
            (0, 1, 2, 0, 1_000_000),
            (0, 3, 1, 0, 1_000_000),
            (0, 1, 1, 0, 1_000_000),
            (1, 2, 1, 0, 1_000_000),
        ],
    )
    # Supervised: 5 tasks, 3/5 first-pass (60%), rework cost $8/$20 (40%), 5/5 tested edits (100%), total $20
    _seed_project(
        store,
        project_id="proj:supervised",
        unit_id="u-sup",
        task_specs=[
            (0, 1, 1, 0, 2_000_000),
            (0, 1, 1, 0, 2_000_000),
            (0, 1, 1, 0, 2_000_000),
            (1, 1, 1, 0, 2_000_000),
            (0, 1, 6, 5, 2_000_000),  # red loop failure
        ],
    )
    # Pair: 5 tasks, 2/5 first-pass (40%), rework cost $18/$30 (60%), 1 red loop, total $30
    _seed_project(
        store,
        project_id="proj:pair",
        unit_id="u-pair",
        task_specs=[
            (0, 1, 1, 0, 3_000_000),
            (0, 1, 1, 0, 3_000_000),
            (1, 1, 1, 0, 3_000_000),
            (2, 1, 1, 0, 3_000_000),
            (0, 1, 8, 6, 3_000_000),
        ],
    )
    # Insufficient data: 3 tasks (<5), total $6
    _seed_project(
        store,
        project_id="proj:small",
        unit_id="u-small",
        task_specs=[
            (0, 1, 1, 0, 1_000_000),
            (0, 1, 1, 0, 1_000_000),
            (0, 1, 1, 0, 1_000_000),
        ],
    )

    report = build_readiness(store, as_of=AS_OF)

    assert (report.date_from, report.date_to) == (AS_OF - timedelta(days=29), AS_OF)
    assert [p.project_id for p in report.projects] == [
        "proj:pair",
        "proj:supervised",
        "proj:delegate",
        "proj:small",
    ]

    pair, supervised, delegate, small = report.projects
    assert pair.level == "pair"
    assert pair.first_pass_pct == Decimal(40)
    assert pair.rework_cost_pct == Decimal(60)
    assert pair.red_loop_runs == 1
    assert "First-pass" in pair.bottleneck

    assert supervised.level == "supervised"
    assert supervised.first_pass_pct == Decimal(60)
    assert supervised.rework_cost_pct == Decimal(40)
    assert supervised.tested_edit_pct == Decimal(100)
    assert supervised.red_loop_runs == 1
    assert "First-pass" in supervised.bottleneck

    assert delegate.level == "delegate"
    assert delegate.display_name == "alpha-delegate"
    assert delegate.first_pass_pct == Decimal(80)
    assert delegate.rework_cost_pct == Decimal(20)
    assert delegate.tested_edit_pct == Decimal(100)
    assert delegate.red_loop_runs == 0
    assert delegate.bottleneck == "Strong first-pass and test verification rates"

    assert small.level == "insufficient_data"
    assert small.tasks == 3
    assert small.bottleneck == "Need at least 5 tasks (have 3)"


def test_readiness_handles_zero_edit_runs_with_none_tested_edit_pct(store: Store) -> None:
    _seed_project(
        store,
        project_id="proj:delegate",
        unit_id="u-readonly",
        task_specs=[(0, 0, 0, 0, 1_000_000) for _ in range(5)],
    )

    (proj,) = build_readiness(store, as_of=AS_OF).projects

    assert proj.tested_edit_pct is None
    assert proj.level == "delegate"


def test_readiness_supervised_bottleneck_reports_untested_edits(store: Store) -> None:
    # 5/5 first pass (100%), 0% rework cost, but only 2/5 edited runs ran tests (40% < 80%)
    _seed_project(
        store,
        project_id="proj:supervised",
        unit_id="u-untested",
        task_specs=[
            (0, 2, 1, 0, 1_000_000),
            (0, 2, 1, 0, 1_000_000),
            (0, 2, 0, 0, 1_000_000),
            (0, 2, 0, 0, 1_000_000),
            (0, 2, 0, 0, 1_000_000),
        ],
    )

    (proj,) = build_readiness(store, as_of=AS_OF).projects

    assert proj.level == "supervised"
    assert proj.first_pass_pct == Decimal(100)
    assert proj.rework_cost_pct == Decimal(0)
    assert proj.tested_edit_pct == Decimal(40)
    assert "Tested edits" in proj.bottleneck


def test_readiness_zero_cost_tasks_yield_zero_rework_cost_pct(store: Store) -> None:
    _seed_project(
        store,
        project_id="proj:delegate",
        unit_id="u-unpriced",
        task_specs=[(0, 1, 1, 0, 1_000_000) for _ in range(5)],
        model="unknown-unpriced-model",
    )

    (proj,) = build_readiness(store, as_of=AS_OF).projects

    assert proj.total_cost_usd == Decimal(0)
    assert proj.rework_cost_pct == Decimal(0)
    assert proj.level == "delegate"


def test_readiness_filters_by_project_and_deterministic_as_of_window(store: Store) -> None:
    _seed_project(
        store,
        project_id="proj:delegate",
        unit_id="u-in",
        task_specs=[(0, 1, 1, 0, 1_000_000) for _ in range(5)],
        day_offset=0,
    )
    _seed_project(
        store,
        project_id="proj:pair",
        unit_id="u-old",
        task_specs=[(1, 1, 0, 6, 1_000_000) for _ in range(5)],
        day_offset=-40,
    )

    filtered = build_readiness(store, as_of=AS_OF, project_id="proj:delegate")
    assert [p.project_id for p in filtered.projects] == ["proj:delegate"]

    # Window of 30 days excludes day_offset=-40
    all_recent = build_readiness(store, as_of=AS_OF)
    assert [p.project_id for p in all_recent.projects] == ["proj:delegate"]

    # Wider window includes the older project
    wider = build_readiness(store, as_of=AS_OF, limits=ReadinessThresholds(window_days=60))
    assert {p.project_id for p in wider.projects} == {"proj:delegate", "proj:pair"}


def test_readiness_document_and_render_output(store: Store) -> None:
    empty = build_readiness(store, as_of=AS_OF)
    assert readiness_document(empty) == {
        "from": (AS_OF - timedelta(days=29)).isoformat(),
        "to": AS_OF.isoformat(),
        "projects": [],
    }
    assert "No tasks found" in render_readiness(empty)

    _seed_project(
        store,
        project_id="proj:delegate",
        unit_id="u-doc",
        task_specs=[(0, 1, 1, 0, 1_000_000) for _ in range(5)],
    )
    report = build_readiness(store, as_of=AS_OF)
    doc = readiness_document(report)
    serialized = json.dumps(doc, sort_keys=True)
    assert serialized == json.dumps(readiness_document(build_readiness(store, as_of=AS_OF)), sort_keys=True)
    assert doc["projects"] == [
        {
            "project_id": "proj:delegate",
            "display_name": "alpha-delegate",
            "level": "delegate",
            "tasks": 5,
            "total_cost_usd": "10.00",
            "first_pass_pct": "100",
            "rework_cost_pct": "0",
            "tested_edit_pct": "100",
            "red_loop_runs": 0,
            "bottleneck": "Strong first-pass and test verification rates",
        }
    ]

    rendered = render_readiness(report)
    assert "Delegation readiness" in rendered
    assert "alpha-delegate" in rendered
    assert "delegate" in rendered
    assert "$10.00" in rendered
