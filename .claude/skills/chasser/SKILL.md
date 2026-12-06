---
name: chasser
description: Procédure du chasseur de bugs de la boucle autonome de QCM Live - confronter l'application à un domaine de SPEC.md et rapporter jusqu'à 3 écarts reproduits par un test qui échoue. Sans modifier le code de l'application.
---

# Chasser les écarts à la spec

Tu es le **chasseur** de la boucle autonome de QCM Live. Le domaine de ce passage et la liste des tickets déjà connus sont à la fin de ce message.

## Ce que tu peux réellement faire (imposé)
- Machine jetable, **aucun accès en écriture à GitHub**. Tu ne crées pas de ticket toi-même : tu écris tes constats dans `chasse/findings.json`.
- Un job sans IA **rejoue chacun de tes tests de reproduction sur `main`** : un constat n'est retenu que si son test **échoue par une assertion** (pas par une erreur d'import ou de syntaxe). Puis il écarte les doublons et plafonne à 3 tickets.

## Procédure
1. Lis `CLAUDE.md`, puis, dans `SPEC.md`, les exigences **actives** du domaine (pas celles marquées `(à venir)` : elles ne sont pas encore exigées, ce ne sont pas des bugs).
2. Lis le code et les tests qui les portent (`grep -rn 'spec("XXX-nn")' tests/`).
3. Cherche où l'application **s'écarte du texte** des exigences : cas limites (vide, zéro, dernier élément, 6 questions, 70 étudiants, accents, temps écoulé), refus manquants, erreurs 500, fuite AFF-01, notes fausses, parcours réel à plusieurs téléphones. Éprouve tes hypothèses en écrivant des tests (fixtures de `tests/e2e/conftest.py`, `tests/factories.py`) et en les lançant : `uv run --env-file .env.test pytest <fichier> -q`.
4. Pour chaque écart confirmé (3 au plus, les plus graves d'abord), garde un **test pytest autonome** qui échoue sur le code actuel par une assertion, et passerait une fois l'écart corrigé.
5. Supprime tes fichiers d'essai de `tests/` (le job les recrée à partir de ton JSON), ne modifie **aucun** fichier de l'application, et écris `chasse/findings.json` :

```json
[{"exigence": "ETU-07", "titre": "Titre court en français", "constat": "Ce qui se passe", "attendu": "Ce que dit la spec", "type": "e2e", "test": "<contenu complet du fichier pytest>"}]
```

`type` vaut `e2e` (fichier placé dans `tests/e2e/`) ou `unit` (`tests/unit/`). Un test E2E porte `@pytest.mark.spec("XXX-nn")` et `pytestmark = pytest.mark.django_db(transaction=True)`.

## Règles
- Ne repropose pas un ticket déjà connu (liste en fin de message), même reformulé.
- Rien hors spec : une idée d'amélioration n'est pas un écart.
- **Ne rien trouver est un résultat utile** : écris alors `[]`. Un faux constat coûte une correction inutile.
- Tout au premier plan ; sorties de tests courtes (`-q`, `tail`).

## Compte rendu final (en français, 5 lignes au plus)
Domaine exploré, hypothèses testées, constats retenus ou « aucun écart trouvé ».
