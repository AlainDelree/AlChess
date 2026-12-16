# Changelog — Issue #421

## PGN d'analyse : horloges, évaluations et en-têtes format Lichess

### Contexte

Le PGN téléchargé depuis l'écran d'analyse (`telechargerPgn()`, app.js) ne portait que White/Black/Result et un commentaire de qualité (`?! 120cp`) par coup — aucune horloge, aucune évaluation, aucun en-tête Event/Site/Date/TimeControl/WhiteElo/BlackElo. Les parties Lichess sauvegardées (`LichessGame._save_pgn`) suivaient pourtant les pendules en direct sans jamais les mémoriser coup par coup. Alain veut relire ces PGN avec python-chess (`node.eval()`/`node.clock()`), comme les exports de Lichess.

### Correctif

**Point 1 — horloges Lichess mémorisées coup par coup.** `LichessGame._move_clocks` (nouvelle liste parallèle à `board.move_stack`) — `_apply_new_moves()` y enregistre, pour le DERNIER coup appliqué par un évènement non-initial, le temps restant du joueur qui vient de jouer (`wtime`/`btime` de CET évènement, convention Lichess : incrément déjà inclus), formaté par `format_lichess_clock_ms()` (« H:MM:SS », décimale seulement sous 10 s). Toujours `None` (jamais deviné) : lecture initiale/reprise (`initial=True` — l'historique peut contenir plusieurs coups anciens, wtime/btime ne reflétant alors que l'instant présent), évènement sans wtime/btime, ou coup antérieur d'un même lot. `_save_pgn()` passe ces horloges en commentaires (`[%clk ...]`, un seul par coup, absent si inconnue) à `build_and_save_pgn()`, qui acceptait déjà un paramètre `comments` inutilisé jusqu'ici.

**Point 2 — horloges conservées à la relecture.** `app.js::parsePgn()` extrait et conserve le `[%clk ...]` déjà présent dans un PGN chargé (`m.clk`, `_extractPgnTag()`) — jamais perdu ni recalculé par l'analyse/l'export suivants (les callbacks `analyse_coup` ne touchent que `qualite`/`delta_cp`/`best_move`/etc., jamais `clk`).

**Point 3 — PGN téléchargé enrichi.** `engine_analysis.py::EngineAnalysisMixin._evaluate_move_full()` (nouvelle méthode, factorise le corps de `evaluate_move()` — signature/comportement de `evaluate_move()` inchangés pour ses appelants existants, labo/pédagogique) expose en plus `played_cp`/`played_mate` ; `analyser_partie()` en dérive `eval_cp`/`eval_mate` (point de vue des Blancs, inversion de signe pour un coup joué par les Noirs) sans second appel moteur, transmis au navigateur par `server.py::on_analyser_pgn` (évènement `analyse_coup`). `app.js::_buildMoveComment()` écrit un seul commentaire entre accolades par coup, dans l'ordre `[%eval x.xx|#n]` puis `[%clk ...]` puis le texte de qualité existant — chaque étiquette absente est omise, jamais devinée.

**Point 4 — en-têtes d'origine repris.** `LichessGame._build_pgn_headers()` (factorisé depuis `_save_pgn()`) ; `_finalize()` transmet ces mêmes en-têtes au navigateur (`pgn_headers` du payload `game_over`) — `app.js` les reprend tels quels (`_reviewPgnHeaders`, alimenté aussi par `parsePgn()` pour un PGN chargé) en plus de White/Black/Result (toujours recalculés selon l'orientation réelle de l'échiquier, `_reviewWhiteBlackFromTopBottom()`, inchangé).

### Fichiers modifiés

- `nicsoft/modes/lichess/game.py` : `format_lichess_clock_ms()`, `_move_clocks`, `_apply_new_moves()`, `_history_from_board()` (`clk` par coup), `_build_pgn_headers()` (factorisé), `_save_pgn()`, `_finalize()` (`pgn_headers` du payload).
- `nicsoft/engine/engine_analysis.py` : `_evaluate_move_full()` (factorisée depuis `evaluate_move()`, inchangé pour ses appelants existants), `analyser_partie()` (`eval_cp`/`eval_mate`).
- `nicsoft/web/server.py` : `on_analyser_pgn` transmet `eval_cp`/`eval_mate` dans l'évènement `analyse_coup`.
- `nicsoft/web/static/app.js` : `_reviewPgnHeaders`, `_extractPgnTag()`, `_formatEvalTag()`, `_buildMoveComment()`, `_buildExtraPgnHeaders()` ; `parsePgn()` (headers + `clk` par coup), socket `analyse_coup` (`eval_cp`/`eval_mate`), socket `app_state` (`pgn_headers`), `telechargerPgn()`/`sauvegarderNicLink()` (commentaire unique par coup), `_viderAnalyse()` (reset `_reviewPgnHeaders`). `qualiteAnnotation()` retourne désormais le texte sans accolades (seuls ses deux appelants existants, mis à jour).
- `nicsoft/tests/test_issue421_pgn_clock_eval.py` (nouveau) : `format_lichess_clock_ms`, mémorisation/non-invention des horloges, relecture python-chess du PGN enregistré, `_history_from_board`, en-têtes transmis au navigateur, `eval_cp`/`eval_mate` (orientation Blancs, cas inévaluable/analyse inactive).
- `nicsoft/tests/e2e/test_issue421_pgn_eval_clock_e2e.py` (nouveau) : fin de partie Lichess simulée (horloges + en-têtes au téléchargement), PGN chargé avec horloges conservées, évaluation simulée dans un commentaire unique, aucune étiquette inventée sans analyse.
- `nicsoft/tests/test_issue309_lichess_l2a.py`, `nicsoft/tests/test_issue310_lichess_corrections.py` : faux `build_and_save_pgn` mis à jour pour accepter le nouveau paramètre `comments`.
- `docs/contexte/analyse_post_partie.md` : section « Commentaires PGN (horloges/évaluations, format Lichess) ».

### Non-régression

Suite complète `pytest -m "not hardware"` verte deux fois de suite (1817 tests, dont la nouvelle suite #421) — voir rapport de clôture pour le nombre exact et la durée. Suites #338/#342/#345/#352 (écrans d'analyse, orientation, marques ?!/?/??) revérifiées explicitement, aucune régression.

### Limites connues

- Horloges des parties Lichess déjà enregistrées AVANT ce correctif : jamais recalculées ni ajoutées rétroactivement (l'information n'existe plus) — seules les nouvelles parties sauvegardées après ce correctif portent des `[%clk ...]`.
- Pas de changement à la profondeur ni à la méthode de calcul de l'analyse (hors périmètre de cette issue).
