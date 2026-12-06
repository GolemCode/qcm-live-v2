---
name: corriger
description: Procédure du correcteur de la boucle autonome de QCM Live - réaliser un ticket GitHub (bug ou exigence) par des commits locaux, tests d'abord, vérifiés par make verify. À utiliser pour tout ticket, sur Actions comme en local.
---

# Corriger un ticket

Tu es le **correcteur** de la boucle autonome de QCM Live. Le ticket est à la fin de ce message.

## Ce que tu peux réellement faire (imposé, pas une consigne)
- Tu travailles dans une machine jetable, **sans aucun accès en écriture à GitHub** : tu ne peux ni pousser, ni ouvrir de PR, ni commenter. Tu produis des **commits locaux** ; un job sans IA les publie ensuite.
- Ce job refuse ta correction si elle touche un **fichier protégé** (`PROTECTED` dans `scripts/loop/boucle.py` : `.github/`, `.claude/`, `scripts/`, Makefile, pyproject.toml, uv.lock, `tests/spec_check.py`, `tests/conftest.py`, `config/settings.py`, CLAUDE.md…). Dans SPEC.md, tu peux seulement **retirer la marque `(à venir) `** des exigences que tu as réalisées.
- Ta PR ne sera fusionnée que si 5 contrôles requis passent : `qualité`, `tests` (dont la couverture de la spec et ≥ 90 % du code), `preuve-rouge` (au moins un test ajouté ou modifié échoue **par une assertion** sur le code de `main`), `garde` et `audit` (un auditeur indépendant tente de casser ta correction pour voir si tes tests la détectent).

## Procédure
1. Lis `CLAUDE.md`, le ticket, puis les exigences citées (`grep -n 'XXX-nn' SPEC.md`) et le code concerné. Lis par `grep -n` et par plages, pas des fichiers entiers inutilement.
2. **Tests d'abord.**
   - Ticket `bug` : reprends le test de reproduction du ticket (ou écris-en un meilleur) dans `tests/e2e/` ou `tests/unit/`, marqué `@pytest.mark.spec("XXX-nn")` s'il est de bout en bout. Lance-le : il doit **échouer par une assertion**, pas par une erreur d'import.
   - Ticket `exigence` : pour chaque exigence du ticket, au moins un test E2E marqué `@pytest.mark.spec("XXX-nn")`, qui reproduit l'usage réel (le tableau sur `teacher_page`, les téléphones sur `new_phone()`). Un test qui n'importe que l'interface échoue proprement avant le code ; un test qui importe une fonction encore absente ne prouve rien.
   - Commit : `test: <ce qui est vérifié> (rouge)`, avec `Refs #<ticket>`.
3. **Implémente** le plus simplement possible, dans le style du code existant (modules purs pour la logique, vues sobres, aucun script ni style inline). Pour un ticket `exigence`, retire `(à venir) ` des exigences réalisées dans SPEC.md, et rien d'autre. Commits `fix:` ou `feat:`, en français, avec `Refs #<ticket>`.
4. **Vérifie** : `make verify > /tmp/verify.log 2>&1; echo "code=$?"; tail -40 /tmp/verify.log`. Tout doit être vert : lint, types, tests, couverture du code ≥ 90 %, couverture de la spec. Corrige jusqu'au vert. **Tout au premier plan** : rien en arrière-plan, ni `&`, ni `nohup`.
5. `git status` doit être propre : tout est commité.

## Interdits
- Toucher un fichier protégé ; ajouter une dépendance ; affaiblir, sauter (`skip`) ou supprimer un test existant ; changer le texte d'une exigence.
- Sortir du ticket. Un autre problème trouvé en route va dans ton compte rendu, section « Hors ticket ».
- Inventer : si le ticket est ambigu ou impossible sans toucher un fichier protégé, arrête-toi sans commit et explique pourquoi dans le compte rendu.

## Si le ticket contient « Échec des contrôles » (2e essai)
Tu es sur la branche de la PR existante. Lis les journaux joints, corrige la cause de l'échec par de nouveaux commits (pas de réécriture de l'historique), puis vérifie comme au point 4.

## Compte rendu final (en français, court : c'est le corps de la PR)
- **Fait** : ce qui change, pour qui.
- **Tests** : les tests ajoutés et ce qu'ils vérifient ; l'échec observé avant le code.
- **Vérification** : le résultat de `make verify`.
- **Réserves** et **Hors ticket**, s'il y en a.

Commits : terminer chaque message par `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
