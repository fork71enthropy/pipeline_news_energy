import subprocess
import sys

import psycopg

from pipeline.config import DATABASE_URL

# Donne au service Railway « publication » le refresh token X courant, une seule fois, au
# déploiement. Il passe par la variable X_REFRESH_TOKEN (point de départ de pipeline/diffusion/jeton_x.py) :
# au premier passage, Railway l'échange et range le nouveau dans sa propre base, sans que
# celle-ci ait besoin d'une adresse publique.
# Un refresh token ne sert qu'une fois : s'il restait aussi en local, un lancement local le
# consommerait et Railway ne pourrait plus publier. La ligne locale est donc supprimée.

SERVICE = "publication"

if __name__ == "__main__":
    with psycopg.connect(DATABASE_URL) as locale:
        ligne = locale.execute("SELECT refresh_token FROM jetons_oauth WHERE plateforme = 'x'").fetchone()
        if ligne is None:
            sys.exit("Aucun jeton X dans la base locale : rien à transférer.")
        envoi = subprocess.run(
            ["railway", "variables", "--service", SERVICE, "--set-from-stdin", "X_REFRESH_TOKEN", "--skip-deploys"],
            input=ligne[0], text=True, capture_output=True,
        )
        if envoi.returncode != 0:
            sys.exit(f"Envoi vers Railway en échec (code {envoi.returncode}) : le jeton reste en local.")
        locale.execute("DELETE FROM jetons_oauth WHERE plateforme = 'x'")
    print(f"Jeton X confié au service Railway « {SERVICE} » et supprimé de la base locale (sans être affiché).")
    print("Ne lance plus de publication en local : elle n'aurait plus de jeton valide.")
