from pydantic import BaseModel

from pipeline.config import RACINE
from pipeline.redaction.notation import MODELE, charger_skill

SKILL = charger_skill(RACINE / "skills" / "relecture-titre-energie")

MOIS = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]


class Relecture(BaseModel):
    valide: bool
    raison: str


def date_lisible(date):
    # En toutes lettres : le mois compte pour juger si une période est terminée.
    return f"{date.day} {MOIS[date.month - 1]} {date.year}"


def relire(client, article, titre, date_du_jour):
    # Renvoie None si le titre est validé, sinon la raison du refus (pour le rédacteur).
    message = (
        f"<date_du_jour>{date_lisible(date_du_jour)}</date_du_jour>\n"
        "<article>\n"
        f"<titre_original>{article['titre_original']}</titre_original>\n"
        f"<date>{date_lisible(article['date_publication'])}</date>\n"
        f"<texte>{article['texte_complet'] or article['contenu']}</texte>\n"
        "</article>\n"
        f"<titre_propose>{titre}</titre_propose>"
    )
    reponse = client.beta.messages.parse(
        model=MODELE,
        max_tokens=8000,
        system=SKILL,
        messages=[{"role": "user", "content": message}],
        output_config={"effort": "high"},
        output_format=Relecture,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if reponse.stop_reason == "refusal":
        raise RuntimeError(f"refus du modèle ({reponse.stop_details.category if reponse.stop_details else 'inconnu'})")
    if reponse.stop_reason == "max_tokens":
        raise RuntimeError("réponse tronquée (max_tokens)")
    resultat = reponse.parsed_output
    return None if resultat.valide else resultat.raison
