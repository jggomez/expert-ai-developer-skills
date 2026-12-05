"""Deterministic delegation readiness scoring over the §6 DuckDB views.

Given the same data, prices, thresholds and ``as_of`` date the result is identical, so nothing
here reads the clock. Scores classify each project into ``delegate``, ``supervised``, ``pair``,
or ``insufficient_data`` based solely on observed first-pass, rework cost, and test verification rates.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Final, Literal

if TYPE_CHECKING:
    from agent_meter.report.data import ViewSource

__all__ = [
    "DelegationReadiness",
    "ReadinessReport",
    "ReadinessThresholds",
    "build_readiness",
    "readiness_document",
    "render_readiness",
]

ReadinessLevel = Literal["delegate", "supervised", "pair", "insufficient_data"]

ZERO: Final = Decimal(0)
_WHOLE: Final = Decimal("1")
_CENT: Final = Decimal("0.01")

_READINESS_SQL: Final = """
WITH scoped_tasks AS (
  SELECT task_id, project_id, display_name, retries, test_failures, COALESCE(cost_usd, 0) AS cost_usd
  FROM v_tasks
  WHERE {scope}
),
task_agg AS (
  SELECT project_id,
         MAX(display_name) AS display_name,
         COUNT(*) AS tasks,
         COUNT(*) FILTER (WHERE retries = 0 AND test_failures < ?) AS first_pass_tasks,
         SUM(cost_usd) AS total_cost_usd,
         SUM(cost_usd) FILTER (WHERE retries > 0 OR test_failures >= ?) AS rework_cost_usd
  FROM scoped_tasks
  GROUP BY project_id
),
run_agg AS (
  SELECT t.project_id,
         COUNT(*) FILTER (WHERE r.files_touched > 0) AS edit_runs,
         COUNT(*) FILTER (WHERE r.files_touched > 0 AND r.test_runs > 0) AS tested_edit_runs,
         COUNT(*) FILTER (WHERE r.test_failures >= ?) AS red_loop_runs
  FROM v_agent_runs r
  JOIN scoped_tasks t ON t.task_id = r.task_id
  GROUP BY t.project_id
)
SELECT ta.project_id,
       ta.display_name,
       ta.tasks,
       ta.first_pass_tasks,
       ta.total_cost_usd,
       ta.rework_cost_usd,
       COALESCE(ra.edit_runs, 0) AS edit_runs,
       COALESCE(ra.tested_edit_runs, 0) AS tested_edit_runs,
       COALESCE(ra.red_loop_runs, 0) AS red_loop_runs
