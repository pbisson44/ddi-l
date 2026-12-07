---
description: >-
  How ddi-l assures quality: naming conventions, the kinds of tests, the
  gates every change passes, the quality metrics and their thresholds, and
  the procedures for pull requests, defects and releases.
---

# Quality assurance

This page is the reference for how `ddi-l` is kept correct: what each kind of
test is for, which names are public, which checks every change passes, what
is measured and the procedures that tie them together. The
[development guide](DEVELOPMENT.en.md) covers setting up and running the tools;
this page says what they are for and when they must pass.

Each convention names the check that enforces it: a convention with no check
drifts.

## Naming conventions

### Three tiers of names

| Tier | How it is spelt | Who may use it | Promise |
| --- | --- | --- | --- |
| **Public API** | Listed in `__all__` of a public module | Anyone | Documented; changed only with a release note |
| **Package-internal** | Any name in a private module (`_x.py`); or, in a public module, a name without an underscore that `__all__` leaves out and another `ddi_l` module imports | `ddi_l` modules | None: may change in any release |
| **Module-private** | A leading underscore: `_helper`, `_Writer`, `_CACHE` | The defining module (and its white-box tests) | None |

A **public module** is one with no underscore-prefixed segment in its dotted
path: `ddi_l.lint` and `ddi_l.spec.compile` are public; `ddi_l._etree`,
`ddi_l.schema_loader._validation` and `ddi_l.server._routes` are private,
along with everything in them.

### Rules

**Files**

- Module files are lower-case `snake_case.py`; a private one starts with an
  underscore (`_lossless.py`). A module that only serves other `ddi_l`
  modules is private.
- Test files at the top of `tests/` are `test_<subject>.py`; shared test code
  lives in `tests/helpers/` and is never named `test_*`. Gherkin features live
  in `tests/features/<journey>.feature`.
- Scripts in `scripts/` are verbs or verb phrases (`check_mutation.py`,
  `quality_metrics.py`) and run from any directory.

**Names**

- Every public module that defines a public name declares a static
  `__all__`: a list of string literals, sorted (ruff `RUF022`), with no
  duplicates and no `_`-prefixed names. Each name in it can be imported.
- In a public module, a function or class without a leading underscore is
  either in `__all__` or imported by another `ddi_l` module. Anything else is
  spelt with a leading underscore.
- A `_`-prefixed name is used only by the module that defines it. When two
  modules need the same helper, it drops the underscore (it is then
  package-internal) or moves to a private module. It is never reached for
  across modules: not with `from .x import _y`, and not as `x._y`.
- A type that appears in a public signature or a public attribute
  (`QuestionMap.item_maps` holds `ItemMap`s) is itself public.
- Casing follows PEP 8 (ruff `N`): `snake_case` functions and variables,
  `CapWords` classes, `UPPER_CASE` constants.
- Tests may import `_`-prefixed names to test them directly (white-box
  tests). Gherkin step definitions use the public API only.

**Checked by** `tests/test_naming_conventions.py` (reads the source with
`ast`, so it covers every module whatever extras are installed), ruff's `N`
and `RUF022` rules, and `tests/test_public_api.py` for the top-level `ddi_l`
namespace. Generated code under `models/_generated/` is excluded: change the
generator instead.

### Renaming

Renaming a public name is a breaking change: note it in the release notes
under **Changed**, in both languages. Renaming a package-internal or
module-private name needs no note. Either way, mutant names follow the
function's name (`ddi_l.lint.x_element_path__mutmut_3`), so rename the
matching entries in `tests/mutation_baseline.txt` in the same change; the
numbers after `mutmut_` stay the same.

## Kinds of tests

