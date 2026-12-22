# AlChess — Mode Finales (`nicsoft/modes/finales/`)

Lire avant toute tâche sur `modes/finales/` ou sur la suite du portage ChessCoach (issue #458 et suivantes).

## But

Portage du mode « Finales » de ChessCoach : apprendre une technique de finale par étapes (démonstration, répétition, adversaire varié, position au hasard), avec un verdict sûr quand les tables le permettent. Socle A (issue #458) et socle B bis (issue #464) : logique pure seulement. Écran et branchement menu complets depuis l'étape 2 (#481/#482, voir "État du portage" ci-dessous) — prochaine étape : étape 3 (aides), l'échiquier physique ne venant qu'à l'étape 7 du plan. Dossier conceptuel complet : `~/NicLink/data/import_chesscoach/Finales_dossier_conceptuel_et_fonctionnel_pour_le_portage_vers_AlChess.md` (hors dépôt).

## Modules du paquet

| Module | Rôle | Fonctions passées en paramètre (jamais d'appel moteur/réseau direct) |
|---|---|---|
| `syzygy_tables.py` | Sondage direct des tables Syzygy (`chess.syzygy`), distances DTZ | — |
| `finale_tablebase.py` | Service Lichess (`tablebase.lichess.ovh`) + repli Syzygy local, tirage par matériel | — |
| `finale_stockfish_hasard.py` | Tirage/verdict estimé (WDL) hors périmètre des tables | `evaluer_fn(board) -> (int,int,int)\|None`, `jouer_fn(board) -> chess.Move\|None` |
| `finale_hasard.py` | Étape 5 : même matériel au hasard, verdict préservé | `verifier_position(board, camp_alain) -> dict` ({"game_over_info","verdict","verdict_source"}) |
| `finale_adversaire_varie.py` | Choix d'une défense variée (case « Adversaire varié ») | `obtenir_top_coups_moteur() -> list[{"move","cp","mate"}]` |
| `finales.py` (#464) | Bibliothèque JSON de positions-types (`FINALES_PATH`) + mats fournis, fusion idempotente par id | — |
| `finale_demos.py` (#464) | Recherche/validation/choix d'une ligne de démonstration PGN (`FINALE_DEMOS_DIR`), commentaires | — |
| `finale_pgn_import.py` (#464) | Import d'un PGN quelconque (texte brut) : parties, validation, navigation, écriture d'une démo | — |
| `finale_demo_add.py` (#464) | Ajout d'une recette PGN à une finale déjà choisie de la bibliothèque | — |
| `finale_partie.py` (#466, étape 2a) | Déroulement d'une partie de finale (`PartieFinale`) : fin de partie serveur seul (mat/pat/matériel insuffisant/triple répétition/75 coups), signal 50 coups (proposition si l'ordinateur défend, rappel si Alain défend — persistant tant que `halfmove_clock>=100`, jamais réclamable par Alain), « Reprendre mon coup », « Camps inversés » figé au 1er coup, hachures | `jouer_fn(board) -> chess.Move \| None` (`get_move_full_strength`) |

Aucun de ces modules n'importe `nicsoft.web` (ARC-001, garde `test_no_web_import.py`, découverte automatique).

## Réglages (`nicsoft/config.py`)

`SYZYGY_PATH` (= `DATA_DIR/"syzygy"`, réglable) ; `FINALE_TABLEBASE_URL/_TIMEOUT_S/_MAX_ESSAIS/_MAT_PAS_AVANT_DEFAUT` ; `FINALE_STOCKFISH_MAX_ESSAIS/_GENERATION_TEMPS_S/_SEUIL_GAGNANT/_SEUIL_PERDANT/_SEUIL_ECRASANT/_MARGE_ERREUR` ; `FINALE_HASARD_MAX_ESSAIS/_DISTANCE_MIN_DEMI_COUPS` ; `FINALE_ADVERSAIRE_VARIE_MARGE_DEMI_COUPS/_CP` ; `FINALE_DEMO_AJOUT_MAX_OCTETS` (200 000) ; `FINALE_IMPORT_SEUIL_NULLE_CP` (30) ; `FINALE_REPETITION_MARGE_CP` (30) — mêmes noms/valeurs que ChessCoach. `FINALES_PATH`/`FINALE_DEMOS_DIR` : mêmes noms, mais emplacement propre à AlChess (voir "Données" ci-dessous).

## Données

Tables Syzygy 3-4-5 pièces : `SYZYGY_PATH` (292 fichiers, déposés manuellement par Alain, jamais dans le dépôt). Dossier absent/vide (ex. Windows) : repli silencieux (`syzygy_tables._get_tablebase()` capture toute exception), avertissement journalisé, jamais une erreur — le mode continue avec le service en ligne puis Stockfish seul.

Bibliothèque de positions (`FINALES_PATH` = `DATA_DIR/"finales"/"finales.json"`) : même format JSON que ChessCoach (entrées `id`/`nom`/`fen`/`camp_alain`/`description`, `categorie` optionnelle — `"finale"` par défaut), chargé **sans conversion** (`finales.get_finales`). Mats fournis (9 mats classiques, `finales._MATS_FOURNIS`) fusionnés par `id` au démarrage, jamais par nom, jamais en écrasant une entrée d'Alain (`fusionner_mats_fournis`). Recettes PGN (`FINALE_DEMOS_DIR` = `DATA_DIR/"finales"/"demos"`) : un fichier `.pgn` par ligne, étiquettes `SetUp`/`FEN`, commentaires `{...}` entre coups — association à une finale par disposition des pièces + trait (compteurs ignorés), jamais par nom de fichier. Sécurité des noms : un nom fourni par un futur appelant (nom de finale, texte libre) n'est **jamais** utilisé tel quel comme nom de fichier — toujours un slug nettoyé (`[a-z0-9_]` seulement) ou un numéro généré par le programme, avec vérification que le chemin final reste bien DANS `FINALE_DEMOS_DIR` avant toute écriture (défense en profondeur contre la traversée de chemin) ; jamais d'écrasement d'un fichier existant (suffixe numérique croissant en cas de collision).

## Moteur (`nicsoft/engine/`)

- `uci_engine.finale_engine_options()` : Threads/Hash (`analysis_engine_options()`) + option UCI `SyzygyPath` si `SYZYGY_PATH` existe et contient au moins un fichier (sinon avertissement, jamais d'exception).
- `EngineAnalysisMixin.get_move_full_strength(board, think_time)` : coup via `_engine_eval.play()` — pleine force, jamais le moteur bridé (`_engine_play`, Elo limité) des parties pédagogiques.
- `EngineManager.get_multipv(board, n, depth)` (déjà existant) : N meilleurs coups `{"move","cp","mate","pv"}` → `obtenir_top_coups_moteur`.
- `EngineManager.evaluate(board)["wdl"]` (déjà existant) : probabilités gain/nulle/perte → `evaluer_fn`.

Rien de tout cela n'est branché par défaut : un futur appelant du mode Finales passe `engine_options=finale_engine_options()` explicitement. Maia/Rodent et le moteur pédagogique bridé restent inchangés (aucune table, jamais pleine force).

## Ordre de priorité des sources de verdict

1. Service de tables Lichess (`tablebase.lichess.ovh`, sans clé, ≤7 pièces) — sûr, DTM + DTZ.
2. Tables Syzygy locales (≤5 pièces) — sûr, DTZ seulement.
3. Stockfish, probabilités WDL — estimé, aucune distance.

`win`/`loss` Lichess → gagnant/perdant ; `draw`/`cursed-win`/`blessed-loss` → nulle (règle des 50 coups) ; `maybe-*`/`unknown` → incertain (jamais un verdict sûr).

## Conventions de signe

- **DTZ** (`syzygy_tables.probe_dtz`) : point de vue du camp **au trait**, positif s'il gagne, négatif s'il perd, 0 si nulle ; magnitude en demi-coups.
- **WDL** (`evaluer_fn`) : probabilités (victoire, nulle, défaite) /1000 du point de vue du camp au trait — réorientées **du point de vue d'Alain** par `finale_stockfish_hasard.info_pour_alain`.
- **DTM** (service Lichess) : demi-coups, point de vue du camp au trait ; « mat pas avant N coups complets » ⟺ `dtm >= 2*N-1`.

## État du portage (étape 2, plan en 7 issues)

Étape 2a (#466) : `PartieFinale` fait tourner une finale en Python pur, testée (faux moteur), SANS AUCUN branchement.

Étape 2b (#481) : branchement complet, mode virtuel uniquement (l'échiquier physique vient à l'étape 7 du plan). Lanceur `core/game_manager_modes/finales.py` (`launch_finales_menu`/`launch_finale`, générations comme `labo_session`) ; `_app_state` ∈ `"finales"` (écran de choix) / `"finale_playing"` (partie, ajouté à `_ACTIVE_GAME_STATES`) ; actions navigateur → serveur : `mode`/`"finales"`, `start_finale` (id + camps_inverses), `finale_reprendre_coup`, `finale_accepter_nulle` (règle des 50 coups, jamais automatique ni réclamable par Alain — `finale_refuser_nulle` reste purement côté navigateur) ; évènement `finale_etat` (état complet, voir `PartieFinale.etat()`) et `finale_erreur` (`message_key`). Coups d'Alain reçus par le chemin virtuel générique existant (`virtual_move` → `VirtualBoard.post_move()`/`await_move()`, comme `modes/exercices/exercices.py::_wait_human_move` — rien à ajouter côté serveur pour ça). Adversaire : `EngineManager.get_move_full_strength()` pleine force, `finale_engine_options()` (tables Syzygy). `launch_finales_menu()` appelle désormais `fusionner_mats_fournis()` (jusqu'ici jamais branché nulle part) et lit `config.json::finales_hachures` (`config_manager.DEFAULT_CONFIG`, défaut `True`, mémorisé via `config_save` — jamais `localStorage`, le port peut changer, #478). Écran : `static/app_finales.js` (dernier fichier JS chargé, après `app_lichess_puzzles.js`), échiquier cliquable via `_VIRT_BOARDS.finales` (app.js). `static/finales/` (mentionné par le dossier de portage) n'a jamais existé dans AlChess : le découpage par écran (`app_*.js`, voir architecture.md) remplit le même rôle.

Étape 2, correctifs (#482) : `PartieFinale.jouer_coup_alain_seul()`/`jouer_coup_adversaire()` (`finale_partie.py`) séparent le coup d'Alain de la réponse — `jouer_coup_alain()` reste leur composition, inchangée, pour les appelants qui n'ont pas besoin de les distinguer. `_run_finale()` envoie `finale_etat` (champ `reflexion: bool` en plus, jamais dans `PartieFinale.etat()`) JUSTE après le coup d'Alain, PUIS calcule la réponse (jamais les deux coups dans le même évènement) — sauf si ce coup termine déjà la partie (fin affichée directement, `reflexion: false`). Entre les deux, `en_reflexion` (`threading.Event`) + `partie_lock` (`threading.Lock`) bloquent "Reprendre mon coup"/"Accepter la nulle" (ignorés en silence si reçus quand même — fil `_actions_watcher`, même `partie`) ; tout coup reçu pendant ce temps est jeté par `VirtualBoard.discard_pending_moves()` juste avant la prochaine attente, jamais rejoué ni signalé illégal après coup (cause du défaut original : une file jamais vidée). "Retour au menu" reste traité à tout moment ; bascule aussi la génération (`_bump_finale_generation()`) pour qu'un réaffichage immédiat du menu/d'une autre finale ne soit jamais écrasé par la réémission tardive de "menu" en toute fin de `_run_finale`. Hachures : classe CSS dédiée `finale-hachure` (`main.css`, hachures diagonales grises) — jamais `sq-error` (réservé aux cases en erreur de position physique).

Étape 2, correctifs (#484) : « Hachures » et « Camps inversés » vivent désormais UNIQUEMENT dans l'écran de la partie (`#finale-playing-hachures`/`#finale-playing-camps-inverses`, `app_finales.js`) — l'écran de choix (`#screen-finales`) ne garde que son titre, son retour au menu et les deux listes. **Règle pour toute future case d'aide (étape 3)** : même emplacement (écran de la partie, jamais l'écran de choix) et même enregistrement — `config_save`/`config.json` (`finales_hachures`/`finales_camps_inverses`, `config_manager.DEFAULT_CONFIG`), jamais `localStorage`, lu par le serveur au lancement (`launch_finale`) et renvoyé frais à la reconnexion (`server.py::on_connect`, évènement `app_state` sur `"finale_playing"` — jamais la liste `"finales"`, qui n'en a plus besoin). « Camps inversés » reste modifiable tant qu'Alain n'a joué AUCUN coup (`PartieFinale._coups_alain_joues`, `finale_partie.py` — un coup d'ouverture de l'adversaire ne bloque PAS, contrairement à l'ancienne règle) ; un changement accepté relance la MÊME finale depuis sa position de départ, camps échangés (historique vidé, adversaire rejoue son ouverture s'il a désormais le trait) — `camp_perdant` (donc hachures/50 coups) reste celui du matériel, jamais inversé. Action dédiée `finale_camps_inverses` (`{"value": bool}`), vérifiée et persistée côté serveur (`_handle_finale_action`, jamais côté navigateur) — une demande tardive (coup déjà joué, ou pendant la réflexion) est ignorée, `camps_inverses_modifiable` (ajouté à `PartieFinale.etat()`) dit au navigateur si la case doit rester active. « Choisir une autre finale » (`finale_autre_finale`) : même nettoyage que "Retour au menu" (fils/moteur fermés), mais affiche directement l'écran de choix (jamais le menu) une fois ce nettoyage terminé — `_run_finale` ne peut pas appeler `launch_finales_menu()` ici (un thread ne peut pas se `join()` lui-même) : `_finales_screen_payload()` factorise la construction des deux listes pour les deux appelants.
