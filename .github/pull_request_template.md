<!-- markdownlint-disable-file MD041 -- sections are pasted into PR bodies, which have their own title -->
<!--
Thanks for contributing. CONTRIBUTING.md covers development setup; this
template is just the context a reviewer needs that a diff cannot show.
-->

## What this changes

<!-- The behaviour that differs after this PR, in a sentence or two. -->

## Why

<!--
The problem being solved. If it fixes an issue, link it (`Fixes #123`).
If the reasoning is subtle, prefer putting it in a code comment where it will
be read again later; this repository leans on comments that explain why.
-->

## Checks

- [ ] `uv run pytest` passes (coverage gate: 93% of lines and branches)
- [ ] New behaviour has tests: unit tests, and a Gherkin scenario in
      `tests/features/` if users would notice it
- [ ] Names are in the right tier: public names in `__all__`, module-private
      names start with `_` (`tests/test_naming_conventions.py`)
- [ ] `uv run python scripts/quality_metrics.py --check` passes, and any
      threshold this PR improved is tightened in `pyproject.toml`
- [ ] `uv run ruff format --check . && uv run ruff check .` passes
- [ ] `uv run mypy src tests` passes
- [ ] Docs updated (both `.en.md` and `.fr.md` if a page changed)
- [ ] `uv run make release-check` passes (only if packaging, schemas, or
      distribution contents changed)

## Notes for the reviewer

<!--
Anything worth flagging: a deliberate trade-off, a follow-up you chose not to
fold in, output you verified by hand, or a golden file that changed and why.
-->
