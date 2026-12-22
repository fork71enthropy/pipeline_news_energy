import psycopg

from pipeline.config import DATABASE_URL

DELAI_EXPIRATION = "3 days"

# Seuls les articles encore en stock expirent, y compris un titre validé jamais publié
# (X en panne plusieurs jours). On ne supprime jamais rien : sinon la collecte
# retrouverait l'article dans le flux RSS et le réinsérerait.
REQUETE_EXPIRATION = """
    UPDATE articles
    SET statut = 'expire'
    WHERE statut IN ('collecte', 'resume')
      AND date_publication < now() - %s::interval
"""


def expirer_articles(connexion):
    return connexion.execute(REQUETE_EXPIRATION, (DELAI_EXPIRATION,)).rowcount


if __name__ == "__main__":
    with psycopg.connect(DATABASE_URL) as connexion:
        expires = expirer_articles(connexion)
    print(f"{expires} article(s) passé(s) en expiré.")
