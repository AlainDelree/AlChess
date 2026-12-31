# Changelog — Issue #555

## Puzzles et menu — onglets identiques, titres du menu centrés, filtres sur une ligne

**VERDICT : succès.**

Avant de commencer, vérifié que `master` contient bien la #554 (`00cac50`) — confirmé (`git log --oneline master`).

### 1. Barre d'onglets identique sur les deux écrans « Puzzles »

`#screen-mes-puzzles` (écran liste) rejoint le groupe `flex:1`/`overflow:hidden` déjà utilisé par `#screen-config-lichess-puzzle` (`main.css`) : même `.cfg-hh-titlebar` (barre d'onglets seule, pleine largeur) et même `.cfg-hh-footer` (bouton « Retour », sorti de la barre) sur les deux écrans — ils ne bougent donc plus en changeant d'onglet. Le contenu de la liste (import, filtres, boutons, puzzles) est dans un `.cfg-hh-scroll` qui défile en interne, jamais la page (`index.html`). `#screen-mes-puzzles-edit` (formulaire d'ajout/modification) n'a volontairement PAS rejoint ce groupe — reste une colonne scrollable ordinaire, comme avant.

Choix simple assumé : « Retour » déplacé dans un pied de page dédié (`.cfg-hh-footer`), même position/structure que sur l'écran Puzzles Lichess, plutôt qu'ailleurs dans le contenu — reste visible et atteignable sans jamais dépendre du contenu de la liste.

### 2. Titres des 4 cartes menu centrés

`.menu-card-head { text-align: center; }` (au lieu de `left`) dans `main.css` — Mode Pédagogique, Laboratoire, Finales, Ouvertures sont désormais centrés comme le bouton « Puzzles » (bouton simple, centré par défaut du navigateur). `.menu-card-foot`/`.menu-card-chk-label` (case « Mode virtuel ») non touchés — classe distincte, inchangée.

### 3. Filtres « Mes puzzles » sur une ligne

Les 3 `<select>` (Adversaire/Type/Couleur), auparavant empilés (chacun avec `max-width:20rem`, occupant la moitié de l'écran), sont désormais regroupés dans `.mp-filtres-row` (flex, 3 colonnes `.mp-filtre-col` égales) — largeur alignée sur celle de la liste des puzzles (`#mes-puzzles-liste`/`.mp-liste`) juste en dessous.

### 4. Dernier onglet mémorisé dans `data/config.json`

Nouvelle clé `puzzles_last_tab` dans `DEFAULT_CONFIG` (`config_manager.py`, défaut `"mes_puzzles"`). Côté client (`app.js`) : `_puzzlesLastTab` (variable module-level) remplace la lecture `localStorage.getItem("niclink_puzzles_last_tab")` ; mise à jour immédiate au clic sur un onglet (`case "puzzles_tab"`) et persistée par `socket.emit("config_save", {puzzles_last_tab: ...})` (mécanisme déjà existant, utilisé tel quel — aucune validation serveur ajoutée, valeur déjà bornée aux deux boutons fixes du DOM). Rechargée à chaque arrivée sur le menu (`socket.on("config_data", ...)`, round-trip déjà déclenché par `config_get` à `state === "menu"`). Comportement inchangé : « Mes puzzles » par défaut au premier passage, ou si l'onglet Lichess est grisé (pas de jeton).

### Tests

`nicsoft/tests/e2e/test_issue554_puzzles_tabs_voir_e2e.py` (fichier déjà dédié à cet écran, complété plutôt que dupliqué — pas de nouvel `_app_state`, donc rien à ajouter aux `SCENARIOS` de `test_issue459_exercices_js_console_e2e.py`) :
- `test_barre_onglets_identique_entre_les_deux_ecrans` : `.cfg-hh-titlebar` de même position ET même taille (bounding box) sur les deux écrans ; un seul bouton « Retour », hors de la barre.
- `test_titres_cartes_menu_centres` : `text-align: center` sur les 4 `.menu-card-head`, `.menu-card-foot .menu-card-chk-label` toujours en `display:flex`.
- `test_filtres_cote_a_cote` : les 3 filtres sur la même ligne (même `y`), largeur de la ligne = largeur de la liste.
- `test_puzzles_last_tab_persiste_cote_serveur` : aller-retour RÉEL `config_save`/`config_get` (le vrai handler `config_data` est détaché pour tout le module, donc écoute ponctuelle `socket.once`), `localStorage` jamais réécrit.
- `test_mesure_ecran_liste` : nouvelle mesure aux 5 résolutions demandées × {fr, de} pour l'écran liste lui-même (captures `/tmp/alchess_issue555_liste_<res>_<langue>.png`), en plus des 3 déjà existantes pour « Voir »/édition position/solution — aucun débordement horizontal, aucun défilement vertical de la page, barre d'onglets/filtres/liste/pied de page tous atteignables.

Remplacé les anciennes vérifications `localStorage` par la variable JS `_puzzlesLastTab` dans les tests #554 déjà existants (mécanisme de mémorisation déplacé, comportement identique).

Mesures effectuées dans un vrai navigateur (Chromium, Playwright) aux 5 résolutions demandées (1298×620, 1366×768, 1805×923, 1912×958, 2490×1290) en fr ET en de, pour l'écran liste — captures regardées une à une (`/tmp/alchess_issue555_liste_*.png`) : barre d'onglets pleine largeur identique dans les deux langues, filtres sur une ligne sans débordement, liste et pied de page « Retour » visibles sans défilement de page aux 5 résolutions, dans les 2 langues. Centrage des titres du menu vérifié de la même façon par une capture manuelle à 1366×768 en fr/en/de (serveur lancé isolément avec `ALCHESS_SKIP_BOARD=1 ALCHESS_NO_BROWSER=1`, `ALCHESS_DIR` temporaire, arrêté par son PID exact puis dossier temporaire supprimé) : les 4 titres (Mode Pédagogique/Laboratoire/Finales/Ouvertures, et leurs traductions) sont bien centrés dans les 3 langues.

### Suite complète (hors matériel, priorité basse, deux groupes, lancée deux fois)

`nicsoft/tests` sans e2e (`-n 8 --dist loadfile`) :
- Run 1 : `1 failed, 3750 passed, 106 skipped` — `test_issue337_disconnect_shutdown_signal.py::test_timeout_deconnexion_envoie_sigterm_pas_os_exit` (`AttributeError: 'NoneType' object has no attribute 'join'` sur `timer.join(timeout=2)`, `_disconnect_timer` jamais démarré — course avec un autre test sous `-n 8`, passe seul : `2 passed in 0.14s`). Sans rapport avec cette issue (aucun fichier touché ici ne concerne `server.py`/les déconnexions).
- Run 2 : `1 error, 3750 passed, 106 skipped` — `ERROR nicsoft/tests/test_issue310_lichess_corrections.py::test_lichess_game_join_est_un_no_op_securise` (`PytestUnhandledThreadExceptionWarning: Exception in thread lichess_beep`, thread daemon d'un AUTRE test laissé actif par l'exécution parallèle, capté par pytest au moment de celui-ci — passe seul : `1 passed in 0.09s`). Sans rapport avec cette issue (aucun fichier touché ici ne concerne le bip Lichess/`game.py`).

Deux flakys préexistants de l'exécution parallèle (`-n 8`), chacun différent d'un run à l'autre, aucun des deux lié aux fichiers modifiés par cette issue — confirmés non reproductibles en exécution isolée.

`nicsoft/tests/e2e` seul (sans parallélisme) :
- Run 1 : `1000 passed, 1 skipped` (8 min 20)
- Run 2 : `1000 passed, 1 skipped` (8 min 17)

### Fichiers de contexte

`docs/contexte/interface.md` : 2 nouvelles entrées (barre d'onglets identique issue #555, titres de cartes centrés issue #555) — déjà indexé dans `CONTEXTE.md` (inchangé, le fichier de domaine suffit). `docs/contexte/mes_puzzles.md` : description de l'ouverture des onglets/du « Retour » mise à jour (barre identique, `puzzles_last_tab` dans `config.json`). `main.css` : commentaire de #554 sur `#screen-mes-puzzles-edit` corrigé (référençait l'ancien bloc CSS partagé avec `#screen-mes-puzzles`, désormais séparés).

py_compile OK sur `config_manager.py`/`server.py` (ce dernier non modifié, vérifié par prudence) et sur le fichier de test modifié.
