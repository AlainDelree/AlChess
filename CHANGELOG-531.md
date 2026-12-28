# Changelog — Issue #531

## Main, Ouvertures — suppression de l'Explorateur et ouverture directe de l'écran des exercices (#531)

1. **Explorateur d'ouvertures supprimé** — ses deux écrans
   (`#screen-opening-explorer-select`/`-play`), son script
   (`app_opening_explorer.js`), ses événements serveur (`explorer_load`,
   `explorer_next`, `explorer_prev`, `explorer_choose_move`, `explorer_chat`,
   `explorer_back`, `explorer_tts_stop`, `explorer_get_list`), son lanceur et
   sa session (`core/game_manager_modes/explorer.py`,
   `modes/opening_explorer/explorer_session.py`, `sources.py`), ses styles
   et ses textes (fr/en/de) sont retirés. `modes/opening_explorer/` ne
   contient plus que le code partagé encore utilisé par l'assistant IA de
   l'écran d'analyse (`llm_*`, `tts_engine.py` — ce dernier non câblé,
   conservé pour l'issue suivante). « Explorer un livre Polyglot » (Outils
   Exercices) n'a pas été touché, c'est un outil distinct.
2. **Bug trouvé en vérifiant le code partagé** : `app.js::socket.on("config_data")`
   appelait encore `explUpdateChatAvailability()`/`explUpdateTtsToggle()`
   (définies uniquement dans le script supprimé), jetant une
   `ReferenceError` à CHAQUE arrivée de `config_data` — donc à chaque
   démarrage de page. Supprimé avec les variables `_explHasApiKey`/
   `_explTtsEnabled` et la lecture de `#expl-tts-volume`, qui n'avaient plus
   d'élément DOM cible. `test_issue304_security.py` pinçait l'ancien nom de
   variable : assertion changée pour vérifier la présence de
   `data.has_llm_api_key` (le comportement réel qu'elle garde), sans toucher
   à la seconde assertion (la vraie clé API ne doit jamais être lue).
3. **Écran intermédiaire « Ouvertures » supprimé** (`#screen-ouvertures`) —
   ses classes CSS d'en-tête (`.ouvertures-header`/`.ouvertures-h2`) restent
   en place, toujours utilisées par l'écran Finales.
4. **Le bouton « Ouvertures » du menu devient une carte** identique à
   Pédagogique/Laboratoire/Finales (case « Mode virtuel », même mécanisme
   `_syncVirtualCheckboxes`/`_menuCardLaunch`) — clic direct vers l'écran des
   exercices (`data-mode="exercices"`), plus d'écran intermédiaire. Sa
   description ne mentionne plus l'exploration ni l'IA.
5. **Écran des exercices renommé « Ouvertures »** (titre et sous-titre
   seulement — états, identifiants et modules internes inchangés ;
   « Outils Exercices » garde son nom).
6. **Onglets réordonnés** : « Mes lignes », Blancs, Noirs (`_exTab` par
   défaut passe de `"white"` à `"mes-lignes"`) — barre du Drill affichée et
   curseur Variété masqué par défaut sur ce premier onglet, ensuite choix
   conservé comme avant. Couleur de l'onglet actif au tout premier affichage
   (`.ex-tab-btn-active-init`, avant le premier clic réel) corrigée pour
   refléter la couleur de « Mes lignes » (rouge) au lieu de l'ancienne
   couleur de « Blancs » (or), restée par erreur après le changement de
   défaut.
7. Commentaires de code pointant vers `explorer.py` (supprimé) mis à jour
   vers `labo.py` (même garde-fou SystemExit/repli virtuel) dans
   `exercices.py` et `test_issue446_board_connection_survie.py`.

**Observation (hors périmètre, non corrigée)** : sur l'onglet « Mes lignes »
vide, le message d'aide (`app_exercices.js::exRenderMesLignes`) a sa
deuxième ligne (« Placez vos fichiers .pgn dans… ») câblée en dur en
français, jamais traduite en allemand/anglais — bug préexistant, sans
rapport avec cette issue, repéré en prenant les captures d'écran demandées.

Tests Python : `test_issue304_security.py` (assertion mise à jour),
`test_issue446_board_connection_survie.py` (commentaire), tests e2e des
anciens écrans (`test_issue398_board_uniform_size_e2e.py`,
`test_issue523_coord_file_alignment_e2e.py`) adaptés pour retirer la
famille d'écrans « ouvertures » disparue ; `test_issue459_exercices_js_console_e2e.py`
(SCENARIOS) adapté : le scénario "exercices" ouvre directement la carte
« Ouvertures » du menu, plus de scénario "opening_explorer".
