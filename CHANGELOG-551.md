# Changelog — Issue #551

## Mes puzzles — mise en page, adversaire proposé à l'import et puzzles « à craindre »

**VERDICT : succès.**

Avant de commencer, vérifié que `master` contient bien la #550 (`06ba2f5 Mes puzzles — bibliothèque personnelle de puzzles (#550)`, suivi du merge CHANGELOG automatique) — confirmé.

### 1. Mise en page (`index.html`, `main.css`)

- **Écran « Puzzles »** : « Puzzles Lichess » et « Mes puzzles » utilisaient deux classes différentes (`.menu-btn.menu-btn-secondary` vs `.btn` avec un style en ligne) — tailles et apparences incohérentes. « Mes puzzles » reprend désormais `.menu-btn.menu-btn-primary` (même largeur/police/rayon que « Puzzles Lichess », couleur rouge « action disponible »). L'état grisé de « Puzzles Lichess » (`disabled`) est inchangé.
- **« Voir » un puzzle** (défaut principal) : la vue s'ajoutait sous tout le reste de l'écran (import/filtre/liste/boutons) au lieu de le remplacer — confirmé par capture d'écran (scroll nécessaire, lettres a-h décalées). Cause de la seconde moitié du défaut : `.pos-init-board-col` (`display:flex`) utilisée seule (pas comme item d'une rangée flex) prend le display EXTÉRIEUR "block" et s'étale sur toute la largeur de son conteneur (48rem) — `.coord-file` (`align-self:flex-end`) se cale alors sous le bord droit de ces 48rem, loin à droite de l'échiquier. Corrigé en : (1) regroupant import/filtre/liste/boutons Ajouter+Importer dans un nouveau bloc `#mes-puzzles-main`, basculé en `display:none` par `mesPuzzlesVoir()`/remis par `mesPuzzlesVoirFermer()` (même filtre conservé, jamais re-rendu) ; (2) enveloppant `.pos-init-board-col` du panneau « Voir » dans un `.finale-np-position-panel` (même motif que l'écran « Nouvelle position », déjà exempté du plafond 48rem par une règle CSS existante). Résultat mesuré : tient sans défiler à 1298×620 dans les deux orientations (Blancs/Noirs), lettres/chiffres bien alignés. Note ajoutée à `docs/contexte/interface.md` (piège réutilisable).
- **Échiquiers de l'ajout/modification** (position posée/importée, « Jouer les coups ») : déjà corrects aux deux orientations (vérifié par capture d'écran) — ces panneaux utilisent déjà `.pos-init-board-col` comme item d'une rangée flex (`.finale-np-position-panel`), jamais seule. Aucun changement nécessaire, seulement vérifié comme demandé.
- **Panneau d'import en lot** : `max-width:none` en ligne le faisait s'étaler sur toute la largeur de la fenêtre. Retiré — reprend `max-width:40rem` de `.finale-np-import-panel`, dans la même colonne centrée que le reste (48rem).
- **Lignes de la liste** : fond bleu nuit (`#16213e`) codé en dur en JS, incohérent avec le reste de l'interface claire. Remplacé par une nouvelle classe `.mp-liste-row` (fond blanc, bordure `#a0b8d0`, même esprit que `.outil-card`) ; couleurs de texte ajustées en conséquence. **Choix assumé** : la liste des parties d'un PGN importé dans le formulaire d'ajout (`#mp-edit-parties-liste`, `.finale-np-partie-row`) garde son fond sombre existant — motif PARTAGÉ avec les écrans Finales (`app_finale_np.js`/`app_finales.js`), hors du périmètre explicite de cette issue (« les lignes de la liste » = la bibliothèque « Mes puzzles », pas cette liste d'import générique).

### 2. Adversaire proposé à l'import (`app_mes_puzzles.js`, `index.html`)

