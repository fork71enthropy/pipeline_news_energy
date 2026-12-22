import commun  # noqa: F401  (chemin du projet)
from pipeline.redaction.verification import LONGUEUR_MAX, verifier

TEXTE = (
    "Le prix repère de vente du gaz augmentera de 7,2 % au 1er décembre. "
    "Les ménages équipés d'un compteur de 6 kVA paieront 1 600 € par an en moyenne. "
    "La production a atteint 69,2 TWh en 2026."
)
PASSAGE = "Le prix repère de vente du gaz augmentera de 7,2 % au 1er décembre."

cas = [
    ("Gaz : le prix repère grimpe de 7,2 % au 1er décembre.", PASSAGE, True, "chiffre et unité présents, point final"),
    ("Gaz : le prix repère grimpe de 6 % en décembre.", PASSAGE, False, "« 6 % » absent (seul « 6 kVA » existe)"),
    ("Électricité : une facture moyenne de 1 600 euros par an.", PASSAGE, True, "« euros » équivaut à « € », séparateur des milliers"),
    ("Production record de 69,2 GW en 2026.", PASSAGE, False, "bon nombre, mauvaise unité (TWh dans le texte)"),
    ("Gaz : hausse de 7,2 % au 1er décembre.", "Une phrase qui n'est pas dans l'article.", False, "passage source inventé"),
    ("x" * (LONGUEUR_MAX + 1), PASSAGE, False, "titre trop long"),
]
for titre, passage, attendu, motif in cas:
    raison = verifier(titre, passage, TEXTE)
    assert (raison is None) == attendu, f"{motif} : {raison}"
    print(f"{'accepté' if raison is None else 'refusé '} : {motif}")
print("Vérification : OK")
