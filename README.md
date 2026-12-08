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

### Réveil de la boucle (à régler une fois)

Le cron d'Actions n'est pas garanti : il a sauté les 24 créneaux de la nuit du 7 décembre. Un service extérieur réveille donc la boucle chaque nuit, en envoyant l'événement `boucle` à l'API GitHub (`repository_dispatch`). Cet événement passe par les mêmes portails que le cron : nuit, plafonds, disjoncteur. Une fois réveillée, la boucle se relance elle-même jusqu'à la fin de la nuit.

1. **Jeton** : https://github.com/settings/personal-access-tokens/new
   - *Token name* : `qcm-live-reveil` ; *Expiration* : 90 jours.
   - *Repository access* : **Only select repositories** → `GolemCode/qcm-live-v2`.
   - *Permissions* : **Contents : Read and write**, et rien d'autre. C'est la seule permission que GitHub accepte pour `repository_dispatch`.
2. **Service** : [cron-job.org](https://cron-job.org) (gratuit), *Create cronjob* :
   - *URL* : `https://api.github.com/repos/GolemCode/qcm-live-v2/dispatches`
   - *Execution schedule* : *Custom*, minutes `5,35`, heures `22,23,0,1,2,3,4,5,6`, fuseau `Europe/Paris`.
   - *Advanced* → *Request method* : `POST` ; *Request body* : `{"event_type":"boucle"}`.
   - *Headers* : `Authorization: Bearer <le jeton>`, `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`.
   - *Notifications* : en cas d'échec.
   - *Test run* : la réponse attendue est **204**. De jour, le correcteur et le chasseur démarrent et répondent aussitôt « hors de la nuit ».
3. Le jeton ne va **pas** dans les secrets du dépôt : seul cron-job.org le connaît.
