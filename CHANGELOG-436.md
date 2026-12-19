# Changelog — Issue #436

## Lichess : reprise silencieuse d'une partie en cours, position/historique faux, horloge « illimitée » affichée comme un vrai temps

### Contexte

Alain avait lancé une partie Lichess depuis AlChess ; AlChess a repris SANS AVERTISSEMENT une ancienne partie IA niveau 1, créée depuis une position personnalisée et sans pendule, restée ouverte sur le compte. L'échiquier affiché montrait la position de départ standard avec un historique vide (alors que la vraie partie était une fin de partie, un coup déjà joué par l'IA) ; le coup physique joué par Alain a donc été refusé par Lichess (« la pièce en d2 ne peut pas aller en d4 »). Les deux horloges affichaient « 35791:24 » — exactement 2 147 483 647 ms, la sentinelle « illimité » de Lichess, affichée comme un vrai temps.

### 1. Cause établie de la reprise silencieuse

`get_ongoing_games()` (`modes/lichess/client.py`) ignorait systématiquement toute partie `speed="correspondence"` (`_IGNORED_SPEED`), au motif qu'une vraie partie par correspondance (délai en jours) durerait trop longtemps pour compter comme « en cours ». Or cette même catégorie couvre AUSSI toute partie **sans pendule**, y compris contre l'IA — confirmé : la partie d'Alain (IA niveau 1, sans pendule) portait bien `speed="correspondence"`. Exclue de la liste, elle échappait entièrement au garde-fou « une seule partie à la fois » (`_refuse_create_if_games_ongoing`, `game_manager_modes/lichess.py`) : une nouvelle partie IA demandée pendant qu'elle restait ouverte a fait répondre Lichess avec **cette même partie déjà entamée** plutôt qu'une partie neuve — AlChess l'a traitée comme neuve (d'où la position standard affichée, l'historique vide, et le coup refusé).

