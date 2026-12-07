---
description: >-
  Le guide de développement de ddi-l : environnement, contrôles qualité,
  générateur de code XSD, architecture, documentation et publication.
---

# Guide de développement

Merci de contribuer à améliorer `ddi-l` ! Deux documents couvrent la
contribution :

- [`CONTRIBUTING.md`](https://github.com/pbisson44/ddi-l/blob/main/CONTRIBUTING.md),
  sur GitHub, est la version courte : préparer l'environnement, lancer les
  contrôles, ouvrir une pull request. Commencez par là.
- Ce guide est la référence détaillée qui le complète : l'architecture, le
  générateur de code à partir des XSD, l'ajout d'une version de DDI, les
  moteurs XML, la chaîne de documentation et le processus de publication.

## Préparer votre environnement

**Python 3.11 ou plus récent** est requis. Le projet est géré avec
[uv](https://docs.astral.sh/uv/), et `uv.lock` est la source unique de vérité
pour les versions des dépendances ; la CI installe à partir de ce fichier
avec `--locked`.

```bash
uv sync --group dev              # Dépendances d'exécution et de développement
uv sync --group dev --extra full # ...plus le backend optionnel lxml
uv sync --group docs             # Chaîne de production de la documentation
```

`uv.lock` installe `ddi-l-native` sous la forme de son remplaçant en Python
pur (`native/fallback/`) : aucune de ces commandes ne demande Rust, et les
tests tournent avec lxml ou la bibliothèque standard.
[Les backends XML](#les-backends-xml) disent comment construire et tester le
noyau natif.

Préfixez les commandes avec `uv run` (`uv run pytest`), ou activez
l'environnement avec `source .venv/bin/activate`.

!!! note "`full` est un extra, pas un groupe de dépendances"
    Le backend optionnel `lxml` est déclaré sous
    `[project.optional-dependencies]` : il s'installe donc avec
    `--extra full`. Le demander comme groupe (`--group full`) échoue.

Si vous préférez pip :

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e '.[full]' ./native/fallback --group dev   # pip 25.1+ reads groups
```

## Contrôles qualité

Exécutez-les avant d'ouvrir une pull request :

```bash
uv run ruff format --check .   # Formatage
uv run ruff check .            # Linting (inclut les docstrings Google)
uv run mypy src tests          # Vérification de types (bloquante en CI)
uv run pytest                  # Tests, scénarios Gherkin, 93 % de couverture (lignes+branches)
uvx pip-audit --strict         # Scan de vulnérabilités
git diff --exit-code           # Un run de tests ne doit modifier aucun fichier suivi
```

`pytest` tourne sur tous les cœurs (`-n auto`, pytest-xdist) ; passez `-n 0`
pour un seul processus, comme le demande `--pdb`.

`ruff` et `mypy` sont épinglés à des versions exactes dans le groupe `dev`.
Une nouvelle version de l'un ou l'autre peut changer ce qui constitue une
violation : l'épinglage est ce qui rend la CI reproductible. Mettez-le à jour
délibérément, dans un commit dédié.

Le Makefile fournit également :

```bash
make qa                        # Les contrôles ci-dessus, puis les métriques de qualité
make release-check             # Construit les distributions et vérifie l'empaquetage
make docs-build                # Construit la documentation en mode strict
make docs-serve                # Serveur de prévisualisation
```

[Assurance qualité](quality.fr.md) explique à quoi sert chaque contrôle, les
conventions de nommage que `tests/test_naming_conventions.py` fait respecter,
comment écrire un scénario Gherkin (`tests/features/`), et les métriques de
qualité avec leurs seuils.

`make release-check` est le contrôle déterminant avant une publication. Il
construit les deux distributions, vérifie la présence des XSD intégrés et des
fichiers d'exemple, vérifie que `ddi_l` est le *seul* paquet de premier niveau
dans la roue, puis installe la roue dans un environnement virtuel vierge et y
valide un document.

### Tests de mutation

La couverture dit qu'une ligne a été exécutée. Elle ne dit pas qu'un test
remarquerait une erreur dans cette ligne. `mutmut` le vérifie : il apporte de
petites modifications au code (des « mutants »), lance les tests et signale
chaque modification qu'aucun test n'a remarquée (un « survivant »).

```bash
make mutation                           # mutmut run, puis la vérification
uv run mutmut results                   # ce qui a survécu
uv run mutmut show <nom-du-mutant>      # le diff d'un survivant
uv run mutmut run <nom-du-mutant>       # revérifier après avoir ajouté un test
```

**Portée.** `[tool.mutmut]` dans `pyproject.toml` liste dix-huit modules qui
contiennent de vrais embranchements : le lint, la base de faits que ses
règles partagent et ce que le lint incrémental garde, les règles Colectica,
la lecture et l'édition des conditions, le langage de spécification avec son
évaluateur et son encodage pour le solveur, la conformité avec son index du
questionnaire, ce qu'un répondant atteint dans un flux, la validation, les
entrées-sorties, la conversion, et le découpage d'un document en un élément
par fragment. Pas les modèles générés, dont presque tous
les mutants sont équivalents.

**La barrière.** `tests/mutation_baseline.txt` liste les survivants connus.
`scripts/check_mutation.py` échoue quand survit un mutant que la liste ne
nomme pas, et quand un mutant listé ne survit plus : la liste ne peut que
raccourcir. `.github/workflows/mutation.yml` lance les deux chaque mois
(le 1er) et sur demande ; une exécution complète dure des heures, elle ne
tourne donc pas sur chaque PR.

**Exemples.** Sous mutmut, chaque test de propriété tire au plus 30
exemples, les mêmes à chaque exécution (`tests/helpers/examples.py`) : il
tourne une fois par mutant qu'il couvre, et un mutant doit être attrapé à
chaque exécution ou jamais. La suite elle-même en tire 300.

**Quand la vérification échoue sur un nouveau survivant**, lancez
`mutmut show <nom>` et décidez :

- **Un vrai manque** : un test attraperait une erreur comme celle-ci. Écrivez
  ce test.
- **Équivalent** : aucun test ne peut distinguer le mutant de l'original, par
  exemple `getattr(node, "nsmap", )` au lieu de `getattr(node, "nsmap", None)`.
  Ajoutez le nom à la liste avec `# equivalent:` et la raison.
- **Moteur stdlib seulement** : l'exécution utilise lxml, donc une modification
  du code que seul le moteur de la bibliothèque standard exécute survit.
  Ajoutez `# stdlib backend only:` et la raison.
- **Moteur natif seulement** : de même pour le code que seul le moteur natif
  exécute, comme ce que garde le lint incrémental (`ddi_l/_incremental.py`) ;
  ses tests tournent sur le moteur natif. Ajoutez `# native backend only:` et
  la raison.

Modifier une fonction renumérote ses mutants. Après une telle modification,
lancez `uv run python scripts/check_mutation.py --update`, qui garde les
raisons des entrées toujours présentes, et relisez le diff de la liste.

## Normes de codage

- **Longueur de ligne** : 88 caractères.
- **Linting** : `ruff` avec les jeux de règles `E`, `F`, `W`, `I`, `N`,
  `UP`, `B`, `SIM`, `RUF` et `D` (docstrings Google).
- **Types** : `mypy` sur `src/` et `tests/`, bloquant en CI.
- **Docstrings** : Style Google avec sections `Args:`, `Returns:`, `Raises:`.
- **Tests** : `pytest` avec `pytest-cov`, `hypothesis` et `pytest-bdd`.
  Seuil de couverture : 93 % des lignes et des branches ensemble.
- **Noms** : publics, internes au paquet ou privés au module, tels que les
  définit l'[assurance qualité](quality.fr.md#conventions-de-nommage).
- **Imports** : L'intégration isort de Ruff gère l'ordre.

## Pipeline de génération de code à partir des XSD

Toutes les classes de modèles sont générées à partir des fichiers XSD DDI 3.3.
Le XSD est la source unique de vérité pour les champs, l'ordre des éléments,
les espaces de noms et la documentation.

### Fonctionnement

1. `codegen/xsd_introspect.py` extrait le modèle de contenu complet du XSD :
   l'arbre ordonné des particules, la cardinalité, les espaces de noms, les
   attributs, l'indicateur mixte et le texte `xs:documentation`.
2. `codegen/generate_model_bases.py` émet des dataclasses de base (champs
   uniquement) sous `src/ddi_l/models/_generated/`. Chacune porte ses champs
   dérivés du XSD ainsi que trois tables de classe : `_FIELD_XML_MAP` (nom de
   champ vers balise et type), `_ATTR_XML_MAP` (nom de champ vers attribut XML)
   et `_ELEMENT_ORDER` (l'ordre des enfants déclaré par le XSD). Il émet aussi
   `_generated/label_slots.py`, une table couvrant tout le schéma indiquant
   quels éléments peuvent porter un `r:Label` ; la règle de lint
   `ddi.maintainable.labels` s'en sert pour ne jamais exiger un libellé que le
   schéma n'autorise pas, et `ALLOW_LABELS` en est dérivé à la création de la
   classe plutôt que tenu à la main. Une seconde table couvrant tout le schéma,
   `_generated/fixed_attributes.py`, recense les attributs que le XSD fixe à
   une valeur donnée ; la conversion JSON vers XML les supprime, puisqu'un
   attribut fixé par le schéma ne porte aucune information et que le réécrire
   ferait rendre au aller-retour plus que ce qu'on lui a fourni. Trois autres
   servent la fidélité des allers-retours : `_generated/child_order.py` donne
   les enfants de chaque modèle de contenu par groupes de rang (les membres
   d'un choix répétable partagent un rang, si bien que leur entrelacement est
   conservé), dont les modèles se servent pour remettre dans l'ordre du schéma,
   à toute profondeur, le contenu qu'ils conservent sans le mapper ;
   `_generated/element_layout.py` indique quels éléments vides portent du
   texte, l'ordre de déclaration des attributs et les têtes des groupes de
   substitution, pour l'écrivain Colectica (`ddi_l.colectica`) ; et
   `_generated/fragment_items.py` liste chaque type d'élément qu'un
   `ddi:Fragment` peut contenir, à partir de quoi `ddi_l.models.items`
   enregistre un modèle pour chaque type sans classe écrite à la main.
3. Le moteur XML générique de `MaintainableBase.from_xml()` / `.to_xml()`
   (`src/ddi_l/models/base.py`) pilote la sérialisation à partir de ces tables
   et émet les enfants dans l'ordre déclaré par le XSD. Tout ce que les tables
   ne nomment pas est préservé tel quel via le passthrough `other_elements` /
   `other_attributes` : un aller-retour ne perd jamais de contenu.
4. Les classes écrites à la main dans `src/ddi_l/models/*.py` héritent des
   bases générées et n'ajoutent que des helpers, de la validation et des
   constructeurs de commodité.

### Régénérer les modèles

```bash
uv run python -m codegen.generate_model_bases
```

La CI inclut un contrôle de dérive qui échoue si le code généré diffère de ce
que le XSD produirait :

```bash
uv run python -m codegen.generate_model_bases
git diff --exit-code src/ddi_l/models/_generated/
```

Ne modifiez jamais les fichiers sous `_generated/` manuellement.

### Audit de couverture

`uv run python -m codegen.coverage_audit` régénère
`codegen/COVERAGE_AUDIT.md`, qui mesure la part du XSD exposée par la couche
générée sous forme de champs nommés par rapport à celle préservée via le
passthrough.

## Prendre en charge une nouvelle version de DDI

Cette section existe pour que la prochaine personne n'ait pas à rétro-concevoir
ce qui est lié à une version de DDI. C'est délibérément un cadre de décision et
non un script de migration : DDI 4.0 n'est pas entièrement publié, et un plan
détaillé écrit contre une spécification qui n'a pas atterri serait de la
fiction.

### Ce qui est réellement couplé à la version

Le point le plus souvent mal compris à propos de ce paquet :

!!! warning "La validation est multi-version. La couche de modèles ne couvre que 3.3."
    `doc.validate(version="3.1")` fonctionne vraiment. `ddi_l.models.*` est un
    **modèle DDI 3.3** qui se trouve aussi valider des documents 3.1 et 3.2.
    Ajouter `"3.4"` à `SUPPORTED_SCHEMA_VERSIONS` vous apporterait la
    validation, et rien d'autre.

| Point de couplage | Où | Notes |
| --- | --- | --- |
| XSD intégrés | `src/ddi_l/schemas/ddi/v3_1/`, `v3_2/`, `v3_3/` | Livres dans la roue ; résolus via `importlib.resources` |
| Versions prises en charge | `_schema_versions.SUPPORTED_SCHEMA_VERSIONS` | Pilote `normalize_version()` et le `--version` de la CLI |
| Modèles d'espaces de noms | `_schema_versions._SCHEMA_NAMESPACE_TEMPLATES` | Suppose que chaque espace de noms est `ddi:{module}:{suffix}` |
| Sommes de contrôle | `_schema_versions.SCHEMA_ARCHIVE_CHECKSUMS` | SHA-256 par version ; vérifiée au téléchargement |
| Rafraîchissement | `schema_sync.update_schema_package()` | Télécharge et réécrit une arborescence `v3_x/` |
| Détection de version | `schema_loader/_versions.py` | Déduit la version depuis l'espace de noms ou `schemaLocation` |
| **Point d'entrée de la génération** | `codegen/xsd_introspect.py` | **Figé sur 3.3** : `SCHEMA_DIR = .../v3_3`, `ENTRY_SCHEMA = instance_3_3.xsd`, et une table d'espaces de noms littérale |

### Voie A : une nouvelle version mineure DDI 3.x

Cette voie est balisée ; 3.1 et 3.2 ont toutes deux été ajoutées ainsi.

1. Enregistrez le SHA-256 de l'archive dans `SCHEMA_ARCHIVE_CHECKSUMS`.
2. Lancez `update_schema_package("3.x")` pour peupler
   `src/ddi_l/schemas/ddi/v3_x/`.
3. Ajoutez la version à `SUPPORTED_SCHEMA_VERSIONS`.
4. Vérifiez que la convention `ddi:{module}:{suffix}` tient toujours. Si la
   version ajoute un espace de noms, `tests/test_schema_versions.py` échouera :
   il dérive l'ensemble attendu des XSD livres plutôt que de faire confiance à
   la liste écrite à la main.
5. Décidez **explicitement** si la couche de modèles générée passe à la nouvelle
   version. Ce n'est ni automatique ni gratuit : régénérer contre un nouveau XSD
   modifie `_FIELD_XML_MAP`, `_ATTR_XML_MAP` et `_ELEMENT_ORDER`, donc la sortie
   sérialisée, donc l'ensemble des fixtures de référence sous
   `tests/fixtures/`. Traitez cela comme un changement
   cassant.

### Voie B : DDI 4.0

Ne supposez pas qu'il s'agit de la voie A avec un numéro plus grand. Cette
section consigne ce que dit le modèle **DDI Lifecycle 4.0 bêta 4**, lu dans
l'étiquette `v4.0-beta.4` (janvier 2026) de
[ddialliance/ddimodel](https://github.com/ddialliance/ddimodel), la version que
la DDI Alliance a présentée comme la
[dernière bêta avant l'examen public](https://ddialliance.org/news/ddi-lifecycle-v4.0-beta-4-review).
Ce sont des faits sur une bêta : revérifiez chacun contre la version finale
avant de construire dessus.

**Générer à partir du modèle, pas du XSD.** 4.0 part du modèle. Sa source est
un ensemble de fichiers CSV gérés avec COGS (le Convention-based Ontology
Génération System de la DDI Alliance), et le XML Schéma n'est qu'un des quelque
douze formats que COGS en génère, avec JSON Schéma, OWL, SHACL, ShEx, UML XMI,
LinkML et une bibliothèque C#. `codegen/xsd_introspect.py` pourrait introspecter
le XSD publié, mais les CSV en disent davantage :

| Source | Contenu |
| --- | --- |
| `ItemTypes/<Nom>/<Nom>.csv` | 172 types d'items (les objets identifiables), une ligne par propriété avec son type et sa cardinalité |
| `CompositeTypes/<Nom>/<Nom>.csv` | 320 types de valeurs structurées |
| `ItemTypes/<Nom>/Extends.<Base>` | Héritage : 72 types d'items étendent `Versionable`, 42 `Maintainable`, les autres l'une de neuf autres bases abstraites |
| Colonnes `DeprecatedNamespace`, `DeprecatedElementOrAttribute` | Pour 2 325 des 2 631 propriétés, l'espace de noms 3.3 d'origine et s'il s'agissait d'un élément ou d'un attribut ; les 306 autres sont nouvelles en 4.0 |
| `Topics/` | Huit regroupements : Agent, Classification, Data Capture, Data Description, Foundational et Study, plus les fourre-tout « All Content Items » et « Non-Packaging Items » |

Les colonnes `Deprecated*` sont les plus utiles pour ce paquet : la
correspondance 3.3 vers 4.0 fait partie du modèle, elle n'est pas à
rétro-concevoir.

**La convention d'espaces de noms ne survit pas.** La construction officielle
publie le XSD dans un seul espace de noms, `ddi:instance:4_0`
(`cogs publish-xsd ... --namespace "ddi:instance:4_0"` dans
`build/build-windows.bat`), là où 3.3 en compte dix-sept. `_build_release()`
formate chaque espace de noms depuis un modèle unique `ddi:{module}:{suffix}`,
et le générateur écrit un module Python par espace de noms : ni l'un ni l'autre
ne se transpose. 4.0 a besoin de sa propre description de version, et les
modules générés d'une autre clé de regroupement : les thèmes du modèle, ou
l'espace de noms 3.3 majoritaire de chaque type d'après les colonnes
`Deprecated*`, ce qui garderait les noms de modules actuels.

**L'inclusion devient référence.** Une propriété dont le type est un type
d'item est une référence, et 635 propriétés le sont. Un `VariableScheme` 4.0
liste des `VariableReference` au lieu de contenir des éléments `Variable` : les
items sont autonomes et les schémas pointent vers eux. Les modèles écrits à la
main supposent l'imbrication 3.3 (un `Document` parcourt `StudyUnit` →
`LogicalProduct` → `VariableScheme` → `Variable`) ; c'est donc le changement de
plus grande portée, bien au-delà d'un renommage.

**Identification.** Chaque item 4.0 a une `URN` obligatoire en plus de
`Agency`, `ID` et `Version` (`Settings/Identification.csv` et
`Identification.Mixin.csv`). La mécanique de référence 3.3 s'y transpose, mais
l'URN n'est plus facultative.

**Un successeur, avec un long chevauchement.** La DDI Alliance présente 4.0
comme le contenu de 3.3 dans une structure qui prend en charge plusieurs
syntaxes : il succède à 3.3 au lieu de coexister avec lui comme DDI-CDI. Les
fichiers 3.3 resteront en usage des années, donc la conclusion ne change pas :
ajouter un second paquet de modèles à côté de l'existant plutôt que migrer
`ddi_l.models`, ce qui casserait tous les consommateurs sans rien apporter à
ceux qui ont encore des données 3.3.

**La fidélité de l'aller-retour reste ouverte.** Le passthrough
`other_elements` / `other_attributes` et les fixtures de référence sont les
garanties sur lesquelles ce paquet est bâti. Le modèle ne dit rien de leur
transposition ; tranchez avant de prototyper.

#### Ordre de travail suggéré

1. **Attendre la version finale.** Les propriétés et types de la bêta peuvent
   encore changer.
2. **Validation seule.** Intégrer le XSD 4.0, ajouter une description de
   version qui contourne le modèle d'espaces de noms 3.x, apprendre à
   `schema_loader/_versions.py` l'espace de noms `ddi:instance:4_0`, et ajouter
   `"4.0"` à `SUPPORTED_SCHEMA_VERSIONS`. C'est la voie A plus cette seule
   exception, et cela donne `validate(version="4.0")` sans toucher aux modèles.
   Prenez les noms de fichiers et le schéma d'entrée dans le paquet publié ;
   ils ne figurent pas dans le dépôt du modèle.
3. **Modèles.** Ajouter à `codegen/` une seconde entrée qui lit les CSV COGS à
   une étiquette `ddimodel` figée et écrit les bases générées dans un paquet
   distinct (par exemple `ddi_l.models_v4`), en réutilisant la table de types
   de `generate_model_bases.py`. Laisser le pipeline 3.3 intact.
4. **Conversion.** Construire une table de correspondance 3.3 ↔ 4.0 à partir
   des colonnes `Deprecated*` et fonder la conversion dessus. Les 306 nouvelles
   propriétés demandent des décisions à la main.

### Invariants à défendre, quelle que soit la voie

Ce sont eux qui font qu'une migration future reste circonscrite au lieu de
devenir une réécriture :

- **Tout ce qui est généré reste derrière `src/ddi_l/models/_generated/`** et
  n'est consommé que comme classes de base. Le code écrit à la main ne doit
  jamais importer les rouages du générateur. Cette couture est ce qui rend le
  remplacement du générateur circonscrit.
- **Le contrôle de dérive reste vert.** Régénérer sur un arbre propre doit être
  sans effet, afin qu'un rafraîchissement de schéma et une modification du
  générateur restent distinguables en revue.
- **`SCHEMA_ARCHIVE_CHECKSUMS` reste renseigné**, pour la même raison.
- **Une seule liste d'espaces de noms.** `codegen/xsd_introspect.py` et
  `_schema_versions.py` énumèrent tous deux les espaces de noms DDI ;
  `tests/test_schema_versions.py` les compare aux schémas livres. Lancez-le si
  vous touchez l'un des deux.

### Espaces de noms synthétiques, et la règle qui les encadré

`_schema_versions._SYNTHETIC_NAMESPACE_TEMPLATES` déclare
`urn:ddi-l:extension:process:1` et `urn:ddi-l:extension:methodology:1`.
**Aucune version de DDI Lifecycle ne déclare l'un ou l'autre.** Ils accueillent
des types de modèles que DDI 3.3 ne définit pas : `Process`, `ProcessStep`,
`ProcessControl`, `ProcessMethod`, leurs schemes, ainsi que `MethodologyItem`,
`MethodologyScheme` et `ReviewEvent`. Le vocabulaire de processus propre à DDI
(`ProcessingEvent`, `ProcessingInstruction`, `ControlConstruct`) se trouve dans
`ddi:datacollection:3_3` et est modélisé séparément.

**La règle : un type qui a une place dans le schéma doit l'utiliser.** Les
espaces de noms synthétiques ne servent qu'au contenu que DDI ne définit pas.
`Methodology`, par exemple, est un élément DDI 3.3 et s'écrit dans
`ddi:datacollection:3_3`.

`tests/test_namespace_provenance.py` vérifie les deux volets : aucun modèle ne
peut émettre un espace de noms en forme de `ddi:` qui ne soit ni déclaré par le
schéma ni enregistré comme synthétique, et aucun type dans un espace de noms
synthétique ne peut porter le nom d'un élément réel des XSD. Ajouter un nouveau
type synthétique impose de l'inscrire explicitement : c'est donc une décision,
pas un accident.

Les espaces de noms synthétiques ne sont délibérément **pas** de la forme
`ddi:`, afin que personne ne les prenne pour des espaces de noms de la DDI
Alliance, et ils ne portent aucune version DDI : toutes les versions pointent
vers le même URI. La détection de version n'utilise que l'espace de noms
`instance` et le nom du fichier de schéma.

## Vue d'ensemble de l'architecture

```text
src/ddi_l/
  __init__.py                # API publique : new_study, open_ddi, Document
  document.py                # Document, DDIDocument, DDIFragment, StudyCursor
  _document_maintainables.py # Helpers de recherche / rattachement
  _document_namespaces.py    # Gestion des espaces de noms pour Document
  models/
    base.py                  # InternationalString, Reference, MaintainableBase
                             # et le moteur generique from_xml / to_xml
    _generated/              # Bases generees (champs uniquement, ne pas editer)
    datacollection/          # Types DataCollection (seul sous-paquet de modeles)
    logicalproduct.py        # Variables, listes de codes, categories, NCubes
    conceptualcomponent.py   # Concepts, univers, variables conceptuelles
    reusable.py, study.py, archive.py, group.py, physical.py, process.py,
    quality.py, comparison.py, methodology.py, classification.py, ...
  schema_loader/             # Resolution des schemas, validation, conversion JSON
  schemas/                   # XSD DDI 3.1 / 3.2 / 3.3 integres (CC-BY-4.0)
  examples/                  # Instances et fixtures d'exemple empaquetees
  validation.py              # Validation de haut niveau
  lint.py                    # Moteur lint et regles
  cli.py                     # Point d'entree CLI (`ddi`)
  io.py                      # Lecture/ecriture bas niveau et streaming
  index.py                   # Index d'identifiants pour find() / references
  registry/                  # Registre des types maintainable
  schema_sync.py             # Rafraichit le lot de schemas integre
```

Répertoires de support hors du paquet : `codegen/` (générateurs à la
construction), `tests/`, `benchmarks/`, `demo/` et `docs/`. Aucun n'est
empaqueté : rien de ce qu'ils contiennent ne peut servir de point d'entrée
console ni être importe à l'exécution.

## Les backends XML

`lxml` est un accélérateur optionnel installé avec `ddi-l[full]`, et le noyau
natif (`native/`, la wheel `ddi-l-native` dont dépend `ddi-l`) en est un autre.
Leur présence ne doit pas changer ce que `ddi-l` entend par un document.
`DDI_L_XML_BACKEND=native|lxml|stdlib` choisit le backend d'une exécution des
tests.

`ddi-l-native` est publié deux fois à chaque version : des wheels compilées
pour les plateformes de `.github/workflows/publish.yml`, et un remplaçant en
Python pur (`native/fallback/`) que pip prend partout ailleurs. Importer le
remplaçant lève `ModuleNotFoundError` : `ddi-l` se rabat sur lxml ou la
bibliothèque standard, et l'installer ne compile jamais Rust. `uv.lock`
installe le remplaçant ; construisez le vrai noyau par-dessus (Rust et, sous
Windows, les Build Tools de Visual Studio avec la charge de travail C++), puis
lancez avec `--no-sync`, puisque `uv sync` et `uv run` remettent le
remplaçant :

```bash
DDI_L_XML_BACKEND=lxml uv run pytest
uv pip install --reinstall-package ddi-l-native ./native
DDI_L_XML_BACKEND=native uv run --no-sync pytest --no-cov
```

Les éléments natifs se comportent comme ceux de la bibliothèque standard : le
backend natif partage les fonctions du backend stdlib dans
`ddi_l/_etree.py` et n'en diffère que par l'analyse. Le code en Python pur est
la référence : `tests/test_native.py` compare l'analyseur à celui de la
bibliothèque standard (et le teste au hasard), et les empreintes et l'index de
la source natifs à `ddi_l/_lossless.py`.

Le code Rust est dans `native/`. Après une modification, reconstruisez
l'extension et lancez ses vérifications :

```bash
uv pip install --reinstall-package ddi-l-native ./native
cd native && cargo fmt --check && cargo clippy --all-targets -- -D warnings
```

Sur le moteur natif, ce que le lint et `revise` lisent d'un élément est gardé
sous l'empreinte de son contenu (`ddi_l/_incremental.py`) : un appel suivant
ne relit que ce qui a changé. Un lecteur passé à `per_element` ou à
`per_chunk` ne doit dépendre que de l'élément. Une règle de `_PER_ITEM`
(`ddi_l/colectica_lint.py`) doit signaler un élément à partir de cet élément
seul, par `LintContext.finding`. `tests/test_incremental.py` vérifie, après des
modifications au hasard, que chaque passe signale ce que signale une passe
qui relit tout.

La différence de résolution des préfixes entre stdlib et lxml mérite d'être
comprise avant de toucher à la sérialisation :

- **`ElementTree` (bibliothèque standard)** résout les préfixes au moment de la
  *sérialisation*, depuis un registre. ddi-l tient ce registre lui-même, par
  fil ou par tâche (il n'écrit jamais celui d'ElementTree, commun à tout le
  processus) : un préfixe enregistré en construisant un document affecte tous
  les suivants dans le même fil.
- **`lxml`** résout depuis le `nsmap` de chaque élément, **figé à la création
  de l'élément**. Il ne peut pas être redéfini sur place, d'où le fait que
  `apply_namespace_map()` renvoie une racine au lieu d'en muter une.

Cette asymétrie est la source la plus fréquente de comportements propres à un
backend : lancez la suite sur chaque backend quand vous touchez à la
sérialisation.

### Ce qui est garanti

- **Les documents produits par `ddi-l` sont sérialisés en octets identiques sur
  les deux backends.** Chaque espace de noms DDI reçoit son préfixe canonique,
  et les déclarations sont hissées sur la racine. `tests/test_backend_parity.py`
  le vérifie.
- **Un aller-retour ne modifie jamais le contenu**, sur l'un ou l'autre
  backend : mêmes éléments, mêmes noms qualifiés, mêmes attributs, même texte.

### Ce qui n'est pas garanti

L'aller-retour d'un fichier tiers dont les espaces de noms sont disposés
autrement que les nôtres (racine préfixée et redéclarations `xmlns=` par
élément, comme dans le `Quality_of_Life.xml` livré) peut différer par
l'*écriture des préfixes* entre les backends. lxml reproduit la disposition
source ; la bibliothèque standard la canonise sur la racine. Les documents sont
sémantiquement identiques.

Obtenir l'égalité octet par octet imposerait de reconstruire, dans `write()`,
chaque sous-arbre qui porte son propre `nsmap` : un coût réel sur le chemin le
plus chaud pour une question de préfixes. Toute modification doit garder la
bibliothèque standard sur les préfixes canoniques `c:`/`d:`/`l:` ; mesurez les
deux backends sur `Quality_of_Life.xml` et `example_instance.xml`.

## Schémas intégrés

Les XSD DDI sont livres dans le paquet, sous `src/ddi_l/schemas/`, afin que la
validation fonctionne hors ligne depuis un simple `pip install ddi-l`.
Résolvez-les toujours via `importlib.resources`
(`resources.files("ddi_l.schemas")`), jamais via un chemin relatif à la racine
du dépôt : un tel chemin fonctionne dans un clone et casse dans une roue
installée.

Les schémas sont sous licence CC-BY-4.0 de la DDI Alliance. `license.txt` et
`readme.txt` sont redistribués avec eux pour satisfaire l'attribution et
doivent rester dans la distribution.

## Documentation

Le site de documentation est construit avec [Zensical](https://zensical.org/),
en anglais et en français. Les pages vont par paires `.en.md` / `.fr.md` :
**mettez à jour les deux** lorsque vous modifiez du contenu destiné aux
utilisateurs.

```bash
make docs-serve    # Prévisualisation en direct (anglais) ; `python scripts/docs.py serve --lang fr` pour le français
make docs-build    # Construit les deux langues dans site/ et échoue au moindre avertissement
```

Zensical construit une langue à la fois et n'a pas de hooks de construction :
`scripts/docs.py` prépare donc chaque langue d'abord. Il copie `docs/` dans
`.docs-build/<langue>/`, garde les pages de cette langue sans leur suffixe
(`index.fr.md` devient `index.md`) en réécrivant les liens en conséquence, et
remplit les pages générées :

- les [corrigés](curriculum/answer-keys.fr.md) du programme, réunis par
  `scripts/docs_answer_keys.py` à partir des réponses `??? success` de chaque
  module. Ajoutez ou modifiez une réponse dans le module, jamais sur la page
  des corrigés ;
- les [règles lint](lint-rules.fr.md), rendues par `scripts/docs_lint_rules.py`
  à partir du registre des règles.

Le site est configuré dans le format propre à Zensical : `zensical.toml` pour
le site anglais et `zensical.fr.toml` pour le site français. Le fichier
français est le fichier anglais avec le texte en français (la description, les
titres de la navigation, la langue du thème, les libellés du bouton de palette
et l'annonce) ; `tests/test_docs_site_config.py` vérifie qu'ils listent les
mêmes pages et que tous les autres réglages concordent : une modification du
thème, des extensions Markdown ou des plugins va donc dans les deux fichiers. La
construction écrit l'anglais à la racine de `site/` et le français sous
`site/fr/`, comme le site publié les sert.

Les personnalisations du thème sont dans `docs/overrides/` : la bannière de la
page d'accueil (`home.html`, remplie à partir de l'en-tête `hero:` de
`docs/index.*.md`), la barre d'annonce (`main.html`, texte dans
`extra.announce`), le sélecteur de langue qui garde le lecteur sur la même
page, et le bouton de modification qui ouvre le fichier `.en.md` ou `.fr.md` de
la page. Les couleurs sont dans `docs/assets/stylesheets/palette.css` et la mise
en page dans `site.css`. Le logo, le favicon et leurs règles d'usage sont
décrits dans les [ressources de marque](assets/README.fr.md).

Une version publie le site avec `.github/workflows/deploy-docs.yml` : il le
construit et le valide dans la branche `gh-pages` sous `latest/`, avec une page
racine qui y redirige et une page 404 qui envoie les anciens liens (sans
`latest/`, ou sous un numéro de version) vers la même page sous `latest/`.

### Versions de la chaîne de documentation

`uv.lock` fige les versions exactes ; l'intégration continue et le déploiement
installent avec `uv sync --locked --group docs`. Zensical est plafonné sous sa
prochaine version mineure dans `pyproject.toml`, puisqu'une mineure 0.x peut
changer de comportement, afin qu'une mise à niveau soit adoptée délibérément ;
Dependabot la propose sous forme de pull request testée.
`tests/test_docs_site_config.py` vérifie que chaque plugin activé dans
`zensical.toml` est fourni par le groupe `docs`.

### `VIRTUAL_ENV does not match the project environment path`

Un avertissement de uv, pas un réglage du projet : rien dans ce dépôt ne choisit
un chemin d'environnement. Il signifie que votre shell a un virtualenv actif
tandis que uv résout celui du projet ailleurs, généralement parce que
`UV_PROJECT_ENVIRONMENT` est définie dans votre profil. Annulez-la, pointez-la
vers le `.venv` de ce dépôt, ou passez `--active` pour que uv utilise
l'environnement actuellement activé.

## Publier une version

Les versions sont publiées sur PyPI par `.github/workflows/publish.yml` au moyen
de la [publication de confiance](https://docs.pypi.org/trusted-publishers/)
(OIDC, sans jeton d'API), avec des attestations PEP 740.

### Configuration initiale

1. Sur [PyPI](https://pypi.org/manage/account/publishing/) et
   [TestPyPI](https://test.pypi.org/manage/account/publishing/), ajoutez un
   éditeur de confiance pour chacun des projets `ddi-l` et `ddi-l-native` :
   propriétaire `pbisson44`, dépôt `ddi-l`, workflow `publish.yml`,
   environnement `pypi` (TestPyPI : `testpypi`).
2. Dans les paramètres du dépôt GitHub, créez les environnements `pypi` et
   `testpypi`. Si `pypi` exige un relecteur, chaque version, l'automatique
   comprise, attend cette approbation avant de téléverser, d'étiqueter et de
   créer la Release.

Seul `pbisson44/ddi-l` publie. Dans une copie du dépôt, comme un fork ou le
dépôt de travail `pbisson44/ddi`, une poussée sur `main` ne publie rien.

### À chaque version

1. Fixez la version et la date de publication en une commande :

    ```bash
    uv run python scripts/set_version.py 0.3.0 --date 2027-01-15
    # ou : patch, minor, major au lieu de la version ; --date vaut aujourd'hui par défaut
    ```

    ddi-l et ddi-l-native partagent une version. Le script l'écrit dans
    `pyproject.toml` (avec la dépendance `ddi-l-native==X.Y.Z`),
    `native/pyproject.toml`, `native/Cargo.toml`, `native/Cargo.lock`,
    `native/fallback/pyproject.toml`, `CITATION.cff`, les citations du
    README et de la page d'accueil ; il règle `date-released` et l'année des
    citations, puis lance `uv lock`. Il n'écrit rien tant que chaque fichier
    ne correspond pas. Quand il ouvre une nouvelle série, ajoutez-la au
    tableau de `SECURITY.md` ; le script le signale. `tests/test_release_metadata.py`
    et le workflow de publication refusent une version où elles diffèrent,
    et `tests/test_set_version.py` échoue quand un autre fichier se met à
    indiquer la version.
2. Dans `docs/release-notes.en.md` et `docs/release-notes.fr.md`, remplacez à
   la main le titre `## X.Y.Z (unreleased)` (`(non publiée)`) par `## X.Y.Z`,
   dans la même demande de fusion. Les notes de version sont un historique,
   le script n'y touche pas. `tests/test_release_notes.py` fait échouer la
   demande de fusion tant que la version n'a pas de titre `## X.Y.Z` dans
   l'une des deux langues : la section anglaise devient les notes de la
   GitHub Release.
3. Lancez les contrôles locaux : `uv run make release-check` et la suite de
   tests complète.
4. Si vous le souhaitez, un essai à blanc : déclenchez **Publish to PyPI**
   depuis l'onglet Actions, sur la branche de la demande de fusion, avec la
   cible `testpypi`, puis installez depuis TestPyPI dans un environnement
   propre :

    ```bash
    pip install --index-url https://test.pypi.org/simple/ \
        --extra-index-url https://pypi.org/simple/ ddi-l
    ```

5. Fusionnez la demande. Sur `main`, `publish.yml` constate que la version
   n'a pas encore d'étiquette `vX.Y.Z`, et :

    1. lance toute la suite de CI (`ci.yml`) sur le commit fusionné ;
    2. construit ddi-l, les roues de ddi-l-native et les deux sdists, et les
       téléverse sur PyPI ;
    3. étiquette le commit `vX.Y.Z` et crée la GitHub Release, avec la
       section de la version dans les notes anglaises (leurs liens pointés
       vers le site publié, et un lien vers les notes françaises) ;
    4. publie la documentation (`deploy-docs.yml`).

    Une poussée sur `main` qui ne change pas la version ne publie rien.

### À la main

- **Une GitHub Release publiée à la main** publie toujours : son étiquette
  doit être `vX.Y.Z` (ou `X.Y.Z`) pour la version du paquet. Le workflow
  lance la suite, téléverse et publie la documentation ; il ne crée pas de
  Release.
- **Publish to PyPI avec la cible `pypi`**, depuis l'onglet Actions, relance
  un téléversement. Un fichier déjà sur PyPI est sauté : relancer est sans
  risque.
- **Deploy documentation**, depuis l'onglet Actions, republie la
  documentation depuis la branche où il tourne, pour corriger une page entre
  deux versions.

## Soumettre des modifications

1. Forkez le dépôt et créez une branche.
2. Écrivez ou mettez à jour les tests.
3. Mettez à jour les pages anglaise et française pour tout changement visible.
4. Exécutez les contrôles qualité ci-dessus.
5. Commitez avec des messages clairs.
6. Ouvrez une pull request avec un résumé et les références d'issues.
