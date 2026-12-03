"""Step definitions for the Gherkin acceptance scenarios in ``tests/features``.

Each ``.feature`` file describes one user journey in the words of the person
who has it; the steps below drive the public API (``ddi_l`` and the ``ddi``
command) only, never private helpers, so a scenario keeps passing through any
refactor that keeps the behaviour. State moves between steps in a
`ScenarioContext`, one per scenario.

Run them alone with ``uv run pytest tests/test_features.py``; they also run
with the rest of the suite.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

import ddi_l as ddi
from ddi_l import cli
from ddi_l.exceptions import DDIModelError, DDIParseError
from ddi_l.lint import LintFinding, iter_registered_profiles, run_profile
from ddi_l.validation import validate_document, validate_fragment
from tests import SAMPLES_DIR, TEST_FIXTURES_DIR

scenarios("features")

_STAMP = "2026-01-31T00:00:00.0000000Z"
_REUSABLE = "ddi:reusable:3_3"
_MALFORMED = "<DDIInstance xmlns='ddi:instance:3_3'>\n  <Broken>\n</DDIInstance>"


@dataclass
class ScenarioContext:
    """What one scenario's steps hand to each other."""

    document: Any = None
    reopened: Any = None
    item: Any = None
    question: Any = None
    source: Any = None
    error: BaseException | None = None
    issue: Any = None
    finding: LintFinding | None = None
    exit_status: int | None = None
    stdout: str = ""
    stderr: str = ""
    workdir: Path | None = None
    written: list[Path] = field(default_factory=list)
    fragment: Any = None
    concept: Any = None
    universe: Any = None
    raw: bytes = b""


@pytest.fixture
def context() -> ScenarioContext:
    """A fresh context per scenario."""
    return ScenarioContext()


def _fixture_file(name: str) -> Path:
    """Look a fixture up where the suite keeps them (packaged samples first)."""
    for folder in (
        SAMPLES_DIR,
        TEST_FIXTURES_DIR,
        TEST_FIXTURES_DIR / "instances",
        TEST_FIXTURES_DIR / "colectica",
    ):
        if (folder / name).exists():
            return folder / name
    raise FileNotFoundError(name)


# ---- Given -----------------------------------------------------------------------


@given(
    parsers.parse('a new study titled "{title}" for agency "{agency}"'),
)
def _new_study(context: ScenarioContext, title: str, agency: str) -> None:
    context.document = ddi.new_study(title=title, agency=agency)


@given(parsers.parse('the study has a variable "{name}" labelled "{label}"'))
def _study_has_variable(context: ScenarioContext, name: str, label: str) -> None:
    context.item = context.document.add_variable(name=name, label=label)


@given(parsers.parse('the DDI file "{name}"'))
def _ddi_file(context: ScenarioContext, name: str) -> None:
    context.source = _fixture_file(name)


@given("XML text that is not well formed")
def _malformed_text(context: ScenarioContext) -> None:
    context.source = _MALFORMED


@given("a working directory")
def _working_directory(context: ScenarioContext, tmp_path: Path) -> None:
    context.workdir = tmp_path


# ---- When ------------------------------------------------------------------------


@when(parsers.parse('I add a question "{text}" labelled "{label}"'))
def _add_question(context: ScenarioContext, text: str, label: str) -> None:
    context.question = context.document.add_question(text=text, label=label)


@when(
    parsers.parse(
        'I add a variable "{name}" labelled "{label}" measuring that question'
    )
)
def _add_variable_for_question(context: ScenarioContext, name: str, label: str) -> None:
    context.item = context.document.add_variable(
        name=name, label=label, question=context.question
    )


@when(parsers.parse('I add a variable "{name}" labelled "{label}"'))
def _add_variable(context: ScenarioContext, name: str, label: str) -> None:
    context.item = context.document.add_variable(name=name, label=label)


@when(parsers.parse('I add a variable "{name}" without a label'))
def _add_unlabelled_variable(context: ScenarioContext, name: str) -> None:
    context.item = context.document.add_variable(name=name)


@when("I save the study and open the file again")
def _save_and_reopen(context: ScenarioContext, tmp_path: Path) -> None:
    path = tmp_path / "study.xml"
    context.document.save(path)
    context.reopened = ddi.open_ddi(path)


