---
description: >-
  ddi-l, ddigraph and ddi2sdmx are sister Python packages: ddi-l writes,
  edits, validates and lints DDI Lifecycle XML, ddigraph turns DDI metadata
  into a knowledge graph, and ddi2sdmx turns it into SDMX structures. What
  each one does, and how to hand a study from ddi-l to the other two.
---

# ddi-l, ddigraph and ddi2sdmx

`ddi-l` has two sister packages by the same author,
[ddigraph](https://pbisson44.github.io/ddigraph/) and
[ddi2sdmx](https://pbisson44.github.io/ddi2sdmx/). The three work on the
same metadata, at different steps:

- **`ddi-l` works on the document.** It writes DDI Lifecycle 3.3 XML, reads
  and edits it, validates it against the DDI Alliance's schemas and lints it
  for what the schemas miss.
- **ddigraph works on the graph.** It reads DDI files (Codebook, Lifecycle
  and DDI-CDI) and turns them into a knowledge graph: in Neo4j, as RDF, in
  SQL tables, or in memory with NetworkX or pandas. In the graph you query
  across files and studies: which variables use a question, which questions
  use a code list, where two datasets describe the same variable.
- **ddi2sdmx turns DDI into SDMX.** It reads DDI Lifecycle and DDI Codebook
  files and writes the codelists, concepts, data structure definition (DSD)
  and dataflow that an SDMX registry loads, with a PROV-O record of the DDI
  item each one came from.

None of the packages depends on the others. They meet at the file: `ddi-l`
writes a DDI file, ddigraph loads it, and ddi2sdmx converts it. They also
meet at the URN that names each DDI item, `urn:ddi:{agency}:{id}:{version}`:
ddigraph names its nodes by it, and ddi2sdmx names its sources by it.

## Which package does what

| Task | `ddi-l` | ddigraph | ddi2sdmx |
| --- | --- | --- | --- |
| Write new DDI | yes, DDI Lifecycle 3.3 | no | no |
| Edit a DDI file | yes, DDI Lifecycle 3.3 | no | no |
| Validate against the DDI schemas | Lifecycle 3.1, 3.2 and 3.3 | Codebook, Lifecycle 3.x and DDI-CDI | Lifecycle 3.1, 3.2 and 3.3, and Codebook 2.5 |
| Lint for what the schemas miss | yes, [with rules you can extend](lint-rules.en.md) | no | no |
| Load metadata from spreadsheets | [yes](spreadsheet-import.en.md) | no | no |
| DDI Codebook | [convert it to Lifecycle yourself](curriculum/module-20-codebook-to-lifecycle.en.md) | loads it as it is | converts 2.5 and 2.6 to SDMX |
| DDI-CDI | [write it yourself](curriculum/module-21-ddi-cdi.en.md) | loads 1.0; 1.1 is experimental | no |
| SDMX | no | no | writes SDMX-ML 3.0 and 2.1, and SDMX-JSON, and publishes to a registry |
| Graph databases | no | Neo4j, PostgreSQL, DuckDB, Oxigraph, Gremlin | no |
| RDF | [a JSON-LD summary, for discovery](interoperability.en.md#linked-data-rdf-and-sparql) | the whole graph, with SHACL shapes | PROV-O provenance |
| HTTP API | [`ddi serve`](server.en.md) | `ddigraph serve` | no |

## How they fit together

```mermaid
flowchart LR
    A["Spreadsheets, scripts,<br>Colectica exports"] --> B["ddi-l<br>write and edit"]
    B --> C["ddi-l<br>validate and lint"]
    C --> D["ddi-l<br>to-fragment"]
    D --> E["ddigraph<br>load or export"]
    E --> F[("Neo4j, RDF, SQL,<br>NetworkX, pandas")]
    C --> G["ddi2sdmx<br>convert"]
    G --> H[("SDMX structures<br>and provenance")]
```

1. **Write or fix the metadata with `ddi-l`**, from Python, from
   spreadsheets, or by editing a file another tool wrote.
2. **Check it with `ddi-l`.** Validation and lint catch a broken file where
   it is made, not after it is in the graph or in a registry.
3. **For ddigraph, convert it to a `FragmentInstance` with `ddi-l`.**
   ddigraph reads DDI Lifecycle in that form only; the next section explains
   why. ddi2sdmx reads either form.
4. **Load it with ddigraph**, into a database, or export it to files. **Or
   convert it with ddi2sdmx** into the SDMX structures of the same study.

## Hand a study to ddigraph

ddigraph reads a DDI Lifecycle file only when its root element is
`<FragmentInstance>`: one item per `<Fragment>`, the way Colectica exchanges
them. `doc.save()` writes a `<DDIInstance>`, where the study holds its items
inline. ddigraph refuses that file before it writes anything:

```text
pets.xml: only FragmentInstance documents can be loaded; this file's root element is <DDIInstance>. Save the DDI-L content as a FragmentInstance and load that file.
```

`to_fragment()` writes the same study as a `FragmentInstance`, with every
identifier and reference kept;
[Convert a study into fragments](colectica.en.md#convert-a-study-into-fragments)
has the details. Build the study, check it, and write both files:

```python
import ddi_l as ddi

survey = ddi.new_study(title="Pet survey", agency="example.org")
question = survey.add_question(
    text="How many pets live in your home?", label="Pet count question"
)
survey.add_variable(name="PetCount", question=question, label="Number of pets")

print(survey.validate(), survey.lint())
# -> [] []
survey.save("pets.xml")
survey.to_fragment().save("pets-fragment.xml")
```

ddigraph takes it from there. With ddigraph installed, this writes the graph
to a JSON file, with no database:

<!-- docs-test: skip -->
```python
import ddigraph

print(ddigraph.detect("pets-fragment.xml"))
# -> lifecycle
result = ddigraph.export("pets-fragment.xml", "pets-graph.json", format="json")
print(result.nodes, "nodes,", result.relationships, "relationships")
# -> 8 nodes, 8 relationships
```

The same steps from the command line:

```bash
ddi validate pets.xml
ddi lint pets.xml
ddi to-fragment pets.xml -o pets-fragment.xml
ddigraph preview pets-fragment.xml
```

`ddigraph preview` shows the graph the file becomes, before anything is
loaded. Each item of the study is a node, and each reference an edge:

```text
Nodes: 8   Relationships: 8

Node types
  DataCollection  1
  Dataset         1
  LogicalProduct  1
  QuestionItem    1
  QuestionScheme  1
  StudyUnit       1
  Variable        1
  VariableScheme  1

Relationships
  (DataCollection)-[:IN_QUESTION_SCHEME]->(QuestionScheme)  1
  (Dataset)-[:HAS_ENTRY_POINT]->(StudyUnit)  1
  (LogicalProduct)-[:IN_VARIABLE_SCHEME]->(VariableScheme)  1
  (QuestionScheme)-[:ASKS_QUESTION]->(QuestionItem)  1
  (StudyUnit)-[:HAS_DATA_COLLECTION]->(DataCollection)  1
  (StudyUnit)-[:LOGICALPRODUCT]->(LogicalProduct)  1
  (Variable)-[:REFERENCES_QUESTION]->(QuestionItem)  1
  (VariableScheme)-[:REFERENCES_VARIABLE]->(Variable)  1
```

The `Dataset` node is ddigraph's own: it stands for the file you loaded. To
load the study into Neo4j, set the connection as
[ddigraph's quick start](https://pbisson44.github.io/ddigraph/getting-started/quickstart/)
shows, then:

```bash
ddigraph bootstrap
ddigraph load pets-fragment.xml --dataset-id pets
```

## Hand a study to ddi2sdmx

ddi2sdmx reads both forms, `DDIInstance` and `FragmentInstance`. It converts
the variables of a data file, so the study must describe one in a
`PhysicalInstance`; without one, it stops with
`No PhysicalInstance elements found`. Each coded variable becomes an SDMX
dimension with its code list, and each other variable an attribute.

Give the pet survey a coded variable and its data file:

```python
from ddi_l.models.logicalproduct import Category
from ddi_l.models.physical import PhysicalInstance

regions = survey.add_code_list(name="Region codes", label="Region codes")
for value, name in [("1", "North"), ("2", "South")]:
    regions.add_code(value, survey.add_item(Category, name=name, label=name))
where = survey.add_question(text="Where do you live?", label="Region question")
survey.add_variable(name="Region", question=where, label="Region").set_coded(regions)

# ddi2sdmx converts the variables of a data file: describe the file.
data_file = survey.add_item(PhysicalInstance, name="Pet survey 2026")
data_file.set_data_file("https://example.org/pets-2026.csv")

print(survey.validate(), survey.lint())
# -> [] []
survey.save("pets.xml")
```

Then convert it:

```bash
ddi2sdmx convert --physical pets.xml --agency EXAMPLE \
    --output-sdmx pets_DSD.xml --output-prov pets_prov.ttl
```

```text
--- Conversion summary ---
Input          : DDI-L 3.3
Variables      : 2
Codelists      : 1
Dimensions     : 1
Attributes     : 1
Questions linked: 2
```

`pets_DSD.xml` holds the codelist `CL_REGION_CODES`, the dimension `REGION`
and the attribute `PETCOUNT`. `pets_prov.ttl` says which DDI item each one
came from, by its URN. ddigraph's Turtle export names its nodes by the same
URNs, so one SPARQL query over both files goes from an SDMX dimension to the
DDI question behind it:
[Use ddi2sdmx with ddi-l and ddigraph](https://pbisson44.github.io/ddi2sdmx/guide/sister-packages/)
shows it.

## Install all three

```bash
pip install "ddi-l>=0.2.2" ddigraph ddi2sdmx
```

Use Python 3.12 or later: ddigraph needs 3.12, and `ddi-l` and ddi2sdmx
3.11. Each package ships its own copy of the DDI Alliance's schemas and its
own compiled code (`ddi-l-native`, `ddigraph-core` and ddi2sdmx's optional
`ddi2sdmx-core`, each with a fallback where no wheel fits), so they install
side by side. ddigraph's NetworkX, pandas and RDF outputs are extras, such as
`pip install "ddigraph[networkx]"`; see
[ddigraph's installation page](https://pbisson44.github.io/ddigraph/getting-started/installation/).

`to_fragment()` came in `ddi-l` 0.2.2, and ddigraph refuses a `DDIInstance`
since 0.6.0. The examples on this page were checked with `ddi-l` 0.2.2,
ddigraph 0.6 and ddi2sdmx 0.0.1.

## Keep identities stable

ddigraph names a DDI Lifecycle item by its URN,
`urn:ddi:{agency}:{id}:{version}`, made of the item's Agency, ID and Version.
In a database, the same item loaded from two files is one node. A reference
to an item in another file ends at a stub until that file is loaded too, and
then reaches the item. ddi2sdmx's provenance names each source item by the
same URN. So:

- **Build once, then edit.** `ddi.new_study()` gives the study and its
  schemes new identifiers on every run. A script that builds the study again
  each time hands ddigraph new items each time, next to the old ones, and
  the provenance of an earlier conversion no longer matches them. Save the
  study once, then reopen it with `ddi.read_ddi()` and change it.
- **Change the version, not the identifier.** A new version of an item is
  a new node next to the old one. Both keep the item's Agency and ID, so a
  query finds every version of it. See
  [Module 15](curriculum/module-15-update-and-version.en.md).
- **Reload a file with `--replace`.**
  `ddigraph load pets-fragment.xml --dataset-id pets --replace` deletes the
  dataset, then loads the file again. A node that another dataset also holds
  stays.

## Other files

- **Colectica exports** are `FragmentInstance` files already. Check them with
  `ddi lint` (see [Work with Colectica exports](colectica.en.md)), then load
  them in ddigraph, or convert them with ddi2sdmx, as they are.
- **DDI 3.1 and 3.2** `FragmentInstance` files load in ddigraph too, and
  ddi2sdmx converts DDI 3.1 and 3.2 in either form. `ddi-l` validates and
  lints them, but converts DDI 3.3 only: `to_fragment()` on a DDI 3.1 or 3.2
  document raises `DDIModelError`.
- **DDI Codebook** files load in ddigraph directly, and ddi2sdmx converts
  them to SDMX directly. To reuse their questions and variables across
  studies, rewrite them as DDI Lifecycle with `ddi-l`, as
  [Module 20](curriculum/module-20-codebook-to-lifecycle.en.md) shows.

## RDF from each package

The three packages write RDF, for different jobs:

- **`ddi to-jsonld`** writes a summary of a study (its variables, questions,
  concepts and universes) in the DDI Alliance's DDI-RDF Discovery vocabulary,
  for a data catalogue. It does not convert back. See
  [Linked data: RDF and SPARQL](interoperability.en.md#linked-data-rdf-and-sparql).
- **`ddigraph export --format turtle`** writes the whole graph, every item and
  relationship, in ddigraph's own vocabulary, which is aligned with DDI-RDF
  Discovery, SKOS and XKOS. It comes with SHACL shapes to check it, and
  ddigraph can load it back.
- **`ddi2sdmx convert --output-prov`** writes PROV-O: each SDMX codelist,
  code, concept and component, the DDI item it came from, and the file and
  line of that item.

## Where to go next

- [ddigraph's documentation](https://pbisson44.github.io/ddigraph/) and
  [ddi2sdmx's documentation](https://pbisson44.github.io/ddi2sdmx/), in
  English and French, each with its own training course.
- [Convert a study into fragments](colectica.en.md#convert-a-study-into-fragments),
  for the options of `to_fragment()`.
- [Work with other tools](interoperability.en.md), for every other way
  `ddi-l` exchanges metadata.
