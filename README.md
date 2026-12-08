# QCM Live (V2)

QCM d'évaluation en direct : les énoncés sont projetés au tableau, les étudiants répondent sur leur téléphone. Projet d'école sur le vibecoding ; la V1 est [GolemCode/qcm-live](https://github.com/GolemCode/qcm-live).

Cette V2 est reconstruite de zéro, puis **améliorée par une boucle autonome sur GitHub** : un agent cherche les écarts à la spécification et ouvre des tickets, un autre les réalise, un troisième audite la correction, et GitHub fusionne seul quand les contrôles requis sont verts.

| Document | Contenu |
|---|---|
| [SPEC.md](SPEC.md) | Exigences du commanditaire ; `(à venir)` = pas encore réalisée |
| [PLAN.md](PLAN.md) | Architecture, boucle autonome, garde-fous et leur nature (imposé ou consigne) |
| [REX.md](REX.md) | Retour d'expérience de la V2, au fil de l'eau |
| [CLAUDE.md](CLAUDE.md) | Règles et pièges pour les agents |

## Développer

Prérequis : [uv](https://docs.astral.sh/uv/) et `make`.

```sh
make setup       # dépendances, Chromium de test, .env (clé aléatoire), base
make superuser   # compte enseignant
make run         # http://localhost:8000
make verify      # tout ce que vérifie la CI
```

Toutes les données du dépôt sont fictives ; aucune clé ni donnée réelle n'y entre.

## La boucle autonome

- **Chasseur** (`.github/workflows/chasseur.yml`, deux fois par nuit) : explore un domaine de la SPEC, propose au plus 3 écarts avec un test qui échoue ; un job sans IA les reproduit, dédoublonne et ouvre les tickets.
- **Correcteur** (`correcteur.yml`, toutes les 30 min la nuit) : prend le plus ancien ticket fiable, écrit les tests puis le code, sans jeton GitHub ; un job sans IA publie la PR et active la fusion automatique.
- **Contrôles requis** (`ci.yml`, `audit.yml`) : `qualité`, `tests`, `preuve-rouge`, `garde`, `audit`.
- **Arrêt** : plafonds par nuit, disjoncteur, et désactivation automatique après un tour complet de la SPEC sans rien trouver. Bilans dans le ticket « Journal de la boucle ».
- **Mesures** : durée, tokens et modèle de chaque agent, en commentaire de chaque ticket ; `make mesures` les rassemble.

Pour demander une évolution : ouvrir un ticket (en tant que propriétaire du dépôt).

### Réveil de la boucle

Le cron d'Actions n'est pas garanti : il a sauté les 24 créneaux de la nuit du 7 décembre. Le workflow **Veilleur** (`veilleur.yml`) réveille donc la boucle sans lui. Un job attend ; de 22 h à 7 h, il envoie l'événement `boucle` (`repository_dispatch`) toutes les 30 min ; avant la limite de 6 h d'un job, il lance son successeur. Chaque fusion dans `main` relance une chaîne rompue. Les portails décident de tout (nuit, plafonds, disjoncteur) : le veilleur ne fait que réveiller. Une fois réveillée, la boucle se relance elle-même jusqu'à la fin de la nuit (job `relance`). Rien à régler, aucun service extérieur.
