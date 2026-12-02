"""``to_fragment()``: a DDI 3.3 document as one item per ``<Fragment>``.

What it must guarantee, whatever the input:

* every item a ``ddi:Fragment`` may carry gets a fragment of its own, once;
* an item that held another holds the reference the schema offers in its
  place, so the result stays schema-valid and its references resolve;
* identifiers and versions are kept, and the source is not changed;
* a Colectica export, already one item per fragment, comes back byte for byte.
"""

from __future__ import annotations

import io
import json
import re
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as StdlibTree

import pytest

import ddi_l as ddi
from ddi_l import cli, operations
from ddi_l._etree import fromstring
from ddi_l.exceptions import DDIModelError, DuplicateIdentifierError
from ddi_l.models._generated.fragment_items import FRAGMENT_ITEM_TYPES
from ddi_l.models._generated.fragment_references import FRAGMENT_REFERENCES
from ddi_l.validation import validate_fragment
from tests import EXAMPLES_DIR, SAMPLES_DIR, TEST_FIXTURES_DIR

R = "ddi:reusable:3_3"
D = "ddi:datacollection:3_3"
L = "ddi:logicalproduct:3_3"
S = "ddi:studyunit:3_3"
I = "ddi:instance:3_3"  # noqa: E741
STAMP = "2026-01-31T00:00:00.0000000Z"
COLECTICA_EXPORTS = sorted((TEST_FIXTURES_DIR / "colectica").glob("pets_*.ddi33.xml"))


def _study() -> ddi.Document:
    doc = ddi.new_study(title="My Study", agency="ca.statcan")
    question = doc.add_question(text="How old are you?", label="Age of respondent")
    doc.add_variable(name="age", question=question, label="Age in years")
    return doc


def _payloads(fragment: ddi.DDIFragment) -> list:
    return [next(iter(f)) for f in fragment.iter_fragments()]


def _kinds(fragment: ddi.DDIFragment) -> list[str]:
    return [p.tag.rpartition("}")[2] for p in _payloads(fragment)]


def _identity(element) -> tuple[str | None, ...]:
    return tuple(element.findtext(f"{{{R}}}{n}") for n in ("Agency", "ID", "Version"))


def _item_identities(root) -> Counter:
    """Every item nested anywhere under ``root``, as (tag, agency, id, version)."""
    return Counter(
        (element.tag, *_identity(element))
        for element in root.iter()
        if isinstance(element.tag, str) and element.tag in FRAGMENT_REFERENCES
    )


def _instance_with(edit) -> ddi.DDIDocument:
    """The `_study` document, with ``edit`` applied to its XML first."""
    root = StdlibTree.fromstring(_study().to_xml().encode("utf-8"))
    edit(root)
    document = ddi.read_ddi(StdlibTree.tostring(root))
    assert isinstance(document, ddi.DDIDocument)
    return document


# ---- The generated table -----------------------------------------------------------


def test_every_item_but_notes_and_the_instance_has_a_reference() -> None:
    without = set(FRAGMENT_ITEM_TYPES) - set(FRAGMENT_REFERENCES)
    assert {tag.rpartition("}")[2] for tag in without} == {"Note", "DDIInstance"}
    assert all(tag.endswith("Reference") for tag in FRAGMENT_REFERENCES.values())


def test_a_substitution_group_member_maps_to_its_heads_reference() -> None:
    # The schema lists l:BaseLogicalProduct; documents hold l:LogicalProduct.
    assert (
        FRAGMENT_REFERENCES[f"{{{L}}}LogicalProduct"]
        == f"{{{R}}}LogicalProductReference"
    )


# ---- A study, as ddi.new_study builds it -------------------------------------------


def test_each_item_gets_a_fragment_of_its_own() -> None:
    fragment = _study().to_fragment(version_date=STAMP)

    assert _kinds(fragment) == [
        "StudyUnit",
        "DataCollection",
        "QuestionScheme",
        "QuestionItem",
        "LogicalProduct",
        "VariableScheme",
        "Variable",
    ]
    assert fragment.validate() == []
    report = validate_fragment(fragment)
    assert report.lint_findings == []