**Correction** : `_IGNORED_SPEED` retiré — plus aucune partie n'est ignorée dans `get_ongoing_games()`. `_is_board_compatible()` traite désormais `"correspondence"` comme toujours compatible avec l'API Board (règle exacte de lila : `game.clockConfig.forall(...)` est vacueusement vraie sans configuration d'horloge, donc toujours vraie pour une partie par correspondance, pendule ou pas). `_RESUMABLE_VARIANT` (singulier, `"standard"` seul) devient `_RESUMABLE_VARIANTS` (`frozenset({"standard", "fromPosition"})`) : une partie commencée depuis une position personnalisée (variante Lichess `"fromPosition"`, mêmes règles que les échecs standard) est désormais reconnue reprenable, plus seulement affichée « variante non standard ». La partie apparaît maintenant dans la liste des parties en cours (menu Lichess) avec ses vrais détails (adversaire, cadence/« correspondance », au tour de qui, nombre de demi-coups joués si déductible du FEN) et trois choix explicites, déjà structurellement présents sur cet écran : **Reprendre** cette partie, **Retour** (menu, la partie reste ouverte sur Lichess, non reprise), ou **Terminer** (annulation si Lichess la permet — moins de 2 demi-coups joués — sinon abandon ; confirmation explicite, irréversible). Le texte de confirmation de « Terminer » annonce maintenant à l'avance s'il s'agira d'une annulation ou d'un abandon (nouvelles clés i18n `lichess.annuler_confirmer_titre`/`_bouton`, calcul du nombre de demi-coups côté navigateur à partir du FEN déjà transmis, même seuil que la décision réelle côté serveur `abandon_lichess_game`).

### 2. Cause établie de la position/historique faux à la reprise

`LichessGame._apply_game_full()` (`modes/lichess/game.py`) faisait systématiquement `self.board = chess.Board()` (position de départ standard), sans jamais lire `gameFull["initialFen"]` (doc officielle `GameFullEvent.yaml` : `"startpos"` pour une partie standard, un FEN réel pour une partie commencée depuis une position personnalisée). Conséquence : pour une telle partie, tous les coups déjà joués étaient rejoués depuis la mauvaise position — silencieusement ignorés dès qu'un coup ne correspondait plus (exception `ValueError`/`AssertionError` attrapée), d'où l'historique vide et l'échiquier affiché à la position de départ standard.

**Correction** : `self._initial_board_fen` (nouveau, `None` pour une partie standard) mémorise la position de départ réelle lue dans `initialFen`, utilisée pour construire `self.board`. `_history_from_board()` (sert à l'historique envoyé au navigateur ET de base au PGN téléchargé par l'écran d'analyse) rejoue désormais depuis cette même position — plus jamais `chess.Board()` standard par défaut. `_save_pgn()` transmet cette position à `pgn_manager.build_and_save_pgn()` (nouveau paramètre `start_fen`, répercuté dans `build_game_from_moves()` déjà existant) pour que le PGN enregistré sur disque porte les en-têtes `SetUp`/`FEN` corrects. Vaut pour une partie contre un humain comme contre l'IA (code commun, aucune branche séparée). L'écran de mise en place d'une reprise (cases rouges, LED) utilisait déjà `self.board.board_fen()` comme cible — bénéficie de la correction sans changement supplémentaire.

### 3. Horloge d'une partie sans pendule

Lichess envoie `wtime`/`btime` = `2147483647` (sentinelle `Integer.MAX_VALUE` côté lila) pour une partie sans limite de temps — jamais un vrai temps restant. Affiché tel quel avant cette issue (`35791:24`).

**Correction** : `LICHESS_UNLIMITED_CLOCK_MS`/`is_unlimited_clock_ms()` (`modes/lichess/game.py`) détectent cette sentinelle exacte. L'évènement `lichess_clock` porte désormais un champ `unlimited` (bool) ; `app.js::_lichessRenderClock()` affiche « ∞ » pour les deux pendules dans ce cas, sans compte à rebours ni classe d'alerte `is-low` — les parties à pendule normal ne changent pas. Aucune étiquette PGN `[%clk ...]` absurde n'est plus écrite pour un coup joué sous cette sentinelle (`_apply_new_moves`).

### Limite assumée

La liste des parties en cours affiche la cadence `"correspondance"` (catégorie Lichess officielle) pour toute partie sans configuration d'horloge, qu'il s'agisse d'une vraie partie par correspondance (humaine, délai en jours) ou d'une partie sans pendule comme celle d'Alain — le schéma `NowPlayingGame` ne distingue pas les deux à ce niveau (il faudrait l'aperçu complet `gameFull`, lu seulement à la reprise/l'abandon). Distinction non ajoutée : jugée hors du périmètre strict de cette issue (son enjeu réel, prévenir avant toute action, est couvert) ; la bonne valeur « ∞ » ou un vrai temps restant reste de toute façon affichée une fois la partie reprise (point 3 ci-dessus).

### Tests

7 tests ajoutés (`test_issue436_lichess_resume_display_clock.py`) : reconstruction de `self.board`/`_initial_board_fen` depuis une position personnalisée (`gameFull["initialFen"]`), non-régression pour une partie standard (absente/`"startpos"`), `_history_from_board()` rejouée depuis la bonne position, détection de la sentinelle « illimité » (fonction pure), propagation du champ `unlimited` dans l'évènement `lichess_clock` (partie sans pendule vs partie normale), absence d'étiquette `[%clk ...]` absurde pour un coup sous cette sentinelle.

2 tests remplacés dans `test_issue323_lichess_resume.py` (l'ancien `test_get_ongoing_games_ignore_la_correspondance` n'avait plus lieu d'être) : une partie `speed="correspondence"` est désormais listée et reprenable ; une partie en variante `"fromPosition"` est désormais reprenable.

2 stubs de test préexistants (`test_issue309_lichess_l2a.py`, `test_issue310_lichess_corrections.py`) adaptés à la nouvelle signature de `build_and_save_pgn(..., start_fen=None)` (paramètre optionnel, comportement par défaut inchangé) — cassés par l'ajout, corrigés sans changer ce qu'ils vérifient.

Suite complète `pytest nicsoft/tests -m "not hardware"` : 1545 passed, 15 skipped, 1466 deselected (avant correction des 2 stubs ci-dessus ; après correction, mêmes résultats sans les 2 échecs transitoires). Un échec préexistant sans rapport (`test_outils_exercices_e2e.py::test_corbeille_charger_pgn_affiche_preview`, bouton "Load" de la corbeille d'exercices resté désactivé, Playwright) — fichier non touché par cette issue, non corrigé.

### Documentation

`docs/contexte/lichess.md` mis à jour (nouveau paragraphe récapitulant les 3 causes et corrections). `docs/contexte/interface.md` non modifié : aucun changement de dimension/mise à l'échelle dans cette issue (texte et logique seulement).
