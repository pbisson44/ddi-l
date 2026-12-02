"""Removing an item that other items still refer to.

``remove()`` used to take the item out and leave every reference to it
pointing at nothing, with no word at the time: only ``lint()`` and ``save()``
noticed, and its docstring wrongly said ``validate()`` would. It now refuses
by default (`ItemInUseError` names the referrers), or, when asked, keeps the
references or takes them out, without breaking the schema. It also takes a
URN, which it used to ignore silently.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import ddi_l as ddi
from ddi_l.exceptions import ItemInUseError
from ddi_l.models.logicalproduct import Category
from ddi_l.validation import validate_fragment
from tests import TEST_FIXTURES_DIR

PETS = TEST_FIXTURES_DIR / "colectica" / "pets_instrument.ddi33.xml"
QUESTION_ID = "44444444-4444-4444-8444-000000000060"


def _study():
    doc = ddi.new_study(title="S", agency="GIDE")
    question = doc.add_question(text="How old are you?", label="Age question")
    variable = doc.add_variable(name="age", label="Age", question=question)
    return doc, question, variable


def _urn(item) -> str:
    return f"urn:ddi:{item.agency}:{item.identifier}:{item.version}"


def _errors(doc) -> list[str]:
    return [f.rule_id for f in doc.lint() if f.severity == "error"]


# ---- Document: refuse (the default) ------------------------------------------------


def test_removing_an_item_in_use_is_refused_and_changes_nothing() -> None:
    doc, question, variable = _study()
    before = doc.to_xml()

    with pytest.raises(ItemInUseError) as raised:
        doc.remove(question.identifier)

    assert raised.value.referrers == [variable]
    assert str(raised.value) == (
        f"QuestionItem 'Age question' (id {question.identifier}) is still "
        f"referred to by 1 item: Variable 'age' (id {variable.identifier}). "
        "Pass references='remove' to take those references out as well, or "
        "references='keep' to leave them pointing at nothing."
    )
    assert doc.to_xml() == before
    assert len(doc.questions) == 1


def test_referrers_lists_them_beforehand() -> None:
    doc, question, variable = _study()
    other = doc.add_variable(name="age2", label="Age again", question=question)

    for name in (question, question.identifier, _urn(question)):
        assert doc.referrers(name) == [variable, other]
    assert doc.referrers(variable) == []
    assert doc.referrers("not-an-item") == []


def test_an_item_nothing_refers_to_is_removed() -> None:
    doc, question, variable = _study()
    assert doc.remove(variable) is True
    assert doc.variables == []
    assert doc.remove(question.identifier) is True
    assert doc.questions == []


def test_references_inside_the_removed_item_do_not_count() -> None:
    doc = ddi.new_study(title="S", agency="GIDE")
    codes = doc.add_code_list(name="Gender", label="Gender")
    male = doc.add_item(Category, name="Male", label="Male")
    codes.add_code("m", male)

    # The list's codes refer to the category; nothing refers to the list.
    assert doc.remove(codes) is True
    assert doc.code_lists == []
    assert doc.items(Category) == [male]


def test_references_to_an_item_inside_the_removed_one_count() -> None:
    doc, _, variable = _study()
    (collection,) = doc.study_unit.data_collections

    with pytest.raises(ItemInUseError) as raised:
        doc.remove(collection.identifier)
    assert raised.value.referrers == [variable]


# ---- Document: keep and remove -----------------------------------------------------


def test_keep_leaves_the_reference_for_lint_to_report() -> None:
    doc, question, variable = _study()
    assert doc.remove(question.identifier, references="keep") is True

    assert [r.identifier for r in variable.question_references] == [question.identifier]
    assert _errors(doc) == ["ddi.reference.integrity"]
    assert doc.validate() == []  # the schema does not check references


def test_remove_takes_the_references_out_too() -> None:
    doc, question, variable = _study()
    assert doc.remove(question, references="remove") is True

    assert variable.question_references == []
    assert _errors(doc) == []
    assert doc.validate() == []


def test_remove_changes_nothing_when_the_schema_needs_a_reference() -> None:
    """DDI 3.3 requires every l:Code to keep its r:CategoryReference."""
    doc = ddi.new_study(title="S", agency="GIDE")
    codes = doc.add_code_list(name="Gender", label="Gender")
    male = doc.add_item(Category, name="Male", label="Male")
    code = codes.add_code("m", male)
    before = doc.to_xml()

    with pytest.raises(ItemInUseError, match="The schema requires") as raised:
        doc.remove(male, references="remove")

    assert raised.value.referrers == [code]
    assert code.category is not None
    assert doc.items(Category) == [male]
    assert doc.to_xml() == before


# ---- Document: naming the item -----------------------------------------------------


def test_a_urn_names_the_item_and_must_match_its_version_and_agency() -> None:
    doc, question, _ = _study()
    wrong_version = f"urn:ddi:GIDE:{question.identifier}:9"
    wrong_agency = f"urn:ddi:OTHER:{question.identifier}:1"

    assert doc.remove(wrong_version, references="keep") is False
    assert doc.remove(wrong_agency, references="keep") is False
    assert doc.remove(_urn(question), references="keep") is True


@pytest.mark.parametrize("value", ["", "   ", "urn:ddi:GIDE"])
def test_an_empty_name_or_a_malformed_urn_is_an_error(value: str) -> None:
    doc, _, _ = _study()
    with pytest.raises(ValueError):
        doc.remove(value)


def test_none_and_an_unknown_item_remove_nothing() -> None:
    doc, _, _ = _study()
    assert doc.remove(None) is False
    assert doc.remove("not-an-item") is False


def test_the_mode_is_checked() -> None:
    doc, question, _ = _study()
    with pytest.raises(ValueError, match="references takes 'refuse'"):
        doc.remove(question, references="cascade")


def test_the_cursor_and_the_document_agree(tmp_path: Path) -> None:
    doc, question, variable = _study()
    path = tmp_path / "study.xml"
    doc.save(path)
    reopened = ddi.open_ddi(path)

    with pytest.raises(ItemInUseError):
        reopened.remove(question.identifier)
    assert [v.identifier for v in reopened.referrers(question.identifier)] == [
        variable.identifier
    ]


# ---- DDIFragment ---------------------------------------------------------------------


def test_a_fragment_refuses_and_names_every_referrer() -> None:
    fragment = ddi.open_fragment(PETS)
    before = fragment.to_colectica_bytes()

    with pytest.raises(ItemInUseError) as raised:
        fragment.remove(QUESTION_ID)

    kinds = sorted(type(item).__name__ for item in raised.value.referrers)
    # A Sequence binds the question's OutParameter: it counts as a referrer.
    assert kinds == [
        "QuestionConstruct",
        "QuestionConstruct",
        "QuestionItem",
        "Sequence",
    ]
    assert fragment.to_colectica_bytes() == before
    assert len(fragment.referrers(QUESTION_ID)) == 4


def test_a_fragment_keeps_everything_when_the_schema_needs_a_reference() -> None:
    fragment = ddi.open_fragment(PETS)
    before = fragment.to_colectica_bytes()

    # Another question's r:Binding needs the SourceParameterReference that
    # points into this one: taking it out would break the schema.
    with pytest.raises(ItemInUseError, match="The schema requires"):
        fragment.remove(QUESTION_ID, references="remove")
    assert fragment.to_colectica_bytes() == before


def test_a_fragment_keeps_references_when_asked() -> None:
    fragment = ddi.open_fragment(PETS)
    question = fragment.get(QUESTION_ID)
    assert question is not None

    assert fragment.remove(_urn(question), references="keep") == 1
    assert fragment.get(QUESTION_ID) is None
    rules = [f.rule_id for f in validate_fragment(fragment).lint_findings]
    assert "ddi.reference.integrity" in rules


def test_the_top_level_reference_counts_and_can_go_too() -> None:
    _, question, _ = _study()
    fragment = ddi.DDIFragment.from_items([question])

    with pytest.raises(ItemInUseError, match="the TopLevelReference"):
        fragment.remove(question.identifier)
    assert fragment.referrers(question.identifier) == []

    assert fragment.remove(question.identifier, references="remove") == 1
    assert fragment.get_top_level_reference() is None
    assert fragment.validate() == []


def test_a_fragment_checks_the_mode() -> None:
    fragment = ddi.open_fragment(PETS)
    with pytest.raises(ValueError, match="references takes"):
        fragment.remove(QUESTION_ID, references="drop")


# ---- remove_references: keep the item, take out what points at it -----------------


def test_remove_references_keeps_the_item_and_unlinks_it() -> None:
    doc, question, variable = _study()
    other = doc.add_variable(name="age2", label="Age again", question=question)

    assert doc.remove_references(question) == 2

    assert doc.questions == [question]
    assert variable.question_references == []
    assert other.question_references == []
    assert doc.referrers(question) == []
    assert _errors(doc) == []
    assert doc.validate() == []
    # Nothing refers to it any more, so it can now go without references=.
    assert doc.remove(question) is True


def test_remove_references_takes_an_identifier_or_a_urn() -> None:
    doc, question, variable = _study()
    assert doc.remove_references(f"urn:ddi:GIDE:{question.identifier}:9") == 0
    assert variable.question_references != []
    assert doc.remove_references(_urn(question)) == 1
    assert doc.remove_references(question.identifier) == 0


def test_remove_references_on_nothing_or_an_unknown_item_is_zero() -> None:
    doc, _, variable = _study()
    assert doc.remove_references(variable) == 0
    assert doc.remove_references("not-an-item") == 0
    with pytest.raises(ValueError):
        doc.remove_references("")


def test_remove_references_changes_nothing_when_the_schema_needs_one() -> None:
    doc = ddi.new_study(title="S", agency="GIDE")
    codes = doc.add_code_list(name="Gender", label="Gender")
    male = doc.add_item(Category, name="Male", label="Male")
    code = codes.add_code("m", male)
    before = doc.to_xml()

    with pytest.raises(ItemInUseError) as raised:
        doc.remove_references(male)

    message = str(raised.value)
    assert message.startswith(
        f"The references to Category 'Male' (id {male.identifier}) from "
        f"CodeItem 'm' (id {code.identifier}) cannot be taken out: the schema "
        "requires at least one of them, so nothing was changed: "
    )
    assert "references=" not in message
    assert raised.value.referrers == [code]
    assert doc.to_xml() == before


def test_a_fragment_removes_references_and_keeps_the_item() -> None:
    doc, question, _ = _study()
    fragment = doc.to_fragment()
    # In a fragment, the question scheme refers to its question too.
    kinds = sorted(type(i).__name__ for i in fragment.referrers(question.identifier))
    assert kinds == ["QuestionScheme", "Variable"]

    assert fragment.remove_references(_urn(question)) == 2
    assert fragment.get(question.identifier) is not None
    assert fragment.referrers(question.identifier) == []
    assert fragment.validate() == []
    assert fragment.remove(question.identifier) == 1


def test_a_fragment_keeps_its_top_level_reference() -> None:
    _, question, _ = _study()
    fragment = ddi.DDIFragment.from_items([question])
    assert fragment.remove_references(question.identifier) == 0
    assert fragment.get_top_level_reference() is not None


def test_a_fragment_changes_nothing_when_the_schema_needs_a_reference() -> None:
    fragment = ddi.open_fragment(PETS)
    before = fragment.to_colectica_bytes()
    with pytest.raises(ItemInUseError, match="cannot be taken out"):
        fragment.remove_references(QUESTION_ID)
    assert fragment.to_colectica_bytes() == before
