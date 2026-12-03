"""Public and private names follow the project's naming conventions.

The conventions, in full, are in ``docs/quality.en.md`` ("Naming
conventions"). In short, three tiers:

* **Public API**: a name listed in ``__all__`` of a public module (one with no
  underscore-prefixed segment in its dotted path). Documented, and changed only
  with a release note.
* **Package-internal**: any name in a private module (``ddi_l/_x.py``,
  ``ddi_l/pkg/_x.py``), and a name without a leading underscore that a public
  module does not list in ``__all__`` but that another ddi_l module imports.
  Shared between ddi_l modules; no stability promise.
* **Module-private**: a name with a leading underscore. Used only by the
  module that defines it; tests may reach in, other ddi_l modules may not.

These tests read the source with ``ast``, so they check every module whatever
extras are installed.
"""

from __future__ import annotations

import ast
import importlib
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT_ROOT / "src"
PACKAGE_ROOT = SOURCE_ROOT / "ddi_l"
TESTS_ROOT = PROJECT_ROOT / "tests"

# Generated from the XSD (never hand-edited) and packaged sample scripts.
_EXCLUDED_PACKAGES = ("ddi_l.models._generated", "ddi_l.examples")
# Optional extras: importing these needs the extra installed.
_OPTIONAL_IMPORTS = {
    "ddi_l.server": "litestar",
    "ddi_l.spec._smt": "z3",
}
_MODULE_FILE_NAME = re.compile(r"^_?[a-z][a-z0-9_]*$")
_TEST_FILE_NAME = re.compile(r"^(test_[a-z0-9_]+|conftest|__init__)\.py$")
_API_DIRECTIVE = re.compile(r"^:::\s*(ddi_l[\w.]*)", re.MULTILINE)


def _is_private_segment(segment: str) -> bool:
    return segment.startswith("_") and not segment.startswith("__")


def _is_private_name(name: str) -> bool:
    """A single leading underscore: ``_x``, not ``__x__``."""
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


@dataclass
class _Module:
    """What the conventions need to know about one source module."""

    name: str
    path: Path
    tree: ast.Module
    all_names: list[str] | None = None
    all_is_static: bool = True
    definitions: dict[str, int] = field(default_factory=dict)

    @property
    def is_package(self) -> bool:
        return self.path.name == "__init__.py"

    @property
    def is_public(self) -> bool:
        return not any(_is_private_segment(part) for part in self.name.split("."))


