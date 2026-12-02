"""Codes, text lengths and decimal places without reaching into the model.

A user writing a code list by hand reached for ``code_list.append(...)``,
built each ``CodeItem`` with ``uuid4`` and a version of their own, and had
no way to say "at most 20 characters" or "2 decimals" short of setting XML
attributes. ``CodeList.add_code``, ``set_text(max_length=...)`` and
``set_numeric(decimal_positions=...)`` cover those.
"""

from __future__ import annotations

from pathlib import Path

import pytest

import ddi_l as ddi
from ddi_l.models.base import Reference
from ddi_l.models.logicalproduct import Category, CodeItem


@pytest.fixture
def doc() -> ddi.Document:
    return ddi.new_study(title="Bruxelles-2026", agency="GIDE")


def _gender(doc: ddi.Document):
    gender = doc.add_code_list(name="Gender Codes", label="Genre", label_lang="fr")
    categories = {}
    for value, label in (("m", "Homme"), ("f", "Femme"), ("o", "Autre")):
        categories[value] = doc.add_item(
            Category, name=label, label=label, label_lang="fr"
        )
        gender.add_code(value, categories[value])
    return gender, categories


# ---- CodeList.add_code -------------------------------------------------------------


def test_a_code_takes_the_lists_identity_and_links_its_category(doc) -> None:
    gender, categories = _gender(doc)

    assert [code.value for code in gender.codes] == ["m", "f", "o"]
    for code in gender.codes:
        assert isinstance(code, CodeItem)
        assert (code.agency, code.version) == (gender.agency, gender.version)
        assert code.category is not None
        assert code.category.identifier == categories[code.value].identifier
        assert code.category.type_of_object == "Category"
    assert len({code.identifier for code in gender.codes}) == 3
    assert doc.validate() == []
    assert doc.lint() == []


def test_add_code_returns_the_code_and_takes_a_reference_or_an_identifier(doc) -> None:
    gender = doc.add_code_list(name="Yes/No", label="Yes/No")
    elsewhere = Reference(
        agency="GIDE", identifier="cat-yes", version="1", type_of_object="Category"
    )

    code = gender.add_code("1", elsewhere, identifier="code-yes")

    assert code is gender.codes[-1]
    assert code.category == elsewhere
    assert code.identifier == "code-yes"


def test_a_code_needs_its_category(doc) -> None:
    """DDI 3.3 requires r:CategoryReference on every l:Code."""
    codes = doc.add_code_list(name="C", label="C")
    with pytest.raises(TypeError, match="got NoneType"):
        codes.add_code("9", None)
    assert codes.codes == []


@pytest.mark.parametrize("value", ["", "   ", None])
def test_a_code_needs_a_value(doc, value) -> None:
    codes = doc.add_code_list(name="C", label="C")
    male = doc.add_item(Category, name="Male", label="Male")
    with pytest.raises(ValueError, match="A code needs a value"):
        codes.add_code(value, male)


def test_a_value_is_used_once_per_list(doc) -> None:
    gender, categories = _gender(doc)
    with pytest.raises(ValueError, match="already has a code 'm'"):
        gender.add_code("m", categories["m"])
    assert len(gender.codes) == 3


def test_a_category_is_a_category_or_a_reference(doc) -> None:
    codes = doc.add_code_list(name="C", label="C")
    with pytest.raises(TypeError, match="got str"):
        codes.add_code("m", "Male")
    # Another kind of item is refused too, though the annotation allows items.
    with pytest.raises(TypeError, match="got Concept"):
        codes.add_code("m", doc.add_concept(name="Gender", label="Gender"))
    assert codes.codes == []


def test_codes_survive_saving_and_reopening(doc, tmp_path: Path) -> None:
    _, categories = _gender(doc)
    path = tmp_path / "study.xml"
    doc.save(path)

    (reread,) = ddi.open_ddi(path).code_lists
    assert [(c.value, c.category.identifier) for c in reread.codes if c.category] == [
        (value, categories[value].identifier) for value in ("m", "f", "o")
    ]


# ---- set_text(max_length=, min_length=) --------------------------------------------


def test_text_lengths_are_written_and_read_back(doc, tmp_path: Path) -> None:
    name = doc.add_variable(name="name", label="Name").set_text(max_length=20)
    code = doc.add_variable(name="postcode", label="Postcode")
    code.set_text(min_length=4, max_length=4)
    assert doc.validate() == []
    xml = doc.to_xml()
    assert '<r:TextRepresentation maxLength="20"/>' in xml
    assert 'minLength="4"' in xml
    path = tmp_path / "study.xml"
    doc.save(path)

    reread = {v.names[0].text: v for v in ddi.open_ddi(path).variables}
    representation = reread["name"].variable_representation
    assert representation is not None and representation.text_representation
    assert representation.text_representation.other_attributes["maxLength"] == "20"
    assert name.variable_representation.text_representation is not None


def test_set_text_without_lengths_is_unchanged(doc) -> None:
    variable = doc.add_variable(name="note", label="Note").set_text()
    assert variable.variable_representation.text_representation.other_attributes == {}
    assert "<r:TextRepresentation/>" in doc.to_xml()


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"max_length": -1}, "max_length takes a whole number of 0 or more; got -1."),
        ({"min_length": 2.5}, "min_length takes a whole number of 0 or more; got 2.5."),
        (
            {"max_length": True},
            "max_length takes a whole number of 0 or more; got True.",
        ),
        (
            {"min_length": 5, "max_length": 2},
            "min_length (5) is greater than max_length (2).",
        ),
    ],
)
def test_text_lengths_are_checked(doc, kwargs, message) -> None:
    variable = doc.add_variable(name="name", label="Name")
    with pytest.raises(ValueError) as raised:
        variable.set_text(**kwargs)
    assert str(raised.value) == message


# ---- set_numeric(decimal_positions=) -----------------------------------------------


def test_decimal_positions_are_written_and_read_back(doc, tmp_path: Path) -> None:
    price = doc.add_variable(name="price", label="Price")
    price.set_numeric("Decimal", low=0, high=50, decimal_positions=2)
    assert doc.validate() == []
    assert '<r:NumericRepresentation decimalPositions="2">' in doc.to_xml()
    path = tmp_path / "study.xml"
    doc.save(path)

    (reread,) = ddi.open_ddi(path).variables
    representation = reread.variable_representation
    assert representation is not None
    numeric = representation.numeric_representation
    assert numeric is not None
    assert numeric.other_attributes["decimalPositions"] == "2"
    assert numeric.number_range is not None


def test_decimal_positions_sit_beside_missing_values(doc) -> None:
    price = doc.add_variable(name="price", label="Price")
    price.set_numeric("Decimal", missing_values=["-9"], decimal_positions=0)
    attributes = price.variable_representation.numeric_representation.other_attributes
    assert attributes == {"missingValue": "-9", "decimalPositions": "0"}
    assert doc.validate() == []


def test_decimal_positions_are_checked(doc) -> None:
    price = doc.add_variable(name="price", label="Price")
    with pytest.raises(ValueError, match="decimal_positions takes a whole number"):
        price.set_numeric("Decimal", decimal_positions=-2)
