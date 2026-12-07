"""scripts/release_notes.py writes a GitHub Release's notes from the docs.

The publish workflow releases on a version bump to main, with the section of
docs/release-notes.en.md for that version as the Release's notes. So the
version in pyproject.toml must have its notes, in both languages, before the
bump is merged: these tests fail the pull request instead.
"""

from __future__ import annotations

import importlib.util
import re
import tomllib
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTES = {lang: ROOT / "docs" / f"release-notes.{lang}.md" for lang in ("en", "fr")}

# docs/ is not shipped in the sdist.
pytestmark = pytest.mark.skipif(
    not NOTES["en"].is_file(), reason="docs/ is not shipped in the sdist"
)

SITE = "https://pbisson44.github.io/ddi-l/latest/"

NOTES_TEXT = """# Release notes

## 7.3.0 (unreleased)

- Not out yet.

## 7.2.2

### Fixed

- A fix.

## 7.2.1

- An older fix.
"""


def _script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "release_notes", ROOT / "scripts" / "release_notes.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release_notes = _script()


def _version() -> str:
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def _headings(lang: str) -> list[str]:
    text = NOTES[lang].read_text(encoding="utf-8")
    return re.findall(r"^## (.+?)[ \t]*$", text, re.MULTILINE)


def test_the_section_runs_to_the_next_version() -> None:
    assert release_notes.section(NOTES_TEXT, "7.2.2") == "### Fixed\n\n- A fix."
    assert release_notes.section(NOTES_TEXT, "7.2.1") == "- An older fix."


def test_a_version_is_matched_whole_and_only_once_released() -> None:
    """``7.2`` is not ``7.2.2``, and an unreleased heading is not the notes yet."""
    assert release_notes.section(NOTES_TEXT, "7.2") == ""
    assert release_notes.section(NOTES_TEXT, "7.3.0") == ""
    assert release_notes.notes(NOTES_TEXT, "9.9.9", "o/r") == (
        f"See the [release notes]({SITE}release-notes/) for details.\n"
    )


def test_short_notes_are_the_section_and_a_link_to_the_french_ones() -> None:
    assert release_notes.notes(NOTES_TEXT, "7.2.2", "o/r") == (
        f"### Fixed\n\n- A fix.\n\n---\n\nNotes en français : <{SITE}fr/release-notes/>\n"
    )


@pytest.mark.parametrize(
    ("link", "rewritten"),
    [
        ("](colectica.en.md)", f"]({SITE}colectica/)"),
        (
            "](colectica.en.md#convert-a-study-into-fragments)",
            f"]({SITE}colectica/#convert-a-study-into-fragments)",
        ),
        (
            "](curriculum/module-09-code-lists.en.md)",
            f"]({SITE}curriculum/module-09-code-lists/)",
        ),
        ("](index.en.md)", f"]({SITE})"),
        ("](curriculum/index.en.md#tier-1)", f"]({SITE}curriculum/#tier-1)"),
        ("](#020)", f"]({SITE}release-notes/#020)"),
        (
            "](downloads/ddi-tables-template.zip)",
            f"]({SITE}downloads/ddi-tables-template.zip)",
        ),
        ("](<server.en.md>)", f"](<{SITE}server/>)"),
        ("](https://ddialliance.org/)", "](https://ddialliance.org/)"),
        ("](mailto:someone@example.org)", "](mailto:someone@example.org)"),
    ],
)
def test_links_point_at_the_published_site(link: str, rewritten: str) -> None:
    assert release_notes.absolute_links(f"See [the page]{link}.") == (
        f"See [the page]{rewritten}."
    )


def test_a_reference_definition_is_rewritten_too() -> None:
    assert release_notes.absolute_links("[guide]: validation.en.md#lint") == (
        f"[guide]: {SITE}validation/#lint"
    )


def test_a_link_text_that_spans_lines_keeps_its_target() -> None:
    text = "[Convert a study\ninto fragments](colectica.en.md#convert)"
    assert release_notes.absolute_links(text) == (
        f"[Convert a study\ninto fragments]({SITE}colectica/#convert)"
    )


def test_long_notes_are_cut_at_a_paragraph_and_link_the_whole_page() -> None:
    paragraphs = "\n\n".join(f"- Entry {n} " + "x" * 80 for n in range(100))
    text = f"## 1.0.0\n\n{paragraphs}\n\n## 0.9.0\n"

    cut = release_notes.notes(text, "1.0.0", "owner/repo", limit=2_000)

    assert len(cut) <= 2_000
    assert "- Entry 0 " in cut
    assert "- Entry 99 " not in cut
    assert (
        "[docs/release-notes.en.md](https://github.com/owner/repo/blob/v1.0.0/"
        "docs/release-notes.en.md)"
    ) in cut
    assert cut.endswith(f"Notes en français : <{SITE}fr/release-notes/>\n")
    kept = cut.split("\n\n---\n\n")[0]
    assert kept.endswith("x"), "the cut falls between entries, not inside one"


def test_every_released_version_fits_a_release() -> None:
    text = NOTES["en"].read_text(encoding="utf-8")
    released = [h for h in _headings("en") if re.fullmatch(r"\d+\.\d+\.\d+", h)]
    assert released, "no released version in the English notes"
    for version in released:
        assert len(release_notes.notes(text, version, "o/r")) <= release_notes.LIMIT


@pytest.mark.parametrize("lang", ["en", "fr"])
def test_the_packaged_version_has_released_notes(lang: str) -> None:
    """A version bump must bring its notes, with the heading no longer unreleased.

    Merging a bump to main releases it, and its Release takes this section.
    A heading still reading ``## X.Y.Z (unreleased)`` would release with no
    notes, so the bump's pull request must also turn it into ``## X.Y.Z``.
    """
    version = _version()
    assert version in _headings(lang), (
        f"docs/release-notes.{lang}.md has no '## {version}' heading. "
        "Before the version bump is merged, give the release its notes and "
        "drop '(unreleased)' / '(non publiée)' from its heading."
    )


def test_both_languages_list_the_same_versions() -> None:
    assert _headings("en") == [
        heading.replace("(non publiée)", "(unreleased)") for heading in _headings("fr")
    ]


def test_main_writes_the_notes(capsys: pytest.CaptureFixture[str]) -> None:
    assert release_notes.main([_version(), "o/r"]) == 0
    out = capsys.readouterr().out
    assert out.strip()
    assert not out.startswith("See the [release notes]")
    assert release_notes.main([]) == 2