def _top_level(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    """Module-level statements, looking inside ``if``/``try`` blocks."""
    for node in body:
        if isinstance(node, ast.If):
            yield from _top_level(node.body)
            yield from _top_level(node.orelse)
        elif isinstance(node, ast.Try):
            for block in (node.body, node.orelse, node.finalbody):
                yield from _top_level(block)
            for handler in node.handlers:
                yield from _top_level(handler.body)
        else:
            yield node


def _module_name(path: Path) -> str:
    parts = list(path.relative_to(SOURCE_ROOT).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _parse(path: Path) -> _Module:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    module = _Module(_module_name(path), path, tree)
    for node in _top_level(tree.body):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            module.definitions.setdefault(node.name, node.lineno)
            continue
        targets: list[ast.expr] = []
        value: ast.expr | None = None
        if isinstance(node, ast.Assign):
            targets, value = list(node.targets), node.value
        elif isinstance(node, ast.AnnAssign):
            targets, value = [node.target], node.value
        for target in targets:
            if not isinstance(target, ast.Name) or target.id != "__all__":
                continue
            try:
                names = ast.literal_eval(value) if value is not None else None
            except ValueError:
                module.all_is_static = False
                continue
            module.all_names = list(names) if names is not None else None
    return module


@cache
def _modules() -> dict[str, _Module]:
    modules = {}
    for path in sorted(PACKAGE_ROOT.rglob("*.py")):
        name = _module_name(path)
        if name.startswith(_EXCLUDED_PACKAGES):
            continue
        modules[name] = _parse(path)
    return modules


def _resolve(module: _Module, node: ast.ImportFrom) -> str:
    """The absolute module an ``ImportFrom`` reads from."""
    if not node.level:
        return node.module or ""
    package = module.name.split(".")
    if not module.is_package:
        package.pop()
    if node.level > 1:
        package = package[: len(package) - (node.level - 1)]
    return ".".join([*package, *([node.module] if node.module else [])])


def _is_submodule(name: str) -> bool:
    candidate = PACKAGE_ROOT.parent.joinpath(*name.split("."))
    return candidate.with_suffix(".py").exists() or (candidate / "__init__.py").exists()


@dataclass(frozen=True)
class _Use:
    """One ddi_l module using a name that another ddi_l module defines."""

    user: str
    line: int
    source: str
    name: str


@cache
def _cross_module_uses() -> tuple[_Use, ...]:
    """Every ``from ddi_l.x import y`` and ``x.y`` across ddi_l modules."""
    uses: list[_Use] = []
    modules = _modules()
    for module in modules.values():
        aliases: dict[str, str] = {}
        for node in ast.walk(module.tree):
            if isinstance(node, ast.ImportFrom):
                source = _resolve(module, node)
                if not source.startswith("ddi_l"):
                    continue
                for alias in node.names:
                    target = f"{source}.{alias.name}"
                    if _is_submodule(target):
                        aliases[alias.asname or alias.name] = target
                    elif source != module.name:
                        uses.append(_Use(module.name, node.lineno, source, alias.name))
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith("ddi_l") and alias.asname:
                        aliases[alias.asname] = alias.name
        for node in ast.walk(module.tree):
            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id in aliases
                and not _is_submodule(f"{aliases[node.value.id]}.{node.attr}")
            ):
                source = aliases[node.value.id]
                if source != module.name:
                    uses.append(_Use(module.name, node.lineno, source, node.attr))
    return tuple(uses)


def _public_modules() -> list[_Module]:
    return [module for module in _modules().values() if module.is_public]


def _describe(module: _Module, line: int) -> str:
    return f"{module.path.relative_to(PROJECT_ROOT)}:{line}"


# ---- Files -----------------------------------------------------------------------


def test_module_files_are_snake_case() -> None:
    """``name.py`` or ``_name.py``, lower case: no CamelCase or hyphens."""
    offenders = [
        str(path.relative_to(PROJECT_ROOT))
        for path in PACKAGE_ROOT.rglob("*.py")
        if path.stem != "__init__" and not _MODULE_FILE_NAME.match(path.stem)
    ]
    assert offenders == []


def test_test_files_are_named_for_discovery() -> None:
    """Top-level test files start ``test_``; helpers live in ``tests/helpers``."""
    offenders = [
        path.name
        for path in TESTS_ROOT.glob("*.py")
        if not _TEST_FILE_NAME.match(path.name)
    ]
    assert offenders == []
    helpers = [
        path.name
        for path in (TESTS_ROOT / "helpers").glob("*.py")
        if path.name.startswith("test_")
    ]
    assert helpers == [], "a helper named test_* is collected as a test module"


def test_api_reference_documents_public_modules_only() -> None:
    """``::: ddi_l.x`` directives never name a private module or name."""
    offenders = []
    for page in (PROJECT_ROOT / "docs").rglob("*.md"):
        for match in _API_DIRECTIVE.finditer(page.read_text(encoding="utf-8")):
            dotted = match.group(1)
            if any(_is_private_segment(part) for part in dotted.split(".")):
                offenders.append(f"{page.relative_to(PROJECT_ROOT)}: {dotted}")
    assert offenders == []


# ---- __all__ ---------------------------------------------------------------------


def test_public_modules_declare_a_static_all() -> None:
    """A public module that defines anything public says which names are API."""
    offenders = []
    for module in _public_modules():
        public = [name for name in module.definitions if not _is_private_name(name)]
        if module.all_names is None and (public or not module.all_is_static):
            offenders.append(f"{module.name}: no static __all__ (defines {public})")
    assert offenders == []


@pytest.mark.parametrize("module", _modules().values(), ids=lambda module: module.name)
def test_all_lists_unique_underscore_free_names(module: _Module) -> None:
    """``__all__`` names no ``_x`` (dunders such as ``__version__`` are fine)."""
    if module.all_names is None:
        return
    assert len(module.all_names) == len(set(module.all_names)), "duplicates"
    assert [name for name in module.all_names if _is_private_name(name)] == []


@pytest.mark.parametrize("module", _public_modules(), ids=lambda module: module.name)
def test_all_names_exist(module: _Module) -> None:
    """Every name ``__all__`` promises can be imported from the module."""
    if not module.all_names:
        return
    for prefix, needs in _OPTIONAL_IMPORTS.items():
        if module.name.startswith(prefix):
            pytest.importorskip(needs)
    imported = importlib.import_module(module.name)
    missing = [name for name in module.all_names if not hasattr(imported, name)]
    assert missing == []


def test_public_definitions_are_exported_shared_or_underscored() -> None:
    """In a public module, ``def f`` / ``class C`` without ``_`` is never accidental.

    It is listed in ``__all__`` (public API), or another ddi_l module imports
    it (package-internal). Anything else is module-private and is spelt
    ``_f``.
    """
    used = {(use.source, use.name) for use in _cross_module_uses()}
    offenders = []
    for module in _public_modules():
        exported = set(module.all_names or ())
        for name, line in module.definitions.items():
            if name.startswith("_") or name in exported:
                continue
            if (module.name, name) not in used:
                offenders.append(
                    f"{_describe(module, line)} {name}: add it to __all__ or "
                    f"rename it _{name}"
                )
    assert offenders == []


# ---- Module-private names ----------------------------------------------------------


def test_no_module_uses_another_modules_private_names() -> None:
    """``_x`` is private to its module: siblings import a name without ``_``.

    A helper two modules share lives in a private module (whose own leading
    underscore marks it internal) or drops the underscore; it is not reached
    for across modules.
    """
    modules = _modules()
    offenders = [
        f"{_describe(modules[use.user], use.line)} uses {use.source}.{use.name}"
        for use in _cross_module_uses()
        if _is_private_name(use.name)
    ]
    assert offenders == []
