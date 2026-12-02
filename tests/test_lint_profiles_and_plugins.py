"""Your own lint rules and profiles, from Python and from ``ddi lint``.

A team writes a rule (say, every variable needs a label), groups it with
built-in rules into a profile, and runs that profile on a document in Python
(``doc.lint(profile=...)``) or on a file (``ddi lint --plugin rules.py
--profile ...``).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import ddi_l as ddi
from ddi_l.cli import main

PLUGIN = '''
from ddi_l.lint import LintFinding, register_profile, register_rule
from ddi_l.models.base import qn

LOGICAL = "ddi:logicalproduct:3_3"
REUSABLE = "ddi:reusable:3_3"


def variables_have_labels(document):
    """Every variable has a label."""
    for variable in document.root.iter(qn(LOGICAL, "Variable")):
        if variable.find(qn(REUSABLE, "Label")) is None:
            yield LintFinding(
                rule_id="team.variable.label",
                message="A variable has no label.",
                severity="warning",
            )


register_rule("team.variable.label", variables_have_labels, default=False)
register_profile("team", ["team.variable.label", "ddi.reference.integrity"])
'''


def _study() -> ddi.Document:
    doc = ddi.new_study(title="S", agency="GIDE")
    doc.add_variable(name="age")
    doc.add_variable(name="sex", label="Sex")
    return doc


@pytest.fixture
def plugin(tmp_path: Path) -> Path:
    path = tmp_path / "team_rules.py"
    path.write_text(PLUGIN, encoding="utf-8")
    return path


@pytest.fixture
def study_file(tmp_path: Path) -> Path:
    path = tmp_path / "study.xml"
    _study().save(path)
    return path


def _load(plugin: Path) -> None:
    from ddi_l.cli import _load_lint_plugin

    _load_lint_plugin(str(plugin))


# ---- doc.lint(profile=) ------------------------------------------------------------


def test_lint_runs_a_profile_you_registered(plugin: Path) -> None:
    _load(plugin)
    doc = _study()

    findings = doc.lint(profile="team")

    assert [f.rule_id for f in findings] == ["team.variable.label"]
    # Not in the default set: default=False keeps it to the profile.
    assert "team.variable.label" not in {f.rule_id for f in doc.lint()}


def test_lint_runs_a_built_in_profile() -> None:
    doc = _study()
    assert isinstance(doc.lint(profile="colectica-questionnaire"), list)


def test_lint_takes_rules_or_a_profile_not_both() -> None:
    with pytest.raises(ValueError, match="rules or a profile, not both"):
        _study().lint(rules=["ddi.reference.integrity"], profile="ddi-default")


def test_an_unknown_profile_is_a_key_error() -> None:
    with pytest.raises(KeyError, match="no-such-profile"):
        _study().lint(profile="no-such-profile")


# ---- ddi lint --plugin -------------------------------------------------------------


def test_the_cli_loads_a_plugin_file_and_runs_its_profile(
    plugin: Path, study_file: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out.json"
    code = main(
        [
            "lint",
            str(study_file),
            "--plugin",
            str(plugin),
            "--profile",
            "team",
            "--output",
            str(out),
            "--fail-severity",
            "error",
        ]
    )
    assert code == 0
    findings = json.loads(out.read_text(encoding="utf-8"))["lint_findings"]
    assert [f["rule_id"] for f in findings] == ["team.variable.label"]


def test_the_cli_lists_the_plugins_profiles(
    plugin: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["lint", "--plugin", str(plugin), "--list-profiles"]) == 0
    assert '"team"' in capsys.readouterr().out


def test_a_plugin_named_twice_registers_once(plugin: Path, study_file: Path) -> None:
    args = ["lint", str(study_file), "--plugin", str(plugin), "--profile", "team"]
    assert main([*args, "--plugin", str(plugin)]) in (0, 1)


def test_a_missing_plugin_is_a_usage_error(
    tmp_path: Path, study_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "nope.py"
    assert main(["lint", str(study_file), "--plugin", str(missing)]) == 2
    assert "cannot load plugin" in capsys.readouterr().err


def test_a_plugin_that_fails_is_a_usage_error_and_can_be_fixed(
    tmp_path: Path, study_file: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / "broken.py"
    broken.write_text("raise RuntimeError('oops')\n", encoding="utf-8")
    assert main(["lint", str(study_file), "--plugin", str(broken)]) == 2
    assert "RuntimeError: oops" in capsys.readouterr().err

    broken.write_text("", encoding="utf-8")
    assert main(["lint", str(study_file), "--plugin", str(broken)]) == 0


def test_a_plugin_can_be_a_module_name(
    plugin: Path, study_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(plugin.parent))
    monkeypatch.chdir(plugin.parent.parent)
    monkeypatch.delitem(__import__("sys").modules, "team_rules", raising=False)
    assert main(
        ["lint", str(study_file), "--plugin", "team_rules", "--profile", "team"]
    ) in (0, 1)
    assert main(["lint", str(study_file), "--plugin", "no_such_module_xyz"]) == 2
