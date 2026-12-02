"""Measure the project's quality metrics and check them against their floors.

    uv run pytest --cov-branch --cov-report=json:coverage.json
    uv run python scripts/quality_metrics.py --coverage coverage.json
    uv run python scripts/quality_metrics.py --coverage coverage.json --check
    uv run python scripts/quality_metrics.py --json metrics.json

Prints a Markdown report (CI appends it to the job summary). With
``--check`` it exits 1 when a metric is past its threshold in
``[tool.ddi-l.quality]`` of ``pyproject.toml``. The thresholds are a ratchet,
like ``tests/mutation_baseline.txt``: set at today's values so nothing gets
worse, and tightened when something improves. ``docs/quality.en.md`` says what
each metric means and how to act on it.

Everything is read from the source tree with ``ast`` and from the files named
on the command line: the script imports nothing from ``ddi_l`` and needs no
network, so it runs from any directory and on any interpreter the project
supports.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
import tomllib
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT_ROOT / "src" / "ddi_l"
TESTS_ROOT = PROJECT_ROOT / "tests"
FEATURES_ROOT = TESTS_ROOT / "features"
MUTATION_BASELINE = TESTS_ROOT / "mutation_baseline.txt"
# Generated from the XSD: measured by the codegen drift check, not here.
GENERATED = SOURCE_ROOT / "models" / "_generated"

_TYPE_IGNORE = re.compile(r"#\s*type:\s*ignore")
_NOQA = re.compile(r"#\s*noqa\b")
_NO_COVER = re.compile(r"#\s*pragma:\s*no\s*cover")
_SCENARIO = re.compile(r"^\s*Scenario( Outline)?:", re.MULTILINE)
_EXAMPLE_ROW = re.compile(r"^\s*\|")
_COMPLEXITY = re.compile(r"\((\d+) > 0\)")


@dataclass(frozen=True)
class Metric:
    """One measured value and, when it has one, its threshold."""

    key: str
    label: str
    value: float | int | None
    unit: str = ""
    # "min": the value must stay at or above the threshold; "max": at or below.
    direction: str | None = None
    threshold: float | int | None = None

    @property
    def passed(self) -> bool | None:
        """Whether the value is within its threshold; ``None`` when unchecked."""
        if self.threshold is None or self.direction is None or self.value is None:
            return None
        if self.direction == "min":
            return self.value >= self.threshold
        return self.value <= self.threshold

    def formatted(self) -> str:
        """The value as the report prints it."""
        if self.value is None:
            return "n/a"
        if isinstance(self.value, float):
            return f"{self.value:.2f}{self.unit}"
        return f"{self.value}{self.unit}"


# ---- Measuring ---------------------------------------------------------------------


def iter_source_files(root: Path = SOURCE_ROOT) -> Iterator[Path]:
    """The hand-written Python modules of the package."""
    for path in sorted(root.rglob("*.py")):
        if GENERATED in path.parents or "__pycache__" in path.parts:
            continue
        yield path


def ruff_complexities(root: Path = SOURCE_ROOT) -> list[int]:
    """McCabe complexity of every function, as ruff's ``C901`` computes it.

    Runs the pinned ruff with the limit at 0, so it reports every function,
    and reads the number from each message. The project's ruff configuration
    applies, so generated code is left out as it is for linting.
    """
    output = subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--select",
            "C901",
            "--config",
            "lint.mccabe.max-complexity=0",
            "--output-format",
            "json",
            "--exit-zero",
            str(root),
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=PROJECT_ROOT,
    ).stdout
    complexities = []
    for finding in json.loads(output):
        match = _COMPLEXITY.search(finding["message"])
        if match:
            complexities.append(int(match.group(1)))
    return complexities


def code_lines(text: str) -> int:
    """Lines that are neither blank nor only a comment."""
    return sum(
        1
        for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )


@dataclass(frozen=True)
class SourceStats:
    """Size, complexity and suppression counts of the hand-written source."""

    modules: int
    code_lines: int
    functions: int
    complexity_mean: float
    complexity_max: int
    complex_functions: int
    type_ignores: int
    noqa: int
    no_cover: int


def measure_source(
    paths: Iterable[Path], complexities: Sequence[int], complexity_limit: int
) -> SourceStats:
    """Read every module once and total what the report needs."""
    modules = lines = type_ignores = noqa = no_cover = 0
    for path in paths:
        text = path.read_text(encoding="utf-8")
        modules += 1
        lines += code_lines(text)
        type_ignores += len(_TYPE_IGNORE.findall(text))
        noqa += len(_NOQA.findall(text))
        no_cover += len(_NO_COVER.findall(text))
    return SourceStats(
        modules=modules,
        code_lines=lines,
        functions=len(complexities),
        complexity_mean=sum(complexities) / len(complexities) if complexities else 0,
        complexity_max=max(complexities, default=0),
        complex_functions=sum(1 for c in complexities if c > complexity_limit),
        type_ignores=type_ignores,
        noqa=noqa,
        no_cover=no_cover,
    )


def public_api(paths: Iterable[Path], root: Path = SOURCE_ROOT) -> tuple[int, int]:
    """Names in public modules' ``__all__``, and how many have a docstring.

    A name counts as documented when it is a function or class defined in the
    module with a docstring; a constant or a re-export counts as documented
    (its documentation lives with its definition).
    """
    exported = documented = 0
    for path in paths:
        relative = path.relative_to(root.parent).with_suffix("").parts
        if any(p.startswith("_") and p != "__init__" for p in relative):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = _static_all(tree)
        definitions = {
            node.name: node
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        }
        for name in names:
            if name.startswith("__"):
                continue
            exported += 1
            node = definitions.get(name)
            if node is None or ast.get_docstring(node):
                documented += 1
    return exported, documented


def _static_all(tree: ast.Module) -> list[str]:
    for node in tree.body:
        target = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        elif isinstance(node, ast.AnnAssign):
            target, value = node.target, node.value
        if isinstance(target, ast.Name) and target.id == "__all__":
            try:
                return list(ast.literal_eval(value))  # type: ignore[arg-type]
            except ValueError:
                return []
    return []


@dataclass(frozen=True)
class TestStats:
    """How much test code there is, and of which kinds."""

    test_functions: int
    property_tests: int
    feature_files: int
    scenarios: int
    test_code_lines: int


def measure_tests(
    tests_root: Path = TESTS_ROOT, features_root: Path = FEATURES_ROOT
) -> TestStats:
    """Count test functions, Hypothesis tests and Gherkin scenarios."""
    functions = properties = lines = 0
    for path in sorted(tests_root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        lines += code_lines(text)
        if not path.name.startswith("test_"):
            continue
        for node in ast.walk(ast.parse(text)):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if not node.name.startswith("test_"):
                continue
            functions += 1
            if any(_decorator_name(d) == "given" for d in node.decorator_list):
                properties += 1
    features = sorted(features_root.glob("*.feature"))
    return TestStats(
        test_functions=functions,
        property_tests=properties,
        feature_files=len(features),
        scenarios=sum(count_scenarios(p.read_text(encoding="utf-8")) for p in features),
        test_code_lines=lines,
    )


def _decorator_name(decorator: ast.expr) -> str:
    if isinstance(decorator, ast.Call):
        decorator = decorator.func
    if isinstance(decorator, ast.Attribute):
        return decorator.attr
    if isinstance(decorator, ast.Name):
        return decorator.id
    return ""


def count_scenarios(feature: str) -> int:
    """Scenarios a feature file runs: an outline runs once per example row."""
    total = 0
    blocks = _SCENARIO.split(feature)
    # split() keeps the "( Outline)" group: [preamble, outline?, body, ...]
    for outline, body in zip(blocks[1::2], blocks[2::2], strict=True):
        if not outline:
            total += 1
            continue
        rows = [line for line in body.splitlines() if _EXAMPLE_ROW.match(line)]
        # The first row of each Examples table is its header.
        tables = body.count("Examples:")
        total += max(len(rows) - tables, 0)
    return total


@dataclass(frozen=True)
class CoverageStats:
    """Totals from a coverage.py JSON report."""

    lines: float
    branches: float | None
    combined: float


def read_coverage(path: Path) -> CoverageStats:
    """Read ``coverage json`` output (``--cov-report=json``)."""
    totals = json.loads(path.read_text(encoding="utf-8"))["totals"]
    statements = totals["num_statements"]
    lines = 100.0 * totals["covered_lines"] / statements if statements else 100.0
    branches = None
    if totals.get("num_branches"):
        branches = 100.0 * totals["covered_branches"] / totals["num_branches"]
    return CoverageStats(lines, branches, float(totals["percent_covered"]))


@dataclass(frozen=True)
class MutationStats:
    """Known survivors, from the baseline, and the score when results exist."""

    survivors: int
    unreviewed: int
    score: float | None


def read_mutation(
    baseline: Path = MUTATION_BASELINE, results: Path | None = None
) -> MutationStats:
    """Survivors listed in the baseline; the score from ``mutmut results``.

    ``results`` is the output of ``mutmut results --all true`` (one
    ``name: status`` per line), as the monthly workflow saves it.
    """
    survivors = unreviewed = 0
    for line in baseline.read_text(encoding="utf-8").splitlines():
        name, _, reason = line.partition("#")
        if not name.strip():
            continue
        survivors += 1
        if not reason.strip():
            unreviewed += 1
    score = None
    if results is not None:
        statuses = [
            line.rpartition(": ")[2].strip()
            for line in results.read_text(encoding="utf-8").splitlines()
            if ": " in line
        ]
        caught = {"killed", "timeout", "caught by type check"}
        checked = [s for s in statuses if s not in {"skipped", "not checked"}]
        if checked:
            score = 100.0 * sum(s in caught for s in checked) / len(checked)
    return MutationStats(survivors, unreviewed, score)


# ---- Reporting ---------------------------------------------------------------------


def load_thresholds(
    pyproject: Path = PROJECT_ROOT / "pyproject.toml",
) -> dict[str, Any]:
    """``[tool.ddi-l.quality]``: one key per metric, plus ``complexity_limit``."""
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    return dict(data.get("tool", {}).get("ddi-l", {}).get("quality", {}))


# key -> (label, unit, direction). Order is report order.
_DEFINITIONS: dict[str, tuple[str, str, str | None]] = {
    "line_coverage": ("Line coverage", "%", "min"),
    "branch_coverage": ("Branch coverage", "%", "min"),
    "combined_coverage": ("Combined coverage (coverage.py total)", "%", "min"),
    "mutation_score": ("Mutation score (last full run)", "%", "min"),
    "mutation_survivors": ("Known surviving mutants (baseline)", "", "max"),
    "unreviewed_survivors": ("Survivors with no reason recorded", "", "max"),
    "test_functions": ("Test functions", "", "min"),
    "property_tests": ("Property-based tests (Hypothesis)", "", "min"),
    "scenarios": ("Gherkin scenarios", "", "min"),
    "test_to_code_ratio": ("Test code lines per source line", "", "min"),
    "code_lines": ("Source lines of code", "", None),
    "modules": ("Source modules", "", None),
    "functions": ("Functions and methods", "", None),
    "complexity_mean": ("Mean cyclomatic complexity", "", "max"),
    "complexity_max": ("Highest cyclomatic complexity", "", "max"),
    "complex_functions": ("Functions over the complexity limit", "", "max"),
    "public_api": ("Public API names (__all__)", "", None),
    "public_api_documented": ("Public API names documented", "%", "min"),
    "type_ignores": ("`# type: ignore` comments", "", "max"),
    "noqa": ("`# noqa` comments", "", "max"),
    "no_cover": ("`# pragma: no cover` comments", "", "max"),
}


def collect(
    *,
    coverage: Path | None,
    mutation_results: Path | None,
    thresholds: Mapping[str, Any],
) -> list[Metric]:
    """Measure everything and attach each metric's threshold."""
    limit = int(thresholds.get("complexity_limit", 15))
    source = measure_source(iter_source_files(), ruff_complexities(), limit)
    tests = measure_tests()
    mutation = read_mutation(results=mutation_results)
    exported, documented = public_api(iter_source_files())
    values: dict[str, float | int | None] = {
        "mutation_score": mutation.score,
        "mutation_survivors": mutation.survivors,
        "unreviewed_survivors": mutation.unreviewed,
        "test_functions": tests.test_functions,
        "property_tests": tests.property_tests,
        "scenarios": tests.scenarios,
        "test_to_code_ratio": round(tests.test_code_lines / source.code_lines, 2),
        "code_lines": source.code_lines,
        "modules": source.modules,
        "functions": source.functions,
        "complexity_mean": round(source.complexity_mean, 2),
        "complexity_max": source.complexity_max,
        "complex_functions": source.complex_functions,
        "public_api": exported,
        "public_api_documented": (
            round(100.0 * documented / exported, 2) if exported else 100.0
        ),
        "type_ignores": source.type_ignores,
        "noqa": source.noqa,
        "no_cover": source.no_cover,
        "line_coverage": None,
        "branch_coverage": None,
        "combined_coverage": None,
    }
    if coverage is not None:
        stats = read_coverage(coverage)
        values["line_coverage"] = round(stats.lines, 2)
        values["branch_coverage"] = (
            None if stats.branches is None else round(stats.branches, 2)
        )
        values["combined_coverage"] = round(stats.combined, 2)
    metrics = []
    for key, (label, unit, direction) in _DEFINITIONS.items():
        label = label.replace("the complexity limit", f"complexity {limit}")
        metrics.append(
            Metric(key, label, values[key], unit, direction, thresholds.get(key))
        )
    return metrics


