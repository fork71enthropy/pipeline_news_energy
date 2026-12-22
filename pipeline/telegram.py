import json
import os
import sys
import urllib.request

import pipeline.config  # noqa: F401  (charge le .env)


def envoyer(message):
    # Un échec d'envoi ne doit jamais faire planter le pipeline : on l'affiche et on continue.
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print(f"[Telegram non configuré] {message}", file=sys.stderr)
        return False

    donnees = json.dumps({"chat_id": chat_id, "text": message}).encode("utf-8")
    requete = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=donnees,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(requete, timeout=15):
            return True
    except OSError as erreur:
        # Le message d'erreur de urllib ne contient pas l'URL, donc pas le token.
        print(f"[Telegram en échec : {erreur}] {message}", file=sys.stderr)
        return False


def alerter(message):
    return envoyer(f"⚠️ Pipeline news énergie\n{message}")


if __name__ == "__main__":
    ok = envoyer("✅ Test du bot de contrôle du pipeline news énergie.")
    print("Message envoyé." if ok else "Échec de l'envoi (voir ci-dessus).")