def test_an_item_holds_references_where_it_held_items() -> None:
    fragment = _study().to_fragment(version_date=STAMP)
    by_kind = dict(zip(_kinds(fragment), _payloads(fragment), strict=True))

    study = by_kind["StudyUnit"]
    assert study.find(f"{{{D}}}DataCollection") is None
    reference = study.find(f"{{{R}}}DataCollectionReference")
    assert reference is not None
    assert _identity(reference) == _identity(by_kind["DataCollection"])
    assert reference.findtext(f"{{{R}}}TypeOfObject") == "DataCollection"
    assert study.find(f"{{{R}}}LogicalProductReference") is not None

    scheme = by_kind["QuestionScheme"]
    (question_reference,) = scheme.findall(f"{{{D}}}QuestionItemReference")
    assert _identity(question_reference) == _identity(by_kind["QuestionItem"])
    assert question_reference.findtext(f"{{{R}}}TypeOfObject") == "QuestionItem"


def test_identifiers_and_versions_are_kept() -> None:
    doc = _study()
    source = fromstring(doc.to_xml().encode("utf-8"))
    fragment = doc.to_fragment()

    kept = Counter((p.tag, *_identity(p)) for p in _payloads(fragment))
    assert kept == _item_identities(source)


def test_the_top_level_reference_names_the_study() -> None:
    doc = _study()
    top = doc.to_fragment().get_top_level_reference()
    assert top is not None
    assert (top.type_of_object, top.identifier) == (
        "StudyUnit",
        doc.study_unit.identifier,
    )


def test_the_source_document_is_not_changed() -> None:
    doc = _study()
    before = doc.to_xml()
    doc.to_fragment()
    assert doc.to_xml() == before
    assert doc.validate() == []


def test_pending_edits_are_included() -> None:
    doc = _study()
    doc.to_fragment()
    doc.add_variable(name="sex", label="Sex")
    assert _kinds(doc.to_fragment()).count("Variable") == 2


def test_colectica_attributes_are_added_and_can_be_left_out() -> None:
    fragment = _study().to_fragment(version_date=STAMP)
    for payload in _payloads(fragment):
        assert payload.get("isUniversallyUnique") == "true"
        assert payload.get("versionDate") == STAMP
        assert payload.findtext(f"{{{R}}}URN", "").startswith("urn:ddi:ca.statcan:")

    plain = _study().to_fragment(colectica=False)
    for payload in _payloads(plain):
        assert payload.get("isUniversallyUnique") is None
        assert payload.get("versionDate") is None
        assert payload.find(f"{{{R}}}URN") is None
    assert plain.validate() == []


def test_the_output_is_reproducible_with_a_fixed_version_date() -> None:
    doc = _study()
    first = doc.to_fragment(version_date=STAMP).to_colectica_bytes()
    assert doc.to_fragment(version_date=STAMP).to_colectica_bytes() == first


def test_the_result_reads_back_as_a_fragment(tmp_path: Path) -> None:
    path = tmp_path / "study.ddi33.xml"
    _study().to_fragment().save(path)

    reopened = ddi.open_fragment(path)
    assert reopened.validate() == []
    assert validate_fragment(reopened).lint_findings == []


def test_several_studies_come_out_under_their_group() -> None:
    """With a second study the document holds a g:Group, which is top-level."""
    doc = _study()
    second = doc.add_study(title="Wave 2")
    fragment = doc.to_fragment()

    top = fragment.get_top_level_reference()
    assert top is not None and top.type_of_object == "Group"
    kinds = _kinds(fragment)
    assert kinds[0] == "Group" and kinds.count("StudyUnit") == 2
    group = _payloads(fragment)[0]
    studies = [_identity(r)[1] for r in group.iter(f"{{{R}}}StudyUnitReference")]
    assert studies == [doc.study_unit.identifier, second.identifier]
    assert fragment.validate() == []


def test_an_instance_with_no_items_gives_an_empty_fragment() -> None:
    document = ddi.read_ddi(SAMPLES_DIR / "minimal_instance.xml")
    fragment = document.to_fragment()
    assert list(fragment.iter_fragments()) == []
    assert fragment.get_top_level_reference() is None
    assert fragment.validate() == []


# ---- top_level ---------------------------------------------------------------------


def test_top_level_takes_an_item_a_reference_a_list_or_nothing() -> None:
    doc = _study()
    (question,) = doc.questions
    (variable,) = doc.variables

    named = doc.to_fragment(top_level=question).get_top_level_reference()
    assert named is not None and named.identifier == question.identifier

    by_reference = doc.to_fragment(top_level=variable.to_reference())
    top = by_reference.get_top_level_reference()
    assert top is not None and top.type_of_object == "Variable"

    both = doc.to_fragment(top_level=[question, variable])
    assert len(both.root.findall(f"{{{I}}}TopLevelReference")) == 2

    none = doc.to_fragment(top_level=[])
    assert none.get_top_level_reference() is None
    assert none.validate() == []


