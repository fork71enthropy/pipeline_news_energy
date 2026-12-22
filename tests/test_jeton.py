import os, sys, threading, time, urllib.request
import commun  # noqa: F401  (chemin du projet)
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import psycopg
from pipeline.config import DATABASE_URL
from pipeline.diffusion import jeton_x as J

appels = []
compteur = [0]
def faux_rafraichir(rt):
    appels.append(rt); compteur[0] += 1
    return {"access_token": f"AT{compteur[0]}", "refresh_token": f"RT{compteur[0]}", "expires_in": 7200}
J.rafraichir = faux_rafraichir

def ligne():
    with psycopg.connect(DATABASE_URL) as c:
        return c.execute("SELECT access_token, refresh_token FROM jetons_oauth WHERE plateforme='x'").fetchone()
def vieillir():
    with psycopg.connect(DATABASE_URL) as c:
        c.execute("UPDATE jetons_oauth SET expire_le = now() - interval '1 minute' WHERE plateforme='x'")

# Un vrai jeton éventuel est mis de côté pendant le test, puis remis tel quel.
with psycopg.connect(DATABASE_URL) as c:
    sauvegarde = c.execute("SELECT plateforme, access_token, refresh_token, expire_le, empreinte_depart FROM jetons_oauth WHERE plateforme='x'").fetchone()
    c.execute("DELETE FROM jetons_oauth WHERE plateforme='x'")
env_depart = os.environ.get("X_REFRESH_TOKEN")
try:
    os.environ["X_REFRESH_TOKEN"] = ""
    try: J.jeton_acces(); raise AssertionError
    except RuntimeError: print("1. ni base ni .env : erreur claire")

    os.environ["X_REFRESH_TOKEN"] = "DEPART_A"
    assert J.jeton_acces() == "AT1" and appels[-1] == "DEPART_A" and ligne() == ("AT1", "RT1")
    print("2. premier lancement : part du .env, nouveau refresh token sauvé")

    assert J.jeton_acces() == "AT1" and len(appels) == 1
    print("3. jeton encore valide : réutilisé, pas de rafraîchissement")

    vieillir()
    assert J.jeton_acces() == "AT2" and appels[-1] == "RT1" and ligne() == ("AT2", "RT2")
    print("4. jeton expiré : rafraîchi avec le refresh token de la base (pas celui du .env)")

    os.environ["X_REFRESH_TOKEN"] = "DEPART_B"
    assert J.jeton_acces() == "AT3" and appels[-1] == "DEPART_B"
    print("5. nouveau refresh token dans .env (nouvelle autorisation) : il repart de lui")

    vieillir()
    def echec(rt): raise ValueError("HTTP error! status: 400 (simulé)")
    J.rafraichir = echec
    try: J.jeton_acces(); raise AssertionError
    except ValueError: pass
    assert ligne() == ("AT3", "RT3")
    print("6. échec du rafraîchissement : la base garde le dernier refresh token valide")
finally:
    with psycopg.connect(DATABASE_URL) as c:
        c.execute("DELETE FROM jetons_oauth WHERE plateforme='x'")
        if sauvegarde:
            c.execute("INSERT INTO jetons_oauth (plateforme, access_token, refresh_token, expire_le, empreinte_depart) VALUES (%s, %s, %s, %s, %s)", sauvegarde)
    if env_depart is None:
        os.environ.pop("X_REFRESH_TOKEN", None)
    else:
        os.environ["X_REFRESH_TOKEN"] = env_depart

# 7. Le client X envoie bien un jeton OAuth 2.0 (Bearer) sur les écritures
from xdk import Client
from xdk.media.models import UploadRequest
cl = Client(access_token="AT_TEST")
vu = {}
def faux_post(url, **kw):
    vu["auth"] = kw["headers"]["Authorization"]
    return SimpleNamespace(ok=True, status_code=200, raise_for_status=lambda: None, json=lambda: {"data": {"id": "1"}})
cl.session.post = faux_post
cl._raise_for_status = lambda r: None
cl.media.upload(body=UploadRequest(media="aGVsbG8=", media_category="tweet_image"))
assert vu["auth"] == "Bearer AT_TEST"
print("7. upload : en-tête Authorization: Bearer <jeton OAuth 2.0>")

# 8. Serveur de rappel d'autoriser_x
from scripts import autoriser_x as A
A.URL_RAPPEL = "http://127.0.0.1:8799/callback"
res = {}
t = threading.Thread(target=lambda: res.update(code=A.attendre_code("ETAT")))
t.start(); time.sleep(0.5)
urllib.request.urlopen("http://127.0.0.1:8799/callback?state=ETAT&code=CODE123").read()
t.join(5)
assert res["code"] == "CODE123"
print("8. rappel OAuth : code récupéré, state vérifié")
