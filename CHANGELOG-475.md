# Changelog — Issue #475

## Découpage d'app.js, étape 10 (dernière) : sortie de la partie Lichess en ligne dans app_lichess.js

### Contexte

Dernière étape du découpage d'`app.js` en un fichier par écran (#457 à #474). Vérification
préalable faite : la branche contenait déjà `app_lichess_puzzles.js` et sa balise dans
`index.html` (#474). Cette étape sort tout ce qui reste de Lichess dans `app.js` : carte menu,
réseau, baromètre de connexion + adéquation à la cadence, configuration, partie amicale,
parties en cours — sept morceaux dispersés, mêlés à du code partagé.

### Correctif

- `static/app_lichess.js` (nouveau, 1716 lignes) : sept morceaux déplacés tels quels, dans
  l'ordre d'origine, derrière un en-tête de commentaire :
  1. `_applyLichessCardState`, `_applyLichessNetworkState`, les variables/constantes
     `_lichessNetwork*`/`LICHESS_NETWORK_CHECK_*`/`_onLichessConfigScreen`, les fonctions de
     vérification/minuterie, et les deux écouteurs `window.addEventListener("online"/"offline")`
     qui les suivent ;
  2. toute la section « Indicateur permanent "baromètre" » (cadence favorite et adéquation à la
     cadence comprises), avec ses propres écouteurs `online`/`offline` (→
     `_lichessNetIndicatorRender`) et l'écouteur clavier (Échap) qui ferme sa fenêtre — items 1
     et 2 sont en réalité contigus dans l'`app.js` d'origine (un seul morceau, lignes 936-1413) ;
  3. `_lichessShowOpponentEndBanner`, seule, juste après le gestionnaire `game_over` (qui reste) ;
  4. toute la section « LICHESS — partie amicale contre l'IA » et ses sous-sections (adversaire
     parti, nulle, premier coup, fin de partie inattendue), jusqu'à `lichessAbortedReplay`
     incluse — y compris les gestionnaires `socket.on("lichess_network_status"/
     "lichess_network_indicator_snapshot"/"lichess_new_rating"/"lichess_seek_tick"/...)`
     physiquement logés dans cette zone (TDZ historique : enregistrés après `const socket =
     io()`, raison devenue sans objet une fois le fichier séparé, mais l'ordre relatif n'a pas
     été changé). Exception : `_stripRatingSuffix` (utilisée par `app_review.js`) reste dans
     `app.js` ; `_lichessRatedInfo`/`_lichessRenderRatedInfo`/`_lichessRatingSuffix` partent
     malgré leur usage par `app_review.js`, qui ne les appelle que dans une fonction exécutée
     après chargement complet ;
  5. les constantes `LICHESS_TOAST_*` et `afficherToastLichess` (`afficherToast` reste) ;
  6. la section « CONFIG LICHESS », jusqu'à `startGameLichess` incluse (`_copyFenFallback`,
     juste après, reste — partagée avec le Labo et l'éditeur de position) ;
  7. la section « Partie(s) Lichess en cours » (liste, reprise, `ouvrirModalAbandonOngoing`),
     jusqu'au gestionnaire `lichess_resume_setup` inclus (`_setNavControls`/`renderHistory`,
     juste après, restent — partagés avec la revue de partie).
- `static/app.js` (4475 lignes, -1709) : les sept morceaux retirés, rien d'autre — diff ne
  contenant que des suppressions (vérifié : `git diff --stat` = 1709 deletions(-), 0 insertion).
  Restent en place, partagés par toute l'application : `_stripRatingSuffix`, `_lichessHasToken`/
  `_parametresDeletingLichessToken` (partagées avec `app_parametres.js`/`config_data`/
  `config_saved`), `_lichessMenuBannerChecked` (gestionnaire partagé `app_state` seulement),
  `_copyFenFallback`, `_setNavControls`, `renderHistory`, les gestionnaires `swap_color_hh`/
  `history`/`nulle_refusee`/`pgn_sauvegarde`/`position_initiale`, et tout le tronc commun
  (socket, échiquier/rendu, config pédagogique/HH, `_applyBoardBadge`, `_refreshDynamicLabels`,
  le dispatcher data-action, `afficherToast`, `fermerModal`, `renderBoard`/
  `renderBoardWithErrors`, `_reviewRegisterKnownName`, etc.).
- Preuve du pur déplacement : script Python de vérification (non versionné) qui réinsère les
  sept morceaux d'`app_lichess.js` à leur place d'origine dans `app.js` → fichier identique
  octet pour octet à l'ancien `app.js` (6184 lignes).
- `templates/index.html` : balise `<script src="/static/app_lichess.js?v=...">` ajoutée juste
  après `app_review.js` et AVANT `app_lichess_puzzles.js`.