| Kind | What it guards | Where |
| --- | --- | --- |
| **Unit and white-box** | One function or class, including error paths | `tests/test_<module>.py`, `tests/test_<module>_coverage.py` |
| **Property-based** | Invariants over generated input (Hypothesis): round trips, parser agreement | `@given` tests, examples in `tests/helpers/examples.py` |
| **Golden and round-trip** | Byte-for-byte output on real exports; read then write gives the same document | `tests/fixtures/golden/`, `test_roundtrip_fidelity.py`, `test_lossless.py` |
| **Backend parity** | The standard-library, lxml and native backends agree | `test_backend_parity.py`, `test_native.py` |
| **Guardrails** | Project-wide invariants: naming, organisation-neutral content, packaging, import cost, docs configuration | `test_naming_conventions.py`, `test_org_agnostic.py`, `test_packaging.py`, `test_import_cost.py` |
| **Acceptance (Gherkin)** | User journeys in plain language, through the public API and the `ddi` command | `tests/features/*.feature`, steps in `tests/test_features.py` |
| **Documented samples** | Every code sample in the docs runs | `test_docs_execution.py` (`-m docs`), `test_docs_r.py` |
| **Mutation testing** | The tests would notice a wrong line, not only run it | `mutmut`, `tests/mutation_baseline.txt` |
| **Fuzzing** | Random and damaged XML through the native parser | `test_native.py -k "fuzzed or damaged"` (monthly) |

### Writing a Gherkin scenario

Write one when a change alters something a user does or sees: a new command,
a new way to author or read a document, a changed error. A scenario describes
behaviour in the user's words; the test for an edge case of one function
belongs in a unit test.

- One `.feature` file per journey, opening with **As a / I want / So that**.
- Steps say what, not how: `When I add a variable "Age" labelled "Age in
  years"`, not `When I call add_variable(name=..., label=...)`.
- Reuse a step before writing a new one; keep each step definition a few
  lines over the public API.
- Use a **Scenario Outline** with **Examples** for the same behaviour over
  several inputs (each DDI version, each exit code).
- A scenario passes on every XML backend: assert what all backends report
  (an XPath, not a line number, which only lxml gives).

## Quality gates

Every pull request passes these in CI before it merges.

| Gate | Command | CI job |
| --- | --- | --- |
| Formatting | `uv run ruff format --check .` | Lint and audit |
| Linting (incl. naming, docstrings) | `uv run ruff check .` | Lint and audit |
| Types | `uv run mypy src tests` | Type check |
| Tests and coverage (lines + branches ≥ 93%) | `uv run pytest` | Python matrix, both XML backends |
| Native backend | the suite with `DDI_L_XML_BACKEND=native` | Native core |
| Quality metrics within thresholds | `scripts/quality_metrics.py --check` | Python 3.11 (lxml) leg |
| Dependency audit | `pip-audit --strict` on the locked set | Lint and audit |
| Generated code in step with the XSD | `python -m codegen.generate_model_bases` + `git diff` | Codegen drift |
| Packaging | `make release-check`, then the suite from the sdist | Packaging check |
| Documentation builds | `scripts/docs.py build --strict` | Documentation build |
| Documented samples run | `pytest -m docs` | Documented samples, R examples |
| A test run leaves the tree clean | `git diff --exit-code` | Python matrix |

Monthly, and on demand, `.github/workflows/mutation.yml` runs mutation testing
against the baseline and fuzzes the native parser.

`make qa` runs the per-PR gates that need no extra services, ending with the
metrics check.

### Coverage

Coverage counts lines **and branches** (`branch = true`): a line covered only
on its `if` side does not count as tested. `fail_under = 93` in
`[tool.coverage.report]` is the gate on every leg; the metrics hold the line
and branch figures separately so a drop in either shows.

`# pragma: no cover` is for code no test environment can reach (a branch for
another operating system, a defensive `raise` after an exhaustive `match`).
Say why on the same line. The number of them is a metric with a ceiling.

### Mutation testing

