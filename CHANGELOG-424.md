# Changelog — Issue #424

## Export PGN analysé au format Lichess : évaluations, horloges connues, variantes des coups fautifs, en-têtes

### Contexte

Le bouton « Télécharger le PGN » de l'écran d'analyse (`telechargerPgn()`, `app.js`) n'écrivait que les en-têtes White/Black/Result, puis les coups avec un commentaire du type « { ?! 120cp } » — aucune évaluation exploitable, aucune horloge, aucune variante, aucun en-tête Event/Date/TimeControl/Elo. Alain veut relire ce PGN avec python-chess (un autre assistant), au format Lichess, en priorité pour ses parties de club (retranscription) et d'entraînement (mode pédagogique) — les parties Lichess utilisent déjà l'export du site.

### Correctif

**Point 1 — construction du PGN déplacée côté serveur.** `telechargerPgn()` n'assemble plus le texte PGN à la main en JS : elle envoie `reviewMoves`/en-têtes au serveur (`socket.emit("telecharger_pgn_analyse", ...)`, nouveau handler `server.py::on_telecharger_pgn_analyse`) qui construit le PGN avec python-chess (`nicsoft/engine/pgn_manager.py::build_review_pgn()`) et répond par `"pgn_analyse_construit"`. Seule cette bibliothèque garantit une relecture sans erreur (`node.eval()`/`node.clock()`/`node.variations`), bien plus délicate à obtenir à la main pour les variantes (numérotation des coups interrompue par un commentaire/une RAV). `telechargerPgn()` retourne désormais une Promise (résolue une fois le téléchargement déclenché) — seul le test e2e en dépend, le clic du bouton ignore la valeur retournée.

**Point 2 — évaluations.** `build_review_pgn()` écrit « [%eval x.xx] »/« [%eval #n] » (point de vue Blancs, convention Lichess) à partir de `eval_cp`/`eval_mate` déjà calculés par l'analyse (#421/#423) — jamais une étiquette devinée pour un coup non évalué.

**Point 3 — horloges.** « [%clk H:MM:SS] » écrit uniquement quand `clk` est connu pour ce coup (PGN chargé avec horloges déjà présentes, ou partie Lichess terminée) — jamais d'interpolation ni de valeur devinée. Provision pour la retranscription (point demandé, sans saisie associée pour l'instant) : `retranscription._build_pgn()`/`export_partie()` acceptent un paramètre optionnel `clocks` (table de temps par coup) qu'ils écrivent coup par coup s'il est fourni — aucune saisie de l'écran de retranscription ne l'alimente encore, donc aucun changement de comportement par défaut.

**Point 4 — variantes des coups fautifs.** `get_multipv()` (`engine_analysis.py`) expose désormais la continuation complète de chaque ligne (`"pv"`, en plus de `"move"`/`"cp"`/`"mate"`) ; `analyser_partie()` garde les lignes brutes (`"lines"`) même en passe 1 (pas seulement en passe 2) pour qu'un coup fautif dont la passe 2 n'a pas (encore) tourné dispose quand même de lignes à la profondeur de la passe 1. `server.py` transmet `"lines"` dans `"analyse_coup"`/`"analyse_approfondissement_coup"`. Un coup est **fautif** quand sa perte affichée (`delta_cp`) atteint `REVIEW_PASS2_SEUIL_CP` (100cp, move_quality.py) — même seuil que l'approfondissement passe 2 (#423), donc en pratique les coups approfondis sont exactement les coups fautifs. `build_review_pgn()` ajoute alors jusqu'à 3 variantes PGN standard (alternatives au coup joué, jamais répété) à partir de la position avant ce coup : premier coup de la variante commenté avec son « [%eval ...] » (converti au point de vue Blancs selon le camp au trait), puis la continuation du moteur jusqu'à 8 demi-coups au total (moins si la ligne est plus courte).

**Point 5 — en-têtes.** `_reviewPgnHeaders` (Event/Site/Date/TimeControl/WhiteElo/BlackElo, seulement si connus) transmis tel quel au serveur par `telechargerPgn()` (`_buildExtraPgnHeaders()`, devenue inutile côté JS, a été retirée) — désormais alimenté aussi par le mode pédagogique : `pedagogique.Game._review_pgn_headers()` (nouveau) transmet Event/Site/Date (format PGN pur `AAAA.MM.JJ`) et la cote du moteur (`EngineElo` → `WhiteElo`/`BlackElo` selon le camp joué par le moteur) dans l'évènement `game_over` (`"pgn_headers"`) — jamais de cote inventée pour le joueur humain. La retranscription n'avait rien à changer : son PGN exporté (Event/Date/White/Black déjà écrits) est relu tel quel via `parsePgn()` quand on ouvre « Dans l'analyse » (mécanisme #421 déjà en place).

