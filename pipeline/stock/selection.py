import psycopg
from psycopg.rows import dict_row

from pipeline.config import DATABASE_URL
from pipeline.stock.menage import DELAI_EXPIRATION

# Meilleur score d'abord. À score égal, le plus récent (pile, pas file).
# pubDate n'a que le jour : date_collecte départage deux articles du même jour collectés
# à des passages différents. Dans un même passage, date_collecte est identique pour tous :
# le flux liste du plus récent au plus ancien, donc le plus petit id est le plus récent.
# Le filtre de date double celui de la tâche de nuit, qui tourne après la publication de 7 h.
REQUETE_SELECTION = """
    SELECT id, url, source, titre_original, contenu, texte_complet, date_publication, score, justification
    FROM articles
    WHERE statut = 'collecte'
      AND score IS NOT NULL
      AND date_publication >= now() - %s::interval
    ORDER BY score DESC, date_publication DESC, date_collecte DESC, id ASC
    LIMIT 1
"""


def selectionner(connexion):
    connexion.row_factory = dict_row
    return connexion.execute(REQUETE_SELECTION, (DELAI_EXPIRATION,)).fetchone()


if __name__ == "__main__":
    with psycopg.connect(DATABASE_URL) as connexion:
        article = selectionner(connexion)
    if article is None:
        print("Stock vide : aucun article noté de moins de 3 jours, le créneau est sauté.")
    else:
        print(f"Article choisi ({article['score']}/35, publié le {article['date_publication']:%d/%m/%Y}) :")
        print(f"  {article['titre_original']}")
        print(f"  {article['url']}")
        print(f"  {article['justification']}")
