# QCM Live V2 — Proposition de cadrage

Référence : la V1 (`GolemCode/qcm-live`), lue en entier pour SPEC.md, CLAUDE.md, ARCHITECTURE.md, REX.md, `rex/pieges.md`, `rex/I19-21.md`, `.claude/` et `.github/`. Aucun code n'en est copié.

Légende des garanties, reprise de la V1 (règle 10) :
- **[imposé]** : GitHub ou un programme l'empêche ou l'exige, quoi que fasse l'agent ;
- **[détecté]** : un contrôle requis échoue, et la fusion est bloquée ;
- **[consigne]** : seulement écrit dans un prompt ou un document.

---

## 1. Ce que je reprends, simplifie ou abandonne

### Repris (cela a fait ses preuves)
| Élément V1 | Raison |
|---|---|
| Django + SQLite + gabarits + un peu de JS natif, interrogation périodique en JSON (pas de WebSocket) | Simple, rapide sur 40 téléphones, sans infrastructure. Django 6 apporte désormais la CSP en standard : plus de middleware maison. |
| Décisions du commanditaire de SPEC.md (barème AMC, AFF-01, couleurs Okabe-Ito et formes, rotation par groupes de N, contenu figé au lancement, notes masquées, CSV Excel FR…) | Elles appartiennent au commanditaire, pas à la V1. Je les reprends textuellement quand le comportement est gardé, avec **le même identifiant** (traçabilité V1 → V2). |
| Une exigence = un identifiant `[XXX-nn]` = au moins un test E2E Playwright `@pytest.mark.spec(...)`, contrôle automatique de couverture | C'est le cœur vérifiable de la méthode. |
| Tests d'abord | Désormais **prouvé par la CI** (voir 2.4, contrôle `preuve-rouge`), et non plus par l'ordre des commits. |
| uv, ruff, pyright, gitleaks (pre-commit et CI), `.env.test` versionné sans secret, `.env` jamais lu | Outils sobres et rapides. |
| Pièges techniques : SQLite `transaction_mode: IMMEDIATE`, base de test en fichier, une base par processus pytest, marge ≥ 2 s dans les tests de temps (horloge WSL2), `playwright install --only-shell chromium` sans `--with-deps`, codes de retour jamais masqués | Ce sont des pertes de temps déjà payées. |
| Invariants : AFF-01, `started_at` jamais décalé (temps ajouté = ligne à part), étudiant désigné par son n° de liste, notes jamais projetées | Ce sont les vraies règles métier. |

### Simplifié
| V1 | V2 | Raison |
|---|---|---|
| Incréments numérotés I0…I21, branche `inc/<n>-ticket<k>` | **Le numéro de ticket GitHub est la seule unité.** Branche `boucle/<ticket>-<slug>` | GitHub attribue les numéros de façon atomique : plus de conflit (leçon 5). |
| `(In)` sur chaque exigence, `[tool.qcm] increment`, `deferred`, `make accept INC=n`, cache `.verify-result.json` | Deux états seulement : exigence **active** (test E2E obligatoire) ou **`(à venir)`** | Le numéro d'incrément ne servait qu'à savoir quelles exigences sont exigibles. |
| SPEC.md de 100 Ko, avec l'historique « modifié en Ix » | Une SPEC réécrite et consolidée, avec l'état actuel seulement ; le journal des décisions est gardé | Le texte relu par les agents coûte des tokens à chaque appel. |
| Un REX par incrément (10 à 18 Ko chacun) | **Un seul `REX.md`**, tenu par moi ; les mesures de chaque ticket sont publiées automatiquement en commentaire du ticket | Un agent de la boucle qui écrit un REX, c'est des tokens et des conflits de fusion pour peu de valeur. |
| Agent `spec-auditor` lancé à la main, deux passages, ligne « Audit : » contrôlée par le hook Stop | Un **contrôle requis `audit`**, dans son propre job, au premier plan, borné (tours et minutes) | Leçons 1 et 2. |
| Format CSV ancien + nouveau, migrations MIG-01/02 | Nouveau format seulement (`n°;numéro étudiant;nom`), aucune migration de données | La V2 n'a aucune donnée ancienne à reprendre. |
| Identification par pavé numérique, puis par la liste (I14) | Directement par la liste (ETU-13) | On construit la version finale, pas son historique. |