def test_top_level_rejects_anything_else() -> None:
    with pytest.raises(TypeError, match="top_level takes"):
        _study().to_fragment(top_level=["StudyUnit"])  # type: ignore[list-item]


# ---- Edge cases --------------------------------------------------------------------


def test_the_same_item_written_twice_becomes_one_fragment() -> None:
    def duplicate_question(root) -> None:
        scheme = root.find(f".//{{{D}}}QuestionScheme")
        question = scheme.find(f"{{{D}}}QuestionItem")
        scheme.append(StdlibTree.fromstring(StdlibTree.tostring(question)))

    fragment = _instance_with(duplicate_question).to_fragment()

    assert _kinds(fragment).count("QuestionItem") == 1
    scheme = next(p for p in _payloads(fragment) if p.tag == f"{{{D}}}QuestionScheme")
    # The scheme still lists the question twice, as the source did.
    assert len(scheme.findall(f"{{{D}}}QuestionItemReference")) == 2


def test_two_different_items_with_one_identity_are_refused() -> None:
    def clash(root) -> None:
        scheme = root.find(f".//{{{D}}}QuestionScheme")
        question = scheme.find(f"{{{D}}}QuestionItem")
        copy = StdlibTree.fromstring(StdlibTree.tostring(question))
        text = copy.find(f".//{{{D}}}Text")
        assert text is not None
        text.text = "How tall are you?"
        scheme.append(copy)

    with pytest.raises(DuplicateIdentifierError, match="QuestionItem"):
        _instance_with(clash).to_fragment()


def test_an_item_without_an_identifier_is_refused_by_name() -> None:
    def drop_id(root) -> None:
        question = root.find(f".//{{{D}}}QuestionItem")
        question.remove(question.find(f"{{{R}}}ID"))

    with pytest.raises(DDIModelError, match=r"QuestionItem has no r:ID") as raised:
        _instance_with(drop_id).to_fragment()
    assert "ca.statcan" in str(raised.value)


def test_a_duplicate_laid_out_differently_is_still_the_same_item() -> None:
    def compact_duplicate(root) -> None:
        scheme = root.find(f".//{{{D}}}QuestionScheme")
        question = scheme.find(f"{{{D}}}QuestionItem")
        copy = StdlibTree.fromstring(StdlibTree.tostring(question))
        for element in copy.iter():  # no layout at all, where the source is indented
            if element.text is not None and not element.text.strip():
                element.text = None
            element.tail = None
        scheme.append(copy)

    fragment = _instance_with(compact_duplicate).to_fragment()
    assert _kinds(fragment).count("QuestionItem") == 1


def test_the_duplicate_message_names_the_item_and_what_to_do() -> None:
    def clash(root) -> None:
        question = root.find(f".//{{{D}}}QuestionItem")
        copy = StdlibTree.fromstring(StdlibTree.tostring(question))
        text = copy.find(f".//{{{D}}}Text")
        assert text is not None
        text.text = "How tall are you?"
        root.find(f".//{{{D}}}QuestionScheme").append(copy)

    document = _instance_with(clash)
    question = document.root.find(f".//{{{D}}}QuestionItem")
    agency, identifier, version = _identity(question)
    with pytest.raises(DuplicateIdentifierError) as raised:
        document.to_fragment()
    assert str(raised.value) == (
        f"Two different items are both {agency}:{identifier} version {version} "
        "(QuestionItem). A fragment holds each item once, so they need "
        "different identifiers or versions."
    )


