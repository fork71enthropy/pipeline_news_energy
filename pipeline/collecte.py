import re
import time
import urllib.request
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import psycopg
from bs4 import BeautifulSoup

from pipeline.config import DATABASE_URL

SOURCES = {
    "Connaissance des Énergies": "https://www.connaissancedesenergies.org/rss.xml",
}

# Les tribunes sont des articles d'opinion, pas des actus : on les écarte dès la collecte.
SECTIONS_EXCLUES = {"tribune", "tribune-actualite-energies"}

# Cloudflare renvoie 403 au User-Agent par défaut de urllib.
USER_AGENT = "Mozilla/5.0 (compatible; PipelineNewsEnergie/0.1)"

# Pause entre deux pages d'articles, pour ne pas solliciter le site d'un coup.
PAUSE_ENTRE_PAGES = 1


def telecharger(url):
    requete = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(requete, timeout=20) as reponse:
        return reponse.read()


def parser_flux(xml_brut, source):
    racine = ET.fromstring(xml_brut)
    date_collecte = datetime.now(timezone.utc)
    articles = []
    for item in racine.iter("item"):
        date_texte = item.findtext("pubDate")
        articles.append({
            "url": item.findtext("link", "").strip(),
            "source": source,
            "titre_original": item.findtext("title", "").strip(),
            "contenu": item.findtext("description", "").strip(),
            "date_publication": parsedate_to_datetime(date_texte) if date_texte else None,
            "date_collecte": date_collecte,
        })
    return articles


def extraire_texte(html):
    corps = BeautifulSoup(html, "html.parser").select_one("div.article-body")
    if corps is None:
        return None
    # Les graphiques contiennent des tableaux de données entiers : on ne garde que la prose.
    for element in corps.select("figure, script, style, aside, .not-prose"):
        element.decompose()
    blocs = []
    for element in corps.find_all(["h2", "h3", "p", "li"]):
        bloc = re.sub(r"\s+", " ", element.get_text(" ", strip=True))
        if bloc.startswith("Sources / Notes"):
            break
        if bloc:
            blocs.append(bloc)
    return "\n".join(blocs) or None


def est_exclu(url):
    premier_segment = urlparse(url).path.strip("/").split("/")[0]
    return premier_segment in SECTIONS_EXCLUES


def collecter():
    articles = []
    for source, url in SOURCES.items():
        articles.extend(parser_flux(telecharger(url), source))
    return [a for a in articles if not est_exclu(a["url"])]


def enregistrer(articles):
    requete = """
        INSERT INTO articles (url, source, titre_original, contenu, date_publication, date_collecte)
        VALUES (%(url)s, %(source)s, %(titre_original)s, %(contenu)s, %(date_publication)s, %(date_collecte)s)
        ON CONFLICT (url) DO NOTHING
    """
    nouveaux = 0
    with psycopg.connect(DATABASE_URL) as connexion:
        for article in articles:
            nouveaux += connexion.execute(requete, article).rowcount
    return nouveaux


def completer_textes():
    # Télécharge le texte complet des articles en stock qui ne l'ont pas encore.
    # Une page en échec sera retentée à la prochaine collecte.
    completes, echecs = 0, 0
    with psycopg.connect(DATABASE_URL) as connexion:
        urls = connexion.execute(
            "SELECT url FROM articles WHERE statut = 'collecte' AND texte_complet IS NULL"
        ).fetchall()
        for (url,) in urls:
            try:
                texte = extraire_texte(telecharger(url))
            except OSError as erreur:
                texte, message = None, f"page inaccessible : {erreur}"
            else:
                message = "texte introuvable dans la page (div.article-body)"
            if texte:
                connexion.execute(
                    "UPDATE articles SET texte_complet = %s WHERE url = %s", (texte, url)
                )
                completes += 1
            else:
                connexion.execute("UPDATE articles SET erreur = %s WHERE url = %s", (message, url))
                echecs += 1
            connexion.commit()
            time.sleep(PAUSE_ENTRE_PAGES)
    return completes, echecs


if __name__ == "__main__":
    articles = collecter()
    nouveaux = enregistrer(articles)
    print(f"{len(articles)} actus retenues dans le flux, {nouveaux} nouvelles en base.")
    completes, echecs = completer_textes()
    print(f"Texte complet récupéré pour {completes} article(s), {echecs} échec(s).")
