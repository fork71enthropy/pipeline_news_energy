import sys
from datetime import datetime
from zoneinfo import ZoneInfo

import psycopg

from pipeline.collecte import collecter, completer_textes, enregistrer
from pipeline.config import DATABASE_URL
from pipeline.diffusion.publication import publier
from pipeline.redaction.notation import noter_articles_en_attente
from pipeline.stock.menage import expirer_articles
from pipeline.telegram import alerter, envoyer

# Points d'entrée des crons. Chaque exécution se termine par un message Telegram :
# un heartbeat si tout va bien, une alerte sinon. Pas de message = la tâche n'a pas tourné.

FUSEAU = ZoneInfo("Europe/Paris")


def matin():
    articles = collecter()
    if not articles:
        alerter("Collecte : aucune actu dans le flux RSS. Le flux ou le filtre des tribunes a peut-être changé.")
    nouveaux = enregistrer(articles)
    completes, echecs_texte = completer_textes()
    notes, erreurs_notation = noter_articles_en_attente()

    if echecs_texte:
        alerter(f"Collecte : {echecs_texte} page(s) d'article illisible(s), retentées au prochain passage (détail dans la colonne erreur).")
    if erreurs_notation:
        alerter("Notation en échec, article(s) ignoré(s) ce matin :\n" + "\n".join(erreurs_notation))
    return f"{nouveaux} nouvel(s) article(s) sur {len(articles)} actus du flux, {completes} texte(s) complet(s), {notes} noté(s)."


def publication():
    post_id = publier()
    return "un post est parti sur X." if post_id else "aucun post (voir message ci-dessus)."


def nuit():
    with psycopg.connect(DATABASE_URL) as connexion:
        expires = expirer_articles(connexion)
    return f"{expires} article(s) passé(s) en expiré."


# nom -> (fonction, libellé, heure de Paris où la tâche doit tourner, ou None)
TACHES = {
    "matin": (matin, "Collecte et notation", 6),
    "publication": (publication, "Publication", 7),
    "nuit": (nuit, "Ménage de nuit", None),
}


def executer(nom, forcer=False):
    fonction, libelle, heure = TACHES[nom]
    # Les crons de Railway sont en UTC : ils sont programmés aux deux heures UTC possibles
    # (heure d'hiver et d'été), et seule celle qui tombe à la bonne heure de Paris s'exécute.
    if heure is not None and not forcer and datetime.now(FUSEAU).hour != heure:
        print(f"{libelle} : pas l'heure à Paris ({datetime.now(FUSEAU):%H:%M}), rien à faire.")
        return
    try:
        resume = fonction()
    except Exception as erreur:
        alerter(f"{libelle} : la tâche a planté ({type(erreur).__name__} : {erreur}).")
        raise
    envoyer(f"💓 {libelle} : OK. {resume}")
    print(resume)


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in TACHES:
        sys.exit(f"Usage : python taches.py {{{'|'.join(TACHES)}}} [--forcer]")
    executer(sys.argv[1], forcer="--forcer" in sys.argv[2:])


if __name__ == "__main__":
    main()
