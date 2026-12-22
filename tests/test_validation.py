import os, sys
import commun  # noqa: F401  (chemin du projet)
from datetime import datetime, timedelta, timezone
from pathlib import Path
from pipeline.diffusion import validation as V

os.environ["TELEGRAM_CHAT_ID"] = "42"
article = {"id": 7, "url": "https://exemple.invalid/a"}
img = commun.image_factice()

def scenario(clics, limite_s=5):
    journal = []
    file = [[{"update_id": 100}]] + [clics, []]
    def faux(methode, **p):
        journal.append(methode)
        if methode == "getUpdates":
            return file.pop(0) if file else []
        if methode == "sendPhoto":
            jeton = p["data"]["reply_markup"].split(":7:")[1][:8]
            scenario.jeton = jeton
            return {"chat": {"id": 42}, "message_id": 1}
        return True
    V.appeler = faux
    V.ATTENTE_LONGUE = 1
    # les clics sont construits après l'envoi, une fois le jeton connu
    orig = list(clics); clics.clear()
    def faux2(methode, **p):
        r = faux(methode, **p)
        if methode == "sendPhoto":
            clics.extend(c(scenario.jeton) for c in orig)
        return r
    V.appeler = faux2
    return V.demander_validation(article, "Titre", img, datetime.now(timezone.utc) + timedelta(seconds=limite_s)), journal

clic = lambda rep, chat=42, jeton_ok=True: (lambda j: {"update_id": 101, "callback_query": {"id": "c", "data": f"{rep}:7:{j if jeton_ok else 'vieux000'}", "message": {"chat": {"id": chat}}}})
r, j = scenario([clic("oui")]); assert r is True; print("1. clic Publier -> True", j)
r, j = scenario([clic("non")]); assert r is False; print("2. clic Refuser -> False")
r, j = scenario([clic("oui", chat=99)], 2); assert r is None; print("3. clic depuis un autre chat ignoré -> délai dépassé, None")
r, j = scenario([clic("oui", jeton_ok=False)], 2); assert r is None; print("4. bouton d'une ancienne demande ignoré -> None")