**Point 6 — mode d'accès au PGN.** Fonctionne pour la retranscription et le mode pédagogique (priorité) et pour tout PGN chargé/collé (dont un export Lichess) — tous alimentent `reviewMoves`/`_reviewPgnHeaders` de la même façon pour `telechargerPgn()`.

### Fichiers modifiés

- `nicsoft/engine/pgn_manager.py` : `build_review_pgn()` (nouveau), `_format_eval_tag()`, `_build_move_comment()`, `_add_fautif_variations()`.
- `nicsoft/engine/engine_analysis.py` : `get_multipv()` expose `"pv"` ; `analyser_partie()` garde `"lines"` en passe 1.
- `nicsoft/web/server.py` : `on_telecharger_pgn_analyse()` (nouveau) ; `"lines"` transmis dans `analyse_coup`/`analyse_approfondissement_coup`.
- `nicsoft/web/static/app.js` : `telechargerPgn()` (aller-retour serveur, Promise) ; `_buildExtraPgnHeaders()` retirée (devenue inutile) ; stockage de `m.lines` dans les deux handlers `socket.on`.
- `nicsoft/web/static/i18n/{fr,en,de}.json` : clé `error.pgn_analyse_echec`.
- `nicsoft/modes/pedagogique/pedagogique.py` : `Game._review_pgn_headers()` (nouveau), transmis dans `game_over`.
- `nicsoft/modes/retranscription/retranscription.py` : `_build_pgn()`/`export_partie()` acceptent `clocks` (optionnel, provision).
- `docs/contexte/analyse_post_partie.md` : section « Commentaires PGN » complétée (critère de coup fautif, construction serveur).
- Tests (nouveaux) : `test_issue424_pgn_review_export.py`, `test_issue424_engine_analysis_lines.py`, `test_issue424_server_pgn_analyse.py`, `test_issue424_pedagogique_headers.py`, `test_issue424_retranscription_clocks.py`, `e2e/test_issue424_pgn_variations_e2e.py`.
- Tests existants ajustés : `e2e/test_issue421_pgn_eval_clock_e2e.py` (`telechargerPgn()` est désormais asynchrone — `await`), `test_issue338_review_same_position.py` (fake `Game` stub `_review_pgn_headers`, nouvelle dépendance de `_end_game`).

### Tests

Aucun vrai moteur ni appel réseau. `build_review_pgn()` : eval cp/mate (signe selon le camp), horloge connue/inconnue/jamais interpolée, un seul commentaire par coup (ordre eval/clk/qualité), coup fautif Blanc ET Noir → 3 variantes sans répéter le coup joué (eval convertie au bon point de vue), coup non fautif → aucune variante, coup fautif sans lignes disponibles → aucune variante sans erreur, variante limitée à 8 demi-coups, rétro-compatibilité `"pv"` absent, coup UCI illégal/invalide ignoré sans lever, en-têtes seulement si connus, FEN de départ personnalisé préservé — chaque cas relu avec python-chess. `get_multipv()`/`analyser_partie()` : `"pv"` exposé, `"lines"` conservées en passe 1. `server.py` : `"lines"` transmises dans les deux évènements, nouveau handler construit/répond, erreur de construction sans lever. `pedagogique._review_pgn_headers()` : cote du moteur sur le bon camp, jamais inventée pour l'humain, Date au format PGN pur. `retranscription._build_pgn()`/`export_partie()` : comportement inchangé sans `clocks`, horloges écrites coup par coup si fournies, table plus courte que les coups sans erreur. E2e (page/session partagées, état de base restauré en fin de test) : coup fautif téléchargé avec ses variantes bout en bout (simulation `analyse_coup`), coup non fautif sans variante, non-régression #421 (eval/clk/en-têtes, `await` ajouté). Suite complète `-m "not hardware"` : 2730 passed, 90 skipped, 1 deselected, verte deux fois de suite (272s puis 268s).

### Limites connues

- `sauvegarderNicLink()` (sauvegarde dans la bibliothèque NicLink) n'a pas été touché : il continue à écrire l'ancien format de commentaire simple (eval/clk/qualité, sans variantes) — l'issue ne nommait que le bouton de téléchargement (`telechargerPgn`).
- Horloge de retranscription : seule la provision (`clocks` optionnel) a été faite, comme demandé explicitement par l'issue (« autre issue » pour la saisie) — aucun champ horloge n'existe encore à l'écran de retranscription.
- Non vérifiée en conditions réelles avec un vrai Stockfish (interdiction d'exécuter un moteur tiers dans cet agent) : les scénarios « coup fautif » sont simulés avec des lignes fournies à la main, jamais un vrai calcul moteur — à revalider par Alain à l'usage normal de l'écran d'analyse.
