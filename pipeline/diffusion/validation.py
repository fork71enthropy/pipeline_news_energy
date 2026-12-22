import json
import os
import secrets
import time
from datetime import datetime, timedelta, timezone

import requests

import pipeline.config  # noqa: F401  (charge le .env)

# Dernier contrôle, humain : le titre et l'affiche partent sur Telegram avec deux boutons,
# et rien n'est publié sans un clic sur « Publier ».
DELAI_REPONSE = timedelta(hours=3)
ATTENTE_LONGUE = 50  # secondes par appel getUpdates (long polling)


def appeler(methode, **parametres):
    # Contrairement à telegram.envoyer, une erreur remonte : sans Telegram, pas de validation,
    # donc pas de publication.
    reponse = requests.post(
        f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/{methode}",
        timeout=ATTENTE_LONGUE + 15,
        **parametres,
    )
    donnees = reponse.json()
    if not donnees.get("ok"):
        # Le message d'erreur de Telegram ne contient pas le token (seule l'URL le contient).
        raise RuntimeError(f"Telegram {methode} : {donnees.get('description', reponse.status_code)}")
    return donnees["result"]


def limite_de_reponse():
    return datetime.now(timezone.utc) + DELAI_REPONSE


def demander_validation(article, texte, chemin_image, limite):
    # Renvoie True (Publier), False (Refuser) ou None (pas de réponse avant la limite).
    chat_id = str(os.environ["TELEGRAM_CHAT_ID"])
    jeton = secrets.token_hex(4)  # un bouton d'une ancienne demande ne vaut rien
    boutons = {"inline_keyboard": [[
        {"text": "✅ Publier", "callback_data": f"oui:{article['id']}:{jeton}"},
        {"text": "❌ Refuser", "callback_data": f"non:{article['id']}:{jeton}"},
    ]]}
    heure_limite = limite.astimezone().strftime("%H:%M")
    legende = (
        f"🕵️ À valider avant publication sur X (jusqu'à {heure_limite}) :\n\n{texte}\n\n"
        f"Article : {article['url']}"
    )

    # Les clics plus anciens que cette demande sont ignorés.
    anciens = appeler("getUpdates", json={"offset": -1, "timeout": 0})
    decalage = anciens[-1]["update_id"] + 1 if anciens else None

    with open(chemin_image, "rb") as image:
        message = appeler(
            "sendPhoto",
            data={"chat_id": chat_id, "caption": legende, "reply_markup": json.dumps(boutons)},
            files={"photo": image},
        )

    while datetime.now(timezone.utc) < limite:
        attente = int(min(ATTENTE_LONGUE, (limite - datetime.now(timezone.utc)).total_seconds()))
        try:
            mises_a_jour = appeler(
                "getUpdates",
                json={"offset": decalage, "timeout": max(attente, 1), "allowed_updates": ["callback_query"]},
            )
        except requests.RequestException:
            time.sleep(5)  # coupure réseau passagère : on réessaie jusqu'à la limite
            continue
        for mise_a_jour in mises_a_jour:
            decalage = mise_a_jour["update_id"] + 1
            clic = mise_a_jour.get("callback_query")
            if not clic:
                continue
            reponse, _, cle = clic.get("data", "").partition(":")
            bon_chat = str(clic.get("message", {}).get("chat", {}).get("id")) == chat_id
            if not bon_chat or cle != f"{article['id']}:{jeton}":
                appeler("answerCallbackQuery", json={"callback_query_id": clic["id"], "text": "Demande expirée."})
                continue
            accepte = reponse == "oui"
            appeler("answerCallbackQuery", json={
                "callback_query_id": clic["id"],
                "text": "Publication en cours…" if accepte else "Refusé.",
            })
            conclure(message, legende, "✅ Validé, publication en cours." if accepte else "❌ Refusé, article écarté.")
            return accepte

    conclure(message, legende, "⏰ Pas de réponse à temps : rien n'est publié, le titre sera reproposé.")
    return None


def conclure(message, legende, decision):
    # Retire les boutons et inscrit la décision sous la demande.
    try:
        appeler("editMessageCaption", json={
            "chat_id": message["chat"]["id"],
            "message_id": message["message_id"],
            "caption": f"{legende}\n\n{decision}",
        })
    except (RuntimeError, requests.RequestException):
        pass  # purement cosmétique
