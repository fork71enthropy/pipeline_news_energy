import http.server
import os
import secrets
import urllib.parse
import webbrowser
from pathlib import Path

from dotenv import set_key
from xdk.oauth2_auth import OAuth2PKCEAuth

import config  # noqa: F401  (charge le .env)
from jeton_x import SCOPES

# À lancer une fois, dans ton terminal, sur une machine avec un navigateur.
# L'URL de rappel doit être déclarée à l'identique dans les réglages de l'app X.
URL_RAPPEL = os.environ.get("X_REDIRECT_URI") or "http://127.0.0.1:8765/callback"
FICHIER_ENV = Path(__file__).parent / ".env"


DELAI_ATTENTE = 600  # secondes

# Si X renvoie les paramètres après un « # » (le navigateur ne les transmet pas au serveur),
# cette page les renvoie en paramètres normaux.
PAGE_FRAGMENT = """<!doctype html><meta charset="utf-8"><script>
if (location.hash.length > 1) { location.replace(location.pathname + "?" + location.hash.slice(1)); }
else { document.write("Aucun code reçu de X. Regarde le terminal."); }
</script>"""


def attendre_code(etat_attendu):
    adresse = urllib.parse.urlparse(URL_RAPPEL)
    recu = {}

    class Rappel(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            url = urllib.parse.urlparse(self.path)
            if url.path != adresse.path:
                self.send_response(404)
                self.end_headers()
                return
            parametres = urllib.parse.parse_qs(url.query)
            # Seulement les noms : les valeurs (code d'autorisation) ne s'affichent jamais.
            print(f"Rappel reçu sur {url.path}, paramètres : {sorted(parametres) or 'aucun'}", flush=True)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            if "code" in parametres or "error" in parametres:
                recu.update(parametres)
                message = "Autorisation reçue, tu peux fermer cet onglet." if "code" in parametres else "X a refusé l'autorisation : regarde le terminal."
                self.wfile.write(f"<!doctype html><meta charset=\"utf-8\">{message}".encode("utf-8"))
            else:
                self.wfile.write(PAGE_FRAGMENT.encode("utf-8"))

        def log_message(self, *args):
            pass  # l'URL contient le code d'autorisation : on ne l'affiche pas

    class Serveur(http.server.HTTPServer):
        timeout = DELAI_ATTENTE
        expire = False

        def handle_timeout(self):
            self.expire = True

    with Serveur((adresse.hostname, adresse.port), Rappel) as serveur:
        while "code" not in recu and "error" not in recu:
            serveur.handle_request()
            if serveur.expire:
                raise SystemExit(f"Aucune réponse de X en {DELAI_ATTENTE // 60} min : relance le script.")

    if "error" in recu:
        detail = recu.get("error_description", [""])[0]
        raise SystemExit(f"Autorisation refusée par X : {recu['error'][0]} {detail}")
    if recu.get("state", [None])[0] != etat_attendu:
        raise SystemExit("Paramètre state inattendu : autorisation ignorée.")
    return recu["code"][0]


def main():
    auth = OAuth2PKCEAuth(
        client_id=os.environ["X_CLIENT_ID"],
        client_secret=os.environ.get("X_CLIENT_SECRET") or None,
        redirect_uri=URL_RAPPEL,
        scope=SCOPES,
    )
    etat = secrets.token_urlsafe(16)
    url = auth.get_authorization_url(state=etat)
    print("Ouvre cette adresse et autorise l'app avec le compte X du projet :\n", flush=True)
    print(url, "\n", flush=True)
    webbrowser.open(url)

    code = attendre_code(etat)
    print("Code reçu, échange contre les jetons...", flush=True)
    jeton = auth.exchange_code(code)
    if not jeton.get("refresh_token"):
        raise SystemExit("X n'a pas renvoyé de refresh token : le scope offline.access manque-t-il ?")

    set_key(FICHIER_ENV, "X_REFRESH_TOKEN", jeton["refresh_token"], quote_mode="never")
    accordes = set((jeton.get("scope") or "").split())
    print("Refresh token enregistré dans .env (X_REFRESH_TOKEN), sans être affiché.")
    print(f"Scopes accordés : {' '.join(sorted(accordes))}")
    # X renvoie « media » pour le scope demandé « media.write » (envoi d'image vérifié).
    manquants = set(SCOPES) - accordes - ({"media.write"} if "media" in accordes else set())
    if manquants:
        print(f"Attention, scopes manquants : {' '.join(sorted(manquants))}")


if __name__ == "__main__":
    main()
