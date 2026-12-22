import sys
import commun  # noqa: F401  (chemin du projet)
from pathlib import Path
import psycopg
from psycopg.rows import dict_row
from pipeline.config import DATABASE_URL
from pipeline.diffusion import publication as P

P.connecter_x = lambda: None
P.client_x = lambda: "faux"
P.publier_sur_x = lambda cl, img, txt: "777"
P.envoyer = lambda m: print("   [telegram]", m.splitlines()[0])
P.alerter = lambda m: print("   [alerte]", m.splitlines()[0])
decisions = []
def faux_valider(article, texte, img, limite):
    d = decisions.pop(0); print(f"   [validation] {article['titre_news']} -> {d}"); return d
P.demander_validation = faux_valider

ids = []
with psycopg.connect(DATABASE_URL, row_factory=dict_row) as c:
    for i, titre in enumerate(["Titre test A : 12 GW", "Titre test B : 13 GW"]):
        ids.append(c.execute("""INSERT INTO articles (url, source, titre_original, date_publication, titre_news, statut)
            VALUES (%s, 'Connaissance des Énergies', 'TEST', now(), %s, 'resume') RETURNING id""", (f"https://test.invalid/{i}", titre)).fetchone()["id"])
def statuts():
    with psycopg.connect(DATABASE_URL) as c:
        return dict(c.execute("SELECT titre_news, statut::text FROM articles WHERE id = ANY(%s)", (ids,)).fetchall())
try:
    decisions[:] = [None]
    assert P.publier() is None
    s = statuts(); assert list(s.values()) == ["resume", "resume"], s
    print("1. pas de réponse : rien publié, les deux articles restent 'resume'")

    decisions[:] = [False, True]
    assert P.publier() == "777"
    s = statuts(); assert sorted(s.values()) == ["publie", "rejete"], s
    print("2. refus puis validation :", s)
finally:
    with psycopg.connect(DATABASE_URL) as c:
        c.execute("DELETE FROM publications WHERE article_id = ANY(%s)", (ids,))
        c.execute("DELETE FROM articles WHERE id = ANY(%s)", (ids,))
    for i in ids: Path(f"affiches/article-{i}.png").unlink(missing_ok=True)
print("Données de test supprimées.")
