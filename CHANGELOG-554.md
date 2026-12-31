# Changelog — Issue #554

## Puzzles — onglets (Lichess/Mes puzzles), écran « Voir » retaillé, dernier coup surligné

**VERDICT : succès.**

Avant de commencer, vérifié que `master` contient bien les #552 (`48534e5`) et #553 (`bb6251a`) — confirmé (`git log --oneline master`).

### 1. Onglets au lieu de l'écran de choix intermédiaire

Le bouton de menu « Puzzles » (`data-action="open_puzzles"`, remplace l'ancien `data-action="send_mode"`) appelle `openPuzzlesMenu()` (`app.js`), qui ouvre directement le dernier onglet utilisé (`localStorage.niclink_puzzles_last_tab`, `"mes_puzzles"` par défaut ou si l'onglet Lichess est grisé faute de jeton). L'ancien écran `#screen-puzzles` (deux boutons, dont « Puzzles Lichess » déjà grisé) est supprimé.

Une barre d'onglets (« Puzzles Lichess » / « Mes puzzles », classes `.color-btns`/`.color-btn` déjà existantes — pas de nouveau CSS) est ajoutée en haut de `#screen-mes-puzzles` ET de `#screen-config-lichess-puzzle` (ce dernier gardait son comportement intact, seul son point d'entrée change). Un clic sur un onglet mémorise le choix (`data-action="puzzles_tab"`) et navigue normalement (`sendAction({type:"mode", value})`, inchangé). `_applyLichessPuzzleCardState()` (`app_lichess_puzzles.js`) grise maintenant LES DEUX instances du bouton Lichess (marqueur commun `.puzzles-tab-lichess`). « Retour » des deux écrans ramène au menu principal (`back_menu`, déjà existant côté `#screen-config-lichess-puzzle` ; ajouté côté `#screen-mes-puzzles`, remplaçant l'ancien `mes_puzzles_retour` qui renvoyait vers l'écran de choix disparu).

Choix simple assumé : la mémorisation du dernier onglet est purement côté client (`localStorage`), jamais persistée côté serveur — cohérent avec les autres préférences d'interface du même genre (`niclink_lichess_puzzle_mode`, etc.).

### 2. Écran « Voir » redessiné

Nouvel écran séparé `#screen-mes-puzzles-voir` (`_app_state` `"mes_puzzles_voir"`), remplaçant l'ancien panneau `#mes-puzzles-voir-panel` qui masquait tout le reste de `#screen-mes-puzzles` à sa place. Même échiquier (classe, taille) que les autres écrans de jeu (`.screen-board-layout`, `--bd-size` — plus de taille fixe 20rem), construit avec les mêmes helpers génériques déjà existants (`_buildBoardPosInit`/`_setCoordLabels`), jamais `renderBoardPosInit()` (celui-ci colore les erreurs position physique/cible, sans objet ici — écran en lecture seule). Panneau latéral sobre : nom du puzzle, adversaire, un seul bouton « Retour » vers la liste — aucun onglet, aucun deuxième bouton, conformément à la consigne.