### Abandonné
| V1 | Raison |
|---|---|
| `guard_bash.py` (13 Ko), `language.py`, `session_start.py`, `stop_check.py` | De l'aveu même de la V1, ce n'étaient pas des frontières (contournables par `bash -c`), et **ils ne s'appliquent pas sur Actions** (leçon 1). Ce qu'ils protégeaient passe dans les contrôles requis et les jetons. Je garde localement `permissions.deny` sur `.env` et pre-commit. |
| Workflow `claude.yml` déclenché par `@claude` dans un commentaire | Sur un dépôt public, **n'importe qui** pouvait déclencher l'agent et consommer l'abonnement (aucun filtre sur l'auteur). C'est aussi une porte d'injection de consignes. |
| Workflow `claude-code-review.yml` (plugin, commentaires) | Il est remplacé par le contrôle `audit`, qui bloque au lieu de commenter. |
| `scripts/usage.py` (lecture des journaux locaux) | Remplacé par les mesures du fichier d'exécution de l'action (leçon 8). |
| Mise de l'agent en arrière-plan (`gh pr checks --watch &`, sous-agent d'audit) | Leçon 2 : ce qui tourne en arrière-plan meurt avec le job. Sur Actions, tout est un job ou une étape au premier plan. |

### Périmètre (décision du commanditaire, 6 décembre)
- **Toute la SPEC de la V1 est la cible.** Je construis un **socle**, puis le reste passe par le cycle des tickets GitHub, réalisé par la boucle.
- **Socle**, construit par moi : le squelette sur lequel tout le reste s'appuie, avec une séance complète de bout en bout. Il comprend le compte enseignant, les questions et le QCM, le barème AMC (module pur), l'import d'un groupe, le lancement, l'identification par la liste, le déroulement synchronisé avec la rotation, AFF-01 et les résultats.
- **Tout le reste** est marqué `(à venir)` dans SPEC.md et a un ticket `exigence` ouvert par le propriétaire, dans l'ordre des dépendances. La boucle réalise ces tickets un par un. En réalisant un ticket, le correcteur a le droit de retirer la marque `(à venir)` de SPEC.md, et rien d'autre : le contrôle `garde` le vérifie.
- **Nouvelles demandes du commanditaire** : un ticket qu'il ouvre lui-même. Le portail fait confiance aux tickets ouverts par le propriétaire ou par le bot, et à eux seuls.
- **Priorité** : les tickets `bug` passent avant les tickets `exigence`.

---

## 2. Architecture

### 2.1 Application
```
config/   réglages lus depuis l'environnement, urls, CSP Django 6, mode classe (waitress + whitenoise)
quiz/     questions, QCM, barème AMC (scoring.py : module pur, sans Django)
roster/   groupes et import CSV (csv_import.py : module pur)
live/     sessions, téléphone, tableau, résultats ; schedule.py (créneaux, rotation, temps ajouté : module pur)
tests/    unit/ (modules purs), e2e/ (Playwright, un fichier par domaine), spec_check.py (couverture de la spec)
```
- Il y a trois applications au lieu de quatre (`bank` devient `quiz`, au nom plus parlant) ; toute la logique délicate est dans des modules purs, testés exhaustivement.
- La copie figée d'une session est enregistrée en JSON (questions, barème, liste du groupe) dans la session elle-même : elle remplace les tables miroir.
- Le JSON du tableau ne contient que les énoncés et celui du téléphone que les propositions (AFF-01), chacun produit par sa propre fonction et testé.