À la sélection d'un fichier ou à la saisie du texte dans le panneau d'import en lot, `_mpProposerAdversaire()` lit tous les en-têtes `White`/`Black` du texte (simple motif `\[(White|Black) "..."\]`, pas une analyse PGN complète — tolère un texte encore incomplet), écarte les noms d'Alain via `_knownUserNames` (déjà alimenté par « Mes noms de joueur », `config_data`, #451/#454 — réutilisé tel quel plutôt que de relire `data/config.json` séparément) et remplit « Adversaire » s'il ne reste qu'un seul nom (comparaison accent/casse normalisée localement, `_mpNormalizeNom`, `NFD` + suppression des diacritiques — `_knownUserNames` lui-même n'est PAS modifié, pour ne rien changer à l'orientation d'échiquier #451). Une saisie manuelle (`oninput` dédié sur le champ) n'est plus jamais écrasée ; rouvrir le panneau d'import (fermer/rouvrir) redémarre une nouvelle « session » où l'auto-remplissage redevient possible. Aucun nom reconnu, ou plusieurs noms restants : champ vidé. Vérifié par script Playwright direct (3 cas : nom unique retenu, saisie manuelle jamais écrasée, deux noms non reconnus → vide) et par le scénario e2e `mes_puzzles` mis à jour.

**Choix assumé** : fonctionnalité appliquée uniquement au panneau d'import EN LOT de l'écran liste (`#mes-puzzles-import-adversaire`), pas au champ « Adversaire » du formulaire d'ajout/modification (`#mp-edit-adversaire`) — ce dernier n'est pas lié à un choix de PGN au même sens (son import PGN sert à choisir une POSITION de départ, pas un adversaire), et l'issue parle explicitement de l'« import » (la fonctionnalité d'import en lot de la #550).

### 3. Import d'un puzzle « Ses coups à craindre » (`puzzles_import.py`)

**Défaut trouvé et corrigé** : `camp_alain_blancs` valait `not board.turn` pour un puzzle « craintes » (au lieu de `board.turn` pour « fautes ») — Alain se voyait donc attribuer la couleur OPPOSÉE à celle au trait, alors que la règle voulue est qu'Alain joue TOUJOURS la couleur au trait (« craintes » = il joue à la place de l'adversaire). Conséquences observées avant correction : un puzzle « craintes » d'un seul coup était toujours refusé (« aucun coup de solution », car son unique coup, de la couleur au trait, ne correspondait jamais à l'ancien `camp_alain` inversé) ; un puzzle plus long avec un nombre PAIR de demi-coups était tronqué à tort (son dernier coup, de la couleur au trait, ne correspondait pas non plus) ; et le `camp_alain` enregistré était systématiquement inversé. Corrigé en une ligne : `camp_alain_blancs = board.turn`, sans dépendre de `type_`, exactement comme l'ajout à la main. **Aucune migration des puzzles « craintes » déjà enregistrés avec la mauvaise couleur** (demandé explicitement) — si des puzzles de ce type existent déjà dans la bibliothèque réelle d'Alain, leur `camp_alain` reste celui, erroné, enregistré avant cette correction ; seule une modification manuelle (ou une ré-importation) les corrigera.

