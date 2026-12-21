# Changelog — Issue #458

## Finales, socle A : modules de verdict (tables Syzygy, service Lichess, tirages) et moteur pleine force avec tables

### Contexte

Premier pas du portage du mode « Finales » de ChessCoach vers AlChess (dossier conceptuel :
`~/NicLink/data/import_chesscoach/Finales_dossier_conceptuel_et_fonctionnel_pour_le_portage_vers_AlChess.md`,
hors dépôt). Ce socle porte uniquement la logique pure de verdict et de tirage — **aucun
écran, aucun branchement menu** : le mode Finales reste invisible pour Alain tant que les
issues suivantes du plan de portage (écran, aides, démonstration/répétition, panneau de
gestion, traces, échiquier physique) ne sont pas fusionnées.

### Paquet `nicsoft/modes/finales/`

Cinq modules portés quasi à l'identique (noms de fonctions, signatures des callables injectés
— `evaluer_fn`, `jouer_fn`, `obtenir_top_coups_moteur`, `verifier_position` — et conventions de
signe DTZ/WDL inchangées) :

- `syzygy_tables.py` : imports adaptés (`from nicsoft.config import SYZYGY_PATH`), sinon
  identique.
- `finale_tablebase.py` : imports adaptés (`from nicsoft import config`,
  `from nicsoft.modes.finales import syzygy_tables`) ; appel réseau vers
  `tablebase.lichess.ovh` désormais passé par `nicsoft.utils.net_safety.ensure_https` avant
  tout `urlopen` (famille B de l'audit sécurité, convention déjà utilisée par
  `modes/lichess/`, `modes/opening_explorer/`).
- `finale_stockfish_hasard.py` : imports adaptés ; `evaluer_fn`/`jouer_fn` restent des
  callables injectés par l'appelant (même convention que `EngineManager.evaluate()["wdl"]`/
  `get_move()` — voir la partie moteur ci-dessous).
- `finale_hasard.py` : imports adaptés ; `verifier_position` reste un callable injecté (même
  signature que l'ancien `app._verifier_position_depart_finale` de ChessCoach).
- `finale_adversaire_varie.py` : imports adaptés (`from nicsoft.config import ...`) ;
  `obtenir_top_coups_moteur` reste un callable injecté, directement compatible avec
  `EngineManager.get_multipv()`.

Aucun de ces modules n'importe `nicsoft.web` (ARC-001) — couvert automatiquement par la garde
existante `test_no_web_import.py` (découverte par dossier, pas de liste à mettre à jour).

### `nicsoft/config.py`

Ajout de `SYZYGY_PATH` (= `DATA_DIR/"syzygy"`, réglable — au lieu de `ENGINES_DIR/"syzygy"`
dans ChessCoach, pour suivre la convention AlChess existante) et des réglages
`FINALE_TABLEBASE_*`, `FINALE_STOCKFISH_*`, `FINALE_HASARD_*`, `FINALE_ADVERSAIRE_VARIE_*` —
mêmes noms et mêmes valeurs que ChessCoach. Dossier Syzygy absent/vide (cas Windows) : géré
silencieusement par `syzygy_tables._get_tablebase()` (capture toute exception à l'ouverture),
jamais une erreur.

### Moteur (`nicsoft/engine/`)

Réutilisation de l'existant plutôt que nouvelle logique :

- `EngineManager.get_multipv(board, n, depth)` (déjà là) → alimente directement
  `obtenir_top_coups_moteur` (même forme `{"move","cp","mate",...}`).
- `EngineManager.evaluate(board)["wdl"]` (déjà là) → alimente directement `evaluer_fn`.

Deux ajouts minimaux :

- `uci_engine.finale_engine_options()` : même mécanisme qu'`analysis_engine_options()`
  (Threads/Hash), plus l'option UCI `SyzygyPath` si `config.SYZYGY_PATH` existe et contient au
  moins un fichier — sinon avertissement journalisé, jamais d'exception.
- `EngineAnalysisMixin.get_move_full_strength(board, think_time)` : coup via
  `_engine_eval.play()` — le moteur d'évaluation existant est déjà pleine force (jamais
  l'Elo bridé de `_engine_play`), seule l'action de jouer un coup avec lui était absente.

Rien n'est branché par défaut : seul un futur appelant explicite du mode Finales passera
`engine_options=finale_engine_options()`. Non-régression vérifiée par
`test_issue458_finale_engine_options.py` : `SyzygyPath`/Threads/Hash n'atteignent jamais
`_engine_play` (moteur bridé des parties pédagogiques), et un appelant existant sans
`engine_options` ne voit passer aucune option nouvelle (Maia/Rodent intacts).

### Tests

Six nouveaux fichiers sous `nicsoft/tests/`, inspirés des tests ChessCoach #161/#170/#175/
#193/#194/#195 (parties pures seulement — écrans/`app.py` ignorés, ainsi que
`test_issue157_ui.py`) : faux moteur/fausses tables/réseau entièrement simulé (`unittest.mock`
+ fixtures `monkeypatch`/`tmp_path`), aucun vrai Stockfish, aucune vraie table Syzygy, aucun
réseau, aucun jeton. Convention de signe DTZ et WDL chacune couvertes par un test dédié
explicite ; repli silencieux sans tables (dossier absent/vide) couvert à plusieurs niveaux
(`syzygy_tables` direct, `finale_engine_options`).

### Documentation

Nouveau domaine `docs/contexte/finales.md` + ligne d'index dans `CONTEXTE.md` (3698/3700
caractères) — pour tenir dans la limite, la ligne `gros_fichiers_audit.md` de l'index a été
raccourcie (formulation plus courte, même information). Courte addition dans
`docs/contexte/moteurs.md` pour les deux ajouts côté `engine_manager`.
