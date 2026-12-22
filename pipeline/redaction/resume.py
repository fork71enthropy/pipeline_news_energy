from datetime import datetime
from zoneinfo import ZoneInfo

import anthropic
import psycopg
from pydantic import BaseModel

from pipeline.config import DATABASE_URL, RACINE
from pipeline.redaction.notation import MODELE, charger_skill
from pipeline.redaction.relecture import date_lisible, relire
from pipeline.redaction.verification import verifier
from pipeline.stock.selection import selectionner
from pipeline.telegram import alerter

NB_GENERATIONS_MAX = 3  # la première génération + 2 réessais
FUSEAU = ZoneInfo("Europe/Paris")

SKILL = charger_skill(RACINE / "skills" / "titre-affiche-energie")


class Titre(BaseModel):
    titre: str
    passage_source: str


def aujourd_hui():
    return datetime.now(FUSEAU).date()


def generer_titre(client, article, retour=None, date_du_jour=None):
    date_du_jour = date_du_jour or aujourd_hui()
    message = (
        f"<date_du_jour>{date_lisible(date_du_jour)}</date_du_jour>\n"
        "<article>\n"
        f"<titre_original>{article['titre_original']}</titre_original>\n"
        f"<date>{date_lisible(article['date_publication'])}</date>\n"
        f"<texte>{article['texte_complet'] or article['contenu']}</texte>\n"
        "</article>"
    )
    if retour:
        message += f"\n\n<rejet_precedent>{retour}</rejet_precedent>"

    reponse = client.beta.messages.parse(
        model=MODELE,
        max_tokens=8000,
        system=SKILL,
        messages=[{"role": "user", "content": message}],
        output_config={"effort": "medium"},
        output_format=Titre,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if reponse.stop_reason == "refusal":
        raise RuntimeError(f"refus du modèle ({reponse.stop_details.category if reponse.stop_details else 'inconnu'})")
    if reponse.stop_reason == "max_tokens":
        raise RuntimeError("réponse tronquée (max_tokens)")
    return reponse.parsed_output


def enregistrer_titre(connexion, article_id, titre):
    connexion.execute(
        "UPDATE articles SET titre_news = %s, nb_tentatives = nb_tentatives + 1 WHERE id = %s",
        (titre, article_id),
    )


def produire_titre(connexion, client):
    # Prend le meilleur article, génère son titre, le fait contrôler par le script
    # (chiffres) puis par le relecteur (sens, temps, fidélité). En cas d'échecs répétés,
    # l'article passe en "rejete", une alerte part, et on passe à l'article suivant.
    # Renvoie l'article validé (statut "resume"), ou None si le stock est épuisé.
    while (article := selectionner(connexion)) is not None:
        texte_source = article["texte_complet"] or article["contenu"]
        date_du_jour = aujourd_hui()
        retour = None
        for _ in range(NB_GENERATIONS_MAX):
            resultat = generer_titre(client, article, retour, date_du_jour)
            enregistrer_titre(connexion, article["id"], resultat.titre)
            retour = verifier(resultat.titre, resultat.passage_source, texte_source)
            if retour is not None:
                retour = f"Vérification des chiffres : {retour}"
            else:
                # Le relecteur ne passe qu'après le script : inutile de payer un appel
                # pour un titre dont un chiffre est déjà faux.
                refus = relire(client, article, resultat.titre, date_du_jour)
                if refus is not None:
                    retour = f"Relecture : {refus}"
            if retour is None:
                connexion.execute(
                    "UPDATE articles SET statut = 'resume', erreur = NULL WHERE id = %s",
                    (article["id"],),
                )
                article["titre_news"] = resultat.titre
                return article
            print(f"[Rejet] {resultat.titre} -> {retour}")

        connexion.execute(
            "UPDATE articles SET statut = 'rejete', erreur = %s WHERE id = %s",
            (retour, article["id"]),
        )
        connexion.commit()
        alerter(
            f"Article rejeté après {NB_GENERATIONS_MAX} titres refusés (vérification ou relecture).\n"
            f"{article['titre_original']}\n{article['url']}\n"
            f"Dernière raison : {retour}\n"
            "Passage à l'article suivant."
        )
    return None


if __name__ == "__main__":
    with psycopg.connect(DATABASE_URL) as connexion:
        try:
            article = produire_titre(connexion, anthropic.Anthropic())
        except (anthropic.APIError, RuntimeError) as erreur:
            # Panne de l'API ou refus : ce n'est pas la faute de l'article, on ne le rejette pas.
            connexion.rollback()
            alerter(f"Génération du titre impossible : {erreur}")
            raise
    if article is None:
        print("Stock vide : aucun titre produit, le créneau est sauté.")
    else:
        print(f"Article : {article['titre_original']}")
        print(f"Titre   : {article['titre_news']}")
