# Changelog — Issue #464

## Finales, socle B bis : port fidèle des modules bibliothèque et recettes depuis ChessCoach

### Contexte

Deuxième étape du portage du mode « Finales » de ChessCoach vers AlChess, sans écran. Le socle
A (#458) avait porté 5 modules (tables Syzygy, service Lichess, tirages). Une première tentative
de cette étape (#460) n'avait pas été fusionnée : les modules écrits étaient originaux, donc
incompatibles avec les données existantes d'Alain (recettes JSON au lieu de PGN, format de
bibliothèque inventé, 4 finales au lieu des 9 mats classiques, réglages à des valeurs
différentes). Cette fois, les 4 modules de référence de ChessCoach
(`~/NicLink/data/import_chesscoach/{finales,finale_demos,finale_pgn_import,finale_demo_add}.py`,
leur `config.py` et leur `README.md`, hors dépôt, lus en lecture seule) ont servi de base à un
port fidèle, comme pour le socle A.

### Modules portés (`nicsoft/modes/finales/`)

- `finales.py` : bibliothèque JSON de positions-types (`_SEED_FINALES`), 9 mats classiques
  fournis (`_MATS_FOURNIS`) fusionnés par `id` sans jamais écraser une entrée d'Alain
  (`fusionner_mats_fournis`), ajout/modification (`add_finale`, `modifier_fen`).
- `finale_demos.py` : recherche d'une ligne de démonstration PGN par position de départ
  (`trouver_pgn_demo`, `lister_lignes_demo`, `choisir_ligne_demo`), commentaires PGN
  (`nettoyer_commentaire`, `charger_commentaires_demo`).
- `finale_pgn_import.py` : analyse/validation d'un PGN texte quelconque (`lister_parties`,
  `charger_partie`), navigation (`board_apres`, `suite_moves_san`/`suite_commentaires`), doublon
  (`trouver_doublon`), écriture d'une démonstration (`ecrire_pgn_demo`).
- `finale_demo_add.py` : ajout d'une recette PGN à une finale déjà choisie
  (`filtrer_parties_pour_finale`, `ligne_pour_finale`, `ecrire_pgn_demo_recette`,
  nommage automatique `NN_slug.pgn` jamais fourni par le client).

Adaptations (minimes, par rapport aux modules ChessCoach lus) : imports (`from nicsoft import
config`, `from nicsoft.modes.finales import ...`) ; `board.san(move)`/`verif.san(move)`
remplacés par `san_ep(board, move)` (`nicsoft.engine.board_utils`) dans `finale_pgn_import.py`
et `finale_demo_add.py` (seuls points de notation SAN des modules portés) ; noms de logger
alignés sur la convention déjà en place dans `nicsoft/modes/finales/` (`FinaleFinales`,
`FinaleDemos`, `FinalePgnImport`, `FinaleDemoAdd`). Code, noms de fonctions et formats de
données conservés à l'identique.

### Compatibilité des données

- Bibliothèque : même format JSON que ChessCoach (`id`, `nom`, `fen`, `camp_alain`,
  `description`, `categorie` optionnelle, `"finale"` par défaut) — une bibliothèque réelle
  d'Alain se charge sans conversion (test dédié avec une fixture au format exact de ChessCoach,
  y compris une entrée sans champ `categorie`).
- Recettes : fichiers `.pgn` commentés, un par ligne, format du `README.md` de ChessCoach
  (étiquettes `SetUp`/`FEN`, commentaires `{...}` entre coups) — vérifié avec une fixture PGN au
  format exact de ChessCoach.
- Mats fournis : liste d'origine (9 mats classiques), jamais les 4 finales inventées par la
  tentative #460 non fusionnée.

### Réglages (`nicsoft/config.py`)

Ajoutés avec les mêmes noms et les mêmes valeurs que ChessCoach : `FINALE_DEMO_AJOUT_MAX_OCTETS`
(200 000), `FINALE_IMPORT_SEUIL_NULLE_CP` (30), `FINALE_REPETITION_MARGE_CP` (30).
`FINALES_PATH`/`FINALE_DEMOS_DIR` : mêmes noms, mais emplacement propre à AlChess (hors dépôt,
sous `DATA_DIR/"finales"/`) plutôt que celui de ChessCoach — demandé explicitement par l'issue.
Aucun fichier de données réel créé ni rempli.

### Tests

`nicsoft/tests/test_issue464_finale_{finales,demos,demo_comments,pgn_import,demo_add}.py` et
`test_issue464_finale_compat_chesscoach.py` (inspirés des tests ChessCoach #157/#162/#163/#166/
#169/#178, parties « logique pure » seulement — jamais les parties qui importent `app.py` ou
testent l'écran, hors périmètre de cette issue sans écran) : dossiers temporaires uniquement,
aucune vraie table ni vrai moteur, légalité des 9 mats fournis vérifiée avec python-chess
(`chess.Board.is_valid()` + cohérence du trait avec `camp_alain`), garde de non-régression sur
le format des données existantes. Pas de test dédié porté depuis #171 (répétition guidée) : ce
fichier ChessCoach ne teste que des gestionnaires `app.py`/l'écran, absents du périmètre de
cette issue — rien de pur à en porter.

### Documentation

`docs/contexte/finales.md` complété : 4 nouveaux modules dans le tableau, nouveaux réglages,
section « Données » étendue (format/emplacement de la bibliothèque et des recettes, règles de
sécurité sur les noms de fichiers).