- `server.py::index()` : `app_lichess_js_version=_static_file_version("app_lichess.js")`.
- `nicsoft/tests/test_issue475_lichess_js_order_guard.py` (nouveau) : garde-fou dédié —
  `app_lichess.js` doit toujours être chargé avant `app_lichess_puzzles.js` (ce dernier lit
  `_lichessNetworkAvailable`, désormais déclarée dans `app_lichess.js`, dès son exécution au
  premier niveau via `selectPuzzleModeLichess`).
- `nicsoft/tests/test_issue368_lichess_network.py::test_appjs_boutons_lancement_puzzle_et_partie_combinent_reseau` :
  la borne de fin du bloc `_applyBoardBadge` (`js.index("function _applyLichessCardState()")`)
  engloberait désormais presque tout le reste du code concaténé une fois `_applyLichessCardState`
  déplacée dans `app_lichess.js` — la vérification passerait toujours sans plus rien vérifier.
  Resserrée sur la première accolade fermante non indentée après le début de la fonction (sa
  propre fermeture), jamais sur le nom de la fonction suivante.
- `nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py` : ajout du scénario
  `lichess_game` — même écran que `lichess_puzzles` (deux onglets d'un même écran), bascule
  « Contre un humain » → « Contre l'IA » (affiche la carte de niveau, masquée contre un
  humain), change le niveau puis le rétablit, revient à « Contre un humain », ouvre et referme
  la fenêtre de détails de connexion (`#lichess-net-pill`) ; aucun lancement de partie ni
  recherche, aucun clic sur la cadence favorite ni le bip adversaire (mémorisent un réglage).
- `docs/contexte/architecture.md` : découpage d'`app.js` marqué TERMINÉ, chaîne de chargement
  mise à jour (`app_lichess.js` entre `app_review.js` et `app_lichess_puzzles.js`), règle
  permanente d'ordre explicitée (garde : `test_issue475_lichess_js_order_guard.py`), ce
  qu'`app.js` contient désormais (tronc commun) précisé.
- `docs/contexte/lichess.md` : références `app.js::_lichessSetActionButtons`/
  `_lichessNetModalOpen`/`_LICHESS_CADENCE_KEY_FAMILY`/« Temps écoulé »/
  `lichess_reconnecting`/`lichess_reconnected`/`_lichessResolveToastVars`/`lichessAbortedReplay`/
  `_lichessRenderClock` corrigées en `app_lichess.js` (déménagées) ; `renderBoardPosInit()`/
  `_setCoordLabels()`/`fenToBoard()` restent correctement cités comme `app.js` (outils de
  plateau partagés, n'ont pas bougé).

### Vérifications

- Chargement de la page avec les deux valeurs du mode mémorisé
  (`niclink_lichess_puzzle_mode` = "board" puis "virtual") : script Playwright ad hoc (serveur
  de test isolé, jeton vide, non versionné) — rechargement complet dans les deux cas, valeur
  restaurée, aucune erreur console/pageerror.
- Code de premier niveau, appels indirects compris : aucun appel direct d'une fonction
  d'`app_lichess.js` depuis le premier niveau d'`app.js` ou d'un fichier chargé avant lui ;
  `app_lichess.js` n'atteint rien d'`app_lichess_puzzles.js` à son propre chargement (vérifié
  par lecture, confirmé par le chargement de page ci-dessus sans erreur dans les deux modes).
- `_refreshDynamicLabels` (reste dans `app.js`, appelée tôt par `i18n.js`) : aucun effet visible
  anormal reconfirmé, mention d'adéquation et bouton de cadence favorite compris (scénario e2e
  `lichess_game` ci-dessus — bascule d'onglets, niveau, fenêtre de détails — et suite complète).
- Tous les `onclick`/`onchange`/`oninput`/`data-action` Lichess trouvent leur fonction : vérifié
  par recoupement automatique entre `index.html` et le JS concaténé (52 gestionnaires inline,
  150 `data-action`, 50 évènements serveur Lichess `send_event` ↔ `socket.on`), aucun manquant.

### Tests

- `pytest nicsoft/tests -m "not hardware"` (suite complète) lancé deux fois à priorité basse :
  3451 passed, 102 skipped, 1 deselected les deux fois, identique, aucun échec (donc aucun
  relancement des tests instables connus : test_issue366, test_issue412,
  test_les_quatre_lanceurs_restent_tous_daemon,
  test_labo_loading_affiche_le_spinner_en_mode_physique). Repère après #474 : 3448 passed ;
  +3 constatés (+2 attendus — scénario `lichess_game` et garde d'ordre — plus 1 supplémentaire
  expliqué : `test_issue296_security_suppressions.py::test_suppressions_securite_bien_formees`
  se paramètre sur chaque fichier de test du dépôt, dont le nouveau
  `test_issue475_lichess_js_order_guard.py`).
