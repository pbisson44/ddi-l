---
description: >-
  Comment ddi-l assure la qualité : conventions de nommage, types de tests,
  contrôles que chaque changement passe, métriques de qualité et leurs
  seuils, et procédures pour les demandes de fusion, les défauts et les
  versions.
---

# Assurance qualité

Cette page est la référence sur la façon dont `ddi-l` reste correct : à quoi
sert chaque type de test, quels noms sont publics, quels contrôles chaque
changement doit passer, ce qui est mesuré et les procédures qui relient le
tout. Le [guide de développement](DEVELOPMENT.fr.md) explique comment installer
et lancer les outils ; cette page dit à quoi ils servent et quand ils doivent
passer.

Chaque convention nomme le contrôle qui la fait respecter : une convention
sans contrôle dérive.

## Conventions de nommage

### Trois niveaux de noms

| Niveau | Comment il s'écrit | Qui peut l'utiliser | Engagement |
| --- | --- | --- | --- |
| **API publique** | Listé dans `__all__` d'un module public | Tout le monde | Documenté ; modifié seulement avec une note de version |
| **Interne au paquet** | Tout nom d'un module privé (`_x.py`) ; ou, dans un module public, un nom sans tiret bas absent de `__all__` qu'un autre module `ddi_l` importe | Les modules `ddi_l` | Aucun : peut changer à toute version |
| **Privé au module** | Un tiret bas initial : `_helper`, `_Writer`, `_CACHE` | Le module qui le définit (et ses tests en boîte blanche) | Aucun |

Un **module public** n'a aucun segment commençant par un tiret bas dans son
chemin pointé : `ddi_l.lint` et `ddi_l.spec.compile` sont publics ;
`ddi_l._etree`, `ddi_l.schema_loader._validation` et `ddi_l.server._routes`
sont privés, ainsi que tout ce qu'ils contiennent.

### Règles

**Fichiers**

- Les fichiers de module sont en `snake_case.py` minuscule ; un module privé
  commence par un tiret bas (`_lossless.py`). Un module qui ne sert que
  d'autres modules `ddi_l` est privé.
- Les fichiers de test à la racine de `tests/` s'appellent
  `test_<sujet>.py` ; le code de test partagé vit dans `tests/helpers/` et ne
  s'appelle jamais `test_*`. Les fonctionnalités Gherkin vivent dans
  `tests/features/<parcours>.feature`.
- Les scripts de `scripts/` sont des verbes ou des groupes verbaux
  (`check_mutation.py`, `quality_metrics.py`) et s'exécutent depuis n'importe
  quel répertoire.

**Noms**

- Tout module public qui définit un nom public déclare un `__all__`
  statique : une liste de chaînes littérales, triée (règle ruff `RUF022`),
  sans doublon ni nom préfixé par `_`. Chacun de ses noms peut être importé.
- Dans un module public, une fonction ou une classe sans tiret bas initial
  est soit dans `__all__`, soit importée par un autre module `ddi_l`. Tout le
  reste s'écrit avec un tiret bas initial.
- Un nom préfixé par `_` n'est utilisé que par le module qui le définit.
  Quand deux modules ont besoin du même utilitaire, il perd son tiret bas (il
  devient alors interne au paquet) ou passe dans un module privé. On ne va
  jamais le chercher d'un autre module : ni par `from .x import _y`, ni par
  `x._y`.
- Un type qui apparaît dans une signature ou un attribut publics
  (`QuestionMap.item_maps` contient des `ItemMap`) est lui-même public.
- La casse suit la PEP 8 (règles ruff `N`) : fonctions et variables en
  `snake_case`, classes en `CapWords`, constantes en `UPPER_CASE`.
- Les tests peuvent importer des noms préfixés par `_` pour les tester
  directement (tests en boîte blanche). Les définitions d'étapes Gherkin
  n'utilisent que l'API publique.

**Contrôlé par** `tests/test_naming_conventions.py` (qui lit le source avec
`ast`, et couvre donc tous les modules quels que soient les extras
installés), les règles ruff `N` et `RUF022`, et `tests/test_public_api.py`
pour l'espace de noms `ddi_l` de premier niveau. Le code généré sous
`models/_generated/` est exclu : on modifie le générateur.

