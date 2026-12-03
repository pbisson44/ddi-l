"""scripts/quality_metrics.py measures the tree and holds the ratchet.

The last test runs the real measurement against this checkout, so a change
that adds a ``# type: ignore``, a ``# noqa``, a ``# pragma: no cover`` or a
function over the complexity limit beyond the thresholds in
``[tool.ddi-l.quality]`` fails the ordinary test run, not only CI's report.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "quality_metrics.py"


@pytest.fixture(scope="module")
def metrics() -> ModuleType:
    spec = importlib.util.spec_from_file_location("quality_metrics", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # dataclasses looks the defining module up in sys.modules.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_scenario_outlines_count_once_per_example_row(metrics: ModuleType) -> None:
    feature = """\
Feature: f
  Scenario: plain
    Given x
  Scenario Outline: outline
    Given <a>
    Examples:
      | a |
      | 1 |
      | 2 |
  Scenario Outline: two tables
    Given <a>
    Examples: first
      | a |
      | 1 |
    Examples: second
      | a |
      | 2 |
      | 3 |
"""
    assert metrics.count_scenarios(feature) == 1 + 2 + 3


def test_code_lines_skip_blanks_and_comments(metrics: ModuleType) -> None:
    assert (
        metrics.code_lines("x = 1\n\n# comment\n    # indented\ny = 2  # tail\n") == 2
    )


def test_coverage_totals_are_read_from_json(metrics: ModuleType, tmp_path) -> None:
    report = tmp_path / "coverage.json"
    report.write_text(
        json.dumps(
            {
                "totals": {
                    "num_statements": 200,
                    "covered_lines": 190,
                    "num_branches": 50,
                    "covered_branches": 40,
                    "percent_covered": 92.0,
                }
            }
        )
    )
    stats = metrics.read_coverage(report)
    assert (stats.lines, stats.branches, stats.combined) == (95.0, 80.0, 92.0)


def test_coverage_without_branches(metrics: ModuleType, tmp_path) -> None:
    report = tmp_path / "coverage.json"
    report.write_text(
        json.dumps(
            {
                "totals": {
                    "num_statements": 10,
                    "covered_lines": 5,
                    "percent_covered": 50.0,
                }
            }
        )
    )
    assert metrics.read_coverage(report).branches is None


def test_mutation_survivors_and_score(metrics: ModuleType, tmp_path) -> None:
    baseline = tmp_path / "baseline.txt"
    baseline.write_text("# header\nm.a__mutmut_1  # equivalent\nm.a__mutmut_2\n")
    results = tmp_path / "results.txt"
    results.write_text(
        "    m.a__mutmut_1: survived\n"
        "    m.a__mutmut_2: survived\n"
        "    m.a__mutmut_3: killed\n"
        "    m.a__mutmut_4: timeout\n"
        "    m.a__mutmut_5: skipped\n"
    )
    stats = metrics.read_mutation(baseline, results)
    assert (stats.survivors, stats.unreviewed) == (2, 1)
    assert stats.score == pytest.approx(50.0)
    assert metrics.read_mutation(baseline).score is None


@pytest.mark.parametrize(
    ("direction", "value", "threshold", "passed"),
    [
        ("min", 90.0, 90.0, True),
        ("min", 89.9, 90.0, False),
        ("max", 10, 10, True),
        ("max", 11, 10, False),
        ("max", 11, None, None),
        (None, 11, 10, None),
        ("min", None, 10, None),
    ],
)
def test_metric_threshold_direction(
    metrics: ModuleType, direction, value, threshold, passed
) -> None:
    metric = metrics.Metric("k", "K", value, "", direction, threshold)
    assert metric.passed is passed


def test_report_marks_failures(metrics: ModuleType) -> None:
    rows = metrics.render_markdown(
        [
            metrics.Metric("a", "A", 95.5, "%", "min", 90),
            metrics.Metric("b", "B", 12, "", "max", 10),
            metrics.Metric("c", "C", None),
        ]
    )
    assert "| A | 95.50% | >= 90% | pass |" in rows
    assert "| B | 12 | <= 10 | **FAIL** |" in rows
    assert "| C | n/a |  |  |" in rows


def test_check_fails_past_a_threshold(
    metrics: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys, tmp_path
) -> None:
    monkeypatch.setattr(metrics, "load_thresholds", lambda: {"noqa": -1})
    assert metrics.main(["--check", "--json", str(tmp_path / "m.json")]) == 1
    assert "past its threshold" in capsys.readouterr().err
    written = json.loads((tmp_path / "m.json").read_text())
    assert written["noqa"]["passed"] is False
    # Without --check the report is informational.
    assert metrics.main([]) == 0


def test_missing_input_is_a_usage_error(metrics: ModuleType, tmp_path) -> None:
    with pytest.raises(SystemExit) as excinfo:
        metrics.main(["--coverage", str(tmp_path / "absent.json")])
    assert excinfo.value.code == 2


def test_every_threshold_names_a_metric(metrics: ModuleType) -> None:
    known = set(metrics._DEFINITIONS) | {"complexity_limit"}
    assert set(metrics.load_thresholds()) <= known


def test_this_checkout_meets_its_thresholds(metrics: ModuleType, capsys) -> None:
    """The ratchet: source-only metrics hold on every test run."""
    assert metrics.main(["--check"]) == 0, capsys.readouterr().err
