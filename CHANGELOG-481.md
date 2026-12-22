# Changelog — Issue #481

## Finales, étape 2b : écran Finales pour jouer une finale ou un mat de la bibliothèque (mode virtuel)

### Contexte

Portage du mode « Finales » de ChessCoach (voir `docs/contexte/finales.md` et le dossier conceptuel
cité par l'issue). Étape 2a (#466) avait livré `PartieFinale` (règles de fin, 50/75 coups, camps
inversés, hachures) en Python pur, sans aucun branchement. Cette issue câble tout ça à l'écran :
lanceur, `_app_state`, actions/évènements, échiquier virtuel cliquable, écran dédié.

### Ajout

**Serveur** — `nicsoft/core/game_manager_modes/finales.py` (nouveau) : `launch_finales_menu()`
(écran de choix — deux listes Finales/Mats via `finales.get_finales()`, fusion idempotente des mats
fournis jamais branchée jusqu'ici, réglage « Hachures » lu dans `config.json`) et `launch_finale()`
(démarre une partie — refuse et le dit clairement si le mode virtuel n'est pas actif, sans rien
lancer). La partie tourne dans un fil dédié : adversaire = `EngineManager.get_move_full_strength()`
pleine force (`finale_engine_options()`, tables Syzygy) ; coups d'Alain reçus par le chemin virtuel
déjà générique (`virtual_move` → `VirtualBoard.await_move()`, comme
`modes/exercices/exercices.py::_wait_human_move` — rien à ajouter côté serveur pour ça) ; un fil
d'actions dédié traite `finale_reprendre_coup`/`finale_accepter_nulle`/`back_menu` en parallèle de
l'attente du coup, par `kill_switch` (même principe que `_wait_human_move`).

`nicsoft/web/alchess.py` : deux branches (`mode`/`"finales"`, `start_finale`). `nicsoft/web/
server.py` : `"finale_playing"` ajouté à `_ACTIVE_GAME_STATES`, `app_finales_js_version` (comme les
autres fichiers JS d'écran). `nicsoft/core/config_manager.py` : `finales_hachures` (défaut `True`)
dans `DEFAULT_CONFIG` — mémorisé via `config_save`/`config.json`, jamais `localStorage` (le port peut
changer et le réglage serait perdu, #478).

**Écran** — `nicsoft/web/static/app_finales.js` (nouveau, dernier fichier JS chargé, après
`app_lichess_puzzles.js`) : écran de choix (deux listes, clic direct sur une entrée — sans bouton
« Démarrer » — case « Camps inversés » lue au lancement, case « Hachures »), écran de partie
(échiquier avec hachures marquées par la même convention visuelle que les cases en erreur
`sq-error`, liste des coups en SAN anglais, bouton « Reprendre mon coup », fin de partie avec sa
raison, bandeau de la règle des 50 coups affiché une seule fois — proposition de l'ordinateur
acceptable/refusable, simple rappel côté Alain). `nicsoft/web/static/app.js` : entrée minimale dans
`_VIRT_BOARDS` (`finales` — couleur d'Alain au premier clic, comme les exercices) et affichage des
deux écrans dans le gestionnaire `app_state` — tout le reste de la logique vit dans `app_finales.js`.
`nicsoft/web/templates/index.html` : carte « Finales » dans le menu principal (case « Mode virtuel »,
comme Labo/Pédagogique/Exercices), écrans `#screen-finales` et `#screen-finale-playing` (ce dernier
réutilise `.screen-board-layout`/`.pos-init-*`, déjà dimensionnés par `--bd-size`).

### Tests

`nicsoft/tests/test_issue481_finales_wiring.py` (nouveau) : lanceur, refus en mode physique (aucun
moteur ni partie lancés), id introuvable, coup d'Alain + réponse adversaire, « Reprendre mon coup »,
règle des 50 coups (proposition → acceptation côté ordinateur, rappel jamais automatique côté
Alain), réglage « Hachures » (présent/absent de `config.json`). Jamais de vrai Stockfish
(`_build_jouer_fn` substitué). `nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py` :
scénario Finales ajouté à `SCENARIOS` (bibliothèque réduite au socle fourni par le code —
`_SEED_FINALES`/mats fournis, jamais les données personnelles d'Alain — et moteur factice via
`ALCHESS_FINALES_FAKE_ENGINE=1`).

### Documentation

`docs/contexte/finales.md` : section « État du portage » complétée (câblage, écran, réglage),
mention dépassée de `static/finales/` corrigée (n'a jamais existé dans AlChess — le découpage par
écran `app_*.js` en tient lieu). `docs/contexte/architecture.md` : `app_finales.js` ajouté à la liste
des fichiers JS et à leur ordre de chargement (dernier fichier).