### Renommer

Renommer un nom public est un changement incompatible : notez-le dans les
notes de version sous **Changements**, dans les deux langues. Renommer un nom
interne au paquet ou privé au module ne demande pas de note. Dans les deux
cas, les noms des mutants suivent celui de la fonction
(`ddi_l.lint.x_element_path__mutmut_3`) : renommez les entrées
correspondantes de `tests/mutation_baseline.txt` dans le même changement ;
les numéros après `mutmut_` ne changent pas.

## Types de tests

| Type | Ce qu'il protège | Où |
| --- | --- | --- |
| **Unitaires et en boîte blanche** | Une fonction ou une classe, chemins d'erreur compris | `tests/test_<module>.py`, `tests/test_<module>_coverage.py` |
| **Fondés sur les propriétés** | Des invariants sur des entrées générées (Hypothesis) : allers-retours, accord des analyseurs | Tests `@given`, exemples dans `tests/helpers/examples.py` |
| **Fichiers de référence et allers-retours** | Une sortie identique octet pour octet sur de vrais exports ; lire puis écrire redonne le même document | `tests/fixtures/golden/`, `test_roundtrip_fidelity.py`, `test_lossless.py` |
| **Parité des moteurs** | Les moteurs bibliothèque standard, lxml et natif s'accordent | `test_backend_parity.py`, `test_native.py` |
| **Garde-fous** | Des invariants du projet : nommage, contenu neutre envers les organisations, empaquetage, coût d'import, configuration de la documentation | `test_naming_conventions.py`, `test_org_agnostic.py`, `test_packaging.py`, `test_import_cost.py` |
| **Acceptation (Gherkin)** | Des parcours d'utilisateur en langue courante, par l'API publique et la commande `ddi` | `tests/features/*.feature`, étapes dans `tests/test_features.py` |
| **Exemples documentés** | Chaque exemple de code de la documentation s'exécute | `test_docs_execution.py` (`-m docs`), `test_docs_r.py` |
| **Tests de mutation** | Les tests remarqueraient une ligne fausse, pas seulement l'exécuteraient | `mutmut`, `tests/mutation_baseline.txt` |
| **Fuzzing** | Du XML aléatoire et abîmé dans l'analyseur natif | `test_native.py -k "fuzzed or damaged"` (mensuel) |

### Écrire un scénario Gherkin

Écrivez-en un quand un changement modifie ce qu'un utilisateur fait ou voit :
une nouvelle commande, une nouvelle façon de créer ou de lire un document,
une erreur différente. Un scénario décrit un comportement avec les mots de
l'utilisateur ; le cas limite d'une fonction relève d'un test unitaire.

- Un fichier `.feature` par parcours, qui commence par **As a / I want / So
  that**.
- Les étapes disent quoi, pas comment : `When I add a variable "Age"
  labelled "Age in years"`, et non `When I call add_variable(name=...,
  label=...)`.
- Réutilisez une étape avant d'en écrire une nouvelle ; chaque définition
  d'étape tient en quelques lignes sur l'API publique.
- Utilisez un **Scenario Outline** avec des **Examples** pour le même
  comportement sur plusieurs entrées (chaque version de DDI, chaque code de
  sortie).
- Un scénario passe avec chaque moteur XML : vérifiez ce que tous les moteurs
  rapportent (un XPath, et non un numéro de ligne, que seul lxml donne).

Les scénarios sont écrits en anglais, comme le code et les messages de
`ddi-l`.

## Contrôles qualité {#controles-qualite}

Chaque demande de fusion passe ces contrôles dans l'intégration continue
avant d'être fusionnée.

