"""Split DDI 3.3 items into one item per ``<Fragment>``, as repositories send them.

A ``DDIInstance`` nests its items: a study holds its data collection, which
holds its question scheme, which holds its questions. A ``FragmentInstance``
carries each item a ``ddi:Fragment`` may hold in a fragment of its own, and
an item that held another holds a reference to it instead. The schema says
which reference: wherever an item may sit inside another, the same
``xs:choice`` offers a reference to it (``d:QuestionItem`` or
``d:QuestionItemReference``), and ``FRAGMENT_REFERENCES`` is that table,
generated from the XSD. Replacing in place keeps the parent valid: the
reference is allowed exactly where the item was.

Everything here works on copies of the XML: the source document is never
changed. `ddi_l.document` builds the ``DDIFragment`` from what this returns.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field

from ._etree import Element, create_element
from .exceptions import DDIModelError, DuplicateIdentifierError
from .models._generated.fragment_references import FRAGMENT_REFERENCES
from .models.base import clone_element, qn

__all__ = ["instance_items", "split_fragments"]

REUSABLE_NS = "ddi:reusable:3_3"
_IDENTIFICATION = ("Agency", "ID", "Version")


def _local(tag: str) -> str:
    return tag.rpartition("}")[2]


def instance_items(root: Element) -> list[Element]:
    """The items directly inside a ``DDIInstance``: studies, groups, packages.

    These become the top-level items of the fragment. What else the instance
    holds (its own identification and citation, translation information,
    notes, references to items elsewhere) has no place in a
    ``FragmentInstance`` and is left out.
    """
    return [
        child
        for child in root
        if isinstance(child.tag, str) and child.tag in FRAGMENT_REFERENCES
    ]


def _identification(item: Element) -> tuple[str, str, str]:
    """``(agency, id, version)`` of ``item``, which DDI 3.3 requires of every item.

    Raises:
        DDIModelError: If one of them is missing or empty: the item could not
            be referenced, so it cannot move to a fragment of its own.
    """
    values = [
        (item.findtext(qn(REUSABLE_NS, name)) or "").strip() for name in _IDENTIFICATION
    ]
    missing = [
        name for name, value in zip(_IDENTIFICATION, values, strict=True) if not value
    ]
    if missing:
        known = ", ".join(
            f"{name} {value!r}"
            for name, value in zip(_IDENTIFICATION, values, strict=True)
            if value
        )
        raise DDIModelError(
            f"A {_local(item.tag)} has no r:{' or r:'.join(missing)}"
            f"{f' ({known})' if known else ''}, so it cannot be referenced from "
            "another fragment. Give it one before converting."
        )
    agency, identifier, version = values
    return agency, identifier, version


def _reference_to(item: Element) -> Element:
    """The reference the schema puts in ``item``'s place: Agency, ID, Version, type."""
    reference = create_element(FRAGMENT_REFERENCES[item.tag])
    for name, value in zip(_IDENTIFICATION, _identification(item), strict=True):
        child = create_element(qn(REUSABLE_NS, name))
        child.text = value
        reference.append(child)
    kind = create_element(qn(REUSABLE_NS, "TypeOfObject"))
    kind.text = _local(item.tag)
    reference.append(kind)
    return reference


def _fingerprint(element: Element) -> tuple[object, ...]:
    """``element`` compared as content: layout whitespace and comments ignored."""
    children = tuple(
        _fingerprint(child) for child in element if isinstance(child.tag, str)
    )
    return (
        element.tag,
        tuple(sorted(element.attrib.items())),
        (element.text or "").strip(),
        (element.tail or "").strip(),
        children,
    )


@dataclass
class _Splitter:
    """Collects the fragments' content, each item once, in document order."""

    fragments: list[list[Element]] = field(default_factory=list)
    _seen: dict[tuple[str, str, str], tuple[object, ...]] = field(default_factory=dict)

    def add(self, item: Element, extras: Sequence[Element] = ()) -> None:
        """Add ``item`` (already a copy) and, after it, every item nested in it."""
        nested = list(self._detach_nested(item))
        identity = _identification(item)
        content = _fingerprint(item)
        known = self._seen.get(identity)
        if known is None:
            self._seen[identity] = content
            self.fragments.append([item, *extras])
        elif known != content:
            agency, identifier, version = identity
            raise DuplicateIdentifierError(
                f"Two different items are both {agency}:{identifier} version "
                f"{version} ({_local(item.tag)}). A fragment holds each item "
                "once, so they need different identifiers or versions."
            )
        for child in nested:
            self.add(child)

    def _detach_nested(self, parent: Element) -> Iterator[Element]:
        """Replace each item inside ``parent`` with a reference, and yield it.

        Looks through elements that are not items (a wrapper, a choice
        group's container) but stops at an item: what that item holds is
        detached when it is added in turn.
        """
        for index, child in enumerate(list(parent)):
            if not isinstance(child.tag, str):
                continue
            if child.tag in FRAGMENT_REFERENCES:
                # Whitespace needs no care: a fragment is written in
                # Colectica's layout, which lays out every element afresh.
                parent.remove(child)
                parent.insert(index, _reference_to(child))
                yield child
            else:
                yield from self._detach_nested(child)


def split_fragments(
    fragments: Iterable[Sequence[Element]],
) -> list[list[Element]]:
    """Split each fragment's item, so every nested item gets a fragment of its own.

    Args:
        fragments: The content of each fragment: one item, then anything that
            travels with it (``r:Note``). For a ``DDIInstance``, each of its
            `instance_items` on its own.

    Returns:
        The content of each fragment to write, in document order: an item
        comes before the items it held, and each one appears once. The
        elements are copies; the source is not changed.

    Raises:
        DDIModelError: If an item has no Agency, ID or Version, or a
            fragment holds no item.
        DuplicateIdentifierError: If two different items share an Agency,
            ID and Version. The same item written twice is kept once.
    """
    splitter = _Splitter()
    for content in fragments:
        elements = [element for element in content if isinstance(element.tag, str)]
        items = [element for element in elements if element.tag in FRAGMENT_REFERENCES]
        if not items:
            names = ", ".join(_local(element.tag) for element in elements) or "nothing"
            raise DDIModelError(f"A fragment holds {names} and no item to convert.")
        # The schema allows one item per fragment; should a fragment hold
        # more, each still gets one of its own, and the notes stay with the
        # first.
        first, *others = items
        extras = [
            clone_element(e) for e in elements if e.tag not in FRAGMENT_REFERENCES
        ]
        splitter.add(clone_element(first), extras)
        for item in others:
            splitter.add(clone_element(item))
    return splitter.fragments
