import re
from pathlib import Path

import psycopg
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape
from playwright.sync_api import sync_playwright
from psycopg.rows import dict_row

from config import DATABASE_URL

RACINE = Path(__file__).parent
DOSSIER_POLICES = RACINE / "assets" / "fonts"
DOSSIER_AFFICHES = RACINE / "affiches"
COTE = 1080

MOIS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]



def typographie(texte):
    # Typographie française : espace insécable avant « : % ; ? ! », entre les milliers
    # et devant les unités courantes, et « er » en exposant (1er -> 1<sup>er</sup>).
    texte = re.sub(r" ([:%;?!»])", "\u00a0\\1", texte)
    texte = re.sub(r"« ", "«\u00a0", texte)
    texte = re.sub(r"(\d) (?=\d{3}\b)", "\\1\u00a0", texte)
    texte = re.sub(r"(\d) (?=(?:€|\$|[kMGT]?Wh|[kMG]W|GW|Mb/j|milliards?|millions?)\b)", "\\1\u00a0", texte)
    html = str(escape(texte))
    html = re.sub(r"\b1er\b", "1<sup>er</sup>", html)
    return Markup(html)


gabarits = Environment(
    loader=FileSystemLoader(RACINE / "templates"),
    autoescape=select_autoescape(["html"]),
)
gabarits.filters["typographie"] = typographie


def date_en_francais(date):
    jour = "1er" if date.day == 1 else str(date.day)
    return f"{jour} {MOIS[date.month - 1]} {date.year}"


def taille_titre(titre):
    if len(titre) <= 40:
        return "court"
    if len(titre) <= 60:
        return "moyen"
    return "long"


def rendre_html(titre, source, date):
    return gabarits.get_template("affiche.html").render(
        titre=titre,
        source=source,
        date=date_en_francais(date),
        taille=taille_titre(titre),
        polices=DOSSIER_POLICES.as_uri(),
    )


def capturer(html, chemin_png):
    # Le HTML est écrit à côté du PNG puis ouvert en file:// pour que les polices locales se chargent.
    chemin_png.parent.mkdir(parents=True, exist_ok=True)
    chemin_html = chemin_png.with_suffix(".html")
    chemin_html.write_text(html, encoding="utf-8")
    with sync_playwright() as p:
        navigateur = p.chromium.launch()
        page = navigateur.new_page(viewport={"width": COTE, "height": COTE})
        page.goto(chemin_html.as_uri())
        page.evaluate("document.fonts.ready")
        page.screenshot(path=str(chemin_png))
        navigateur.close()
    chemin_html.unlink()
    return chemin_png


def generer_affiche(article):
    html = rendre_html(article["titre_news"], article["source"], article["date_publication"])
    return capturer(html, DOSSIER_AFFICHES / f"article-{article['id']}.png")


if __name__ == "__main__":
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as connexion:
        article = connexion.execute(
            "SELECT id, titre_news, source, date_publication FROM articles "
            "WHERE statut = 'resume' ORDER BY date_publication DESC, id LIMIT 1"
        ).fetchone()
    if article is None:
        print("Aucun article au statut 'resume' : pas d'affiche à générer.")
    else:
        print(f"Affiche générée : {generer_affiche(article)}")
