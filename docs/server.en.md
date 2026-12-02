---
description: >-
  The ddi-l HTTP API: validate, lint and convert DDI documents over HTTP
  with ddi serve, with Swagger UI and deployment limits.
---

# HTTP API

`ddi-l` ships an optional HTTP service that exposes the same validate, lint and
convert operations as the CLI. It is built on [Litestar](https://litestar.dev/).

Use it when DDI validation has to be reachable from somewhere that is not
Python (a deposit form, a Java pipeline, a CI job in another language) without
each of those reimplementing DDI handling.

!!! info "It is the same code"
    Every endpoint is a thin wrapper over `ddi_l.operations`, which is also what
    the `ddi` CLI calls, so both give the same answer for the same document.

## Install and run

The server is an optional extra, so a plain install never pays for Litestar:

```bash
pip install 'ddi-l[server]'
ddi serve
```

That binds to `127.0.0.1:8000`: this machine only. To accept connections from
elsewhere:

```bash
ddi serve --host 0.0.0.0 --port 8080
```

## Interactive documentation

Open the port in a browser and you land on **[Swagger UI](https://swagger.io/tools/swagger-ui/)
at `/schema`**: <http://localhost:8000/schema>. A browser hitting `/` is
redirected there, so there is nothing to remember.

It is generated from the code, not written by hand, and it documents both
directions of every call:

- **What to send.** Each `POST` declares its request body, and "Try it out"
  arrives prefilled with a valid DDI instance. Press Execute and you get a real
  validation response without composing a request first.
- **Query parameters.** `?version=`, `?lint=` and `?profile=` appear as fields
  you can fill in rather than as prose you have to notice.
- **What comes back.** Every response carries a captured example, including the
  failure cases: what a schema error looks like, and the `{"status_code",
  "detail"}` envelope a `400`, `413`, `503` or `504` returns.

The examples are captured responses, and the test suite checks them against a
running service.

| Path | Serves |
| ------ | -------- |
| `/schema` | Swagger UI; start here |
| `/schema/redoc` | [ReDoc](https://redocly.com/redoc), read-only reference |
| `/schema/elements`, `/schema/rapidoc` | Alternative renderings |
| `/schema/openapi.json`, `/schema/openapi.yaml` | The raw document, for client generators |
| `/schema/fr` | Swagger UI with the descriptions in French |
| `/schema/openapi.fr.json` | The raw document in French |

An API client that requests `/` without `Accept: text/html` is not redirected; it
gets a JSON index of the endpoints instead.

### The French rendering

`/schema/fr` serves the same API with its prose translated: endpoint summaries,
parameter and field descriptions, example captions. What it does **not**
translate is anything a client parses: field names, enum values and the sample
documents are byte-identical to the English spec, because they are the contract
rather than the documentation. `info.title` stays `ddi-l` for the same reason.

Swagger UI's own buttons ("Try it out", "Execute", "Parameters") remain in
English. swagger-ui has no i18n support, and neither do ReDoc, RapiDoc or
Stoplight, so a French reader gets French prose in an English-chromed page.

!!! info "Kept in step with the English"
    The test suite checks that every string in the live spec has a French
    entry, and that every French entry still matches its English source.

## Endpoints

| Method | Path | Does |
| -------- | ------ | ------ |
| `GET` | `/` | Service index: version and the available endpoints. |
| `GET` | `/health` | Liveness probe; returns the running version. |
| `GET` | `/v1/versions` | Bundled DDI schema releases and the default. |
| `POST` | `/v1/validate` | Schema validation plus lint findings. |
| `POST` | `/v1/lint` | Lint rules only. |
| `POST` | `/v1/convert/json` | DDI XML → JSON (lossless, round-trippable). |
| `POST` | `/v1/convert/jsonld` | DDI XML → JSON-LD (linked data, one-way). |
| `POST` | `/v1/convert/fragment` | DDI 3.3 → `FragmentInstance`, one item per fragment, as Colectica exchanges them. |
| `POST` | `/v1/convert/xml` | JSON → DDI XML. |
| `POST` | `/v1/roundtrip` | Re-serialize a document through the model layer. |
| `GET` | `/v1/tables` | The metadata tables and their columns, as JSON. |
| `GET` | `/v1/tables/template` | The tables to fill in: a workbook, or a zip of CSV files. |
| `POST` | `/v1/tables/import` | Metadata tables → DDI XML. |

The document endpoints take the document as the raw request body: a
`DDIInstance`, or a Colectica `FragmentInstance`. They accept
`?version=3.1|3.2|3.3` to pin the schema release instead of using the one the
document declares. `/v1/tables/import` takes a workbook or a zip instead; see
[Load metadata tables](#load-metadata-tables).

### Validate

```bash
curl --data-binary @my-study.xml http://localhost:8000/v1/validate
```

```json
{
  "valid": true,
  "schema_issues": [],
  "lint_findings": [ ... ],
  "messages": [ ... ]
}
```

`valid` answers the caller's actual question and reflects **errors only**:
warnings are reported but do not make a document invalid, matching what
`ddi lint` does with its exit status. Add `?lint=false` for schema validation
alone.

### Lint

```bash
curl --data-binary @my-study.xml http://localhost:8000/v1/lint
curl --data-binary @my-study.xml 'http://localhost:8000/v1/lint?profile=DDI_PROFILE_DEFAULT'
```

The options `ddi lint` takes travel with the request: `?rule=` (repeated)
runs only those rules, `?skip_rule=` leaves out their findings, and
`?lint_config=` takes the JSON object `--lint-config` reads. They apply to
that request alone; `POST /v1/validate` takes `?lint_config=` too. A
`FragmentInstance` is linted as a fragment, as `ddi lint` does.

```bash
curl --data-binary @my-study.xml --get \
  --data-urlencode 'lint_config={"allowed_agencies": ["example.org"]}' \
  --data-urlencode 'skip_rule=ddi.citation.present' \
  -X POST http://localhost:8000/v1/lint
```

### Convert

```bash
curl --data-binary @my-study.xml http://localhost:8000/v1/convert/json > study.json
curl -H 'Content-Type: application/json' --data-binary @study.json \
  http://localhost:8000/v1/convert/xml > study.xml
```

### JSON-LD (linked data)

`/v1/convert/jsonld` renders the document as JSON-LD using the DDI Alliance's
own [DDI-RDF Discovery vocabulary](https://rdf-vocabulary.ddialliance.org/discovery.html)
("Disco"), served as `application/ld+json`:

```bash
curl --data-binary @my-study.xml http://localhost:8000/v1/convert/jsonld > study.jsonld
```

```json
{
  "@context": {"disco": "http://rdf-vocabulary.ddialliance.org/discovery#", "...": "..."},
  "@graph": [
    {
      "@id": "urn:ddi:example.org:8f3a...:1",
      "@type": "disco:Study",
      "dcterms:title": "Household Survey",
      "disco:variable": [{"@id": "urn:ddi:example.org:1c9d...:1"}]
    },
    {
      "@id": "urn:ddi:example.org:1c9d...:1",
      "@type": "disco:Variable",
      "skos:prefLabel": [{"@value": "Age", "@language": "en"}],
      "disco:question": [{"@id": "urn:ddi:example.org:44b1...:1"}]
    }
  ]
}
```

This is a **semantic** mapping, not a transcription of the XML. Studies,
variables, questions and universes become Disco terms with Dublin Core and SKOS
for labels, so the result loads straight into a triple store. `@id` values are
the DDI URNs the library already mints, which are valid IRIs.

!!! warning "Lossy and one-way, by design"
    Disco covers DDI's **discovery** subset: what a dataset is about, so it can
    be found and compared. It has no vocabulary for questionnaire flow logic,
    record layouts, NCubes or processing instructions, and those are dropped
    rather than approximated. Its specification is explicit that the reverse
    transformation "is not intended", so there is no JSON-LD → XML endpoint.

    Use `/v1/convert/json` when the payload has to come back as XML. That format
    is an exact transcription and round-trips through `/v1/convert/xml`.

    A Colectica `FragmentInstance` has no study to describe, so this endpoint
    answers `400` for one.

### Colectica exports

Validate, lint and the JSON conversion take a Colectica `FragmentInstance` as
they take a `DDIInstance`. To check that an export survives a parse, round-trip
it: a file comes back with its unchanged parts as they were posted, so an
unchanged export comes back byte for byte:

```bash
curl --data-binary @export.xml http://localhost:8000/v1/roundtrip > back.xml
cmp export.xml back.xml && echo unchanged
```

`?layout=default` writes this library's layout instead (no byte-order mark, its
own namespace prefixes), which differs from the export even when nothing was
lost. A `DDIInstance` always comes back in this library's layout. `POST
/v1/convert/xml` follows the same rule. See
[Work with Colectica exports](colectica.en.md).

To hand a study to Colectica, convert it to one item per fragment. Each item
keeps its identifier and version, and an item that held another holds a
reference to it instead:

```bash
curl --data-binary @household.xml \
  "http://localhost:8000/v1/convert/fragment?version_date=2026-01-31T00:00:00.0000000Z" \
  > household-fragment.xml
```

`?version_date=` fixes the `versionDate` given to items that have none (by
default, the time of the request), and `?colectica_attributes=false` leaves
out what Colectica writes on every item. A document in DDI 3.1 or 3.2 gets a
`400`. See
[Convert a study into fragments](colectica.en.md#convert-a-study-into-fragments).

### Load metadata tables

`/v1/tables/import` loads metadata kept in spreadsheets, laid out as in
[Load DDI from spreadsheets](spreadsheet-import.en.md): an `.xlsx` workbook with
one sheet per table, or a `.zip` of CSV files. It answers with a Colectica
`FragmentInstance` holding every item:

```bash
curl --data-binary @my-survey.xlsx http://localhost:8000/v1/tables/import > my-survey.xml
curl --data-binary @my-survey.zip  http://localhost:8000/v1/tables/import > my-survey.xml
```

| Query parameter | Does |
| --- | --- |
| `agency` | the agency of every item; overrides `settings` |
| `item_version` | the version of items without their own; overrides `settings` |
| `language` | the language of names; overrides `settings` |
| `study` | a title: answer with a `DDIInstance` study instead of a fragment |

Tables that were read but have problems are a `422`. Every problem is listed
at once, each with its file (or sheet), row and column:

```json
{
  "status_code": 422,
  "detail": "The tables have 1 problem; `extra` lists them.",
  "extra": [
    {
      "where": "variables.csv, row 2, column question",
      "message": "no row in questions has id 'Q_AGE'"
    }
  ]
}
```

A body that is not a workbook or a zip at all is a `400`, like any other
malformed body.

The tables to fill in come from `/v1/tables/template`, as an attachment:

```bash
curl -OJ http://localhost:8000/v1/tables/template                          # blank workbook
curl -OJ 'http://localhost:8000/v1/tables/template?format=zip&example=true' # the example, as CSV files
curl -OJ 'http://localhost:8000/v1/tables/template?lang=en&lang=iu'         # columns for English and Inuktitut
```

`/v1/tables` describes every table and column as JSON (what goes in it,
whether it is required, whether it takes one column per language, which table
it points to), for building a form or checking a file before sending it.

## Running it safely

A library parses what its caller chose to open. A service parses whatever
reaches the port, so the defaults are deliberately conservative.

- **Request bodies are capped at 32 MiB.** Change it with `--max-body-mb`.
  Without a cap, one request can exhaust a worker's memory.
- **XML parsing is hardened, and the server adds no parser of its own.** It goes
  through the same code as the library, which disables entity resolution and
  network access and routes standard-library parsing through `defusedxml`.
  Entity-expansion ("billion laughs") and external-entity (XXE) payloads are
  rejected; `tests/test_server.py` asserts both over HTTP.
- **Requests are bounded at 60 seconds** by default. This caps how long a
  *client* waits, not how long the work runs: validation happens in a worker
  thread and a running Python thread cannot be cancelled, so on timeout the
  caller gets `504` while that thread finishes. The body cap is what bounds the
  work itself.
- **Concurrent work is bounded.** At most `--max-jobs` documents are processed
  at once (default: the number of CPUs); further requests get `503` with
  `Retry-After`. The default schema is loaded at startup, so the first request
  does not pay for it.
- **Nothing is written to disk.** Documents and tables are read from memory.
- **Workbooks and zips are read within limits.** Their files may expand to
  256 MiB in all, there may be 10,000 of them, and a workbook cell past
  Excel's last row or column is refused, so a small upload cannot make the
  reader allocate without end.
- **CORS is off.** Enable named origins with `--cors-allow-origin`; there is
  deliberately no wildcard flag.
- **`/schema` can be turned off** with `--no-openapi` for an internet-facing
  deployment.

!!! warning "Validation is CPU-bound"
    Schema-validating a large instance occupies a worker for the duration. Run
    behind a reverse proxy that enforces its own timeouts and rate limits, and
    size the worker pool for your largest expected document, not your median
    one.

`POST /v1/validate` reports every schema error up to
`ServerConfig.max_schema_issues` (100 by default), then a warning that it
stopped.

## Embedding it

`ddi serve` is a convenience. For a real deployment, build the app yourself and
run it under any ASGI server:

```python
from ddi_l.server import ServerConfig, create_app

app = create_app(
    ServerConfig(
        max_body_bytes=8 * 1024 * 1024,
        cors_allow_origins=("https://metadata.example.org",),
        enable_openapi=False,
    )
)
```

```bash
uvicorn myapp:app --workers 4
```