### 2.2 Environnement de l'agent (local et Actions)
- **Une action composite `.github/actions/setup`** installe Python, uv (`astral-sh/setup-uv`, version épinglée par SHA), `uv sync --locked` et Chromium (`playwright install --only-shell chromium`, avec cache). CI, chasseur, correcteur et auditeur l'utilisent tous (leçon 3).
- `make` : `setup`, `run`, `classe`, `lint`, `test`, `e2e`, `verify` (identique à la CI).
- **CLAUDE.md** court (moins de 80 lignes) : règles, commandes, pièges. Pas de hooks lourds.
- **Skills** : `.claude/skills/corriger/SKILL.md` (procédure du correcteur, la même en local et sur Actions) et `.claude/skills/chasser/SKILL.md`. **Agent** : `.claude/agents/auditeur.md`.
- **Les agents tournent par la CLI Claude Code**, version épinglée (`npm install -g @anthropic-ai/claude-code@2.1.332`), appelée directement : `claude -p … --model <id complet> --max-turns N --output-format json --allowedTools "Bash,Read,Edit,Write,Glob,Grep"`. Il y a aussi `timeout-minutes` sur chaque job et `timeout` autour de chaque agent (leçon 4). Pas de WebFetch ni de WebSearch : aucun texte venu d'Internet n'atteint un agent.
- `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` retire, au mieux, les secrets de l'environnement des commandes de l'agent ; le workflow `diagnostic.yml` le vérifie sur Actions.

### 2.3 La boucle autonome

```
           (cron, 2×/jour)                         (cron, toutes les 30 min)
  ┌──────────── CHASSEUR ────────────┐     ┌──────────────── CORRECTEUR ────────────────┐
  │ job 1 agent  (lecture seule)     │     │ job 0 portail (sans IA) : interrupteur,    │
  │   → findings.json                │     │   plafond du jour ; PR en cours en échec ? │
  │ job 2 sans IA, SANS écriture :   │     │   → 2e essai ou fermeture ; sinon le plus  │
  │   rejoue chaque reproduction     │     │   ancien ticket « prêt »                   │
  │   → verdicts                     │     │ job 1 agent  (lecture seule) → git bundle  │
  │ job 3 sans IA : doublons,        │     │ job 2 sans IA : chemins protégés ?, push,  │
  │   plafond → tickets « prêt »     │     │   PR « Closes #k », lance la CI, active    │
  └──────────────────────────────────┘     │   la fusion auto, publie les mesures       │
                                           └────────────────────────────────────────────┘
                     ▼                                         ▼
          Contrôles requis sur la PR : qualité · tests · preuve-rouge · garde · audit
                     ▼ tous verts
          GitHub fusionne seul (squash) ; « Closes #k » ferme le ticket
```

