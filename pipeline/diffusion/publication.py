import base64
import os
import re
import sys
import uuid

import anthropic
import psycopg
import requests
from psycopg.rows import dict_row
from xdk import Client
from xdk.media.models import UploadRequest
from xdk.posts.models import CreateRequest

from pipeline.config import DATABASE_URL
from pipeline.diffusion.affiche import generer_affiche
from pipeline.diffusion.jeton_x import jeton_acces
from pipeline.diffusion.validation import demander_validation, limite_de_reponse
from pipeline.redaction.resume import produire_titre
from pipeline.stock.menage import DELAI_EXPIRATION
from pipeline.telegram import alerter, envoyer

PLATEFORME = "x"
# Validation humaine sur Telegram avant chaque post. VALIDATION_TELEGRAM=0 pour la couper.
VALIDATION_TELEGRAM = os.environ.get("VALIDATION_TELEGRAM", "1") != "0"
LIMITE_CARACTERES_X = 280

# X facture un post avec lien environ 13 fois plus cher qu'un post sans lien.
# Un nom de domaine seul compte aussi : X le transforme automatiquement en lien.
LIEN = re.compile(
    r"https?://|www\.|\b[\w-]+\.(?:fr|com|org|net|eu|io|info|gouv|co)\b",
    re.IGNORECASE,
)

# Un article au statut "resume" non publié (échec de X la veille, par exemple) passe
# avant un nouveau titre, tant qu'il n'a pas dépassé le délai d'expiration.
REQUETE_ARTICLE_EN_ATTENTE = """
    SELECT id, url, source, titre_original, titre_news, date_publication
    FROM articles
    WHERE statut = 'resume'
      AND date_publication >= now() - %s::interval
    ORDER BY date_publication DESC, id ASC
    LIMIT 1
"""

REQUETE_PUBLICATION = """
    INSERT INTO publications (article_id, plateforme, statut, post_id, erreur)
    VALUES (%s, %s, %s, %s, %s)
    ON CONFLICT (article_id, plateforme) DO UPDATE
    SET statut = EXCLUDED.statut, post_id = EXCLUDED.post_id,
        erreur = EXCLUDED.erreur, date_essai = now()
"""


def texte_du_post(article):
    texte = f"{article['titre_news']}\n\nSource : {article['source']}"
    if LIEN.search(texte):
        raise ValueError(f"le texte du post contient un lien ou un nom de domaine : {texte!r}")
    if len(texte) > LIMITE_CARACTERES_X:
        raise ValueError(f"le texte du post dépasse {LIMITE_CARACTERES_X} caractères")
    return texte


def connecter_x():
    try:
        return client_x()
    except (KeyError, ValueError, RuntimeError, requests.RequestException, psycopg.Error) as erreur:
        alerter(f"Connexion à X impossible (jeton OAuth 2.0) : {erreur}")
        raise


def client_x():
    # OAuth 2.0 en contexte utilisateur. Le jeton est rafraîchi par jeton_x, pas par le SDK :
    # un rafraîchissement automatique du SDK perdrait le nouveau refresh token.
    return Client(access_token=jeton_acces(), timeout=60, max_retries=2)  # réessais sur 429 et 5xx


def publier_sur_x(client, chemin_image, texte):
    image = base64.b64encode(chemin_image.read_bytes()).decode("ascii")
    media = client.media.upload(body=UploadRequest(media=image, media_category="tweet_image"))
    if media.data is None:
        raise RuntimeError(f"envoi de l'image refusé : {media.errors}")

    # La clé évite un double post si une nouvelle tentative suit une réponse perdue.
    post = client.posts.create(
        body=CreateRequest(text=texte, media={"media_ids": [media.data.id]}),
        idempotency_key=f"post-{uuid.uuid4().hex}",
    )
    if post.data is None:
        raise RuntimeError(f"post refusé : {post.errors}")
    return post.data.id


def enregistrer_publication(connexion, article_id, statut, post_id=None, erreur=None):
    connexion.execute(REQUETE_PUBLICATION, (article_id, PLATEFORME, statut, post_id, erreur))


def article_a_publier(connexion, client_claude):
    article = connexion.execute(REQUETE_ARTICLE_EN_ATTENTE, (DELAI_EXPIRATION,)).fetchone()
    if article is not None:
        return article
    return produire_titre(connexion, client_claude)


def publier(essai=False):
    # Mode essai : titre et affiche réels, mais rien n'est envoyé à Telegram ni à X et la
    # base revient à son état de départ (sauf un article rejeté, qui reste rejeté).
    if not essai:
        # Contrôle dès le départ : inutile de payer un titre si X est inaccessible.
        connecter_x()
    limite = limite_de_reponse()

    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as connexion:
        while True:
            try:
                article = article_a_publier(connexion, anthropic.Anthropic())
            except (anthropic.APIError, RuntimeError) as erreur:
                connexion.rollback()
                alerter(f"Génération du titre impossible : {erreur}")
                raise

            if article is None:
                print("Stock vide : rien à publier aujourd'hui.")
                if not essai:
                    envoyer("ℹ️ Pas de publication aujourd'hui : aucun article frais dans le stock.")
                return None

            if essai:
                connexion.rollback()
            else:
                connexion.commit()  # le titre validé est gardé même si la suite échoue

            try:
                texte = texte_du_post(article)
            except ValueError as erreur:
                alerter(f"Publication bloquée : {erreur}\n{article['url']}")
                raise

            chemin_image = generer_affiche(article)
            if essai:
                print(f"[Essai] Affiche : {chemin_image}")
                print(f"[Essai] Texte du post X :\n{texte}")
                return None

            if not VALIDATION_TELEGRAM:
                break
            try:
                decision = demander_validation(article, texte, chemin_image, limite)
            except (KeyError, RuntimeError, requests.RequestException) as erreur:
                alerter(f"Validation Telegram impossible, rien n'est publié : {erreur}")
                raise
            if decision is True:
                break
            if decision is None:
                print("Pas de validation à temps : rien n'est publié, le titre sera reproposé.")
                return None
            # Refusé : l'article est écarté et on propose le suivant, dans le même délai.
            connexion.execute(
                "UPDATE articles SET statut = 'rejete', erreur = %s WHERE id = %s",
                ("refusé à la validation Telegram", article["id"]),
            )
            connexion.commit()
            print(f"Refusé sur Telegram : {article['titre_news']}")

        try:
            # Après la validation : le jeton d'accès (2 h) a pu expirer pendant l'attente.
            post_id = publier_sur_x(client_x(), chemin_image, texte)
        except (requests.RequestException, RuntimeError, ValueError, KeyError, psycopg.Error) as erreur:
            enregistrer_publication(connexion, article["id"], "echec", erreur=str(erreur))
            connexion.commit()
            alerter(
                f"Échec de la publication sur X : {erreur}\n{article['titre_news']}\n"
                "L'article reste au statut 'resume' et sera retenté au prochain passage."
            )
            raise

        enregistrer_publication(connexion, article["id"], "publie", post_id=post_id)
        connexion.execute(
            "UPDATE articles SET statut = 'publie', erreur = NULL WHERE id = %s",
            (article["id"],),
        )
        connexion.commit()

    lien_post = f"https://x.com/i/status/{post_id}"
    envoyer(f"✅ Publié sur X\n\n{texte}\n\nPost : {lien_post}\nArticle : {article['url']}")
    print(f"Publié : {lien_post}")
    return post_id


if __name__ == "__main__":
    publier(essai="--essai" in sys.argv[1:])
