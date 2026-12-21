import os
import sys
from pathlib import Path

# Les tests se lancent depuis n'importe où : ils travaillent à la racine du projet.
RACINE = Path(__file__).resolve().parents[1]
os.chdir(RACINE)
sys.path.insert(0, str(RACINE))


def image_factice():
    # Une « image » quelconque suffit aux tests qui simulent X : elle n'est jamais affichée.
    chemin = RACINE / "affiches" / "test-factice.png"
    chemin.parent.mkdir(exist_ok=True)
    chemin.write_bytes(b"\x89PNG factice pour les tests" * 100)
    return chemin
