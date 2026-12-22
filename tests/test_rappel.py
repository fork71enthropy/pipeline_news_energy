import sys, threading, time, urllib.request
import commun  # noqa: F401  (chemin du projet)
from scripts import autoriser_x as A
A.URL_RAPPEL = "http://127.0.0.1:8799/callback"
res = {}
t = threading.Thread(target=lambda: res.update(code=A.attendre_code("ETAT")))
t.start(); time.sleep(0.5)
page = urllib.request.urlopen("http://127.0.0.1:8799/callback").read().decode()
assert "location.hash" in page and t.is_alive(); print("a. rappel sans paramètre : page de secours, le script attend toujours")
urllib.request.urlopen("http://127.0.0.1:8799/callback?state=ETAT&code=C1").read(); t.join(5)
assert res["code"] == "C1"; print("b. rappel avec code : code récupéré")
A.DELAI_ATTENTE = 1
try: A.attendre_code("E"); raise AssertionError
except SystemExit as e: print("c. délai dépassé :", e)
t = threading.Thread(target=lambda: res.update(r=_try()))
def _try():
    try: A.attendre_code("E")
    except SystemExit as e: return str(e)
A.DELAI_ATTENTE = 10
t.start(); time.sleep(0.5)
urllib.request.urlopen("http://127.0.0.1:8799/callback?error=access_denied&state=E").read(); t.join(5)
print("d. refus :", res["r"])