@pytest.mark.parametrize(
    ("drop", "message"),
    [
        (
            ("Version",),
            "A QuestionItem has no r:Version (Agency 'ca.statcan', ID '{id}'), so "
            "it cannot be referenced from another fragment. Give it one before "
            "converting.",
        ),
        (
            ("ID", "Version"),
            "A QuestionItem has no r:ID or r:Version (Agency 'ca.statcan'), so it "
            "cannot be referenced from another fragment. Give it one before "
            "converting.",
        ),
        (
            ("Agency", "ID", "Version"),
            "A QuestionItem has no r:Agency or r:ID or r:Version, so it cannot be "
            "referenced from another fragment. Give it one before converting.",
        ),
    ],
)
def test_the_missing_identification_message_lists_what_is_missing(
    drop: tuple[str, ...], message: str
) -> None:
    def strip(root) -> None:
        question = root.find(f".//{{{D}}}QuestionItem")
        for name in drop:
            question.remove(question.find(f"{{{R}}}{name}"))

    document = _instance_with(strip)
    identifier = document.root.findtext(f".//{{{D}}}QuestionItem/{{{R}}}ID")
    with pytest.raises(DDIModelError) as raised:
        document.to_fragment()
    assert str(raised.value) == message.format(id=identifier)


def test_comments_and_layout_inside_items_do_not_matter() -> None:
    def comment(root) -> None:
        scheme = root.find(f".//{{{D}}}QuestionScheme")
        scheme.insert(0, StdlibTree.Comment(" kept by hand "))

    fragment = _instance_with(comment).to_fragment(version_date=STAMP)
    assert fragment.validate() == []
    assert "QuestionItem" in _kinds(fragment)


def test_what_only_the_instance_holds_is_left_out() -> None:
    doc = _study()
    source = doc.to_xml()
    xml = doc.to_fragment().to_xml()

    instance_id = re.search(r"<r:ID>([^<]+)</r:ID>", source)
    assert instance_id is not None  # the DDIInstance's own ID comes first
    assert instance_id.group(1) not in xml
    assert "DDIInstance" not in xml
    assert xml.count('<r:String xml:lang="en">My Study</r:String>') == 1  # the study's


@pytest.mark.parametrize(
    "name", ["minimal_instance_3_1.xml", "minimal_instance_3_2.xml"]
)
def test_earlier_ddi_versions_are_refused(name: str) -> None:
    document = ddi.read_ddi(TEST_FIXTURES_DIR / name)
    with pytest.raises(DDIModelError, match="Only DDI 3.3"):
        document.to_fragment()


# ---- Fragments in, fragments out ---------------------------------------------------


def test_a_study_in_one_fragment_splits_like_the_document() -> None:
    doc = _study()
    nested = ddi.DDIFragment.from_items([doc.study_unit], version_date=STAMP)
    assert _kinds(nested) == ["StudyUnit"]

    split = nested.to_fragment(version_date=STAMP)
    assert (
        split.to_colectica_bytes()
        == doc.to_fragment(version_date=STAMP).to_colectica_bytes()
    )


def test_notes_stay_with_their_item() -> None:
    doc = _study()
    nested = ddi.DDIFragment.from_items([doc.study_unit], colectica=False)
    (fragment_element,) = nested.iter_fragments()
    note = fromstring(
        f'<r:Note xmlns:r="{R}">'
        "<r:Relationship><r:RelatedToReference><r:Agency>ca.statcan</r:Agency>"
        f"<r:ID>{doc.study_unit.identifier}</r:ID><r:Version>1</r:Version>"
        "<r:TypeOfObject>StudyUnit</r:TypeOfObject></r:RelatedToReference>"
        "</r:Relationship><r:NoteContent><r:Content>Checked</r:Content>"
        "</r:NoteContent></r:Note>"
    )
    fragment_element.append(note)

    split = nested.to_fragment(colectica=False)
    first = next(iter(split.iter_fragments()))
    assert [child.tag.rpartition("}")[2] for child in first] == ["StudyUnit", "Note"]
    assert split.validate() == []


@pytest.mark.parametrize(
    ("content", "holds"),
    [
        ([f'<r:Note xmlns:r="{R}"/>'], "Note"),
        ([f'<r:Note xmlns:r="{R}"/>'] * 2, "Note, Note"),
        ([], "nothing"),
    ],
)
def test_a_fragment_with_no_item_is_refused(content: list[str], holds: str) -> None:
    fragment = ddi.DDIFragment.create()
    fragment.add_fragment([fromstring(xml) for xml in content])
    with pytest.raises(DDIModelError) as raised:
        fragment.to_fragment()
    assert str(raised.value) == f"A fragment holds {holds} and no item to convert."


def test_a_fragment_holding_two_items_gives_each_its_own() -> None:
    doc = _study()
    (question,) = doc.questions
    (variable,) = doc.variables
    crowded = ddi.DDIFragment.create()
    crowded.add_fragment([question.to_xml(), variable.to_xml()])

    split = crowded.to_fragment(colectica=False)
    assert _kinds(split) == ["QuestionItem", "Variable"]
    assert split.validate() == []