**Qui cherche les bugs, et comment** (workflow `chasseur.yml`)
1. **Sources déterministes, sans tokens** : la CI complète tourne à chaque fusion dans `main`. Un échec sur `main` n'est pas confié au correcteur : il demande un humain, car un test instable ne peut pas passer `preuve-rouge`. *(Écart en construction : `pip-audit` et axe-core sur toutes les pages ne sont pas dans le socle. Une mise à jour de dépendance touche `uv.lock`, protégé, et finirait de toute façon chez un humain ; axe-core arrive avec ACC-01 à ACC-03, réalisées par la boucle.)*
2. **Agent chasseur** (Sonnet épinglé, lecture seule) : à chaque passage, il prend un domaine de la SPEC, à tour de rôle selon le numéro du passage. Il lance l'application au premier plan, la pilote avec Playwright (tableau et plusieurs téléphones), confronte son comportement au texte des exigences et lit le code du domaine. **Il n'ouvre aucun ticket lui-même** : il écrit `findings.json`, où chaque constat a un identifiant d'exigence, un constat, un attendu et **un test de reproduction**.
3. **Job de reproduction, sans IA et sans aucune permission d'écriture** (`contents: read` seulement, `persist-credentials: false`) : il **rejoue chaque test de reproduction sur `main`**. Il ne retient un constat que si pytest rend l'issue `failed`, c'est-à-dire une assertion fausse. Un test qui passe, ou qui rend `error` (chargement, import), est rejeté : c'est le filtre contre les faux positifs. Il ne transmet que ses verdicts, en artefact. Le code écrit par l'agent ne s'exécute donc jamais à côté d'un jeton en écriture.
4. **Job sans IA** qui transforme les verdicts en tickets :
   - il **écarte les doublons** : une empreinte (exigence + test + fichier visé) est cachée dans le corps de chaque ticket, ouvert ou fermé. Pour le dédoublonnage par le sens, l'agent n'a reçu que les titres des tickets **ouverts par le bot ou par le propriétaire** : sur un dépôt public, n'importe qui peut écrire un titre de ticket, et ce texte ne doit jamais atteindre l'agent ;
   - il **plafonne** : 3 tickets par passage, et aucun nouveau ticket tant que 5 tickets **`boucle:prêt`** sont ouverts (les tickets `boucle:humain` ne comptent pas : sinon cinq d'entre eux bloqueraient la chasse pour toujours) ;
   - il ouvre les tickets en français, avec les étiquettes `boucle` et `boucle:prêt`.
   - Un constat sans exigence (proposition d'amélioration) devient un ticket `proposition`, que le correcteur ignore : la SPEC appartient au commanditaire.

**Qui les résout** (workflow `correcteur.yml`, sérialisé)
- **Portail sans IA**, dans cet ordre :
  1. interrupteur et plafond du jour ;
  2. **PR de la boucle en cours** :
     - contrôles en attente : il ne fait rien ;
     - un contrôle en échec, premier essai : il relance l'agent sur la même branche, avec les journaux de l'échec ;
     - un contrôle en échec, essai déjà fait : il **ferme la PR**, étiquette le ticket `boucle:humain` et compte un échec pour le disjoncteur (§2.6) ;
     - le portail ne reste donc jamais bloqué derrière une PR qui ne fusionnera pas ;
  3. sinon, il choisit le plus ancien ticket `boucle:prêt` **ouvert par le bot ou par le propriétaire**, les `bug` avant les `exigence`, pour qu’un inconnu ne puisse pas faire travailler l'agent en ouvrant un ticket sur ce dépôt public. Il y a au plus 2 tentatives par ticket ; ensuite, `boucle:humain`.
- **Agent** (modèle épinglé, jeton en lecture seule, skill `corriger`) : le test de reproduction d'abord, puis la correction, puis `make verify` **au premier plan**. Il rend un `git bundle`. S'il n'a pas fini, rien n'est publié.
- **Publication sans IA** : refus si le diff touche un chemin protégé (le ticket passe en `boucle:humain`) ; push de `boucle/<k>-<slug>` ; PR en français avec « Closes #k » ; lancement des contrôles ; `gh pr merge --auto --squash` ; commentaire des mesures sur le ticket.
- **Sérialisation** : une seule PR de la boucle à la fois, et le cron joue le rôle de file d'attente. Le groupe `concurrency` de GitHub ne suffit pas : il ne garde qu'une seule exécution en attente et annule les autres. Il n'y a donc **aucun conflit de numérotation ni de fusion** (leçon 5).

### 2.4 Ce qui autorise une fusion (leçon 1)
**Ruleset sur `main` [imposé]** : PR obligatoire, push direct, push forcé et suppression interdits, historique linéaire, et **5 contrôles requis** :

| Contrôle | Ce qu'il vérifie | Pourquoi il n'est pas contournable par l'agent |
|---|---|---|
| `qualité` | ruff, pyright, `manage.py check`, migrations à jour, gitleaks | Workflow non modifiable (voir garde-fous) |
| `tests` | tous les tests, couverture ≥ 90 %, **chaque exigence active a un E2E passé** | Le contrôle de couverture de la spec et SPEC.md sont protégés |
| `preuve-rouge` | une PR de la boucle ajoute ou modifie des tests, et **au moins un** d'entre eux rend l'issue pytest `failed` (assertion fausse) sur le code de `main`. L'issue `error` (par exemple l'import d'une fonction encore absente) ne compte pas comme preuve. Tous passent sur la PR (contrôle `tests`) | Tests d'abord **prouvés**, plus seulement déclarés |
| `garde` | pour une PR du bot : aucun chemin protégé n'est touché | Le workflow porte lui-même la liste |
| `audit` | agent auditeur (Sonnet épinglé, lecture seule, ~12 contre-épreuves au plus) : tests affaiblis ?, correction conforme à l'exigence ?, hors sujet ? Il écrit un verdict JSON ; une étape sans IA fait échouer le job si une réserve bloque | Job séparé, au premier plan, borné (leçon 2) |

Seul GitHub fusionne, une fois tout vert. Aucun agent n'appelle `merge`.

### 2.5 Garde-fous (leçon 6 notamment)
| Risque | Garde-fou | Nature |
|---|---|---|
| L'agent affaiblit un workflow | Le `GITHUB_TOKEN` ne peut **pas** pousser dans `.github/workflows/` (il n'a pas la permission `workflows`). La boucle n'utilise que lui, jamais un jeton personnel. | **[imposé]** |
| L'agent affaiblit ce dont dépendent les contrôles (Makefile, pyproject, uv.lock, `tests/spec_check.py`, conftest, SPEC.md, `.claude/`, `.github/`, CODEOWNERS, scripts de la boucle) | Le job de publication refuse ces chemins, et le contrôle requis `garde` échoue pour une PR du bot qui les touche | **[imposé]** et **[détecté]** |
| L'agent pousse sur `main` ou fusionne lui-même | L'agent n'a qu'un jeton en **lecture seule** ; seul un job sans IA pousse, sur une branche `boucle/*` ; le ruleset protège `main` | **[imposé]** |
| Il affaiblit un test existant | `audit` (contre-épreuves) ; une exigence ne peut perdre son dernier E2E (`tests`) | **[détecté]**, de façon partielle |
| Injection de consignes par un ticket externe | Le correcteur ne prend que les tickets ouverts par le bot ou par le propriétaire ; le chasseur ne voit que ces tickets-là ; le code écrit par l'agent tourne dans un job sans jeton en écriture ; plus de déclencheur `@claude` | **[imposé]** |
| Fuite de secret | Dépôt public, données fictives, gitleaks en CI | **[détecté]** |
| `CLAUDE_CODE_OAUTH_TOKEN` lisible par les commandes shell de l'agent | **À vérifier au premier essai** (`env \| grep -c OAUTH` doit afficher 0). Sinon : ne laisser à l'agent que des commandes listées (`--allowedTools`) et noter le risque dans le REX | **non établi** |
| Français dans les tickets et les PR | Les gabarits des jobs sans IA sont en français ; le texte libre de l'agent est en français par consigne | **[consigne]** pour la prose de l'agent |

### 2.6 Consommation et arrêt (leçon 7)
- **La nuit seulement** (décision du commanditaire) : les cron tournent de 22 h à 7 h, heure de Paris, pour laisser l'abonnement libre le jour. Un lancement à la main reste possible à toute heure. **[imposé]**
- **Modèles épinglés** (à ma discrétion) : `claude-opus-5-5` pour le correcteur, qui écrit le code ; `claude-sonnet-5-5` pour le chasseur et l'auditeur, qui lisent et éprouvent.
- **Plafonds [imposé]**, appliqués par les portails sans IA, lus depuis l'historique des exécutions (`gh run list`) :
  - chasseur : 2 passages par jour au plus, 3 tickets par passage, pause si 5 tickets `boucle:prêt` sont ouverts ;
  - correcteur : 8 exécutions de l'agent par nuit au plus, 2 tentatives par ticket ;
  - auditeur : 2 passages par PR ;
  - `--max-turns` et `timeout-minutes` sur chaque job.
- **Arrêt de lui-même** : après **un tour complet des domaines de la SPEC sans constat retenu** (autant de passages consécutifs vides que de domaines, environ 8), une fois la file vide, le chasseur publie un bilan dans le ticket épinglé « Journal de la boucle » et **désactive les workflows chasseur et correcteur** (`gh workflow disable`, permission `actions: write`). Un humain les réactive.
- **Disjoncteur** : 3 échecs consécutifs du correcteur (une PR fermée par le portail compte comme un échec), ou une limite d'usage détectée dans la sortie, provoquent la même désactivation, avec la raison.

### 2.7 Mesure de chaque ticket (leçon 8)
L'action `claude-code-action` produit un fichier d'exécution (JSON). Un script sans IA, `scripts/loop/mesures.py`, en tire **le modèle, la durée, le nombre de tours, les tokens (entrée, sortie, cache lu, cache écrit) et le coût équivalent API**. Il les écrit dans le résumé du job (journal d'Actions) et en commentaire du ticket, pour chaque étape : chasse (au prorata du nombre de constats), correction et audit. `make mesures` les agrège en un tableau, que je reporte dans le REX.

### 2.8 Ma part, et quand je m'arrête
1. Construire le socle en local, tests d'abord, par PR, avant d'activer le ruleset.
2. Écrire les workflows et les fusionner dans `main` **désactivés** (`gh workflow disable`). GitHub ne lance le cron que depuis la branche par défaut, et ne lance un workflow à la main que s'il y existe. Les essayer ensuite avec `gh workflow run --ref <branche d'essai>`, sur un bug planté exprès dans cette branche.
3. Activer la fusion automatique du dépôt (`gh api -X PATCH repos/GolemCode/qcm-live-v2 -F allow_auto_merge=true -F allow_squash_merge=true`), puis le ruleset, puis réactiver les workflows : la boucle est lancée.
4. Surveiller sans intervenir ; je m'arrête après **au moins un cycle complet sans moi** (constat, ticket, correction, contrôles, fusion automatique, mesures) et une première décision d'arrêt ou de plafond prise par la boucle elle-même.

### 2.9 Écarts constatés en construisant (6 décembre)
- **L'action `claude-code-action` est remplacée par la CLI.** Sa documentation annonce le mode automatique sur `workflow_dispatch` comme « bientôt disponible », ne décrit pas le format de son fichier d'exécution, et suppose l'application GitHub Claude. La CLI appelée directement fonctionne sur tous les déclencheurs, n'a besoin d'aucun jeton GitHub, et sa sortie JSON donne la durée, les tours, les tokens par catégorie, le coût et le modèle (vérifié en local). C'est plus simple et plus mesurable.
- **Les contrôles exécutent la version de `main` de leurs scripts.** Sur une PR, un workflow lance le code de la branche. Le jeton protège `.github/workflows/`, mais `garde` et `preuve-rouge` appelaient `scripts/loop/boucle.py`, que la PR aurait pu modifier. Ils lisent donc ce script dans `origin/main` (`git show`). `garde` interdit à la PR de toucher les fichiers dont dépendent les autres contrôles (Makefile, `tests/spec_check.py`, `tests/conftest.py`, l'action composite…). Comme les 5 contrôles sont requis, la chaîne tient. **[imposé]**
- **`preuve-rouge` est dispensée pour une PR qui ne touche que des tests et des textes** : un ticket `exigence` dont le comportement existe déjà n'a aucun test qui puisse échouer sur `main`. Une telle PR ne change aucun comportement ; `tests` et `audit` restent requis.
