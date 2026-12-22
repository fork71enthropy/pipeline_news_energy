import sys
import commun  # noqa: F401  (chemin du projet)
from types import SimpleNamespace
import psycopg
from psycopg.rows import dict_row
import requests
from pipeline.diffusion import publication as P
from pipeline.config import DATABASE_URL

# 1. Filtre anti-lien
cas = {
    "Gaz : le prix repère grimpe de 7,2 %": False,
    "Voir https://exemple.fr": True,
    "RTE.fr alerte sur l'hiver": True,
    "www.cre.fr": True,
    "Le prix atteint 1.5 €/kWh": False,
    "Hausse de 7,2 % selon connaissancedesenergies.org": True,
}
for t, attendu in cas.items():
    assert bool(P.LIEN.search(t)) == attendu, t
print("1. filtre anti-lien : OK")

# 2. Construction des requêtes X avec un faux client
envoye = {}
class FauxMedia:
    def upload(self, body):
        envoye["media"] = body
        return SimpleNamespace(data=SimpleNamespace(id="111"), errors=None)
class FauxPosts:
    def create(self, body, idempotency_key=None):
        envoye["post"] = body; envoye["cle"] = idempotency_key
        return SimpleNamespace(data=SimpleNamespace(id="999"), errors=None)
faux = SimpleNamespace(media=FauxMedia(), posts=FauxPosts())
from pathlib import Path
pid = P.publier_sur_x(faux, commun.image_factice(), "Titre\n\nSource : X")
d = envoye["post"].model_dump(exclude_none=True)
assert pid == "999" and d["media"]["media_ids"] == ["111"] and "text" in d
assert envoye["media"].media_category == "tweet_image" and len(envoye["media"].media) > 1000
print("2. requêtes X :", d, "| clé :", envoye["cle"][:10], "...")

# 3. Parcours complet avec X simulé, sur un article de test
P.client_x = lambda: "faux"
P.connecter_x = lambda: None
P.demander_validation = lambda *a: True
P.envoyer = lambda m: print("   [telegram]", m.replace("\n", " | "))
P.alerter = lambda m: print("   [alerte]", m.replace("\n", " | "))
with psycopg.connect(DATABASE_URL, row_factory=dict_row) as c:
    aid = c.execute("""INSERT INTO articles (url, source, titre_original, date_publication, titre_news, statut)
        VALUES ('https://test.invalid/pub', 'Connaissance des Énergies', 'TEST', now(),
        'Gaz : le prix repère du chauffage pourrait grimper de 7,2 % en décembre', 'resume') RETURNING id""").fetchone()["id"]
try:
    # 3a. échec de X
    def echec(*a): raise requests.HTTPError("403 Forbidden (simulé)")
    P.publier_sur_x = echec
    try: P.publier(); raise AssertionError("aurait dû lever")
    except requests.HTTPError: pass
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as c:
        a = c.execute("SELECT statut FROM articles WHERE id=%s", (aid,)).fetchone()
        p = c.execute("SELECT statut, erreur FROM publications WHERE article_id=%s", (aid,)).fetchone()
    assert a["statut"] == "resume" and p["statut"] == "echec", (a, p)
    print("3a. échec X : article reste 'resume', publication 'echec' :", p["erreur"])
    # 3b. nouvel essai réussi
    P.publier_sur_x = lambda cl, img, txt: "12345"
    assert P.publier() == "12345"
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as c:
        a = c.execute("SELECT statut FROM articles WHERE id=%s", (aid,)).fetchone()
        ps = c.execute("SELECT statut, post_id, erreur FROM publications WHERE article_id=%s", (aid,)).fetchall()
    assert a["statut"] == "publie" and len(ps) == 1 and ps[0]["statut"] == "publie" and ps[0]["erreur"] is None, (a, ps)
    print("3b. réessai : article 'publie', une seule ligne publications :", ps[0])
finally:
    with psycopg.connect(DATABASE_URL) as c:
        c.execute("DELETE FROM publications WHERE article_id=%s", (aid,))
        c.execute("DELETE FROM articles WHERE id=%s", (aid,))
    Path(f"affiches/article-{aid}.png").unlink(missing_ok=True)
print("Données de test supprimées.")