| Contrôle | Commande | Tâche de CI |
| --- | --- | --- |
| Mise en forme | `uv run ruff format --check .` | Lint and audit |
| Analyse statique (nommage et docstrings compris) | `uv run ruff check .` | Lint and audit |
| Types | `uv run mypy src tests` | Type check |
| Tests et couverture (lignes + branches ≥ 93 %) | `uv run pytest` | Matrice Python, deux moteurs XML |
| Moteur natif | la suite avec `DDI_L_XML_BACKEND=native` | Native core |
| Métriques de qualité dans leurs seuils | `scripts/quality_metrics.py --check` | Branche Python 3.11 (lxml) |
| Audit des dépendances | `pip-audit --strict` sur l'ensemble verrouillé | Lint and audit |
| Code généré en phase avec le XSD | `python -m codegen.generate_model_bases` + `git diff` | Codegen drift |
| Empaquetage | `make release-check`, puis la suite depuis le sdist | Packaging check |
| La documentation se construit | `scripts/docs.py build --strict` | Documentation build |
| Les exemples documentés s'exécutent | `pytest -m docs` | Documented samples, R examples |
| Un passage des tests laisse l'arbre propre | `git diff --exit-code` | Matrice Python |

Chaque mois, et sur demande, `.github/workflows/mutation.yml` lance les tests
de mutation contre la référence et soumet l'analyseur natif au fuzzing.

`make qa` lance les contrôles de chaque demande de fusion qui ne demandent
aucun service supplémentaire, et finit par la vérification des métriques.

### Couverture

La couverture compte les lignes **et les branches** (`branch = true`) : une
ligne couverte seulement du côté vrai de son `if` ne compte pas comme testée.
`fail_under = 93` dans `[tool.coverage.report]` est le seuil de chaque
branche de la matrice ; les métriques suivent séparément les lignes et les
branches pour qu'une baisse de l'une ou l'autre se voie.

`# pragma: no cover` est réservé au code qu'aucun environnement de test ne
peut atteindre (une branche pour un autre système d'exploitation, un `raise`
défensif après un `match` exhaustif). Dites pourquoi sur la même ligne. Leur
nombre est une métrique plafonnée.

### Tests de mutation

