# Déploiement sur Railway

Objectif : faire tourner le pipeline tout seul, chaque jour, sans ton ordinateur. Railway héberge la base Postgres et trois tâches planifiées (crons) construites à partir du même code.

| Service | Commande | Cron (UTC) | Heure de Paris |
|---|---|---|---|
| `matin` | `taches.py matin` : collecte, texte complet, notation | `45 4,5 * * *` | 6 h 45 |
| `publication` | `taches.py publication` : titre, relecture, affiche, validation Telegram, post X | `0 5,6 * * *` | 7 h |
| `nuit` | `taches.py nuit` : ménage (expiration) | `0 1 * * *` | 2 h (3 h en été) |

Les horaires sont dans `scripts/configurer_railway.py`. Les crons de Railway sont en UTC. Pour suivre l'heure d'hiver et d'été sans rien changer, `matin` et `publication` sont lancés aux deux heures UTC possibles, et `taches.py` ne s'exécute que si l'heure de Paris est la bonne (l'autre lancement s'arrête aussitôt, sans message).

Chaque exécution se termine par un message Telegram : un heartbeat (« 💓 … : OK ») ou une alerte. **Pas de message le matin = la tâche n'a pas tourné.**

Coût : Railway facture à l'usage, avec un abonnement minimum (offre Hobby, environ 5 $ par mois au moment de l'écriture, à vérifier sur railway.com/pricing). Les crons ne consomment que pendant qu'ils tournent.

---

## Étape 1 : te connecter à Railway

Dans ton terminal, dans le dossier du projet :

```
railway login
```

Un navigateur s'ouvre, connecte-toi. Vérifie avec `railway whoami`.

## Étape 2 : créer le projet et la base

```
railway init
```

Donne-lui un nom (par exemple `pipeline-news-energie`). Puis ajoute Postgres :

```
railway add --database postgres
```

## Étape 3 : créer et régler les trois services

```
railway add --service matin
railway add --service publication
railway add --service nuit
.venv/bin/python -m scripts.configurer_railway
```

`scripts/configurer_railway.py` règle chaque service par l'API de Railway : Dockerfile, commande de démarrage (`init_db.py` puis `taches.py <nom>`), cron, et « ne jamais redémarrer » (une tâche planifiée doit se terminer). Railway refuse les fichiers `railway.json` (config-as-code) sur les nouveaux projets, d'où le script. Relance-le après toute modification des horaires.

**À faire avant le premier `railway up`** : sans ces réglages, Railway lancerait le service comme un programme ordinaire, tout de suite.

## Étape 4 : les variables

Dans le projet, **Settings**, **Shared Variables** (variables communes aux trois services), ouvre le **Raw Editor** et colle, avec les valeurs de ton `.env` :

```
ANTHROPIC_API_KEY=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
X_CLIENT_ID=
X_CLIENT_SECRET=
DATABASE_URL=${{Postgres.DATABASE_URL}}
```

Puis partage-les avec les trois services (bouton **Share** de chaque variable, ou dans chaque service : **Variables**, **Shared Variable**).

À **ne pas** mettre à la main sur Railway :
- `X_REFRESH_TOKEN` : c'est `scripts/transferer_jeton_x.py` qui l'envoie (étape 6). Celui de ton `.env` est déjà périmé.
- `DATABASE_URL` de ton `.env` : c'est ta base locale. Sur Railway, c'est la référence `${{Postgres.DATABASE_URL}}` ci-dessus.

Ces variables peuvent aussi être envoyées depuis le `.env` en ligne de commande, sans les afficher : `railway variables --service <nom> --set-from-stdin <CLÉ> --skip-deploys`, la valeur passant par l'entrée standard.

## Étape 5 : envoyer le code

Dans le dossier du projet (le `.env` n'est pas envoyé, il est exclu par `.dockerignore` et `.gitignore`) :

```
railway up --service matin
railway up --service publication
railway up --service nuit
```

Chaque envoi construit l'image Docker (Python, dépendances, Chromium pour l'affiche) : quelques minutes la première fois.

## Étape 6 : transférer le jeton X

Les tables de la base Railway se créent toutes seules au premier lancement d'un service (`init_db.py` est dans la commande de démarrage). La base n'a pas d'adresse publique, et n'en a pas besoin.

```
.venv/bin/python -m scripts.transferer_jeton_x
```

Le script envoie le refresh token X courant de ta base locale au service `publication`, en variable `X_REFRESH_TOKEN` (par l'entrée standard, sans l'afficher), puis le supprime de ta base locale. Au premier passage, Railway l'échange et range le nouveau jeton dans sa propre base ; la variable ne sert plus ensuite.

**À partir de là, ne lance plus de publication en local** : elle n'a plus de jeton X, et elle se disputerait les clics Telegram avec Railway.

Si un jour le jeton est révoqué : `python -m scripts.autoriser_x` en local (il remplit `X_REFRESH_TOKEN` du `.env`), puis remplace la variable du service `publication` par cette nouvelle valeur, sans lancer de publication locale entre les deux.

## Étape 7 : tester sur Railway

Le service `nuit` n'a pas de condition d'heure : lance-le à la main (dans le service, **Deployments**, bouton de lancement du cron, ou par l'API `deploymentInstanceExecutionCreate`). Tu dois recevoir « 💓 Ménage de nuit : OK » sur Telegram : le conteneur démarre, la base est créée, Telegram répond.

Le lendemain, vérifie les heartbeats de 6 h 45 et 7 h, et la demande de validation.

Les journaux de chaque exécution sont dans le service, onglet **Deployments** (ou `railway logs --service publication`).

**L'historique local ne suit pas** : la base Railway démarre vide. La première collecte y remettra les articles du flux, dont ceux déjà publiés en local ; ils ont plus de 3 jours, donc ils ne seront pas republiés.

---

## En cas de problème

| Symptôme | Cause probable |
|---|---|
| Aucun message Telegram le matin | Le cron n'a pas tourné : regarde **Deployments** du service, et son horaire dans **Settings** (sinon relance `python -m scripts.configurer_railway`). |
| « Connexion à X impossible (jeton OAuth 2.0) » | Jeton absent ou révoqué : relance `python -m scripts.autoriser_x` en local, puis l'étape 6 (seconde commande) avant toute publication locale. |
| « Validation Telegram impossible » | Token du bot faux, ou un autre programme lit les mises à jour du bot en même temps (une publication locale lancée en parallèle). |
| L'affiche ne se génère pas | Chromium : vérifie dans les journaux de construction que `playwright install --with-deps chromium` est passé. |

## Checklist

- [ ] `railway login` fait
- [ ] Projet créé, Postgres ajouté
- [ ] Services `matin`, `publication`, `nuit` créés et réglés par `scripts/configurer_railway.py`
- [ ] Variables partagées renseignées (sans `X_REFRESH_TOKEN`)
- [ ] `railway up` pour les trois services
- [ ] `scripts/transferer_jeton_x.py` lancé (jeton confié au service `publication`, supprimé en local)
- [ ] Lancement manuel du service `nuit` : heartbeat reçu
- [ ] Le lendemain : heartbeats de 6 h 45 et 7 h, demande de validation reçue