@when("I remove that variable")
def _remove_variable(context: ScenarioContext) -> None:
    context.document.remove(context.item.identifier)


@when("I read it")
def _read(context: ScenarioContext) -> None:
    context.document = ddi.read_ddi(context.source)


@when("I try to read it")
def _try_read(context: ScenarioContext) -> None:
    with pytest.raises(DDIParseError) as raised:
        ddi.read_ddi(context.source)
    context.error = raised.value


@when("I try to open it for editing")
def _try_open(context: ScenarioContext) -> None:
    with pytest.raises(DDIModelError) as raised:
        ddi.open_ddi(context.source)
    context.error = raised.value


def _run(context: ScenarioContext, capsys: pytest.CaptureFixture[str], *args: str):
    capsys.readouterr()
    context.exit_status = cli.main(list(args))
    captured = capsys.readouterr()
    context.stdout, context.stderr = captured.out, captured.err


@when(parsers.parse('I run "ddi {command}" on "{name}"'))
def _run_on_file(
    context: ScenarioContext,
    capsys: pytest.CaptureFixture[str],
    command: str,
    name: str,
) -> None:
    _run(context, capsys, *command.split(), str(_fixture_file(name)))


@when(parsers.parse('I run "ddi {command}" on "{name}" into the working directory'))
def _run_into_workdir(
    context: ScenarioContext,
    capsys: pytest.CaptureFixture[str],
    command: str,
    name: str,
) -> None:
    assert context.workdir is not None
    before = set(context.workdir.iterdir())
    _run(
        context,
        capsys,
        *command.split(),
        str(_fixture_file(name)),
        "--output",
        str(context.workdir),
    )
    assert context.exit_status == 0, context.stderr
    context.written = sorted(set(context.workdir.iterdir()) - before)


