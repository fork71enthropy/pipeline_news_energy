CREATE TYPE statut_article AS ENUM ('collecte', 'resume', 'rejete', 'publie', 'expire');

CREATE TABLE IF NOT EXISTS articles (
    id               SERIAL PRIMARY KEY,
    url              TEXT NOT NULL UNIQUE,
    source           TEXT NOT NULL,
    titre_original   TEXT NOT NULL,
    contenu          TEXT,
    texte_complet    TEXT,
    date_publication TIMESTAMPTZ,
    date_collecte    TIMESTAMPTZ NOT NULL DEFAULT now(),
    score            INTEGER,
    justification    TEXT,
    titre_news       TEXT,
    statut           statut_article NOT NULL DEFAULT 'collecte',
    nb_tentatives    INTEGER NOT NULL DEFAULT 0,
    erreur           TEXT
);

CREATE TYPE statut_publication AS ENUM ('publie', 'echec');

-- Une ligne par article et par plateforme (seul X pour l'instant).
-- Un nouvel essai après un échec met à jour la ligne existante.
CREATE TABLE IF NOT EXISTS publications (
    id          SERIAL PRIMARY KEY,
    article_id  INTEGER NOT NULL REFERENCES articles (id),
    plateforme  TEXT NOT NULL,
    statut      statut_publication NOT NULL,
    post_id     TEXT,
    date_essai  TIMESTAMPTZ NOT NULL DEFAULT now(),
    erreur      TEXT,
    UNIQUE (article_id, plateforme)
);

-- Jetons OAuth 2.0 de X. Le refresh token change à chaque rafraîchissement et l'ancien
-- devient invalide : il est gardé ici, car un script ne peut pas réécrire les variables
-- d'environnement (Railway). empreinte_depart est le SHA-256 du X_REFRESH_TOKEN de
-- l'environnement qui a servi de point de départ : s'il change (nouvelle autorisation),
-- c'est lui qui repart.
CREATE TABLE IF NOT EXISTS jetons_oauth (
    plateforme        TEXT PRIMARY KEY,
    access_token      TEXT NOT NULL,
    refresh_token     TEXT NOT NULL,
    expire_le         TIMESTAMPTZ NOT NULL,
    empreinte_depart  TEXT NOT NULL,
    mis_a_jour        TIMESTAMPTZ NOT NULL DEFAULT now()
);