FROM task_agg ta
LEFT JOIN run_agg ra ON ra.project_id = ta.project_id
ORDER BY ta.total_cost_usd DESC, ta.project_id ASC
"""


@dataclass(frozen=True, slots=True)
class ReadinessThresholds:
    window_days: int = 30
    min_tasks: int = 5
    red_loop_failures: int = 5
    delegate_first_pass_pct: Decimal = Decimal(80)
    delegate_max_rework_cost_pct: Decimal = Decimal(20)
    delegate_min_tested_edit_pct: Decimal = Decimal(80)
    supervised_first_pass_pct: Decimal = Decimal(60)
    supervised_max_rework_cost_pct: Decimal = Decimal(40)


@dataclass(frozen=True, slots=True)
class DelegationReadiness:
    project_id: str
    display_name: str
    level: ReadinessLevel
    tasks: int
    total_cost_usd: Decimal
    first_pass_pct: Decimal | None
    rework_cost_pct: Decimal | None
    tested_edit_pct: Decimal | None
    red_loop_runs: int
    bottleneck: str


@dataclass(frozen=True, slots=True)
class ReadinessReport:
    date_from: date
    date_to: date
    projects: tuple[DelegationReadiness, ...]


def _money(value: object) -> Decimal:
    return ZERO if value is None else Decimal(str(value))


def _usd(value: Decimal) -> str:
    return f"${value.quantize(_CENT):,}"


def _pct(numerator: int, denominator: int) -> Decimal | None:
    if denominator <= 0:
        return None
    return (Decimal(numerator) * 100 / Decimal(denominator)).quantize(_WHOLE)


def _cost_pct(rework_cost: Decimal, total_cost: Decimal) -> Decimal:
    if total_cost == ZERO:
        return ZERO
    return (rework_cost * 100 / total_cost).quantize(_WHOLE)


def _classify(
    *,
    tasks: int,
    first_pass_pct: Decimal | None,
    rework_cost_pct: Decimal | None,
    tested_edit_pct: Decimal | None,
    limits: ReadinessThresholds,
) -> tuple[ReadinessLevel, str]:
    if tasks < limits.min_tasks or first_pass_pct is None or rework_cost_pct is None:
        return ("insufficient_data", f"Need at least {limits.min_tasks} tasks (have {tasks})")

    tested_ok = tested_edit_pct is None or tested_edit_pct >= limits.delegate_min_tested_edit_pct
    if (
        first_pass_pct >= limits.delegate_first_pass_pct
        and rework_cost_pct <= limits.delegate_max_rework_cost_pct
        and tested_ok
    ):
        return ("delegate", "Strong first-pass and test verification rates")

    if (
        first_pass_pct >= limits.supervised_first_pass_pct
        and rework_cost_pct <= limits.supervised_max_rework_cost_pct
    ):
        gaps: list[str] = []
        if first_pass_pct < limits.delegate_first_pass_pct:
            gaps.append(f"First-pass rate {first_pass_pct}% < {limits.delegate_first_pass_pct}%")
        if rework_cost_pct > limits.delegate_max_rework_cost_pct:
            gaps.append(f"Rework cost share {rework_cost_pct}% > {limits.delegate_max_rework_cost_pct}%")
        if tested_edit_pct is not None and tested_edit_pct < limits.delegate_min_tested_edit_pct:
            gaps.append(f"Tested edits {tested_edit_pct}% < {limits.delegate_min_tested_edit_pct}%")
        return ("supervised", "; ".join(gaps))

    blockers: list[str] = []
    if first_pass_pct < limits.supervised_first_pass_pct:
        blockers.append(f"First-pass rate {first_pass_pct}% < {limits.supervised_first_pass_pct}%")
    if rework_cost_pct > limits.supervised_max_rework_cost_pct:
        blockers.append(f"Rework cost share {rework_cost_pct}% > {limits.supervised_max_rework_cost_pct}%")
    return ("pair", "; ".join(blockers))


def build_readiness(
    store: ViewSource,
    *,
    as_of: date,
    project_id: str | None = None,
    limits: ReadinessThresholds | None = None,
) -> ReadinessReport:
    """Compute per-project delegation readiness over the ``limits.window_days`` days ending on ``as_of``."""
    limits = limits or ReadinessThresholds()
    start = as_of - timedelta(days=limits.window_days - 1)
    where = "local_date BETWEEN ? AND ?" + (" AND project_id = ?" if project_id else "")
    scope_params: list[object] = [start, as_of, *([project_id] if project_id else [])]
    sql = _READINESS_SQL.format(scope=where)
    rows = store.query(
        sql,
        [*scope_params, limits.red_loop_failures, limits.red_loop_failures, limits.red_loop_failures],
    )

    projects: list[DelegationReadiness] = []
    for row in rows:
        tasks = int(str(row["tasks"] or 0))
        first_pass_tasks = int(str(row["first_pass_tasks"] or 0))
        total_cost = _money(row["total_cost_usd"])
        rework_cost = _money(row["rework_cost_usd"])
        edit_runs = int(str(row["edit_runs"] or 0))
        tested_edit_runs = int(str(row["tested_edit_runs"] or 0))
        red_loop_runs = int(str(row["red_loop_runs"] or 0))

        first_pass_pct = _pct(first_pass_tasks, tasks)
        rework_cost_pct = _cost_pct(rework_cost, total_cost)
        tested_edit_pct = _pct(tested_edit_runs, edit_runs)
        level, bottleneck = _classify(
            tasks=tasks,
            first_pass_pct=first_pass_pct,
            rework_cost_pct=rework_cost_pct,
            tested_edit_pct=tested_edit_pct,
            limits=limits,
        )
        pid = str(row["project_id"])
        projects.append(
            DelegationReadiness(
                project_id=pid,
                display_name=str(row["display_name"] or pid),
                level=level,
                tasks=tasks,
                total_cost_usd=total_cost,
                first_pass_pct=first_pass_pct,
                rework_cost_pct=rework_cost_pct,
                tested_edit_pct=tested_edit_pct,
                red_loop_runs=red_loop_runs,
                bottleneck=bottleneck,
            )
        )

    projects.sort(key=lambda p: (-p.total_cost_usd, p.project_id))
    return ReadinessReport(date_from=start, date_to=as_of, projects=tuple(projects))


def readiness_document(report: ReadinessReport) -> dict[str, Any]:
    return {
        "from": report.date_from.isoformat(),
        "to": report.date_to.isoformat(),
        "projects": [
            {
                "project_id": p.project_id,
                "display_name": p.display_name,
                "level": p.level,
                "tasks": p.tasks,
                "total_cost_usd": str(p.total_cost_usd.quantize(_CENT)),
                "first_pass_pct": None if p.first_pass_pct is None else str(p.first_pass_pct),
                "rework_cost_pct": None if p.rework_cost_pct is None else str(p.rework_cost_pct),
                "tested_edit_pct": None if p.tested_edit_pct is None else str(p.tested_edit_pct),
                "red_loop_runs": p.red_loop_runs,
                "bottleneck": p.bottleneck,
            }
            for p in report.projects
        ],
    }


def _fmt_pct(value: Decimal | None) -> str:
    return "-" if value is None else f"{value}%"


def render_readiness(report: ReadinessReport) -> str:
    lines = [f"Delegation readiness · {report.date_from} → {report.date_to}"]
    if not report.projects:
        lines.append("No tasks found in this period.")
        return "\n".join(lines)

    headers = (
        "Project",
        "Level",
        "Tasks",
        "Cost",
        "1st pass",
        "Rework cost",
        "Tested edits",
        "Red loops",
        "Bottleneck",
    )
    rows = [
        (
            p.display_name,
            p.level,
            str(p.tasks),
            _usd(p.total_cost_usd),
            _fmt_pct(p.first_pass_pct),
            _fmt_pct(p.rework_cost_pct),
            _fmt_pct(p.tested_edit_pct),
            str(p.red_loop_runs),
            p.bottleneck,
        )
        for p in report.projects
    ]
    widths = [max(len(h), *(len(r[i]) for r in rows)) for i, h in enumerate(headers)]
    right_align = {2, 3, 4, 5, 6, 7}

    def fmt_row(cells: tuple[str, ...]) -> str:
        parts = [
            cell.rjust(widths[i]) if i in right_align else cell.ljust(widths[i])
            for i, cell in enumerate(cells)
        ]
        return "  ".join(parts).rstrip()

    lines += ["", fmt_row(headers), "  ".join("-" * w for w in widths), *(fmt_row(r) for r in rows)]
    return "\n".join(lines)