@when(parsers.parse('I run "ddi {command}" on the JSON it wrote'))
def _run_on_written_json(
    context: ScenarioContext, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    assert context.workdir is not None
    (source,) = [path for path in context.written if path.suffix == ".json"]
    json.loads(source.read_text(encoding="utf-8"))
    target = context.workdir / "from-json.xml"
    _run(context, capsys, *command.split(), str(source), "--output", str(target))
    context.written = [target]


@when(parsers.parse('I run "ddi {command}"'))
def _run_command(
    context: ScenarioContext, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    _run(context, capsys, *command.split())


# ---- Then ------------------------------------------------------------------------


@then(parsers.parse("the study has {questions:d} question and {variables:d} variable"))
@then(
    parsers.parse("the study has {questions:d} questions and {variables:d} variables")
)
def _counts(context: ScenarioContext, questions: int, variables: int) -> None:
    assert len(context.document.questions) == questions
    assert len(context.document.variables) == variables


@then("schema validation reports no issues")
def _no_schema_issues(context: ScenarioContext) -> None:
    assert context.document.validate() == []


@then("linting reports no findings")
def _no_findings(context: ScenarioContext) -> None:
    assert context.document.lint() == []


@then(parsers.parse('linting reports a "{severity}" from rule "{rule}"'))
def _finding(context: ScenarioContext, severity: str, rule: str) -> None:
    findings = [
        finding for finding in context.document.lint() if finding.rule_id == rule
    ]
    assert findings, f"no finding from {rule}"
    assert {finding.severity for finding in findings} == {severity}
    context.finding = findings[0]


@then(parsers.parse('that finding is located at an element path ending in "{tag}"'))
def _finding_location(context: ScenarioContext, tag: str) -> None:
    assert context.finding is not None
    assert context.finding.location is not None
    # lxml writes `prefix:Variable`, the standard library `{namespace}Variable`.
    assert re.split(r"[:}/]", context.finding.location)[-1] == tag


@then(
    parsers.parse('the reopened study has a variable named "{name}" labelled "{label}"')
)
def _reopened_variable(context: ScenarioContext, name: str, label: str) -> None:
    (variable,) = context.reopened.variables
    assert [text.text for text in variable.names] == [name]
    assert variable.get_label() == label
    assert variable.identifier == context.item.identifier


@then(parsers.parse('the reopened study is attributed to agency "{agency}"'))
def _reopened_agency(context: ScenarioContext, agency: str) -> None:
    assert context.reopened.agency == agency


@then(parsers.parse('the variable has a non-empty identifier at version "{version}"'))
def _identifier(context: ScenarioContext, version: str) -> None:
    assert context.item.identifier
    assert context.item.version == version


@then(parsers.parse('its DDI version is detected as "{version}"'))
def _version(context: ScenarioContext, version: str) -> None:
    assert f"ddi_version={version!r}" in repr(context.document)


@then("schema validation of the file reports no errors")
def _file_valid(context: ScenarioContext) -> None:
    report = validate_document(context.document, include_lint=False)
    assert not report.has_errors(), report.schema_issues


@then(
    parsers.parse('schema validation of the file reports an error containing "{text}"')
)
def _file_invalid(context: ScenarioContext, text: str) -> None:
    report = validate_document(context.document, include_lint=False)
    matching = [issue for issue in report.schema_issues if text in issue.message]
    assert matching, report.schema_issues
    assert matching[0].severity == "error"
    context.issue = matching[0]


@then(parsers.parse('that error is located at "{xpath}"'))
def _issue_xpath(context: ScenarioContext, xpath: str) -> None:
    # The XPath, not the line: only lxml reports lines for schema issues.
    assert context.issue.xpath == xpath


@then(parsers.parse("a parse error is raised at line {line:d}"))
def _parse_error_line(context: ScenarioContext, line: int) -> None:
    assert isinstance(context.error, DDIParseError)
    assert context.error.location is not None
    assert context.error.location.line == line


@then(parsers.parse('the error message mentions "{text}"'))
def _error_mentions(context: ScenarioContext, text: str) -> None:
    assert text in str(context.error)


@then(parsers.parse('a model error says the document "{text}"'))
def _model_error(context: ScenarioContext, text: str) -> None:
    assert isinstance(context.error, DDIModelError)
    assert text in str(context.error)


@then(parsers.parse("the command exits with status {status:d}"))
def _exit_status(context: ScenarioContext, status: int) -> None:
    assert context.exit_status == status, context.stderr


@then(parsers.parse('standard error is exactly "{text}"'))
def _stderr(context: ScenarioContext, text: str) -> None:
    assert context.stderr.strip() == text


@then(
    parsers.parse(
        'standard output lists the versions "{first}", "{second}" and "{third}"'
    )
)
def _stdout_versions(context: ScenarioContext, first: str, second: str, third: str):
    for version in (first, second, third):
        assert version in context.stdout


@then("the XML it wrote validates against the DDI 3.3 schema")
def _written_valid(context: ScenarioContext) -> None:
    (target,) = context.written
    context.document = ddi.read_ddi(target)
    assert f"ddi_version={'3.3'!r}" in repr(context.document)
    assert not validate_document(context.document, include_lint=False).has_errors()


@then("every registered lint profile runs without raising")
def _profiles_run(context: ScenarioContext) -> None:
    profiles = [name for name, _rules in iter_registered_profiles()]
    assert profiles
    for profile in profiles:
        run_profile(context.document.inner, profile)


# ---- Links between items (authoring.feature) ---------------------------------------


@given(parsers.parse('the study has a concept "{name}"'))
def _study_has_concept(context: ScenarioContext, name: str) -> None:
    context.concept = context.document.add_concept(name=name, label=name)


@given(parsers.parse('the study has a universe "{name}" defined by that concept'))
def _study_has_universe(context: ScenarioContext, name: str) -> None:
    context.universe = context.document.add_universe(
        name=name, label=name, concept=context.concept
    )


@when(parsers.parse('I add a question "{text}" labelled "{label}" about that concept'))
def _add_question_about_concept(context: ScenarioContext, text: str, label: str):
    context.question = context.document.add_question(
        text=text, label=label, concept=context.concept
    )


@when(
    parsers.parse(
        'I add a variable "{name}" labelled "{label}" measuring that question, '
        "describing that universe"
    )
)
def _add_linked_variable(context: ScenarioContext, name: str, label: str) -> None:
    context.item = context.document.add_variable(
        name=name, label=label, question=context.question, universe=context.universe
    )


@then("the variable refers to the question and the universe, and to no concept")
def _variable_links(context: ScenarioContext) -> None:
    variable = context.item
    assert [r.identifier for r in variable.question_references] == [
        context.question.identifier
    ]
    assert [r.identifier for r in variable.universe_references] == [
        context.universe.identifier
    ]
    assert variable.concept_references == []


@then("the question and the universe refer to the concept")
def _question_and_universe_link_concept(context: ScenarioContext) -> None:
    concept = context.concept.identifier
    assert [r.identifier for r in context.question.concept_references] == [concept]
    assert context.universe.defining_concept_reference.identifier == concept


# ---- One item per fragment (colectica.feature) ------------------------------------


def _payload_kinds(fragment: ddi.DDIFragment) -> list[str]:
    return [
        next(iter(element)).tag.rpartition("}")[2]
        for element in fragment.iter_fragments()
    ]


@given(parsers.parse('the Colectica export "{name}"'))
def _colectica_export(context: ScenarioContext, name: str) -> None:
    context.source = _fixture_file(name)
    context.raw = context.source.read_bytes()


@when("I convert the study to a fragment")
def _convert_study(context: ScenarioContext) -> None:
    context.fragment = context.document.to_fragment(version_date=_STAMP)


@when("I convert the export to a fragment")
def _convert_export(context: ScenarioContext) -> None:
    context.fragment = ddi.open_fragment(context.source).to_fragment()


@when("I try to convert it to a fragment")
def _try_convert(context: ScenarioContext) -> None:
    with pytest.raises(DDIModelError) as raised:
        context.document.to_fragment()
    context.error = raised.value


@then(parsers.parse("the fragment holds, in order, a {kinds}"))
def _fragment_kinds(context: ScenarioContext, kinds: str) -> None:
    expected = re.split(r", | and ", kinds)
    assert _payload_kinds(context.fragment) == expected


@then("the question scheme refers to the question by reference")
def _scheme_refers(context: ScenarioContext) -> None:
    payloads = [next(iter(e)) for e in context.fragment.iter_fragments()]
    scheme = next(p for p in payloads if p.tag.endswith("}QuestionScheme"))
    question = next(p for p in payloads if p.tag.endswith("}QuestionItem"))
    assert not [c for c in scheme if c.tag.endswith("}QuestionItem")]
    references = [c for c in scheme if c.tag.endswith("}QuestionItemReference")]
    assert [r.findtext(f"{{{_REUSABLE}}}ID") for r in references] == [
        question.findtext(f"{{{_REUSABLE}}}ID")
    ]


@then("the fragment's top-level reference names the study")
def _top_level_study(context: ScenarioContext) -> None:
    top = context.fragment.get_top_level_reference()
    assert top is not None
    assert (top.type_of_object, top.identifier) == (
        "StudyUnit",
        context.document.study_unit.identifier,
    )


@then("the fragment validates and lints clean")
def _fragment_clean(context: ScenarioContext) -> None:
    report = validate_fragment(context.fragment)
    assert report.schema_issues == []
    assert report.lint_findings == []


@then(
    "the variable in the fragment has the same identifier and version as in the study"
)
def _same_identity(context: ScenarioContext) -> None:
    payloads = [next(iter(e)) for e in context.fragment.iter_fragments()]
    (variable,) = [p for p in payloads if p.tag.endswith("}Variable")]
    assert variable.findtext(f"{{{_REUSABLE}}}ID") == context.item.identifier
    assert variable.findtext(f"{{{_REUSABLE}}}Version") == context.item.version


@then("the result is the export, byte for byte")
def _byte_for_byte(context: ScenarioContext) -> None:
    bom = context.raw.startswith(b"\xef\xbb\xbf")
    assert context.fragment.to_colectica_bytes(bom=bom) == context.raw


@then("the fragment it wrote validates against the DDI 3.3 schema")
def _written_fragment_valid(context: ScenarioContext) -> None:
    (target,) = context.written
    fragment = ddi.open_fragment(target)
    assert fragment.validate() == []
    assert _payload_kinds(fragment)