La couverture dit qu'une ligne s'est exécutée ; les tests de mutation disent
qu'un test remarquerait qu'elle est fausse. La portée, la référence et le tri
d'un survivant sont décrits dans le
[guide de développement](DEVELOPMENT.fr.md#tests-de-mutation). Les règles :

- La référence ne fait que rétrécir : un nouveau survivant fait échouer le
  passage mensuel jusqu'à ce qu'il ait un test ou une raison.
- Chaque survivant porte une raison après `#` (`equivalent: ...`,
  `stdlib backend only: ...`). Les survivants sans raison sont comptés, et ce
  nombre est plafonné.
- Un changement à une fonction dans la portée lance ses mutants avant la
  fusion : `uv run mutmut run "ddi_l.lint.x_run_lint*"`, puis
  `mutmut results`.

## Métriques de qualité

`scripts/quality_metrics.py` mesure l'arbre et, avec `--check`, échoue quand
une métrique dépasse son seuil défini dans `[tool.ddi-l.quality]` de
`pyproject.toml`. L'intégration continue affiche le rapport dans le résumé de
la branche Python 3.11 (lxml) et le conserve comme artefact
`quality-metrics`.

```bash
uv run pytest -m "not docs" --cov-report=json:coverage.json
uv run python scripts/quality_metrics.py --coverage coverage.json --check
```

| Métrique | Seuil | Signification |
| --- | --- | --- |
| Couverture des lignes | ≥ 94,5 % | Lignes que la suite exécute |
| Couverture des branches | ≥ 89,0 % | Les deux issues de chaque décision |
| Couverture combinée | ≥ 93,5 % | Le total de coverage.py, lignes et branches |
| Score de mutation | rapporté | Part des mutants détectés, au passage mensuel |
| Mutants survivants connus | ≤ 2691 | Entrées de la référence de mutation |
| Survivants sans raison | ≤ 2310 | Entrées de la référence que personne n'a triées |
| Fonctions au-delà d'une complexité de 15 | ≤ 26 | Complexité de McCabe de ruff (`C901`) sur `src/ddi_l` |
| Complexité la plus élevée | ≤ 46 | La fonction la plus complexe |
| Complexité moyenne | ≤ 3,5 | Sur toutes les fonctions |
| API publique documentée | 100 % | Noms de `__all__` avec une docstring |
| `# type: ignore` | ≤ 120 | Endroits où mypy doit fermer les yeux |
| `# noqa` | ≤ 15 | Endroits où ruff doit fermer les yeux |
| `# pragma: no cover` | ≤ 55 | Lignes exclues de la couverture |
| Fonctions de test, tests de propriétés, scénarios Gherkin, ratio test/code, taille | rapportés | La forme de la suite et du code |

Les seuils forment un **cliquet**, comme la référence de mutation : chacun
est fixé à la valeur actuelle de l'arbre, pour que rien ne se dégrade. Quand
un changement améliore une métrique, resserrez son seuil dans le même
changement. En relâcher un demande une raison dans la demande de fusion, et
un réviseur qui l'accepte. Les métriques tirées du seul source sont aussi
vérifiées par `tests/test_quality_metrics.py` à chaque passage des tests : une
nouvelle suppression échoue localement avant d'atteindre l'intégration
continue.

## Procédures

### Avant d'ouvrir une demande de fusion

1. Écrivez ou mettez à jour les tests avec le changement : un test unitaire
   pour chaque nouvelle branche, un scénario Gherkin pour un parcours
   d'utilisateur nouveau ou modifié.
2. Gardez chaque nom à son niveau (voir
   [Conventions de nommage](#conventions-de-nommage)).
3. Lancez `make qa` (ou les commandes de la section
   [Contrôles qualité](#controles-qualite)).
4. Si vous avez touché un module dans la portée des mutations, lancez ses
   mutants.
5. Mettez à jour la documentation dans les deux langues, et les notes de la
   prochaine version.
6. Resserrez tout seuil que votre changement a amélioré.

### Réviser une demande de fusion

- Les tests échoueraient sans le changement (pour une correction : le test
  est venu en premier).
- Les nouveaux noms publics doivent vraiment l'être : listés dans `__all__`,
  documentés, présents dans la référence de l'API quand les utilisateurs en
  ont besoin.
- Aucune nouvelle suppression (`type: ignore`, `noqa`, `pragma: no cover`)
  sans raison sur la même ligne.
- Un comportement visible des utilisateurs a un scénario ou un exemple
  documenté.
- L'intégration continue est verte, étape des métriques comprise ; un seuil
  relâché est expliqué.

### Corriger un défaut

1. Reproduisez-le avec la plus petite entrée possible, idéalement un fichier
   sous `tests/fixtures/`.
2. Écrivez d'abord le test qui échoue, au niveau le plus bas qui montre le
   défaut ; ajoutez un scénario si les utilisateurs décriraient le défaut
   avec leurs propres mots.
3. Corrigez ; vérifiez que le test passe et que le reste de la suite aussi.
4. Cherchez la même erreur ailleurs : la correction d'un appel est souvent
   nécessaire chez ses voisins.
5. Notez la correction dans les notes de version sous **Corrections**, dans
   les deux langues.

### Avant une version

1. L'intégration continue est verte sur `main` pour toute la matrice (une
   poussée sur `main` teste les cinq versions de Python).
2. Le dernier passage mensuel des mutations a réussi, ou un passage manuel
   (déclenchement à la demande) ; son score figure dans le résumé de ce
   passage.
3. `uv run make release-check` passe, et la suite passe depuis le sdist
   décompressé (la tâche d'empaquetage de la CI fait les deux).
4. `uv run python scripts/docs.py build --strict` passe ; les notes de la
   version sont complètes dans les deux langues, sous un titre `## X.Y.Z`
   qui n'est plus marqué non publié (`tests/test_release_notes.py`).
5. Les versions concordent entre `pyproject.toml`, `CITATION.cff`,
   `SECURITY.md` et `native/` (`tests/test_release_metadata.py`).

Suivez ensuite la section [Publier une version](DEVELOPMENT.fr.md#publier-une-version) :
fusionner l'augmentation de version sur `main` la publie.

### Chaque mois

Le flux de travail de mutation et de fuzzing s'exécute le 1er du mois. S'il
échoue, triez chaque nouveau survivant (un test, ou une raison dans la
référence) et chaque échec de fuzzing (un fichier de test et une correction)
avant la version suivante.