Nouvelles fonctions `mes_puzzles_voir(action)`/`mes_puzzles_voir_retour()` dans `core/game_manager_modes/mes_puzzles.py`, réexportées par la façade `core/game_manager.py` (piège #518). `_mpv_id` (module-level, même principe que `_mp`/`_np`/`_mpj`) retient le puzzle consulté ; `server.py` gagne une branche de reconnexion dédiée (`_app_state == "mes_puzzles_voir"`), comme les autres écrans à état.

**Bug corrigé (vrai bug préexistant depuis #551, signalé dans l'issue)** : revenir sur « Mes puzzles » après avoir consulté « Voir » rouvrait l'ancien panneau resté affiché, au lieu de la liste — `mesPuzzlesRender()` ne réinitialisait jamais sa visibilité. Corrigé « gratuitement » par le passage à un écran séparé : `launch_mes_puzzles()` remet systématiquement `_mpv_id` à `None`, donc revenir sur la liste y retombe toujours.

Les deux échiquiers du formulaire d'ajout/modification (`#mp-edit-position-panel`, saisie de la position, et `#mp-edit-jouer-board-row`, saisie de la solution) sont retaillés de la même façon (`.screen-board-layout` ajoutée à leur classe existante).

**Bug trouvé et corrigé en mesurant les 5 résolutions demandées** : `#screen-mes-puzzles-edit` (écran parent de `#mp-edit-position-panel`) n'est pas, contrairement aux écrans de jeu habituels, en `flex:1`/`overflow:hidden` — c'est une colonne scrollable ordinaire (formulaire potentiellement long). Une fois l'échiquier agrandi, le panneau latéral du formulaire (nom/adversaire/type/contexte/indice/explication/lien/solution) dépassait systématiquement la fenêtre, forçant un défilement de la PAGE entière aux 5 résolutions, y compris la plus grande (2490×1290). Corrigé par un défilement INTERNE dédié à ce panneau (`#mp-edit-position-panel .pos-init-panel { max-height: calc(100vh - 13.5rem); overflow-y: auto; }`), même motif déjà établi pour `#screen-lichess-puzzle`/`#screen-mes-puzzles-jouer` (offset plus grand ici : `#screen-mes-puzzles-edit` ajoute sa propre rangée titre+Retour, absente de ces deux écrans). `#mp-edit-jouer-board-row` n'a pas ce problème (panneau « Coups » bien plus court).

### 3. Réponse de l'adversaire surlignée (séance « Jouer »)

`mes_puzzles_jouer.py` mémorise désormais `_mpj["last_move_uci"]` : le coup d'Alain s'il termine le puzzle (mat ou dernier coup de la solution, pas de réponse derrière), sinon la réponse jouée automatiquement par l'adversaire — transmis (sans condition) par `etat_ecran()`. `_mpjRenderBoard()` (`app_mes_puzzles_jouer.js`) l'affiche avec les classes `last-move-from`/`last-move-to`, exactement comme sur l'écran des puzzles Lichess — jamais `.finale-dernier-coup` (propre aux Finales, exclu explicitement par l'issue). `uciToCoords()` (déjà fournie par `app.js`) remplace l'ancien helper local `_algToCoord`.

### 4. i18n, documentation

Trois clés i18n devenues orphelines par la suppression de l'écran de choix et le renommage du titre de `#screen-config-lichess-puzzle` (`config.titre.lichess_puzzle`, `mes_puzzles.choix.titre`, `mes_puzzles.liste.titre`) retirées simultanément des 3 fichiers (`fr.json`/`en.json`/`de.json`), vérifié par grep qu'aucune n'était encore utilisée ailleurs — parité des 3 fichiers inchangée. `docs/contexte/mes_puzzles.md` et `docs/contexte/interface.md` mis à jour (nouvel état des écrans/onglets, bug corrigé, groupe « taille identique »).

### 5. Tests

- `nicsoft/tests/test_issue550_mes_puzzles_wiring.py` : garde-fou de façade (#518) étendu aux deux nouvelles fonctions ; fixture `_mes_puzzles_isolee` réinitialise désormais `_mpv_id` ; 4 nouveaux tests pour `mes_puzzles_voir`/`mes_puzzles_voir_retour` (puzzle connu, id inconnu retombe sur la liste, retour navigue vers la liste, `_mpv_id` oublié après `launch_mes_puzzles()` — couvre explicitement le bug #554 corrigé).
- `nicsoft/tests/test_issue552_mes_puzzles_jouer.py` : 3 nouveaux tests pour `last_move_uci` (coup final d'Alain surligné, réponse adverse surlignée après un coup correct non final, remis à `None` après « Recommencer »).
- `nicsoft/tests/e2e/test_issue552_mes_puzzles_jouer_e2e.py` : `_open_mes_puzzles` rendu robuste aux deux onglets possibles (session e2e partagée) ; nouveau test `test_reponse_adverse_et_dernier_coup_surlignes` (classes `last-move-from`/`last-move-to` vérifiées sur le DOM réel après un coup intermédiaire puis le coup final).
- `nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py` : `_open_mes_puzzles`/le scénario « Voir » mis à jour pour le nouvel écran séparé ; docstring de module à jour.
- **Nouveau fichier `nicsoft/tests/e2e/test_issue554_puzzles_tabs_voir_e2e.py`** (38 tests) : absence de l'ancien écran de choix, premier passage sur « Mes puzzles », onglet Lichess mémorisé et retrouvé (jeton simulé, jamais réel), repli sur « Mes puzzles » si l'onglet mémorisé est grisé, « Retour » des deux onglets vers le menu, écran « Voir » (même taille d'échiquier que l'écran de jeu de référence via `--bd-size`, panneau sobre, un seul bouton, retour à la liste), et mesures d'écran (5 résolutions × fr/de) pour l'écran « Voir » et les deux panneaux du formulaire.

**Bugs de test trouvés et corrigés en écrivant/exécutant ce nouveau fichier** (jamais visibles en lisant le code seul) :
1. `wait_for_selector("#a, #b", state="visible")` ne garde que le PREMIER nœud dans l'ordre du DOM (`#screen-config-lichess-puzzle` précède `#screen-mes-puzzles` dans `index.html`), pas forcément celui qui devient réellement visible — remplacé par `wait_for_function` vérifiant l'un OU l'autre (corrigé aussi dans `test_issue459_exercices_js_console_e2e.py`, même helper dupliqué).
2. `[data-action="back_menu"]`/`.puzzles-tab-lichess` existent deux fois dans le DOM (un par onglet) : `.first` prenait toujours l'instance de `#screen-config-lichess-puzzle`, visible ou non — scopé explicitement à l'écran actif.
3. Un retour au menu déclenche un aller-retour serveur réel (`config_get`) qui écrase le `_lichessHasToken` simulé par le vrai jeton (absent du serveur de test) — corrigé en détachant le gestionnaire `config_data` réel pour ce module (même procédé que `test_issue366_regrisage_echiquier_e2e.py`).
4. Le panneau d'import de l'écran liste peut avoir été laissé ouvert par un scénario antérieur de la session e2e partagée (`_mpImportOuvert`, état JS local) — même précaution que `_importer_puzzle` de #552 (ouvrir seulement s'il est fermé).

### Résultats des 4 exécutions demandées

- `nicsoft/tests` hors e2e, `-n 8 --dist loadfile`, deux fois : **3752 passed, 106 skipped** (70,02 s), puis **3752 passed, 106 skipped** (66,74 s).
- `nicsoft/tests/e2e` seul, sans parallélisme, deux fois : **986 passed, 1 skipped** (479,54 s), puis **986 passed, 1 skipped** (410,83 s).

Aucun échec dans aucune des 4 exécutions — rien à rapporter en détail d'échec.

### Mesures d'écran (captures dans `/tmp`, inspectées visuellement)

5 résolutions (1298×620, 1366×768, 1805×923, 1912×958, 2490×1290) × fr/de, pour l'écran « Voir » (nom/adversaire volontairement longs) et les deux panneaux du formulaire (position posée, solution en cours de saisie) — jamais de débordement horizontal, jamais de défilement de la PAGE (seul le panneau latéral du formulaire défile en interne, cf. bug corrigé au point 2), échiquier toujours entièrement dans la fenêtre, boutons toujours atteignables. Vérifié aussi visuellement (captures PNG) : l'écran « Voir » et le formulaire ressemblent exactement à la maquette demandée (grand échiquier + panneau contextuel sobre).

### Choix de simplicité (comme demandé en cas de doute)

- Mémorisation du dernier onglet : `localStorage` côté client uniquement, jamais persisté serveur.
- Panneau « Voir » : aller-retour serveur classique (comme les autres écrans de jeu), plutôt qu'un rendu purement client — profite gratuitement du mécanisme de reconnexion déjà existant et élimine la classe de bug signalée.
- Panneau « Voir » : seuls nom + adversaire affichés (ni type, ni contexte, ni indice) — c'est tout ce que demande l'issue, rien ajouté au-delà.
- Offsets `--bd-vh-offset`/`max-height` des nouveaux/modifiés panneaux : valeurs mesurées empiriquement aux 5 résolutions demandées (jamais une estimation non vérifiée restée telle quelle).

Aucun suivi GitHub nécessaire — aucun comportement laissé de côté par rapport à la demande.
