---
description: >-
  ddi-l, ddigraph et ddi2sdmx sont trois paquets Python frères : ddi-l écrit,
  modifie, valide et analyse (lint) le XML DDI Lifecycle, ddigraph fait des
  métadonnées DDI un graphe de connaissances, et ddi2sdmx en fait des
  structures SDMX. Ce que fait chacun, et comment passer une étude de ddi-l
  aux deux autres.
---

# ddi-l, ddigraph et ddi2sdmx

`ddi-l` a deux paquets frères, du même auteur :
[ddigraph](https://pbisson44.github.io/ddigraph/fr/) et
[ddi2sdmx](https://pbisson44.github.io/ddi2sdmx/fr/). Les trois travaillent
sur les mêmes métadonnées, à des étapes différentes :

- **`ddi-l` travaille sur le document.** Il écrit du XML DDI Lifecycle 3.3,
  le lit et le modifie, le valide selon les schémas de la DDI Alliance et
  l'analyse (lint) pour ce que les schémas ne voient pas.
- **ddigraph travaille sur le graphe.** Il lit des fichiers DDI (Codebook,
  Lifecycle et DDI-CDI) et en fait un graphe de connaissances : dans Neo4j,
  en RDF, dans des tables SQL, ou en mémoire avec NetworkX ou pandas. Dans le
  graphe, vous interrogez plusieurs fichiers et plusieurs études à la fois :
  quelles variables utilisent une question, quelles questions utilisent une
  liste de codes, où deux jeux de données décrivent la même variable.
- **ddi2sdmx transforme le DDI en SDMX.** Il lit des fichiers DDI Lifecycle et DDI
  Codebook et écrit les listes de codes, les concepts, la définition de
  structure de données (DSD) et le flux de données qu'un registre SDMX
  charge, avec une trace PROV-O de l'élément DDI d'où vient chacun.

Aucun des trois ne dépend des autres. Ils se rejoignent au fichier : `ddi-l`
écrit un fichier DDI, ddigraph le charge, et ddi2sdmx le convertit. Ils se
rejoignent aussi à l'URN qui nomme chaque élément DDI,
`urn:ddi:{agency}:{id}:{version}` : ddigraph nomme ses nœuds par elle, et
ddi2sdmx nomme ses sources par elle.

## Qui fait quoi

| Tâche | `ddi-l` | ddigraph | ddi2sdmx |
| --- | --- | --- | --- |
| Écrire du DDI neuf | oui, DDI Lifecycle 3.3 | non | non |
| Modifier un fichier DDI | oui, DDI Lifecycle 3.3 | non | non |
| Valider selon les schémas DDI | Lifecycle 3.1, 3.2 et 3.3 | Codebook, Lifecycle 3.x et DDI-CDI | Lifecycle 3.1, 3.2 et 3.3, et Codebook 2.5 |
| Analyser (lint) ce que les schémas ne voient pas | oui, [avec des règles que vous pouvez étendre](lint-rules.fr.md) | non | non |
| Charger des métadonnées depuis des tableurs | [oui](spreadsheet-import.fr.md) | non | non |
| DDI Codebook | [le convertir vous-même en Lifecycle](curriculum/module-20-codebook-to-lifecycle.fr.md) | le charge tel quel | convertit la 2.5 et la 2.6 en SDMX |
| DDI-CDI | [l'écrire vous-même](curriculum/module-21-ddi-cdi.fr.md) | charge la 1.0 ; la 1.1 est expérimentale | non |
| SDMX | non | non | écrit du SDMX-ML 3.0 et 2.1, et du SDMX-JSON, et publie dans un registre |
| Bases de données orientées graphe | non | Neo4j, PostgreSQL, DuckDB, Oxigraph, Gremlin | non |
| RDF | [un résumé JSON-LD, pour la découverte](interoperability.fr.md#donnees-liees-rdf-et-sparql) | tout le graphe, avec des formes SHACL | la provenance en PROV-O |
| API HTTP | [`ddi serve`](server.fr.md) | `ddigraph serve` | non |

## Comment ils s'articulent

```mermaid
flowchart LR
    A["Tableurs, scripts,<br>exports Colectica"] --> B["ddi-l<br>écrire et modifier"]
    B --> C["ddi-l<br>valider et analyser"]
    C --> D["ddi-l<br>to-fragment"]
    D --> E["ddigraph<br>charger ou exporter"]
    E --> F[("Neo4j, RDF, SQL,<br>NetworkX, pandas")]
    C --> G["ddi2sdmx<br>convertir"]
    G --> H[("Structures SDMX<br>et provenance")]
```

1. **Écrivez ou corrigez les métadonnées avec `ddi-l`**, en Python, depuis
   des tableurs, ou en modifiant un fichier écrit par un autre outil.
2. **Vérifiez-les avec `ddi-l`.** La validation et l'analyse (lint)
   repèrent un fichier défectueux là où il est produit, et non une fois dans
   le graphe ou dans un registre.
3. **Pour ddigraph, convertissez-les en `FragmentInstance` avec `ddi-l`.**
   ddigraph ne lit DDI Lifecycle que sous cette forme ; la section suivante
   explique pourquoi. ddi2sdmx lit l'une ou l'autre forme.
4. **Chargez-les avec ddigraph**, dans une base de données, ou exportez-les
   vers des fichiers. **Ou convertissez-les avec ddi2sdmx** en structures
   SDMX de la même étude.

## Passer une étude à ddigraph

ddigraph ne lit un fichier DDI Lifecycle que si son élément racine est
`<FragmentInstance>` : un élément par `<Fragment>`, comme Colectica les
échange. `doc.save()` écrit une `<DDIInstance>`, où l'étude contient ses
éléments en ligne. ddigraph refuse ce fichier avant d'écrire quoi que ce
soit :

```text
pets.xml: only FragmentInstance documents can be loaded; this file's root element is <DDIInstance>. Save the DDI-L content as a FragmentInstance and load that file.
```

`to_fragment()` écrit la même étude en `FragmentInstance`, en gardant chaque
identifiant et chaque référence ;
[Convertir une étude en fragments](colectica.fr.md#convertir-une-etude-en-fragments)
donne les détails. Construisez l'étude, vérifiez-la, et écrivez les deux
fichiers :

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

ddigraph prend le relais. Avec ddigraph installé, ceci écrit le graphe dans
un fichier JSON, sans base de données :

<!-- docs-test: skip -->
```python
import ddigraph

print(ddigraph.detect("pets-fragment.xml"))
# -> lifecycle
result = ddigraph.export("pets-fragment.xml", "pets-graph.json", format="json")
print(result.nodes, "nodes,", result.relationships, "relationships")
# -> 8 nodes, 8 relationships
```

Les mêmes étapes en ligne de commande :

```bash
ddi validate pets.xml
ddi lint pets.xml
ddi to-fragment pets.xml -o pets-fragment.xml
ddigraph preview pets-fragment.xml
```

`ddigraph preview` montre le graphe que devient le fichier, avant tout
chargement. Chaque élément de l'étude est un nœud, et chaque référence une
arête :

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

Le nœud `Dataset` est propre à ddigraph : il représente le fichier chargé.
Pour charger l'étude dans Neo4j, réglez la connexion comme le montre
[le démarrage rapide de ddigraph](https://pbisson44.github.io/ddigraph/fr/getting-started/quickstart/),
puis :

```bash
ddigraph bootstrap
ddigraph load pets-fragment.xml --dataset-id pets
```

## Passer une étude à ddi2sdmx

ddi2sdmx lit les deux formes, `DDIInstance` et `FragmentInstance`. Il
convertit les variables d'un fichier de données : l'étude doit donc en
décrire un, dans une `PhysicalInstance`. Sans elle, il s'arrête avec
`No PhysicalInstance elements found`. Chaque variable codée devient une
dimension SDMX avec sa liste de codes, et chaque autre variable un attribut.

Donnez à l'enquête une variable codée et son fichier de données :

```python
from ddi_l.models.logicalproduct import Category
from ddi_l.models.physical import PhysicalInstance

regions = survey.add_code_list(name="Region codes", label="Region codes")
for value, name in [("1", "North"), ("2", "South")]:
    regions.add_code(value, survey.add_item(Category, name=name, label=name))
where = survey.add_question(text="Where do you live?", label="Region question")
survey.add_variable(name="Region", question=where, label="Region").set_coded(regions)

# ddi2sdmx convertit les variables d'un fichier de données : décrivez-le.
data_file = survey.add_item(PhysicalInstance, name="Pet survey 2026")
data_file.set_data_file("https://example.org/pets-2026.csv")

print(survey.validate(), survey.lint())
# -> [] []
survey.save("pets.xml")
```

Puis convertissez-la :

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

`pets_DSD.xml` contient la liste de codes `CL_REGION_CODES`, la dimension
`REGION` et l'attribut `PETCOUNT`. `pets_prov.ttl` dit de quel élément DDI
vient chacun, par son URN. L'export Turtle de ddigraph nomme ses nœuds par
les mêmes URN : une seule requête SPARQL sur les deux fichiers va donc d'une
dimension SDMX à la question DDI qui est derrière.
[Utiliser ddi2sdmx avec ddi-l et ddigraph](https://pbisson44.github.io/ddi2sdmx/fr/guide/sister-packages/)
la montre.

## Installer les trois

```bash
pip install "ddi-l>=0.2.2" ddigraph ddi2sdmx
```

Utilisez Python 3.12 ou plus récent : ddigraph demande 3.12, et `ddi-l` et
ddi2sdmx 3.11. Chaque paquet livre sa propre copie des schémas de la DDI
Alliance et son propre code compilé (`ddi-l-native`, `ddigraph-core` et
`ddi2sdmx-core`, optionnel, chacun avec une solution de repli là où aucune
roue ne convient) : ils s'installent côte à côte. Les sorties NetworkX,
pandas et RDF de ddigraph sont des extras, comme
`pip install "ddigraph[networkx]"` ; voir
[la page d'installation de ddigraph](https://pbisson44.github.io/ddigraph/fr/getting-started/installation/).

`to_fragment()` est arrivé dans `ddi-l` 0.2.2, et ddigraph refuse une
`DDIInstance` depuis la 0.6.0. Les exemples de cette page ont été vérifiés
avec `ddi-l` 0.2.2, ddigraph 0.6 et ddi2sdmx 0.0.1.

## Garder des identités stables

ddigraph nomme un élément DDI Lifecycle par son URN,
`urn:ddi:{agency}:{id}:{version}`, faite de l'agence, de l'identifiant et de
la version de l'élément. Dans une base de données, le même élément chargé depuis
deux fichiers est un seul nœud. Une référence vers un élément d'un autre
fichier aboutit à un nœud provisoire (*stub*) tant que ce fichier n'est pas
chargé, puis atteint l'élément. La provenance de ddi2sdmx nomme chaque
élément source par la même URN. Donc :

- **Construisez une fois, puis modifiez.** `ddi.new_study()` donne à l'étude
  et à ses schémas de nouveaux identifiants à chaque exécution. Un script qui
  reconstruit l'étude à chaque fois donne à ddigraph de nouveaux éléments à
  chaque fois, à côté des anciens, et la provenance d'une conversion plus
  ancienne ne leur correspond plus. Enregistrez l'étude une fois, puis
  rouvrez-la avec `ddi.read_ddi()` pour la modifier.
- **Changez la version, pas l'identifiant.** Une nouvelle version d'un
  élément est un nouveau nœud à côté de l'ancien. Les deux gardent l'agence
  et l'identifiant de l'élément : une requête retrouve donc toutes ses
  versions. Voir le [module 15](curriculum/module-15-update-and-version.fr.md).
- **Rechargez un fichier avec `--replace`.**
  `ddigraph load pets-fragment.xml --dataset-id pets --replace` supprime le
  jeu de données, puis charge de nouveau le fichier. Un nœud qu'un autre jeu
  de données contient aussi reste en place.

## Autres fichiers

- **Les exports Colectica** sont déjà des fichiers `FragmentInstance`.
  Vérifiez-les avec `ddi lint` (voir
  [Travailler avec les exports Colectica](colectica.fr.md)), puis chargez-les
  dans ddigraph, ou convertissez-les avec ddi2sdmx, tels quels.
- **Les fichiers `FragmentInstance` DDI 3.1 et 3.2** se chargent aussi dans
  ddigraph, et ddi2sdmx convertit le DDI 3.1 et 3.2 sous l'une ou l'autre
  forme. `ddi-l` les valide et les analyse, mais ne convertit que le
  DDI 3.3 : `to_fragment()` sur un document DDI 3.1 ou 3.2 lève
  `DDIModelError`.
- **Les fichiers DDI Codebook** se chargent directement dans ddigraph, et
  ddi2sdmx les convertit directement en SDMX. Pour réutiliser leurs
  questions et leurs variables d'une étude à l'autre, réécrivez-les en DDI
  Lifecycle avec `ddi-l`, comme le montre le
  [module 20](curriculum/module-20-codebook-to-lifecycle.fr.md).

## Du RDF avec chaque paquet

Les trois paquets écrivent du RDF, pour des besoins différents :

- **`ddi to-jsonld`** écrit un résumé d'une étude (ses variables, questions,
  concepts et univers) dans le vocabulaire DDI-RDF Discovery de la DDI
  Alliance, pour un catalogue de données. Il ne se reconvertit pas. Voir
  [Données liées : RDF et SPARQL](interoperability.fr.md#donnees-liees-rdf-et-sparql).
- **`ddigraph export --format turtle`** écrit tout le graphe, chaque élément
  et chaque relation, dans le vocabulaire propre à ddigraph, aligné sur
  DDI-RDF Discovery, SKOS et XKOS. Il est accompagné de formes SHACL pour le
  vérifier, et ddigraph peut le recharger.
- **`ddi2sdmx convert --output-prov`** écrit du PROV-O : chaque liste de
  codes, code, concept et composant SDMX, l'élément DDI d'où il vient, et le
  fichier et la ligne de cet élément.

## Pour aller plus loin

- [La documentation de ddigraph](https://pbisson44.github.io/ddigraph/fr/) et
  [celle de ddi2sdmx](https://pbisson44.github.io/ddi2sdmx/fr/), en français
  et en anglais, chacune avec son propre cours.
- [Convertir une étude en fragments](colectica.fr.md#convertir-une-etude-en-fragments),
  pour les options de `to_fragment()`.
- [Travailler avec d'autres outils](interoperability.fr.md), pour toutes les
  autres façons dont `ddi-l` échange des métadonnées.