def test_a_fragment_keeps_its_top_level_reference() -> None:
    doc = _study()
    (question,) = doc.questions
    nested = ddi.DDIFragment.from_items([doc.study_unit], top_level=question)

    top = nested.to_fragment().get_top_level_reference()
    assert top is not None and top.identifier == question.identifier


@pytest.mark.parametrize("path", COLECTICA_EXPORTS, ids=lambda p: p.name)
def test_a_colectica_export_comes_back_byte_for_byte(path: Path) -> None:
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    out = ddi.open_fragment(path).to_fragment().to_colectica_bytes(bom=bom)
    if path.name == "pets_defects.ddi33.xml":
        # Its attributes are out of schema order on purpose, and Colectica's
        # layout puts them back: the same as laying the export out afresh.
        relaid = ddi.write_ddi(ddi.open_fragment(path), layout="colectica", bom=bom)
        assert out == relaid != raw
        return
    assert out == raw


def test_converting_twice_changes_nothing() -> None:
    once = _study().to_fragment(version_date=STAMP)
    assert once.to_fragment(version_date=STAMP).to_colectica_bytes() == (
        once.to_colectica_bytes()
    )


# ---- Real documents ----------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        EXAMPLES_DIR / "example_instance.xml",
        TEST_FIXTURES_DIR / "instances" / "example_instance.xml",
        TEST_FIXTURES_DIR / "instances" / "quality_of_life_instance.xml",
    ],
    ids=lambda p: p.name,
)
def test_real_instances_convert_to_valid_fragments(path: Path) -> None:
    document = ddi.read_ddi(path)
    fragment = document.to_fragment(version_date=STAMP)

    assert fragment.validate() == []
    kept = Counter((p.tag, *_identity(p)) for p in _payloads(fragment))
    assert set(kept) == set(_item_identities(document.root))
    assert max(kept.values()) == 1


def _item_fixtures() -> list[Path]:
    return [
        path
        for path in sorted((TEST_FIXTURES_DIR / "models").glob("*.xml"))
        if not path.name.endswith(".golden.xml")
        and fromstring(path.read_bytes()).tag in FRAGMENT_REFERENCES
    ]


@pytest.mark.parametrize("path", _item_fixtures(), ids=lambda p: p.stem)
def test_every_kind_of_nested_item_splits_into_valid_fragments(path: Path) -> None:
    """One fixture per item type: each reference the table writes is valid there."""
    item = fromstring(path.read_bytes())
    nested = ddi.DDIFragment.from_items([item], colectica=False)
    valid_before = nested.validate() == []

    split = nested.to_fragment(colectica=False)

    if valid_before:
        assert split.validate() == []
    assert set(Counter((p.tag, *_identity(p)) for p in _payloads(split))) == set(
        _item_identities(item)
    )


# ---- from_items() says what it takes ------------------------------------------------


def test_from_items_refuses_a_document_and_names_the_way_to_convert_it() -> None:
    doc = _study()
    (question,) = doc.questions
    for items in ([doc, question], doc):
        with pytest.raises(TypeError) as raised:
            ddi.DDIFragment.from_items(items)  # type: ignore[arg-type]
        assert str(raised.value) == (
            "from_items() takes items (a QuestionItem, a Variable, a StudyUnit...), "
            "not a Document. For the whole document, one item per fragment, use "
            "doc.to_fragment(); to choose items, pass them, such as "
            "[doc.study_unit] or [*doc.questions, *doc.variables]."
        )


@pytest.mark.parametrize("kind", ["DDIDocument", "DDIFragment"])
def test_from_items_refuses_the_xml_level_wrappers(kind: str) -> None:
    doc = _study()
    wrapper = doc.inner if kind == "DDIDocument" else doc.to_fragment()
    with pytest.raises(TypeError) as raised:
        ddi.DDIFragment.from_items([wrapper])  # type: ignore[list-item]
    assert str(raised.value) == (
        "from_items() takes items (a QuestionItem, a Variable, a StudyUnit...), "
        f"not a {kind}. For the whole document, one item per fragment, use its "
        "to_fragment()."
    )


