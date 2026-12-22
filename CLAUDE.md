# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Automated French energy-market news pipeline: collect articles from RSS feeds, score them with an AI agent, turn the best one into a short headline, verify it with a script, render a 1080x1080 poster, publish on X, with a Telegram bot for control. The full design is in `docs/PipelineNewsEnergie.pdf`. Read it before adding a new pipeline stage.

**Decisions since the PDF:**
- One post per day, at **7h**, with collection at 6h45. The PDF's 15h slot and its "second best of the morning stock at 15h" rule are dropped.
- **X is the only publication platform.** Facebook and Instagram are dropped (the PDF's Meta steps and `docs/AccesApiMetaEtX.md` Meta part no longer apply).
- **Headlines end with a period** (user request; set in the headline skill, examples included). Verification and the link filter are unaffected: `2026.` parses as the number 2026.
- **X posts never contain a link** (X bills about $0.20 per post with a link vs about $0.015 without): image and text only. Enforce this in the publication step.
- X auth is **OAuth 2.0 user context** (OAuth 1.0a is unavailable for X apps created on or after 2026-12-01). `X_CLIENT_ID` / `X_CLIENT_SECRET` (confidential client), scopes `tweet.read tweet.write users.read media.write offline.access` (X reports `media.write` back as `media` in the granted scopes; upload works). The access token lives 2 h; the refresh token rotates on every refresh (the old one dies), so `pipeline/diffusion/jeton_x.py` refreshes it itself and stores the new pair in the `jetons_oauth` table before anything else. Never let the SDK auto-refresh (build `Client(access_token=...)` only, no `oauth2_auth`), or the new refresh token is lost.
- Opinion pieces (tribunes) are filtered out at collection time (`SECTIONS_EXCLUES` / `est_exclu` in `pipeline/collecte.py`, by first URL path segment), so they never reach the DB or cost a scoring call.

The work goes one step at a time, in the PDF's build order. Current scope: **only Connaissance des Énergies** (`https://www.connaissancedesenergies.org/rss.xml`). RTE and CRE come later.

## Commands

Python 3.15 in `.venv`, dependencies in `requirements.txt` (`.venv/bin/pip install -r requirements.txt`, then `.venv/bin/python -m playwright install chromium` for the poster; on a bare Linux server add `--with-deps`).

Local Postgres 18 runs in Docker on port **5433** (5432 belongs to a system Postgres cluster). The installed `docker-compose` 1.29 is broken, so use plain `docker`:

```bash
# first time: creates the DB and runs schema.sql (only when the volume is empty)
docker run -d --name news_energie_db \
  -e POSTGRES_USER=pipeline -e POSTGRES_PASSWORD=pipeline -e POSTGRES_DB=news_energie \
  -p 5433:5432 -v news_energie_pgdata:/var/lib/postgresql \
  -v "$PWD/schema.sql:/docker-entrypoint-initdb.d/schema.sql:ro" postgres:18
docker start news_energie_db                                   # later runs
docker exec -it news_energie_db psql -U pipeline -d news_energie

.venv/bin/python -m pipeline.collecte                 # fetch feed, insert new articles, print counts
.venv/bin/python -m pipeline.stock.menage             # nightly job: 'collecte' articles older than 3 days -> 'expire'
.venv/bin/python -m pipeline.stock.selection          # print the article that would be picked now (read-only)
.venv/bin/python -m pipeline.redaction.resume         # select -> headline -> verify (script) -> review (agent) -> retries/reject (calls the Claude API, may send Telegram alerts)
.venv/bin/python -m pipeline.telegram                 # send a test message to the control bot
.venv/bin/python -m pipeline.diffusion.affiche        # render the poster PNG for the latest 'resume' article into affiches/
.venv/bin/python -m pipeline.redaction.notation       # score every 'collecte' article that has no score yet (calls the Claude API)
.venv/bin/python -m scripts.autoriser_x               # one-time OAuth 2.0 consent in a browser: writes X_REFRESH_TOKEN into .env (run it yourself, needs a browser)
.venv/bin/python -m pipeline.diffusion.publication --essai  # 7h run without X: real headline (Claude API) and poster, DB rolled back
.venv/bin/python taches.py matin|publication|nuit [--forcer]  # cron entry points with Telegram heartbeat (skip unless it is the right Paris hour)
.venv/bin/python -m pipeline.diffusion.publication    # 7h run: headline, poster, Telegram validation, post on X (billed, ~$0.015), Telegram copy
```

To change the schema locally, edit `schema.sql`, then `docker rm -f news_energie_db && docker volume rm news_energie_pgdata` and run the first-time command again (this wipes the data).

Configuration lives in a `.env` file (gitignored; template in `.env.example`), loaded by `pipeline/config.py`. Every script imports `DATABASE_URL` from `pipeline.config`, so importing it loads `.env` before the Anthropic client reads `ANTHROPIC_API_KEY`. Real environment variables win over `.env` (that is how Railway will set them). `DATABASE_URL` defaults to the local container. Never ask the user to paste a key into the conversation. Tests: `tests/lancer.sh` runs every `tests/test_*.py` (plain scripts, no pytest; `tests/commun.py` sets the project path). They need the local DB, stub Claude, X and Telegram, insert rows under `https://test.invalid/` and delete them, and save and restore any real `jetons_oauth` row. Run one with `.venv/bin/python tests/test_verification.py`. No linter.

## Layout

```
taches.py            cron launcher: calls pipeline.taches.main() (Railway runs `python init_db.py && python taches.py <nom>` from the root)
init_db.py           applies schema.sql on an empty DB
schema.sql           stays at the root: the local container mounts it by path
pipeline/
  config.py          loads .env, DATABASE_URL, RACINE (repo root, used for skills/, templates/, assets/, affiches/, .env)
  taches.py          cron logic (matin, publication, nuit, executer, main)
  telegram.py, collecte.py
  stock/             selection.py, menage.py
  redaction/         notation.py, resume.py, verification.py, relecture.py
  diffusion/         affiche.py, validation.py, publication.py, jeton_x.py
scripts/             autoriser_x.py, configurer_railway.py, transferer_jeton_x.py (one-off, run by hand)
skills/ templates/ assets/ tests/ docs/
```

Modules run with `python -m` from the root, and every import is absolute (`from pipeline.config import DATABASE_URL`). Only `tests/commun.py` touches `sys.path`. Tests stub functions on the module that uses them (`from pipeline.diffusion import publication as P`, then `P.demander_validation = ...`; `from pipeline import taches as T`, not the root `taches`), so a stub on the wrong module would call the real X or Telegram.

## Architecture (planned, see PDF sections 3 to 7)

- Collection and publication are separate. Collection (cron 6h45) fills a stock in Postgres (`articles` table, `url` UNIQUE so duplicates are refused). Publication picks from it, freshest first (stack, not queue).
- Article status (enum `statut_article`, ASCII labels): `collecte` → `resume` → `publie`, or `rejete` / `expire`. Never delete a published or expired row, or the collector would find it in the feed again and republish it.
- "The agent for creativity, the script for truth": scoring and headline generation are AI. Selection, number verification (every figure in the headline must appear in the source), poster rendering and publishing are plain scripts.
- Scoring (`pipeline/redaction/notation.py`): the skill is `skills/notation-articles-energie/` (Agent Skills layout: `SKILL.md` with `name`/`description` YAML frontmatter). `notation.py` strips the frontmatter and sends the body as the system prompt. The model returns one 0-5 mark per criterion plus a one-sentence justification (structured output via `client.beta.messages.parse` with a Pydantic model). The weighted total (weights in `POIDS`, max 35) is computed by the script, not the model. Model `claude-opus-5-5`, effort `low`, server-side refusal fallback (`fallbacks="default"`). An article stays `collecte` once scored; a failure is written to `erreur` and the run moves on to the next article.
- Nightly job (`pipeline/stock/menage.py`): one SQL `UPDATE` sets `collecte` and `resume` (headline validated but never published) articles whose `date_publication` is over 3 days old to `expire`. Never purge rows: the feed reaches back ~7 weeks, so a deleted article would be re-collected and could be republished. For the same reason, `selection.py` also filters on `date_publication` (reusing `menage.DELAI_EXPIRATION`), not only on `statut`, because the nightly job runs after the 7h publication.
- Selection (`pipeline/stock/selection.py`): read-only, returns one row or None (empty stock means the slot is skipped). Order: `score DESC, date_publication DESC, date_collecte DESC, id ASC`. The last key matters: `date_collecte` is identical for every row of one collection run, and the feed lists newest first, so the lowest `id` is the most recent.
- Headline (`pipeline/redaction/resume.py`): second skill `skills/titre-affiche-energie/`. Returns `titre` plus `passage_source` (the verbatim sentence the main figure comes from, never published, for checking). `generer_titre(client, article, retour)` takes the previous rejection reason so a retry can fix it. Effort `medium`. `produire_titre()` loops: select the best article, up to `NB_GENERATIONS_MAX` = 3 generations (1 + 2 retries), each stored in `titre_news` with `nb_tentatives` incremented, each checked by `verification.verifier()`. Pass: `statut = 'resume'`. Three failures: `statut = 'rejete'`, reason in `erreur`, committed immediately, Telegram alert, then the next article. API errors or refusals are not the article's fault: the run is rolled back, an alert is sent, nothing is rejected. The skill tells the model to copy figures exactly as written and never compute, because verification is a dumb string check.
- Review (`pipeline/redaction/relecture.py`, AI): third skill `skills/relecture-titre-energie/`. Runs only after the script verification passes (no paid call for a title with a wrong figure). Gets today's date (Europe/Paris), the article and the title; returns `valide` + `raison`. It judges what the script cannot: tense relative to today (a year almost over is an estimated outcome, not a forecast), fidelity (certainty, scope, what the figure measures, misleading superlatives such as a record beaten by a hair), sense for a non-specialist, main information. A refusal feeds the same retry loop as a verification failure (reason prefixed `Relecture :` or `Vérification des chiffres :`). Effort `high`. Added after a published headline ("l'UE devrait installer un record de 69,2 GW en 2026", written on 21 Dec 2026) passed the figure check but was wrong in tense and misleading. The headline generator also receives `<date_du_jour>` now.
- Verification (`pipeline/redaction/verification.py`, no AI): title at most 80 characters; every figure in the title must appear in the article text **with the same unit** (`UNITE` list), because a bare-number check let `+6 %` pass on an article mentioning `6 kVA`; a figure with no known unit only needs the number. French thousands separators (space, NBSP, narrow NBSP) are normalized. `passage_source` must appear verbatim (whitespace-normalized) in the text. A figure in a unit missing from `UNITE` is checked as a bare number, so extend the list when new units show up. Superscripts become separate tokens (`1er` is stored as `1 er`), which the `er` unit handles.
- Poster (`pipeline/diffusion/affiche.py`, no AI): Jinja2 renders `templates/affiche.html` (1080x1080: graph-paper background, yellow daily load curve, Barlow Condensed headline, source and date), written to a temp HTML next to the PNG and opened via `file://` so the bundled fonts in `assets/fonts/` load (OFL, shipped with the repo because servers won't have them). Output `affiches/article-<id>.png` (gitignored). The `typographie` filter applies French typography (NBSP before `: % ; ? !`, in thousands and before units, `1er` as superscript) after escaping. Headline size has 3 steps by length (`taille_titre`); the 80-char maximum from verification fits in 4 lines above the curve. The date shown is the article's `date_publication`.
- Publication (`pipeline/diffusion/publication.py`, no AI, the 7h entry point): takes a still-fresh `resume` article left over from a failed post, else calls `resume.produire_titre()`; commits the headline, builds the post text (`titre_news` + "Source : <source>"), refuses it if `LIEN` matches (URL or bare domain, which X would auto-link and bill as a link post) or it exceeds 280 chars, renders the poster, uploads it (`xdk`, `media.upload`, base64, `tweet_image`; PNG is fine) and creates the post with an idempotency key. `publications` holds one row per (article, platform), upserted: `publie` with `post_id`, or `echec` with `erreur`. On success the article becomes `publie` and Telegram gets a copy (post link and article link). On X failure the article stays `resume` for the next run and an alert goes out. Empty stock sends an info message.
- Human validation (`pipeline/diffusion/validation.py`): before every X post, the bot sends the poster and the post text with two inline buttons (Publier / Refuser) and long-polls `getUpdates` for the click, up to `DELAI_REPONSE` = 3 h for the whole run. Publier: post. Refuser: article `rejete` (`erreur` = "refusé à la validation Telegram"), next article, same deadline. No answer: nothing posted, the article stays `resume` and is proposed again next run. Clicks from another chat or from an older request (random token in `callback_data`) are ignored. Unlike `telegram.envoyer`, errors here raise (no validation, no post). On by default; `VALIDATION_TELEGRAM=0` turns it off. The X client is (re)built after the click, since the 2 h access token can expire while waiting. Requires no webhook on the bot (getUpdates). Tests that call `publication.publier()` must stub `demander_validation`, or they send a real request and wait 3 h.
- X token (`pipeline/diffusion/jeton_x.py`): `jeton_acces()` reuses the stored access token if it has over 5 min left, else refreshes. `X_REFRESH_TOKEN` from the environment is only a seed: the row keeps the SHA-256 of the seed it started from (`empreinte_depart`), and a different env value (new consent via `scripts/autoriser_x.py`) takes over; otherwise the DB's refresh token is the truth. On Railway, seed with a refresh token never used locally. A failed refresh leaves the stored pair untouched and `publication.py` sends an alert before raising.
- Cron entry points (`pipeline/taches.py`, launched by the root `taches.py`): `matin` (collect, full text, scoring; 6h45), `publication` (7h), `nuit` (cleanup). Each run ends with a Telegram heartbeat (`💓 … : OK` plus counts) or an alert (any exception, empty feed, unreadable pages, scoring errors), so a missing morning message means the cron did not run. Railway crons are UTC: `matin` and `publication` are scheduled at both possible UTC hours (`scripts/configurer_railway.py`) and `executer()` skips silently unless the Paris hour matches (`--forcer` bypasses). `notation.noter_articles_en_attente()` returns `(scored, errors)` for this.
- Railway (`docs/DeploiementRailway.md`): one `Dockerfile` (python:3.15-slim + `libatomic1`, needed by Playwright's Node driver, + Chromium with deps; image ~2.2 GB), three cron services sharing it, configured by `scripts/configurer_railway.py` through `railway api` (mutation `serviceInstanceUpdate`: `dockerfilePath`, `startCommand`, `cronSchedule`, `restartPolicyType` NEVER). Railway rejects config-as-code (`railway.json`, `railwayConfigFile`) on new projects, and the `Builder` enum has no Dockerfile value (the Dockerfile is picked up from its path). The start command runs `init_db.py` first, which applies `schema.sql` only on an empty DB. Railway's Postgres has no public URL (none needed): tables are created by `init_db.py` at service start, and `scripts/transferer_jeton_x.py` hands the current refresh token from the local `jetons_oauth` row to the `publication` service as `X_REFRESH_TOKEN` (stdin, never printed), then deletes the local row, because a refresh token works once; Railway's first run seeds its own `jetons_oauth` from it. The Railway DB starts empty (local history not migrated). After that, never publish locally (no token, and two `getUpdates` pollers would fight over the validation clicks).
- Telegram (`pipeline/telegram.py`): `envoyer()` posts to the Bot API with `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` from `.env`. It never raises: if unconfigured or failing, it prints to stderr so the pipeline keeps running.
- `pipeline/collecte.py` builds dicts whose keys are the `articles` column names and inserts them with `ON CONFLICT (url) DO NOTHING`. Then `completer_textes()` downloads the article page for every `collecte` row whose `texte_complet` is NULL (1 s pause between pages; a failure goes to `erreur` and is retried next run). `contenu` keeps the RSS summary, `texte_complet` the full text; scoring reads `texte_complet`, falling back to `contenu`. An article scored on the fallback is not rescored automatically.

## Feed quirks (Connaissance des Énergies)

- Cloudflare returns 403 to urllib's default User-Agent: always send an explicit `User-Agent` header.
- Article body is `div.article-body` (BeautifulSoup). `extraire_texte` drops `<figure>` and `.not-prose` blocks (charts with whole data tables) and stops at the "Sources / Notes" heading. If the site redesign breaks that selector, `texte_complet` stays NULL and `erreur` says so.
- The legal notice forbids reusing the "brèves AFP" section without AFP's consent; it does not restrict the site's own articles. Never copy text verbatim into posts (reformulate, cite the source).
- `pubDate` is day-only (`00:00:00 +0000`), so it can't order articles within a single day.
- The feed holds ~30 items, about 1 per day, and more than half are opinion pieces (`/tribune-actualite-energies/` and `/tribune/` in the URL). After filtering, only ~13 real news items remain over about 7 weeks.
