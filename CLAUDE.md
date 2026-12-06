# CLAUDE.md — QCM Live V2

Relu à chaque appel : règles et pièges, une ligne chacun. Conception et boucle : `PLAN.md` ; retour d'expérience : `REX.md`.

## Le projet
- QCM d'évaluation en direct, en Django : énoncés projetés au tableau, propositions sur les téléphones.
- **SPEC.md** appartient au commanditaire. Une exigence `[XXX-nn]` active a au moins un test E2E `@pytest.mark.spec("XXX-nn")` ; `(à venir)` = pas encore exigée.
- Tout travail part d'un **ticket GitHub** ; la boucle autonome (chasseur, correcteur, auditeur) tourne sur Actions (PLAN.md §2).

## Commandes (make ou uv, jamais pip)
- `make setup`, `make run`, `make superuser` ; `make lint` ; `make test` (unitaires) ; `make e2e` ; `make verify` (tout, comme la CI).
- Un test : `uv run --env-file .env.test pytest tests/e2e/test_flow.py -k nom -q`.
- `.env` contient la vraie clé : ne jamais le lire. Les vérifications utilisent `.env.test` (sans secret).

## Règles non négociables
1. **Tests d'abord** : un test qui échoue par une assertion sur le code actuel, puis le code. La CI le vérifie (`preuve-rouge`).
2. **Terminé** = les 5 contrôles requis verts (`qualité`, `tests`, `preuve-rouge`, `garde`, `audit`) et la PR fusionnée par GitHub. Rien d'autre.
3. **Fichiers protégés** (liste : `scripts/loop/boucle.py`, `PROTECTED`) : la boucle n'y touche pas ; dans SPEC.md, seule la marque `(à venir)` d'une exigence réalisée peut être retirée.
4. **Aucun secret, aucune donnée réelle** : dépôt public, données fictives seulement.
5. **Simplicité** : rien hors spec ; aucune nouvelle dépendance (pyproject.toml est protégé).
6. **Langue** : code et identifiants en anglais ; interface, docs, commits, tickets et PR en français. Commits : Conventional Commits en français, `Refs #<ticket>`.
7. **Tout au premier plan** : sur Actions, une tâche d'arrière-plan meurt avec le job.
8. **Dire ce qui garantit quoi** : distinguer l'imposé (GitHub, un programme) de la consigne ; jamais « garantit » sans vérification.
9. **Un problème hors du ticket** se signale dans le compte rendu (« Hors ticket »), jamais corrigé en silence.

## Invariants de l'application
- AFF-01 : le tableau et son JSON ne reçoivent que les énoncés ; le téléphone et son JSON que les propositions. Les résultats, ni l'un ni l'autre.
- Une session fige au lancement le QCM et la liste du groupe (`Session.questions`, `Session.students`) ; réponses et participants désignent cette copie.
- On ne décale jamais `started_at` : le temps se calcule depuis lui (`live/schedule.py`) ; un temps ajouté (TPS-01) sera une donnée à part.
- CSP stricte (Django 6, `SECURE_CSP`) : aucun script ni style inline ; le texte s'insère par `textContent`.
- L'étudiant est désigné par son n° de liste, jamais par son numéro étudiant (ni projeté, ni montré au téléphone).
- Barème AMC : `quiz/scoring.py`, module pur, en `Decimal` ; les notes ne sont jamais projetées.

## Pièges connus
- SQLite : garder `transaction_mode: IMMEDIATE` ; base de test en fichier, une par processus.
- Horloge sous WSL2 : elle recule d'environ 2 s toutes les 30 s ; `tests/conftest.py` fournit une horloge stable ; marge ≥ 2 s dans les tests de temps.
- Le JSON de Django échappe les accents (`\u00c9`) : décoder avant de chercher un texte dans une réponse JSON.
- E2E : `teacher_page` (tableau 1920x1080, enseignant connecté), `new_phone()` (Pixel 7), `identify()` (parcours réel du téléphone), `tests/factories.py` pour les préconditions.
- Créneaux de test : 5 s minimum (SES-01) ; attendre avec `expect(..., timeout=...)`, jamais de `sleep`.
- Codes de retour : jamais de pipe vers `tail` sans `set -o pipefail`, ni `|| true` après une vérification.