def test_from_items_wants_a_list_even_of_one_item() -> None:
    (question,) = _study().questions
    with pytest.raises(TypeError) as raised:
        ddi.DDIFragment.from_items(question)  # type: ignore[arg-type]
    assert str(raised.value) == (
        "from_items() takes a list of items; got one QuestionItem. Pass [item]."
    )


def test_from_items_refuses_anything_else_by_type() -> None:
    with pytest.raises(TypeError) as raised:
        ddi.DDIFragment.from_items(["QuestionItem"])  # type: ignore[list-item]
    assert str(raised.value) == (
        "from_items() takes items (a QuestionItem, a Variable, a StudyUnit...) "
        "or their XML elements, not str."
    )


def test_from_items_still_takes_items_and_elements() -> None:
    doc = _study()
    (question,) = doc.questions
    (variable,) = doc.variables
    fragment = ddi.DDIFragment.from_items([question, variable.to_xml()])
    assert _kinds(fragment) == ["QuestionItem", "Variable"]
    assert fragment.validate() == []


# ---- The command and the operation -------------------------------------------------


def test_the_operation_returns_colectica_bytes() -> None:
    data = _study().to_xml().encode("utf-8")
    out = operations.to_fragment_source(data, version_date=STAMP)
    assert out.startswith(b"\xef\xbb\xbf<?xml")
    assert ddi.DDIFragment.from_xml(out).validate() == []
    plain = operations.to_fragment_source(data, colectica=False)
    assert b"isUniversallyUnique" not in plain


def test_the_command_writes_a_file(tmp_path: Path) -> None:
    source = tmp_path / "study.xml"
    _study().save(source)
    target = tmp_path / "study.ddi33.xml"

    assert (
        cli.main(
            ["to-fragment", str(source), "-o", str(target), "--version-date", STAMP]
        )
        == 0
    )
    fragment = ddi.open_fragment(target)
    assert fragment.validate() == []
    assert f'versionDate="{STAMP}"' in target.read_text(encoding="utf-8-sig")


def test_the_command_writes_to_stdout(tmp_path: Path, capsysbinary) -> None:
    source = tmp_path / "study.xml"
    _study().save(source)
    assert cli.main(["to-fragment", str(source), "--no-colectica-attributes"]) == 0
    out = capsysbinary.readouterr().out
    assert b"<ddi:FragmentInstance" in out
    assert b"isUniversallyUnique" not in out


def test_the_command_converts_several_files_into_a_folder(tmp_path: Path) -> None:
    sources = []
    for name in ("a", "b"):
        path = tmp_path / f"{name}.xml"
        _study().save(path)
        sources.append(str(path))
    folder = tmp_path / "out"
    folder.mkdir()

    assert cli.main(["to-fragment", *sources, "-o", str(folder)]) == 0
    assert sorted(p.name for p in folder.iterdir()) == ["a.xml", "b.xml"]


def test_the_command_reports_an_earlier_version_in_one_line(capsys) -> None:
    path = TEST_FIXTURES_DIR / "minimal_instance_3_2.xml"
    assert cli.main(["to-fragment", str(path)]) == 1
    err = capsys.readouterr().err.strip()
    assert err.startswith("Error: Only DDI 3.3") and "\n" not in err


def test_the_command_validates_first_when_asked(capsys) -> None:
    path = SAMPLES_DIR / "invalid_instance_missing_id.xml"
    assert cli.main(["to-fragment", str(path), "--validate", "-o", "-"]) == 1
    # The issues are the report, as `ddi validate` prints it; no fragment.
    out = capsys.readouterr().out
    assert "Missing required identification" in out
    assert "FragmentInstance" not in out


def test_the_command_reads_stdin(monkeypatch, capsysbinary) -> None:
    data = _study().to_xml().encode("utf-8")

    class _Stdin:
        buffer = io.BytesIO(data)

    monkeypatch.setattr(cli.sys, "stdin", _Stdin())
    assert cli.main(["to-fragment"]) == 0
    assert b"<ddi:FragmentInstance" in capsysbinary.readouterr().out


def test_the_command_is_listed_in_help(capsys) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    assert "to-fragment" in capsys.readouterr().out


def test_the_documented_example_runs(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    doc = ddi.new_study(title="My Survey", agency="example.org")
    question = doc.add_question(text="How old are you?", label="Age")
    doc.add_variable(name="age", question=question, label="Age")
    doc.to_fragment().save("my-survey-fragment.xml")
    assert json.loads(json.dumps(ddi.open_fragment("my-survey-fragment.xml").to_dict()))
