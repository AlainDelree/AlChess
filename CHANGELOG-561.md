# Changelog — Issue #561

## Audit — déclarer les données personnelles manquantes dans .audit.json

**VERDICT : succès.**

`.audit.json` ne déclarait pas tous les fichiers/dossiers de données personnelles réellement produits par le programme. Ajout de quatre entrées à `donnees_personnelles` : `data/lichess_puzzle_history.jsonl`, `data/mes_lignes_sousgroupes.json`, `data/finales`, `data/mes_puzzles`. Aucune autre entrée ni exception modifiée.