Coverage says a line ran; mutation testing says a test would notice if it
were wrong. The scope, the baseline and how to triage a survivor are in the
[development guide](DEVELOPMENT.en.md#mutation-testing). The rules:

- The baseline only shrinks: a new survivor fails the monthly run until it
  has a test or a reason.
- Every survivor carries a reason after `#` (`equivalent: ...`,
  `stdlib backend only: ...`). Survivors without one are counted, and the
  count has a ceiling.
- A change to a function in scope runs its mutants before merging:
  `uv run mutmut run "ddi_l.lint.x_run_lint*"`, then `mutmut results`.

## Quality metrics

`scripts/quality_metrics.py` measures the tree and, with `--check`, fails
when a metric is past its threshold in `[tool.ddi-l.quality]` of
`pyproject.toml`. CI prints the report in the job summary of the Python 3.11
(lxml) leg and keeps it as the `quality-metrics` artifact.

```bash
uv run pytest -m "not docs" --cov-report=json:coverage.json
uv run python scripts/quality_metrics.py --coverage coverage.json --check
```

| Metric | Threshold | Meaning |
| --- | --- | --- |
| Line coverage | ≥ 94.5% | Lines the suite runs |
| Branch coverage | ≥ 89.0% | Both outcomes of each decision |
| Combined coverage | ≥ 93.5% | coverage.py's total, lines and branches |
| Mutation score | reported | Share of mutants caught, from the monthly run |
| Known surviving mutants | ≤ 2691 | Entries in the mutation baseline |
| Survivors with no reason | ≤ 2310 | Baseline entries nobody has triaged |
| Functions over complexity 15 | ≤ 26 | ruff `C901` McCabe complexity over `src/ddi_l` |
| Highest complexity | ≤ 46 | The most complex function |
| Mean complexity | ≤ 3.5 | Across every function |
| Public API documented | 100% | `__all__` names with a docstring |
| `# type: ignore` | ≤ 120 | Places mypy is told to look away |
| `# noqa` | ≤ 15 | Places ruff is told to look away |
| `# pragma: no cover` | ≤ 55 | Lines excluded from coverage |
| Test functions, property tests, Gherkin scenarios, test-to-code ratio, size | reported | The shape of the suite and the code |

The thresholds are a **ratchet**, like the mutation baseline: each is set at
the value the tree has, so nothing gets worse. When a change improves a
metric, tighten its threshold in the same change. Loosening one needs a
reason in the pull request, and a reviewer who agrees. The source-only
metrics are also checked by `tests/test_quality_metrics.py` on every test
run, so a new suppression fails locally before it reaches CI.

## Procedures

### Before you open a pull request

1. Write or update tests with the change: a unit test for each new branch,
   a Gherkin scenario for a new or changed user journey.
2. Keep names in their tier (see [Naming conventions](#naming-conventions)).
3. Run `make qa` (or the commands under [Quality gates](#quality-gates)).
4. If you touched a module in mutation scope, run its mutants.
5. Update the docs in both languages, and the release notes under the
   upcoming version.
6. Tighten any threshold your change improved.

### Reviewing a pull request

- The tests would fail without the change (for a fix: the test came first).
- New public names are meant to be public: listed in `__all__`, documented,
  covered by the API reference where users need them.
- No new suppression (`type: ignore`, `noqa`, `pragma: no cover`) without a
  reason on the same line.
- Behaviour visible to users has a scenario or a documented sample.
- CI is green, including the metrics step; a loosened threshold is explained.

### Fixing a defect

1. Reproduce it with the smallest input, ideally a fixture under
   `tests/fixtures/`.
2. Write the failing test first, at the lowest level that shows the bug; add
   a scenario if users would describe the bug in their own words.
3. Fix it; check the test passes and the rest of the suite still does.
4. Look for the same mistake elsewhere: the fix for one call site is often
   needed at its siblings.
5. Note the fix in the release notes under **Fixed**, in both languages.

### Before a release

1. CI is green on `main` across the whole matrix (pushes to `main` test all
   five Python versions).
2. The last monthly mutation run passed, or a manual run has (workflow
   dispatch); its score is in that run's summary.
3. `uv run make release-check` passes, and the suite passes from the
   unpacked sdist (CI's packaging job does both).
4. `uv run python scripts/docs.py build --strict` passes; the release notes
   for the version are complete in both languages, under a `## X.Y.Z`
   heading no longer marked unreleased (`tests/test_release_notes.py`).
5. Versions agree across `pyproject.toml`, `CITATION.cff`, `SECURITY.md` and
   `native/` (`tests/test_release_metadata.py`).

Then follow [Releasing](DEVELOPMENT.en.md#releasing): merging the version
bump to `main` releases it.

### Monthly

The mutation and fuzz workflow runs on the 1st. When it fails, triage each
new survivor (a test, or a reason in the baseline) and each fuzz failure (a
fixture and a fix) before the next release.
