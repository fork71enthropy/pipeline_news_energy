from pathlib import Path

import anthropic
import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel

from config import DATABASE_URL

MODELE = "claude-opus-5-5"
DOSSIER_SKILL = Path(__file__).parent / "skills" / "notation-articles-energie"


def charger_skill(dossier):
    # SKILL.md commence par un en-tête YAML entre deux lignes "---" : on n'envoie que les instructions.
    texte = (dossier / "SKILL.md").read_text(encoding="utf-8")
    _, _, corps = texte.split("---\n", 2)
    return corps.strip()


SKILL = charger_skill(DOSSIER_SKILL)

# Le score final est calculé ici, pas par l'agent : l'agent note, le script compte.
POIDS = {
    "impact_prix": 2,
    "france": 1,
    "chiffre_concret": 2,
    "nouveaute": 1,
    "niche": 1,
}
SCORE_MAX = 5 * sum(POIDS.values())


class Notation(BaseModel):
    impact_prix: int
    france: int
    chiffre_concret: int
    nouveaute: int
    niche: int
    justification: str


def noter(client, article):
    message = (
        "<article>\n"
        f"<titre>{article['titre_original']}</titre>\n"
        f"<date>{article['date_publication']:%d/%m/%Y}</date>\n"
        f"<texte>{article['texte_complet'] or article['contenu']}</texte>\n"
        "</article>"
    )
    reponse = client.beta.messages.parse(
        model=MODELE,
        max_tokens=4000,
        system=SKILL,
        messages=[{"role": "user", "content": message}],
        output_config={"effort": "low"},
        output_format=Notation,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if reponse.stop_reason == "refusal":
        raise RuntimeError(f"refus du modèle ({reponse.stop_details.category if reponse.stop_details else 'inconnu'})")
    if reponse.stop_reason == "max_tokens":
        raise RuntimeError("réponse tronquée (max_tokens)")

    notes = reponse.parsed_output
    score = 0
    for critere, poids in POIDS.items():
        note = getattr(notes, critere)
        if not 0 <= note <= 5:
            raise ValueError(f"note hors bornes pour {critere} : {note}")
        score += poids * note
    return score, notes


def noter_articles_en_attente():
    client = anthropic.Anthropic()
    with psycopg.connect(DATABASE_URL) as connexion:
        connexion.row_factory = dict_row
        articles = connexion.execute(
            "SELECT id, titre_original, contenu, texte_complet, date_publication FROM articles "
            "WHERE statut = 'collecte' AND score IS NULL ORDER BY date_publication DESC"
        ).fetchall()
        print(f"{len(articles)} article(s) à noter.\n")

        notes_ok, erreurs = 0, []
        for article in articles:
            try:
                score, notes = noter(client, article)
            except (anthropic.APIError, RuntimeError, ValueError) as erreur:
                connexion.execute("UPDATE articles SET erreur = %s WHERE id = %s", (str(erreur), article["id"]))
                connexion.commit()
                print(f"[ERREUR] {article['titre_original']} : {erreur}")
                erreurs.append(f"{article['titre_original']} : {erreur}")
                continue

            connexion.execute(
                "UPDATE articles SET score = %s, justification = %s, erreur = NULL WHERE id = %s",
                (score, notes.justification, article["id"]),
            )
            connexion.commit()
            notes_ok += 1
            detail = " ".join(f"{c}={getattr(notes, c)}" for c in POIDS)
            print(f"[{score:2d}/{SCORE_MAX}] {article['titre_original']}")
            print(f"        {detail}")
            print(f"        {notes.justification}\n")
    return notes_ok, erreurs


if __name__ == "__main__":
    noter_articles_en_attente()
