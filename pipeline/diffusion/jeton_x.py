import hashlib
import os
from datetime import datetime, timedelta, timezone

import psycopg
from psycopg.rows import dict_row
from xdk.oauth2_auth import OAuth2PKCEAuth

from pipeline.config import DATABASE_URL

PLATEFORME = "x"
SCOPES = ["tweet.read", "tweet.write", "users.read", "media.write", "offline.access"]
MARGE = timedelta(minutes=5)  # on ne réutilise pas un jeton qui expire dans moins de 5 min
DUREE_PAR_DEFAUT = 7200  # secondes, si X ne renvoie pas expires_in


def empreinte(jeton):
    return hashlib.sha256(jeton.encode("utf-8")).hexdigest()


def rafraichir(refresh_token):
    # Client confidentiel : X_CLIENT_SECRET part en authentification Basic.
    auth = OAuth2PKCEAuth(
        client_id=os.environ["X_CLIENT_ID"],
        client_secret=os.environ.get("X_CLIENT_SECRET") or None,
    )
    return auth.refresh_token(refresh_token)


def jeton_acces():
    # Renvoie un jeton d'accès valide. Rafraîchit si besoin et enregistre aussitôt le
    # nouveau refresh token : X invalide l'ancien dès qu'il a servi.
    depart = os.environ.get("X_REFRESH_TOKEN", "").strip()
    maintenant = datetime.now(timezone.utc)

    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as connexion:
        ligne = connexion.execute(
            "SELECT access_token, refresh_token, expire_le, empreinte_depart "
            "FROM jetons_oauth WHERE plateforme = %s FOR UPDATE",
            (PLATEFORME,),
        ).fetchone()

        nouveau_depart = bool(depart) and (
            ligne is None or ligne["empreinte_depart"] != empreinte(depart)
        )
        if nouveau_depart:
            refresh_token = depart
            empreinte_depart = empreinte(depart)
        elif ligne is None:
            raise RuntimeError(
                "aucun refresh token X : lance python -m scripts.autoriser_x, ou renseigne X_REFRESH_TOKEN"
            )
        elif ligne["expire_le"] > maintenant + MARGE:
            return ligne["access_token"]
        else:
            refresh_token = ligne["refresh_token"]
            empreinte_depart = ligne["empreinte_depart"]

        jeton = rafraichir(refresh_token)
        duree = jeton.get("expires_in") or DUREE_PAR_DEFAUT
        connexion.execute(
            """
            INSERT INTO jetons_oauth (plateforme, access_token, refresh_token, expire_le, empreinte_depart)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (plateforme) DO UPDATE
            SET access_token = EXCLUDED.access_token, refresh_token = EXCLUDED.refresh_token,
                expire_le = EXCLUDED.expire_le, empreinte_depart = EXCLUDED.empreinte_depart,
                mis_a_jour = now()
            """,
            (
                PLATEFORME,
                jeton["access_token"],
                jeton["refresh_token"],
                maintenant + timedelta(seconds=duree),
                empreinte_depart,
            ),
        )
    # Sortie du bloc with : le nouveau refresh token est validé en base.
    return jeton["access_token"]
