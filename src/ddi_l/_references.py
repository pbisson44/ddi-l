"""Find, and take out, the references that point at an item.

`ddi_l.document` uses this before removing an item: a reference left
pointing at an item that is gone is a dangling reference, which
``ddi.reference.integrity`` reports and other tools cannot resolve. So
``remove()`` first asks which items still refer to what it is about to
remove, and then refuses, keeps the references, or takes them out.

References live in two forms. A typed model holds a `Reference` (a
variable's ``question_references``, a code's ``category``); content a model
keeps without mapping it holds the XML (``other_elements``). Both are read
here, and an item's own references are told apart from those of the items it
contains, so each reference is reported against the innermost item holding it.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from typing import Any, cast

from ._etree import Element
from .models.base import Reference, qn

__all__ = [
    "REFERENCE_MODES",
    "Identity",
    "ReferenceHit",
    "child_hit",
    "element_hits",
    "identity_of",
    "is_identified",
    "model_hits",
    "nested_items",
]

#: What ``remove()`` does with references to the item: refuse to remove it,
#: keep them (leaving them dangling), or remove them too.
REFERENCE_MODES = ("refuse", "keep", "remove")

_REUSABLE = "ddi:reusable:3_3"
_LATE_BOUND = ("true", "1")


@dataclass(frozen=True)
class Identity:
    """An item's identification; ``None`` fields match anything."""

    identifier: str
    agency: str | None = None
    version: str | None = None

    @classmethod
    def parse(cls, value: str) -> Identity:
        """``urn:ddi:agency:id:version`` or a bare identifier.

        Raises:
            ValueError: If ``value`` is empty or a URN without an identifier.
        """
        text = value.strip()
        if text.lower().startswith("urn:ddi:"):
            parts = text.split(":")
            if len(parts) < 4 or not parts[3]:
                raise ValueError(
                    f"{value!r} is not a DDI URN (urn:ddi:agency:id:version)."
                )
            return cls(
                identifier=parts[3],
                agency=parts[2] or None,
                version=":".join(parts[4:]) or None,
            )
        if not text:
            raise ValueError("An item is named by its identifier or URN; got ''.")
        return cls(identifier=text)

    def covers(
        self,
        agency: str | None,
        identifier: str | None,
        version: str | None,
        *,
        late_bound: bool = False,
    ) -> bool:
        """Whether a reference with this identification points at this item.

        A late-bound reference means "the latest version", so it points at
        the item whatever version it names.
        """
        if identifier != self.identifier:
            return False
        if self.agency and agency and agency != self.agency:
            return False
        return late_bound or not (self.version and version and version != self.version)


def identity_of(item: object) -> Identity | None:
    """The identity of a model item, or ``None`` when it has no identifier."""
    identifier = getattr(item, "identifier", None)
    if not identifier:
        return None
    return Identity(
        identifier=identifier,
        agency=getattr(item, "agency", None),
        version=getattr(item, "version", None),
    )


def is_identified(value: object) -> bool:
    """A model item with an identifier (not a reference, not a value wrapper)."""
    return (
        dataclasses.is_dataclass(value)
        and not isinstance(value, (type, Reference))
        and hasattr(value, "identifier")
    )


def _children(node: object) -> Iterator[object]:
    """The values of ``node``'s fields, with lists flattened."""
    for spec in dataclasses.fields(cast(Any, node)):
        value = getattr(node, spec.name, None)
        if isinstance(value, list):
            yield from value
        else:
            yield value


def nested_items(item: object) -> list[object]:
    """Every identified item inside ``item``, at any depth (not ``item``)."""
    found: list[object] = []
    pending = [child for child in _children(item) if dataclasses.is_dataclass(child)]
    seen: set[int] = set()
    while pending:
        node = pending.pop()
        if id(node) in seen or isinstance(node, (type, Reference)):
            continue
        seen.add(id(node))
        if is_identified(node):
            found.append(node)
        pending.extend(c for c in _children(node) if dataclasses.is_dataclass(c))
    return found


@dataclass
class ReferenceHit:
    """One reference to a removed item, and how to take it out or put it back."""

    holder: object
    take_out: Callable[[], None]
    put_back: Callable[[], None]


def _covered(targets: Iterable[Identity], reference: Reference) -> bool:
    agency, identifier, version = (
        reference.agency,
        reference.identifier,
        reference.version,
    )
    if not identifier and reference.urn:
        parsed = Identity.parse(reference.urn)
        agency, identifier, version = parsed.agency, parsed.identifier, parsed.version
    late = (reference.other_attributes.get("lateBound") or "").lower() in _LATE_BOUND
    return any(t.covers(agency, identifier, version, late_bound=late) for t in targets)


