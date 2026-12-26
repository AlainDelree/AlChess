# AlChess — Moteurs (`engine_manager.py`)

Lire avant toute tâche touchant la détection ou l'exécution des moteurs UCI.

`find_stockfish/lc0/maia_weights(elo)/rodent()` + `*_available()` ; `server.py` met en cache au démarrage et émet `*_status` ; le front grise ou replie sur le premier disponible.

- **Stockfish** : Linux système/PATH/`engines/stockfish`, Win `engines/stockfish*.exe` ; détection = présence.
- **Maia** : `engines/maia/lc0` et `lc0.exe` + poids `maia-*.pb.gz` (suivis par git).
- **Rodent IV** : Linux `engines/rodent-iv/` ignoré par git (binaire compilé localement, plus un sous-module depuis #260) ; Win `engines/rodent-iv-win/` : 3 fichiers **suivis par git**, téléchargement tout-ou-rien vérifié par SHA-256 (#286). Détection = handshake UCI ; `setoption` Personality→UCI_LimitStrength→UCI_Elo.

**À traiter** : `rodent-iv-win/` contient encore les DLL Visual C++ 2013 (`msvcp120.dll`/`msvcr120.dll`), à retirer avec le téléchargement et leurs empreintes SHA-256 (#286).

Issue #423 — `EngineManager(..., engine_options=...)` : Threads/Hash appliqués UNIQUEMENT à `_engine_eval` (jamais `_engine_play` : force de jeu inchangée), et seulement si le moteur déclare ces options (`_apply_engine_options`, filtrage par `engine.options`) — rien envoyé à Maia/Rodent. `analysis_engine_options()` (uci_engine.py) calcule Threads = cœurs logiques − 1 (min 1) et Hash = 256 Mo (512 si ≥ 8 Go dispo, `nicsoft/platform_utils.py::available_memory_bytes()`, sans dépendance tierce). Utilisé par `server.py::on_analyser_pgn`/`_get_review_multipv_service` (instance d'analyse après partie), jamais par le moteur de jeu.

Issue #450 — `EngineAnalysisMixin.evaluate_move_loss_vs(board, joué, préparé, time_limit=0.5)` (engine_analysis.py) : perte rapide en pions entre deux coups précis, une seule recherche `multipv=2`/`root_moves=[joué, préparé]` limitée en TEMPS (jamais en profondeur) — indépendante de `_analyse_active` (contrairement à `evaluate_move`/`_evaluate_move_full`), car utilisée par le Drill (`ExerciceSession._is_bon_coup_aussi`) même quand l'engine est créé avec `analyse_active=False`. Retourne `None` si `_engine_eval` est absent, en erreur, ou si l'un des deux coups manque des lignes retournées — jamais de blocage.

Issue #520 — correction d'un bug réel de #450 : `evaluate_move_loss_vs` ne demandait que `info=INFO_SCORE` mais lisait `info.get("pv")` pour identifier le coup de chaque score — jamais fournie sans `INFO_PV`, la fonction renvoyait donc toujours `None` avec un vrai Stockfish (repli silencieux sur "erreur", jamais détecté par les tests #450 car leur faux moteur renvoyait `pv` sans condition). Règle à vérifier pour tout futur appel `analyse(..., info=...)` : chaque clé lue sur le résultat (`"score"`/`"pv"`/…) doit correspondre à un bit demandé dans `info=` — un faux moteur de test qui filtre selon `info=` comme python-chess (voir `_FakeEngineEval` de `test_issue450_bon_coup_aussi.py`) l'aurait détecté immédiatement.

Issue #458 (socle du futur mode Finales, pas encore branché) — `finale_engine_options()` (uci_engine.py) : même mécanisme qu'`analysis_engine_options()`, plus l'option UCI `SyzygyPath` si `config.SYZYGY_PATH` existe et contient au moins un fichier (sinon avertissement journalisé, jamais d'exception — dossier absent/vide, ex. Windows). `EngineAnalysisMixin.get_move_full_strength(board, think_time=1.0)` (engine_analysis.py) : coup via `_engine_eval.play()` (pleine force, jamais `_engine_play` bridé en Elo) — aucun appelant existant ne l'utilise encore, comportement des autres modes inchangé.
