#!/bin/sh
# Lance tous les tests. Aucun n'appelle Claude, X ni Telegram : ils sont simulés.
# Il faut la base locale (docker start news_energie_db). Les données de test sont supprimées à la fin.
cd "$(dirname "$0")/.." || exit 1
for f in tests/test_*.py; do
    echo "=== $f"
    .venv/bin/python "$f" || { echo "ÉCHEC : $f"; exit 1; }
done
echo "Tous les tests sont passés."
