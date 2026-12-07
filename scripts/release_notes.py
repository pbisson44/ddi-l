#!/usr/bin/env python3
"""Write a release's notes for its GitHub Release, from the English notes.

    python scripts/release_notes.py VERSION REPOSITORY > release-notes.md

The publish workflow runs this when a version bump on main releases. The
notes are the section of ``docs/release-notes.en.md`` under the heading
``## VERSION``, up to the next version's heading; a heading still marked
``(unreleased)`` does not count. ``REPOSITORY`` is ``owner/name``, for the
link to the whole page when the notes are cut.

A Release is not the docs site, so the notes' links are rewritten for it: a
link to a page (``colectica.en.md#part``), or to a heading of the notes
themselves (``#part``), points at that page on the published site. They end
with a link to the French notes. GitHub refuses a Release body over 125,000
characters; a longer section is cut at a paragraph and ends with a link to
the whole page.

tests/test_release_notes.py covers this, and checks that every released
version has a section in both languages.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

#: GitHub's limit on a Release body, in characters.
LIMIT = 125_000

ROOT = Path(__file__).resolve().parents[1]
NOTES = ROOT / "docs" / "release-notes.en.md"

#: The published site, which serves the newest release (deploy-docs.yml).
SITE = "https://pbisson44.github.io/ddi-l/latest/"

#: The line that starts the next version's section.
_NEXT_VERSION = re.compile(r"^## [0-9]", re.MULTILINE)

# A Markdown link's target: inline (`](target)`) or a reference definition
# (`[name]: target`). The target is a page, a page and a heading, or a heading
# of this page.
_LINK = re.compile(r"(?P<lead>\]\(\s*<?|^\[[^\]\n]+\]:\s*)(?P<target>[^\s()<>]+)", re.M)
_ABSOLUTE = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)
_PAGE = re.compile(r"^(?P<path>.*?)\.(?:en|fr)\.md(?P<fragment>#.*)?$")


def section(notes: str, version: str) -> str:
    """Return the body of ``version``'s section, without its heading, or ``""``.

    Only a heading that is the version alone counts: ``## 0.3.0 (unreleased)``
    is not yet the notes of 0.3.0.
    """
    heading = re.search(rf"^## {re.escape(version)}[ \t]*$", notes, re.MULTILINE)
    if heading is None:
        return ""
    rest = notes[heading.end() :]
    following = _NEXT_VERSION.search(rest)
    return (rest[: following.start()] if following else rest).strip("\n")


def _site_url(target: str) -> str:
    """Return where ``target``, a link on the release-notes page, points on the site."""
    if target.startswith("#"):
        return f"{SITE}release-notes/{target}"
    page = _PAGE.match(target)
    if page is None:
        return SITE + target
    path = page.group("path")
    if path == "index":
        path = ""
    elif path.endswith("/index"):
        path = path[: -len("index")]
    else:
        path += "/"
    return SITE + path + (page.group("fragment") or "")


def absolute_links(text: str) -> str:
    """Point every relative link in ``text`` at the published site."""

    def replace(match: re.Match[str]) -> str:
        target = match.group("target")
        if _ABSOLUTE.match(target):
            return match.group(0)
        return match.group("lead") + _site_url(target)

    return _LINK.sub(replace, text)


def notes(text: str, version: str, repository: str, limit: int = LIMIT) -> str:
    """Return the Release notes for ``version``, at most ``limit`` characters long."""
    body = section(text, version)
    if not body:
        return f"See the [release notes]({SITE}release-notes/) for details.\n"
    body = absolute_links(body)
    french = f"Notes en français : <{SITE}fr/release-notes/>\n"
    footer = f"\n\n---\n\n{french}"
    if len(body) + len(footer) <= limit:
        return body + footer
    footer = (
        "\n\n---\n\nThese notes are cut to fit a GitHub release. The full notes "
        f"are in [docs/release-notes.en.md](https://github.com/{repository}/blob/"
        f"v{version}/docs/release-notes.en.md).\n\n{french}"
    )
    room = limit - len(footer)
    cut = body.rfind("\n\n", 0, room)
    return body[: cut if cut > 0 else room].rstrip() + footer


def main(argv: list[str]) -> int:
    """Print the notes for ``argv[0]`` (the version) of ``argv[1]`` (the repository)."""
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    version, repository = argv
    text = NOTES.read_text(encoding="utf-8")
    if not section(text, version):
        print(
            f"No '## {version}' section in {NOTES.relative_to(ROOT)}; the Release "
            "links to the notes instead.",
            file=sys.stderr,
        )
    sys.stdout.write(notes(text, version, repository))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
