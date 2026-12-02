"""The add_* helpers link an item to the items it refers to, as the schema allows.

``add_variable(question=, concept=)`` always could; ``universe=`` could not,
and neither could the question's concept, the universe's defining concept or
the cube's universe. Each now takes the item (or a `Reference` to it), writes
the reference the schema names, and leaves the list empty when left out.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import ddi_l as ddi
from ddi_l.models.base import Reference
from ddi_l.models.datacollection import QuestionItem
from tests import TEST_FIXTURES_DIR

R = "ddi:reusable:3_3"


@pytest.fixture
def doc() -> ddi.Document:
    return ddi.new_study(title="Health Survey", agency="example.org")


def _ids(references: list[Reference]) -> list[str | None]:
    return [reference.identifier for reference in references]


def test_a_variable_links_its_question_concept_and_universe(doc) -> None:
    concept = doc.add_concept(name="Age", label="Age")
    adults = doc.add_universe(name="Adults 18+", label="Adults 18+")
    question = doc.add_question(text="How old are you?", label="Age question")

    variable = doc.add_variable(
        name="age", label="Age", question=question, concept=concept, universe=adults
    )

    assert _ids(variable.universe_references) == [adults.identifier]
    assert variable.universe_references[0].type_of_object == "Universe"
    assert _ids(variable.question_references) == [question.identifier]
    assert _ids(variable.concept_references) == [concept.identifier]
    assert doc.validate() == []
    assert doc.lint() == []
    assert "<r:UniverseReference>" in doc.to_xml()


def test_a_question_links_the_concept_it_measures(doc) -> None:
    concept = doc.add_concept(name="Age", label="Age")
    question = doc.add_question(text="How old are you?", label="Age", concept=concept)

    assert _ids(question.concept_references) == [concept.identifier]
    assert question.concept_references[0].type_of_object == "Concept"
    assert doc.validate() == []
    assert doc.lint() == []


def test_a_universe_links_its_defining_concept(doc) -> None:
    concept = doc.add_concept(name="Adulthood", label="Adulthood")
    adults = doc.add_universe(name="Adults 18+", label="Adults 18+", concept=concept)

    assert adults.defining_concept_reference is not None
    assert adults.defining_concept_reference.identifier == concept.identifier
    assert adults.defining_concept_reference.type_of_object == "Concept"
    assert doc.validate() == []
    assert "<r:DefiningConceptReference>" in doc.to_xml()


def test_a_cube_links_the_universe_it_describes(doc) -> None:
    adults = doc.add_universe(name="Adults 18+", label="Adults 18+")
    cube = doc.add_ncube(name="Age by region", label="Age by region", universe=adults)

    assert _ids(cube.universe_references) == [adults.identifier]
    assert doc.validate() == []


def test_a_reference_works_in_place_of_the_item(doc) -> None:
    elsewhere = Reference(
        agency="example.org",
        identifier="elsewhere",
        version="1",
        type_of_object="Universe",
    )
    variable = doc.add_variable(name="age", label="Age", universe=elsewhere)
    assert variable.universe_references == [elsewhere]


def test_left_out_means_no_link(doc) -> None:
    assert doc.add_variable(name="age", label="Age").universe_references == []
    assert doc.add_question(text="Q?", label="Q").concept_references == []
    assert doc.add_universe(name="U", label="U").defining_concept_reference is None
    assert doc.add_ncube(name="C", label="C").universe_references == []


def test_the_study_cursor_takes_the_same_links(doc) -> None:
    concept = doc.add_concept(name="Age", label="Age")
    wave2 = doc.add_study(title="Wave 2")
    cursor = doc.study(wave2.identifier)

    teens = cursor.add_universe(name="Teens", label="Teens", concept=concept)
    question = cursor.add_question(
        text="How old are you?", label="Age", concept=concept
    )
    variable = cursor.add_variable(
        name="age", label="Age", question=question, universe=teens
    )
    cube = cursor.add_ncube(name="Ages", label="Ages", universe=teens)

    assert teens.defining_concept_reference is not None
    assert _ids(question.concept_references) == [concept.identifier]
    assert _ids(variable.universe_references) == [teens.identifier]
    assert _ids(cube.universe_references) == [teens.identifier]
    assert variable in wave2.logical_products[0].variables
    assert doc.validate() == []


def test_the_links_survive_saving_and_reopening(doc, tmp_path: Path) -> None:
    concept = doc.add_concept(name="Age", label="Age")
    adults = doc.add_universe(name="Adults 18+", label="Adults 18+", concept=concept)
    question = doc.add_question(text="How old are you?", label="Age", concept=concept)
    doc.add_variable(name="age", label="Age", question=question, universe=adults)
    path = tmp_path / "study.xml"
    doc.save(path)

    reopened = ddi.open_ddi(path)
    (variable,) = reopened.variables
    (universe,) = reopened.universes
    (reread_question,) = reopened.questions
    assert _ids(variable.universe_references) == [adults.identifier]
    assert universe.defining_concept_reference is not None
    assert _ids(reread_question.concept_references) == [concept.identifier]


# ---- QuestionItem.concept_references, the model the question link needed ----------


def test_a_question_concept_goes_after_its_response_domain() -> None:
    fragment = ddi.open_fragment(
        TEST_FIXTURES_DIR / "colectica" / "pets_instrument.ddi33.xml"
    )
    question = next(i for i in fragment.items() if isinstance(i, QuestionItem))
    question.concept_references.append(
        Reference(
            agency=question.agency,
            identifier="a-concept",
            version="1",
            type_of_object="Concept",
        )
    )
    fragment.put(question)

    tags = [child.tag.rpartition("}")[2] for child in question.to_xml()]
    assert tags.index("ConceptReference") > tags.index("NumericDomain")
    assert fragment.validate() == []


def test_a_question_read_with_concepts_keeps_them_typed_and_in_place() -> None:
    doc = ddi.new_study(title="S", agency="example.org")
    first = doc.add_concept(name="A", label="A")
    second = doc.add_concept(name="B", label="B")
    question = doc.add_question(text="Q?", label="Q", concept=first)
    question.concept_references.append(second.to_reference())

    reread = QuestionItem.from_xml(question.to_xml())
    assert _ids(reread.concept_references) == [first.identifier, second.identifier]
    assert not [
        child
        for child in reread.other_elements
        if child.tag == f"{{{R}}}ConceptReference"
    ]
    written = ddi.write_ddi(doc).decode("utf-8")
    assert len(re.findall(r"<r:ConceptReference>", written)) == 2
