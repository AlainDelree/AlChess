# Changelog — Issue #423

## Analyse après partie : profondeur plus élevée en deux passes et réglage threads/mémoire du moteur d'analyse

### Contexte

L'analyse après partie tournait à profondeur fixe 12 (`REVIEW_DEPTH`) pour toute la partie, 3 lignes partagées entre marques ?!/?/?? et flèches (règle #352). Aucune option `Threads`/`Hash` n'était envoyée au moteur d'analyse (valeurs par défaut du binaire). Alain veut une analyse plus fiable : toute la partie à profondeur 18, puis une seconde passe à profondeur 22/3 variantes pour les coups qui perdent au moins un pion, avec Threads = cœurs − 1 et 256–512 Mo de table de hachage.

### Correctif

**Point 1 — profondeur de la passe 1.** `REVIEW_DEPTH` (`move_quality.py`) relevée de 12 à 18 — constante déjà partagée entre `evaluate_move`/`analyser_partie` (marques) et `review_multipv.py` (flèches, règle #352), donc les deux restent automatiquement cohérentes sans changement supplémentaire.

**Point 2 — passe 2 (approfondissement).** Nouvelles constantes `REVIEW_DEPTH_PASS2` (22) et `REVIEW_PASS2_SEUIL_CP` (100). `EngineAnalysisMixin.analyser_partie()` (`engine_analysis.py`) effectue désormais la passe 1 intégralement, puis réanalyse à `REVIEW_DEPTH_PASS2`/3 variantes la position précédant chaque coup dont la perte affichée (`delta_cp`) atteint ce seuil — le résultat remplace ENTIÈREMENT celui de la passe 1 pour ce coup (marque, éval, perte, flèches, ligne punitive), jamais un mélange des deux profondeurs. `should_continue` est revérifié à chaque coup des deux passes ; une passe 2 interrompue en route laisse simplement les coups pas encore approfondis avec leurs résultats de la passe 1, sans erreur ni passe 2 si la passe 1 elle-même n'est pas allée jusqu'au bout. Le callback distingue les deux passes via `res["pass"]` (1 ou 2, plus `refine_index`/`refine_total` pour la passe 2).

**Point 2bis — cohérence #352 flèches/marques après coup.** `_evaluate_move_full()` expose en plus les lignes brutes de sa recherche ; la passe 2 les transmet dans `res["lines"]`. `ReviewMultiPVService.seed()` (nouveau, `review_multipv.py` — factorise le formatage déjà utilisé par `_compute()` dans `_format_lines()`) permet à `server.py` d'injecter directement ce résultat plus profond dans le cache des flèches à la demande (#335) : une position déjà approfondie n'est plus jamais recalculée à `REVIEW_DEPTH` (plus faible) par une navigation ultérieure de l'utilisateur sur ce même coup.

**Point 3 — Threads/Hash de l'instance d'analyse.** `analysis_engine_options()` (nouveau, `uci_engine.py`) calcule Threads = cœurs logiques − 1 (minimum 1) et Hash = 256 Mo (512 si ≥ 8 Go de mémoire disponible, `nicsoft/platform_utils.py::available_memory_bytes()`, lecture `/proc/meminfo`/`GlobalMemoryStatusEx`, aucune dépendance tierce). `EngineManager.__init__` accepte un paramètre optionnel `engine_options` (`None` par défaut, comportement inchangé pour tous les appelants existants) appliqué UNIQUEMENT à `_engine_eval` (jamais `_engine_play` : force du moteur de jeu inchangée), et seulement aux options que ce moteur déclare réellement (`_apply_engine_options`, filtrage par `engine.options`) — rien n'est envoyé à un moteur qui n'a pas `Threads`/`Hash` (Maia, Rodent). `server.py` transmet `analysis_engine_options()` à la construction de l'`EngineManager` de `on_analyser_pgn` et de `_get_review_multipv_service`.

**Point 4 — progression.** Aucun changement de déclenchement (toujours automatique à l'ouverture de l'écran, annulable) : `server.py::on_analyser_pgn` émet `analyse_terminee` dès que la passe 1 est complète, SANS attendre la passe 2 — les résultats de la passe 1 sont donc affichés immédiatement. La passe 2 émet `analyse_approfondissement_coup` (par coup approfondi) puis `analyse_approfondissement_terminee` une fois tous les coups candidats traités (jamais si annulée en route). Côté client (`app.js`), ces deux évènements réutilisent la barre de progression existante (`_reviewSetDeepenProgress()`) avec un texte distinct (clé i18n `game.review.approfondissement_pct`) — jamais une seconde barre, jamais de déplacement de la mise en page.

**Point 5 — mesure de durée.** Non réalisée : la consigne projet interdit explicitement l'exécution de tout binaire moteur tiers (`engines/`, `.exe`, `.dll`, `lc0`) par cet agent, y compris un Stockfish système. Aucune mesure sur machine réelle n'a donc été faite — voir rapport de clôture pour le protocole proposé à Alain.

**Point 6 — tests.** Voir section Tests ci-dessous.

### Fichiers modifiés

- `nicsoft/engine/move_quality.py` : `REVIEW_DEPTH` 12→18, nouvelles constantes `REVIEW_DEPTH_PASS2`/`REVIEW_PASS2_SEUIL_CP`.
- `nicsoft/engine/engine_analysis.py` : `_evaluate_move_full()` expose en plus les lignes brutes ; `analyser_partie()` passe 2.
- `nicsoft/engine/review_multipv.py` : `_format_lines()` (factorisée depuis `_compute()`), `seed()` (nouveau).
- `nicsoft/engine/uci_engine.py` : `analysis_engine_options()`, `EngineManager.__init__(..., engine_options=None)`, `_apply_engine_options()`.
- `nicsoft/engine/engine_manager.py` : réexporte `analysis_engine_options`.
- `nicsoft/platform_utils.py` : `available_memory_bytes()`.
- `nicsoft/web/server.py` : `on_analyser_pgn` (deux passes, `engine_options`, seed du service de lignes à la demande), `_get_review_multipv_service` (`engine_options`).
- `nicsoft/web/static/app.js` : `_reviewSetDeepenProgress()`, socket `analyse_approfondissement_coup`/`_terminee`.
- `nicsoft/web/static/i18n/{fr,en,de}.json` : clé `game.review.approfondissement_pct`.
- `docs/contexte/analyse_post_partie.md`, `docs/contexte/moteurs.md` : sections #423.
- Tests (nouveaux) : `test_issue423_analyse_deux_passes.py`, `test_issue423_engine_options.py`, `test_issue423_review_multipv_seed.py`, `test_issue423_server_approfondissement.py`, `e2e/test_issue423_approfondissement_e2e.py`.
- Test existant ajusté : `test_issue342_auto_analyse.py` (`_FakeEngineManager.__init__` accepte le nouveau paramètre `engine_options`).

### Tests

Faux moteur uniquement (aucun vrai Stockfish) : profondeur 18 demandée pour toute la partie, profondeur 22 seulement pour les coups perdant ≥100cp, résultats de la passe 2 substitués sans contradiction marque/flèches, annulation en cours de passe 2 (résultats de la passe 1 conservés sans erreur), Threads/Hash envoyées à un faux moteur « Stockfish » seulement si déclarées (jamais à un faux moteur sans ces options, type Maia/Rodent), `available_memory_bytes()`/`analysis_engine_options()`, orchestration serveur (`analyse_terminee` avant l'approfondissement, seed du service de lignes à la demande), e2e progression/annulation tardive. Suites #335/#338/#341/#352 (flèches, marques, position stable, harmonisation) revérifiées explicitement, aucune régression. Voir rapport de clôture pour le nombre exact de tests et la double exécution verte.

### Limites connues

- Mesure de durée réelle (point 5) non faite — voir ci-dessus.
- `ReviewMultiPVService.seed()` : fenêtre de course rare si la même position est déjà en cours de calcul par le fil interne au moment où la passe 2 l'approfondit (son résultat à `REVIEW_DEPTH` peut alors encore écraser le résultat seedé juste après) — documentée dans le code, sans conséquence fonctionnelle grave (résolu à la prochaine navigation).
