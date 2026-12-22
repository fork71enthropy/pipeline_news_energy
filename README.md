# pipeline_news_energy

Pipeline automatisé de news sur le marché français de l'énergie. Chaque matin, il collecte les articles du flux RSS de Connaissance des Énergies, les fait noter par Claude, transforme le meilleur en titre court, vérifie ses chiffres par script, le fait relire, rend une affiche 1080x1080 et la publie sur X après validation sur Telegram.

La conception complète est dans `docs/PipelineNewsEnergie.pdf`, le déploiement dans `docs/DeploiementRailway.md` et l'accès à l'API X dans `docs/AccesApiMetaEtX.md`.

## Fonctionnement

| Heure (Paris) | Tâche | Ce qu'elle fait |
|---|---|---|
| 6 h 45 | `matin` | collecte du flux (tribunes exclues), texte complet, notation par Claude |
| 7 h | `publication` | sélection, titre, vérification des chiffres, relecture, affiche, validation Telegram, post X (image et texte, jamais de lien) |
| 2 h (3 h en été) | `nuit` | articles de plus de 3 jours passés en `expire` |

Chaque tâche se termine par un message Telegram (heartbeat ou alerte).

## Arborescence

```
taches.py        lanceur des crons (python taches.py matin|publication|nuit [--forcer])
init_db.py       crée les tables sur une base vide
schema.sql       schéma Postgres
pipeline/        config, taches, telegram, collecte
  stock/         selection, menage
  redaction/     notation, resume, verification, relecture
  diffusion/     affiche, validation, publication, jeton_x
scripts/         autoriser_x, configurer_railway, transferer_jeton_x
skills/          prompts des trois agents (notation, titre, relecture)
templates/       gabarit HTML de l'affiche
assets/          polices
tests/           tests (lancer.sh)
docs/            conception et déploiement
```

## Installation locale

```bash
python3.15 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m playwright install chromium
cp .env.example .env   # puis remplir les valeurs
```

Base Postgres 18 locale dans Docker, sur le port 5433 :

```bash
docker run -d --name news_energie_db \
  -e POSTGRES_USER=pipeline -e POSTGRES_PASSWORD=pipeline -e POSTGRES_DB=news_energie \
  -p 5433:5432 -v news_energie_pgdata:/var/lib/postgresql \
  -v "$PWD/schema.sql:/docker-entrypoint-initdb.d/schema.sql:ro" postgres:18
docker start news_energie_db   # lancements suivants
```

## Commandes

Toutes se lancent depuis la racine du dépôt.

```bash
.venv/bin/python -m pipeline.collecte                       # collecte du flux
.venv/bin/python -m pipeline.stock.selection                # article qui serait choisi maintenant (lecture seule)
.venv/bin/python -m pipeline.diffusion.publication --essai  # essai à blanc, sans X (appelle l'API Claude)
.venv/bin/python -m scripts.autoriser_x                     # consentement OAuth 2.0 X, une seule fois (navigateur)
.venv/bin/python taches.py matin|publication|nuit [--forcer]
```

## Tests

```bash
docker start news_energie_db
tests/lancer.sh                               # tous les tests
.venv/bin/python tests/test_verification.py   # un seul test
```

Les tests simulent Claude, X et Telegram, et suppriment leurs données de test à la fin.

## Production

Trois services cron sur Railway, construits depuis le `Dockerfile`, avec la commande `python init_db.py && python taches.py <nom>`. Voir `docs/DeploiementRailway.md`.