def _position(values: list, entry: object) -> int:
    """Where ``entry`` itself is in ``values`` (an equal entry is another one)."""
    return next(i for i, value in enumerate(values) if value is entry)


def _list_hit(holder: object, values: list, entry: object) -> ReferenceHit:
    index = _position(values, entry)

    def take_out() -> None:
        del values[_position(values, entry)]

    return ReferenceHit(holder, take_out, lambda: values.insert(index, entry))


def _field_hit(holder: object, node: object, name: str) -> ReferenceHit:
    old = getattr(node, name)
    return ReferenceHit(
        holder,
        lambda: setattr(node, name, None),
        lambda: setattr(node, name, old),
    )


def model_hits(holder: object, targets: Iterable[Identity]) -> list[ReferenceHit]:
    """The references ``holder`` itself holds to ``targets``.

    Walks ``holder``'s fields and the value objects inside them (a variable's
    representation, say) but not the items it contains: those are holders in
    their own right.
    """
    wanted = list(targets)
    hits: list[ReferenceHit] = []
    pending: list[object] = [holder]
    seen: set[int] = set()
    while pending:
        node = pending.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        for spec in dataclasses.fields(cast(Any, node)):
            value = getattr(node, spec.name, None)
            entries = value if isinstance(value, list) else [value]
            for entry in entries:
                if isinstance(entry, Reference):
                    if _covered(wanted, entry):
                        hits.append(
                            _list_hit(holder, value, entry)
                            if isinstance(value, list)
                            else _field_hit(holder, node, spec.name)
                        )
                elif isinstance(entry, Element) or _is_element(entry):
                    element = cast(Element, entry)
                    hits.extend(element_hits(holder, element, wanted, owner=value))
                elif (
                    dataclasses.is_dataclass(entry)
                    and not isinstance(entry, type)
                    and not is_identified(entry)
                ):
                    pending.append(entry)
    return hits


def _is_element(value: object) -> bool:
    return hasattr(value, "tag") and hasattr(value, "iter") and hasattr(value, "find")


def _element_identity(element: Element) -> tuple[str | None, str | None, str | None]:
    def text(name: str) -> str | None:
        found = element.findtext(qn(_REUSABLE, name))
        return found.strip() if found else None

    identifier = text("ID")
    if identifier:
        return text("Agency"), identifier, text("Version")
    urn = text("URN")
    if urn and urn.lower().startswith("urn:ddi:"):
        parsed = Identity.parse(urn)
        return parsed.agency, parsed.identifier, parsed.version
    return None, None, None


def _is_reference(element: Element) -> bool:
    """A DDI reference: ``r:ReferenceType`` always has an ``r:TypeOfObject``."""
    return element.find(qn(_REUSABLE, "TypeOfObject")) is not None


def _points_at(element: Element, targets: list[Identity]) -> bool:
    if not isinstance(element.tag, str) or not _is_reference(element):
        return False
    agency, identifier, version = _element_identity(element)
    late = (element.get("lateBound") or "").lower() in _LATE_BOUND
    return any(t.covers(agency, identifier, version, late_bound=late) for t in targets)


def element_hits(
    holder: object,
    root: Element,
    targets: Iterable[Identity],
    *,
    owner: object = None,
) -> list[ReferenceHit]:
    """The references to ``targets`` in the XML under ``root``.

    ``owner`` is the list ``root`` sits in when the model keeps it there
    (``other_elements``), so a reference that is itself the kept element can
    be taken out of that list.
    """
    wanted = list(targets)
    hits: list[ReferenceHit] = []
    if _points_at(root, wanted):
        if isinstance(owner, list):
            hits.append(_list_hit(holder, owner, root))
        return hits
    for parent in root.iter():
        for index, child in enumerate(list(parent)):
            if _points_at(child, wanted):
                hits.append(_element_hit(holder, parent, child, index))
    return hits


def _element_hit(
    holder: object, parent: Element, child: Element, index: int
) -> ReferenceHit:
    return ReferenceHit(
        holder,
        lambda: parent.remove(child),
        lambda: parent.insert(index, child),
    )


def child_hit(
    holder: object, parent: Element, child: Element, targets: Iterable[Identity]
) -> ReferenceHit | None:
    """A hit for ``child`` of ``parent`` if it is a reference to ``targets``."""
    if not _points_at(child, list(targets)):
        return None
    index = next(i for i, node in enumerate(parent) if node is child)
    return _element_hit(holder, parent, child, index)