def render_markdown(metrics: Sequence[Metric]) -> str:
    """A table for the terminal or a GitHub job summary."""
    rows = ["## Quality metrics", "", "| Metric | Value | Threshold | Status |"]
    rows.append("| --- | ---: | ---: | :---: |")
    for metric in metrics:
        if metric.threshold is None or metric.direction is None:
            threshold = ""
        else:
            sign = ">=" if metric.direction == "min" else "<="
            threshold = f"{sign} {metric.threshold}{metric.unit}"
        status = {True: "pass", False: "**FAIL**", None: ""}[metric.passed]
        value = metric.formatted()
        rows.append(f"| {metric.label} | {value} | {threshold} | {status} |")
    return "\n".join(rows) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    """Print the report; with ``--check``, fail on a metric past its threshold."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--coverage", type=Path, help="coverage.py JSON report")
    parser.add_argument(
        "--mutation-results",
        type=Path,
        help="saved output of `mutmut results --all true`",
    )
    parser.add_argument("--json", type=Path, help="also write the metrics as JSON")
    parser.add_argument(
        "--check", action="store_true", help="exit 1 if a threshold is not met"
    )
    args = parser.parse_args(argv)
    for path in (args.coverage, args.mutation_results):
        if path is not None and not path.exists():
            parser.error(f"{path} does not exist")

    metrics = collect(
        coverage=args.coverage,
        mutation_results=args.mutation_results,
        thresholds=load_thresholds(),
    )
    print(render_markdown(metrics))
    if args.json is not None:
        payload = {
            m.key: {"value": m.value, "threshold": m.threshold, "passed": m.passed}
            for m in metrics
        }
        args.json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    failed = [m for m in metrics if m.passed is False]
    if args.check and failed:
        for metric in failed:
            print(
                f"{metric.label}: {metric.formatted()} is past its threshold "
                f"{metric.threshold}{metric.unit}",
                file=sys.stderr,
            )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
