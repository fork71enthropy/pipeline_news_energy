import commun  # noqa: F401  (chemin du projet)
from datetime import datetime
from types import SimpleNamespace as NS
from pipeline.redaction import notation
captured = {}
class FakeMessages:
    def parse(self, **kw):
        captured.update(kw)
        return NS(stop_reason="end_turn", stop_details=None,
                  parsed_output=notation.Notation(impact_prix=5, france=3, chiffre_concret=4, nouveaute=5, niche=0, justification="Test."))
client = NS(beta=NS(messages=FakeMessages()))
art = {"titre_original": "Le prix du gaz va franchir un nouveau cap", "contenu": "Hausse de 7 %.", "texte_complet": None, "date_publication": datetime(2026, 11, 6)}
score, notes = notation.noter(client, art)
# Le score est calculé par le script avec les poids, pas par le modèle.
assert score == 2 * 5 + 3 + 2 * 4 + 5 + 0, score
assert captured["model"] == notation.MODELE and captured["fallbacks"] == "default"
assert "<texte>Hausse de 7 %.</texte>" in captured["messages"][0]["content"]
assert not captured["system"].startswith("---"), "le frontmatter de la skill ne doit pas partir au modèle"
print(f"Notation : OK (score {score}/{notation.SCORE_MAX}, skill de {len(captured['system'])} caractères sans frontmatter)")
