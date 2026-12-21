## Finales, étape 2a : déroulement d'une partie de finale côté serveur (issue #466)

Portage ChessCoach du mode Finales, étape 2 coupée en deux pour ne pas bloquer le découpage d'`app.js` en cours : cette étape (2a) ajoute `nicsoft/modes/finales/finale_partie.py` (`PartieFinale`), toute la logique d'une partie de finale en Python pur, testée avec un faux moteur, **sans aucun branchement écran/serveur** (aucune modification de `app.js`, `server.py`, `alchess.py`, `index.html`, i18n, menu). L'étape 2b (lanceur, `_app_state`, actions/évènements, JS, page) reste entièrement à faire.

Référence lue en lecture seule (hors dépôt) : `~/NicLink/data/import_chesscoach/Finales_dossier_conceptuel_et_fonctionnel_pour_le_portage_vers_AlChess.md` et `reference/app.py`/`reference/finale*.js` (ChessCoach) — comportement seulement, rien recopié.

### Moteur (`nicsoft/engine/`)

Vérifié : **rien à ajouter**. `EngineManager.get_multipv()`, `evaluate()["wdl"]`, `get_move_full_strength()` et `finale_engine_options()` existaient déjà (issue #458, déjà couverts par `test_issue458_finale_engine_options.py`) et fournissent exactement ce dont `finale_adversaire_varie`/`finale_stockfish_hasard` ont besoin.

### `finale_partie.py`

- `PartieFinale(fen, camp_alain, camps_inverses, jouer_fn)` : fin de partie décidée par le serveur seul (mat/pat/matériel insuffisant/triple répétition via `board.is_repetition(3)`/75 coups), historique `move_stack` jamais reconstruit depuis une FEN.
- Signal 50 coups `{"qui_defend", "type"}` **persistant** tant que `halfmove_clock >= 100` (et non un flash au seul coup où le seuil est franchi — l'adversaire répond aussitôt après le coup d'Alain et aurait effacé un flash avant que l'appelant ne le lise) : proposition si l'ordinateur défend, rappel si Alain défend ; aucune méthode de réclamation côté Alain.
- `reprendre_mon_coup()` : annule le dernier coup complet d'Alain.
- `changer_camps_inverses()` : refusé dès qu'un coup a été joué (Alain ou ouverture adverse).
- `cases_hachurees()`/`determiner_camp_perdant()` : cases adjacentes au roi du camp qui n'a que son roi (fixé une fois pour toutes sur la position de départ, indépendant des camps inversés), via `chess.BB_KING_ATTACKS`.
- `etat()` : dict de types natifs (fen, camps, trait, coups `san_ep`, fin, 50 coups, hachures) prêt pour l'étape 2b.

19 tests (`nicsoft/tests/test_issue466_finale_partie.py`), une règle par test : mat, pat, matériel insuffisant, triple répétition en cours de partie, garde move_stack, 50e coup (ordinateur défend / Alain défend), 75e coup, trait d'ouverture adverse, camps inversés (appliqué une fois / refusé après coup / accepté avant), reprise de coup (normal / après mat / refusée), hachures (position connue / aucun camp perdant), moteur indisponible, construction depuis une entrée de bibliothèque.

Suite complète `pytest nicsoft/tests -m "not hardware"` lancée deux fois : **3440 passed, 102 skipped, 1 deselected** (les deux fois, identique).
