# Changelog — Issue #431

## Lichess : pseudo réel du compte au lieu d'un nom saisi, et annotations cohérentes du PGN d'analyse

Deux défauts relevés sur la partie Lichess du 17/12 (o0C24Rra) et son PGN d'analyse.

### 1. Pseudo du compte Lichess

Le champ « Nom » des écrans de lancement Lichess (`cfg-lichess-player`, partie contre un humain, contre l'IA, et problèmes — un seul champ partagé par les trois) n'avait plus de raison d'être : AlChess connaît déjà le pseudo réel du joueur, soit via le compte relié (jeton), soit via les données de la partie reçues de Lichess. Un champ vide retombait sur « Vous », d'où `[White "Vous"]` et des fichiers `Vous_vs_Anjelika7.pgn`.

- HTML (`index.html`) : carte « Nom » retirée de `#screen-config-lichess` (couvre les trois écrans). `cfg-player` (modes non Lichess) inchangé.
- `app.js` : les 3 lectures de `#cfg-lichess-player` (`startGameLichess`, `startLichessPuzzle`, `lichessResumeGame`) et le champ `player` du replay après annulation (`lichessAbortedReplay`) retirés — plus aucun nom saisi envoyé au serveur.
- `game_manager_modes/lichess.py` : `launch_lichess`/`_launch_lichess_human`/`launch_lichess_resume` ne lisent plus `config.get("player")`/`action.get("player")` (toujours `""`, résolu plus tard côté partie). `launch_lichess_puzzle` réutilise l'`account` déjà lu par `test_token()` (appel déjà fait pour vérifier les droits du jeton) comme pseudo — aucune partie "en cours" n'existant pour les problèmes, c'est l'UNIQUE source possible.
- `nicsoft/modes/lichess/game.py::LichessGame._apply_game_full()` : dès le premier `gameFull`, si `self_dict` (mon côté, `white`/`black` selon `user_color`) porte un `name`/`id`, `self.player_name` est écrasé par cette valeur (précédence `name` puis `id`, forme affichable — comme `opponent_name`, contrairement à `_my_username`, qui garde sa précédence `id`/`name` pour `fetch_my_rating`/`GET /api/user/<id>`, inchangée). Tout le reste (affichage en jeu `lichess_init`/`lichess_move`, en-têtes PGN `build_pgn_headers`, nom de fichier `build_final_path`, rejeu) lit `self.player_name` sans autre changement — un seul point de résolution.
- Repli sur `"Vous"` strictement inchangé (`self.player_name = player_name or "Vous"` à la construction) — ne s'applique plus qu'à une vraie inconnue (ex. jamais de `gameFull` reçu avant une fin anormale), jamais à un champ saisi puisqu'il n'existe plus.
- Compatibilité : un ancien nom déjà enregistré dans `config.json` ne casse rien (simplement ignoré, le champ n'est plus lu) ; les anciens fichiers `Vous_vs_*.pgn` ne sont pas renommés.
- i18n : `config.label.nom`/`config.placeholder.nom` restent utilisés par `cfg-player` (mode Pédagogique) — aucune clé devenue orpheline par ce retrait.

### 2. Annotations cohérentes (symbole vs. "Ncp")

`classifier_coup_winrate` (move_quality.py) classe un coup en **chances de gain**, jamais en centipions bruts — volontaire (#352), mais deux conséquences n'étaient pas rendues visibles dans le texte écrit par `qualiteAnnotation()` (app.js) :

- **Position déjà décidée** : quand les deux évaluations comparées sont déjà loin dans la zone plate de la courbe (gain quasi certain ou quasi nul des deux côtés), un grand écart de centipions bruts correspond à une perte de chances de gain minime → "bon", mais `delta_cp` (affichage) restait le vrai écart brut (ex. 2700). Mathématiquement, un coup "bon" avec `delta_cp >= REVIEW_PASS2_SEUIL_CP` (100cp) ne peut QUE venir de cette saturation (un écart de 100cp près de l'équilibre dépasse déjà `ECART_BON`, voir le test associé) — détecté sans nouveau champ, uniquement à partir de `(qualite, delta_cp)`.
- **Mat forcé perdu** : `_delta_cp_affichage` (engine_analysis.py) pouvait rendre un delta proche de 0 pour un coup qui fait perdre un mat forcé (`perd_mat_force`), l'évaluation du coup joué restant parfois, à profondeur limitée, aussi favorable en apparence que l'équivalent du mat perdu — d'où "?? 0cp".

Règle retenue, la plus simple trouvée : ne jamais changer la **position** du nombre "Ncp" (toujours juste après le symbole, format inchangé pour `_qualiteDeltaFromCommentText`/#430), mais :

- `EngineAnalysisMixin._evaluate_move_full()` expose un nouveau booléen `mate_lost` (vrai pour `perd_mat_force`) et fixe alors `delta_cp` à la valeur conventionnelle bornée `_MATE_CP_AFFICHAGE` (1000) — jamais calculée par soustraction de deux équivalents de mat, donc jamais démesurée même pour un mat très lointain (mate in 60 testé). Propagé par `analyser_partie()` (passes 1 et 2) et par `server.py` (`analyse_coup`/`analyse_approfondissement_coup`) jusqu'à `reviewMoves[i].mate_lost` (app.js).
- `qualiteAnnotation(qualite, delta_cp, mate_lost)` (app.js) ajoute un texte explicite **après** le "Ncp", jamais entre le symbole et le nombre : `", mat perdu"` si `mate_lost`, `", position déjà décidée"` si `qualite === "bon"` et `delta_cp >= _REVIEW_PASS2_SEUIL_CP` (miroir JS du seuil Python, gardé par un test anti-dérive). Jamais de parenthèses dans ce texte : `_stripPgnRavVariations()` (#430) les prendrait pour une variante RAV et les effacerait silencieusement au rechargement.
- `[%eval ...]`/`[%clk ...]` et `pgn_manager.py::build_review_pgn`/`_add_fautif_variations` inchangés — `quality_text` reste une chaîne opaque pour eux.
- Les parties déjà analysées (fichiers existants) ne sont pas recalculées : le nouveau texte n'apparaît que pour une analyse relancée.

### Tests

- `nicsoft/tests/test_issue431_annotations_coherentes.py` (aucun vrai moteur) : `mate_lost`/`delta_cp` borné pour un mat forcé perdu (y compris très lointain, mate in 60) ; mat gardé jamais `mate_lost` ; `analyser_partie()` porte `mate_lost` sur chaque résultat (passe 1, y compris la branche d'exception) ; grand écart cp "bon" seulement en position déjà décidée (contre-épreuve : un écart notable près de l'équilibre n'est jamais "bon") ; garde anti-dérive du seuil miroir `_REVIEW_PASS2_SEUIL_CP` (app.js) contre `REVIEW_PASS2_SEUIL_CP` (move_quality.py).
- `nicsoft/tests/e2e/test_issue431_annotations_coherentes_e2e.py` : `qualiteAnnotation()` écrit le bon texte (mat perdu, position déjà décidée, cas normal inchangé) ; un PGN déjà annoté avec la nouvelle présentation n'est PAS réanalysé (`_isAnalysed`/`_analyseActive`, même garde que #430) et restitue les bonnes marques/`delta_cp` ; `[%eval]`/`[%clk]` restent inchangés en présence du nouveau texte.
- Tests adaptés (jamais affaiblis, nom saisi retiré du scénario) : `test_issue368_lichess_network.py` (liste des contrôles grisables), `test_issue310_lichess_e2e.py`/`test_issue368_lichess_network_e2e.py` (sélecteurs de layout/réseau), `test_issue333_lichess_human_resume.py` (reprise : `player_name` transmis à `_run_lichess_resume` est désormais toujours vide, même si l'action porte encore une clé `"player"`), `test_issue418_lichess_replay_and_favorite_cadence_e2e.py` (replay n'envoie plus `player`), `test_issue309_lichess_l2a.py` (en-tête PGN `White` vient désormais du `gameFull` simulé, plus du `player_name` de construction).

Suite complète (`python -m pytest nicsoft/tests -m "not hardware"`), deux fois de suite : voir rapport de clôture de l'issue.