Trois tests existants encodaient ce défaut (ils vérifiaient l'ancien comportement inversé) : réécrits pour vérifier le comportement correct, avec un test supplémentaire couvrant explicitement le cas du puzzle « craintes » d'un seul coup (`test_craintes_un_seul_coup_accepte`). Un test devenu impossible à déclencher par construction après la correction (`aucun coup de solution` ne peut plus survenir via `analyser_partie`, le premier coup de toute solution étant toujours celui de `camp_alain`) a été retiré, remplacé par une note explicative.

**Au passage** (demandé) : une partie avec l'étiquette `FEN` mais sans `SetUp` était refusée comme « sans position de départ » — `chess.pgn.Headers.board()` se fiant déjà uniquement à `FEN`, la condition exigeant `SetUp == "1"` en plus a été retirée.

### Mesures d'écran réelles (Playwright, serveur isolé `ALCHESS_SKIP_BOARD=1 ALCHESS_NO_BROWSER=1`, PID exact, page/session unique)

Mesuré aux 5 résolutions demandées (1298×620, 1366×768, 1805×923, 1912×958, 2490×1290) × fr/de (10 combinaisons), captures des écrans : choix Puzzles, liste (vide et avec un puzzle), accueil/position/« Jouer les coups » de l'ajout, panneau d'import en lot, « Voir » en Blancs ET en Noirs :
- Dans les 10 combinaisons : écran « Puzzles » (boutons identiques/alignés/centrés), import en lot dans la même colonne que le reste, liste en style clair, « Voir » tenant entièrement sans défiler (Blancs et Noirs), lettres/chiffres bien alignés sous/à côté de l'échiquier.
- Aucun débordement horizontal observé en fr ni en de (textes allemands plus longs, boutons compacts à largeur bornée `.menu-btn`/`.btn`).
- Allemand vérifié spécifiquement sur l'écran de choix (« Lichess-Puzzles »/« Meine Puzzles », tient dans `.menu-btn` 18.75rem) et le panneau « Voir » (1298×620, le plus contraint).

### Suite complète (hors matériel, priorité basse, `~/NicLink/venv/bin/python`), lancée DEUX fois

- **Groupe 1 — `nicsoft/tests --ignore=nicsoft/tests/e2e`, `-n 8 --dist loadfile`** :
  - 1ère fois : **3701 passed, 105 skipped** — aucun échec.
  - 2ème fois : **1 failed, 3700 passed, 105 skipped** — échec de `test_issue337_disconnect_shutdown_signal.py::test_timeout_deconnexion_envoie_sigterm_pas_os_exit` (`AttributeError: 'NoneType' object has no attribute 'join'` sur `timer.join(timeout=2)`, `_disconnect_timer` valant `None` — test préexistant, sans rapport avec cette issue, sensible au timing sous `_DISCONNECT_TIMEOUT=0.05` en exécution parallèle). Message complet :
    ```
    def test_timeout_deconnexion_envoie_sigterm_pas_os_exit(monkeypatch):
        monkeypatch.setattr(server, "_DISCONNECT_TIMEOUT", 0.05)
        kill_calls = []
        monkeypatch.setattr(os, "kill", lambda pid, sig: kill_calls.append((pid, sig)))
        exit_calls = []
        monkeypatch.setattr(os, "_exit", lambda code: exit_calls.append(code))

        server.on_disconnect()

        with server._disconnect_timer_lock:
            timer = server._disconnect_timer
    >       timer.join(timeout=2)
            ^^^^^^^^^^
    E       AttributeError: 'NoneType' object has no attribute 'join'

    nicsoft/tests/test_issue337_disconnect_shutdown_signal.py:49: AttributeError
    ```
    Reproduit comme flaky : passe systématiquement seul (`pytest nicsoft/tests/test_issue337_disconnect_shutdown_signal.py` → `2 passed`), confirmant l'absence de lien avec cette issue (fichier jamais touché ici).
- **Groupe 2 — `nicsoft/tests/e2e`, sans parallélisme** :
  - 1ère fois : **917 passed, 1 skipped** en 410 s — aucun échec.
  - 2ème fois : **917 passed, 1 skipped** en 353 s — aucun échec.

### Fichiers touchés

- `nicsoft/modes/puzzles_perso/puzzles_import.py` — fix camp_alain « craintes », fix FEN sans SetUp, docstring à jour.
- `nicsoft/tests/test_issue550_puzzles_import.py` — 3 tests réécrits, 1 nouveau, 1 retiré (devenu inatteignable).
- `nicsoft/web/templates/index.html` — boutons écran choix, regroupement `#mes-puzzles-main`, panneau « Voir » enveloppé, import en lot sans `max-width:none`, nouveaux `oninput` pour l'adversaire proposé.
- `nicsoft/web/static/app_mes_puzzles.js` — toggle `#mes-puzzles-main`/`#mes-puzzles-voir-panel`, style de liste clair, fonctions d'adversaire proposé.
- `nicsoft/web/static/css/main.css` — `.mp-liste-row`.
- `nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py` — scénario `mes_puzzles` existant complété (pas de nouvel `_app_state`, donc pas de nouvelle entrée `SCENARIOS`) : vérifie que « Voir » masque `#mes-puzzles-main`, et que l'adversaire est proposé automatiquement à l'import en lot.
- `docs/contexte/mes_puzzles.md` — règle camp_alain/FEN sans SetUp, `#mes-puzzles-main`/« Voir », adversaire proposé.
- `docs/contexte/interface.md` — piège `.pos-init-board-col` utilisée seule (pas en item flex).

Aucune donnée réelle d'Alain touchée (bibliothèque de test isolée dans un dossier temporaire, jamais `~/NicLink/data/`). Aucun appel réseau, jeton, moteur ni table Syzygy réels. `data/import_chesscoach` jamais lu. Aucun `pkill`/`killall` utilisé — chaque serveur de vérification manuelle arrêté par son PID exact. Pas de push.
