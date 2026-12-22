# Changelog — Issue #474

## Découpage d'app.js, étape 9 : sortie des problèmes (puzzles) Lichess dans app_lichess_puzzles.js

### Contexte

Suite du découpage d'`app.js` en un fichier par écran (#459, #462, #463, #465, #468, #469,
#472, #473). Vérification préalable faite : la branche contenait déjà `app_review.js` et sa
balise dans `index.html`. Cette étape sort tout ce qui est propre aux problèmes Lichess
(réglages thème/phase/enchaînement, échiquier virtuel dédié, copie du FEN/analyse externe,
bilan de séance), dispersé en quatre zones d'`app.js` mêlées à la partie en ligne — étape 10,
non traitée ici.

### Correctif

- `static/app_lichess_puzzles.js` (nouveau, 1135 lignes) : six morceaux déplacés tels quels,
  dans l'ordre d'origine, derrière un en-tête de commentaire :
  1. `_applyLichessPuzzleBoardState`, seule (ses voisines `_applyLichessCardState` et
     `_applyLichessNetworkState` restent) ;
  2. dans la zone « LICHESS — partie amicale » (problèmes et partie mélangés) : les
     gestionnaires `lichess_puzzle_dashboard`/`lichess_puzzle_daily_counts`,
     `_lichessPuzzleDailyCounts`, `_lichessPuzzleRenderDailyCounts`,
     `_lichessPuzzleOnSessionSizeInput`, `LICHESS_PUZZLE_SESSION_SIZE_DEFAUT`,
     `_lichessPuzzleUpdateStartButtonLabel`, `_lichessPuzzleUpdateNextButtonLabel`,
     `lichessSavePuzzleSessionSize`, les constantes `LICHESS_PUZZLE_CHAIN_COUNT_*`,
     `_lichessPuzzleChainEnabled`, `lichessTogglePuzzleChain`, `lichessSavePuzzleChainCounts`
     (non contigus : `lichess_new_rating` et le bip de l'adversaire, entre les deux,
     restent dans `app.js`) ;
  3. toute la section « Problèmes (puzzles) Lichess », « Choix du thème/de la phase »,
     « Copie du FEN / analyse externe » et « Bilan de fin de séance », sauf
     `_copyFenFallback` (sert aussi au Labo et à l'éditeur de position, reste dans `app.js` ;
     appelée depuis le nouveau fichier, sans problème puisqu'`app.js` est chargé avant) ;
     `_isLikelyValidFen`/`_lichessAnalysisColorParam` partent aussi (seuls les problèmes les
     utilisent, vérifié par grep) ; l'appel de premier niveau
     `selectPuzzleModeLichess(_lichessPuzzleMode)` part à sa place relative ;
  4. la section « Échiquier cliquable des problèmes Lichess en mode virtuel », de son en-tête
     à `_puzzleOnSquareClick` incluse (état `_puzzle*` dédié, distinct du mode virtuel
     général qui reste — `_virtInjectStyles`/`_origMoveHandler`/le second gestionnaire
     `init`/`virtual_move_illegal`, juste après, sans nouvel en-tête).
- `static/app.js` (6184 lignes, -1111) : les six morceaux retirés, rien d'autre — diff ne
  contenant que des suppressions. Restent en place, partagés par toute l'application :
  `_copyFenFallback`, `_stripRatingSuffix`, `_coordToAlg`/`_algToCoord`/`_virtAskPromotion`/
  les styles `.virt-*`/`_buildBoardPosInit`/`fenToBoard`/`uciToCoords`/`PIECES`, les
  gestionnaires partagés `app_state`/`config_data`/`config_saved`/`_applyBoardBadge`/
  `_refreshDynamicLabels`/le dispatcher data-action, et tout le reste de Lichess (partie en
  ligne, réseau, baromètre, cadence, parties en cours, toasts, `_lichessHasToken`) — étape 10.
- Preuve du pur déplacement : script Python de vérification (non versionné) qui réinsère les
  six morceaux d'`app_lichess_puzzles.js` à leur place d'origine dans `app.js` → fichier
  identique octet pour octet à l'ancien `app.js` (7295 lignes) ; `git diff` sur `app.js`
  confirme 1111 suppressions, 0 ajout.
- `templates/index.html` : balise `<script src="/static/app_lichess_puzzles.js?v=...">`
  ajoutée juste après `app_review.js` (dernier fichier chargé désormais).
- `server.py::index()` :
  `app_lichess_puzzles_js_version=_static_file_version("app_lichess_puzzles.js")`.
- Aucun test existant ne lisait `static/app.js` directement en texte (tout passe déjà par
  `nicsoft.tests.js_source.app_scripts_text()`, dérivé dynamiquement de `index.html`) —
  aucune modification nécessaire (vérifié : `test_issue390_puzzle_fen_actions.py`,
  `test_issue457_js_loading_guard.py`, `test_issue303_html_escaping.py`,
  `test_issue359_event_handler_guard.py`, etc.).
- `nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py` : ajout du scénario
  `lichess_puzzles` (ouverture de l'écran Lichess par l'action de menu — carte grisée sans
  jeton sur le serveur de test — attente de la liste des thèmes et du compteur du jour,
  changement de langue puis restauration pour reconfirmer `_refreshDynamicLabels()` sans
  erreur ni effet visible anormal sur les listes de thèmes/phases ni le libellé du bouton de
  lancement) ; aucun lancement de problème, aucun clic sur les choix de mode/série
  (mémorisent un réglage), retour au menu en fin de scénario.
- `docs/contexte/architecture.md` : chaîne de chargement JS mise à jour (#474, étape 9 ;
  `app_lichess_puzzles.js` devient le dernier fichier chargé) et liste étendue des symboles
  partagés restés dans `app.js` (ajout de `_puzzle*`/`_lichessPuzzle*`).
- `docs/contexte/lichess.md` : références `app.js::_puzzleOnSquareClick`,
  `_lichessPuzzleSortThemeKeys`, `_lichessPuzzleRenderThemeOptions`/
  `_lichessPuzzleApplyThemeSelection`, `_puzzlePlayingSessionFinal`, `_puzzleSeriesResults`,
  `_lichessPuzzleUpdateStartButtonLabel`/`_lichessPuzzleUpdateNextButtonLabel` corrigées en
  `app_lichess_puzzles.js` (ces fonctions/variables ont déménagé) ; `renderBoardPosInit()`/
  `_setCoordLabels()`/`fenToBoard()` restent correctement cités comme `app.js` (outils de
  plateau partagés, n'ont pas bougé).

### Note pour l'étape 10

`selectPuzzleModeLichess(_lichessPuzzleMode)`, exécuté au chargement d'`app_lichess_puzzles.js`,
appelle `_applyLichessPuzzleBoardState()` (restée dans `app.js`), qui lit
`_lichessNetworkAvailable` quand le mode mémorisé est « Sur l'écran ». Cette variable reste
dans `app.js` aujourd'hui (sans effet), mais le fichier qui la recevra à l'étape 10 devra être
chargé AVANT `app_lichess_puzzles.js`, sinon la page plantera au chargement pour les
utilisateurs dont le mode mémorisé est « Sur l'écran » — noté dans l'en-tête du nouveau
fichier et dans `architecture.md`.

### Vérifications

- Chargement de la page avec les deux valeurs du mode mémorisé (`niclink_lichess_puzzle_mode`
  = "board" puis "virtual", puis restauration de "board") : script Playwright ad hoc (serveur
  de test isolé, jeton vide) — aucune erreur console/pageerror dans les trois cas.
- Code de premier niveau : aucun appel direct d'une fonction d'`app_lichess_puzzles.js` depuis
  le premier niveau d'`app.js` ou d'un autre `app_*.js` (seuls des gestionnaires exécutés après
  chargement complet le font, cas déjà couvert par le mécanisme `DOMContentLoaded`/
  `socket.connect()` différé, #467) ; l'inverse (le nouveau fichier appelle `_copyFenFallback`
  d'`app.js` au premier niveau de sa propre exécution, via `selectPuzzleModeLichess` appelé
  lui-même au premier niveau) est permis puisqu'`app.js` est chargé avant.
- `_refreshDynamicLabels` (app.js, appelée par i18n.js avant le chargement du dernier fichier,
  erreur attrapée côté i18n.js, affichage refait à `DOMContentLoaded` — #472) appelle
  désormais `_lichessPuzzleRenderThemeOptions`/`_lichessPuzzleRenderPhaseOptions`/
  `_lichessPuzzleUpdateStartButtonLabel`/`_lichessPuzzleUpdateNextButtonLabel` : reconfirmé
  sans effet visible (scénario e2e `lichess_puzzles` ci-dessus, changement de langue puis
  restauration, nombre d'options et libellé du bouton inchangés).
- `onclick`/`onchange`/`oninput`/`data-action` des problèmes (`index.html`) : tous résolus,
  vérifié par grep contre les deux fichiers.

### Tests

- `pytest nicsoft/tests -m "not hardware"` (suite complète) lancé deux fois à priorité
  normale : 3448 passed, 102 skipped, 1 deselected (deux fois, identique, aucun échec — donc
  aucun relancement des tests instables connus : test_issue366, test_issue412,
  test_les_quatre_lanceurs_restent_tous_daemon,
  test_labo_loading_affiche_le_spinner_en_mode_physique).
