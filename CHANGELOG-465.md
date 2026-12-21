# Changelog — Issue #465

## Découpage d'app.js, étape 4 : écran Opening Explorer sorti dans app_opening_explorer.js

### Contexte

Suite de l'étape 3 (#463) : `static/app.js` continue de se découper progressivement en un
fichier par écran. Cette étape sort le bloc contigu de l'écran « Opening Explorer » (chat LLM +
TTS, navigation Précédent/Suivant, flèches SVG, échiquier en lecture seule) — pur déplacement,
aucune modification de contenu fonctionnel hors du correctif ciblé du point « piège de
chargement » ci-dessous.

### Déplacement

- Bloc déplacé : lignes 9710–10119 d'`app.js` d'avant modification (en-tête
  `// ── Opening Explorer ───` jusqu'à la fin de `explRenderBoard()`, juste avant l'en-tête
  `// ── Éditeur de position`) → 410 lignes : `_explAtStart/_explEndOfLine/_explFlipped/
  _explFlippedBuilt/_explHasApiKey/_explTtsEnabled`, `explUpdateChatAvailability/
  UpdateTtsToggle/ToggleTts/SetVolume`, le `socket.on("app_state", ...)` de l'écran, `explShowSelect/
  BackToSelect`, `socket.on("explorer_list", ...)`, `explRenderCatalogue/RenderMesLignes/Load/
  ChatSend`, l'écouteur `DOMContentLoaded` du champ de chat, `explNext/Prev/ClearArrows/
  SquareCenter/DrawArrows`, `stripMarkdownForTts/explSpeak/markdownToHtml`, les `socket.on(
  "explorer_explanation"/"explorer_chat_response"/"explorer_tts_fallback"/"explorer_tts_start"/
  "_playing"/"_end", ...)`, `explSetNavDisabled/RenderMovesTable`, `socket.on("explorer_state", ...)`
  et `explBuildBoard/RenderBoard`.
- Vérification « pur déplacement » : reconstruction (réinsertion du bloc retiré dans `app.js`
  actuel, à la ligne de coupe, concaténée avec le reste d'`app.js` actuel) comparée par
  `diff`/`md5sum` à `app.js` d'avant modification (`git show HEAD:...`) — identique octet pour
  octet. Seul ajout : un bref en-tête de fichier (commentaire, 7 lignes), même forme que
  #459/#462/#463.
- Non déplacé (laissé dans `app.js`, conformément à la consigne) : le dispatcher `data-action`
  (appelle `expl_chat_send/expl_nav/expl_toggle_tts/expl_back_to_select` par leur nom global,
  dans des gestionnaires de clic exécutés après le chargement complet des scripts), l'affichage
  de l'écran dans le gestionnaire `app_state` principal, le bloc d'initialisation générique
  immédiatement avant l'ancien emplacement du bloc, et le bloc Paramètres (`socket.on(
  "config_data", ...)`) qui touche `_explHasApiKey`/`_explTtsEnabled`/`explUpdateChatAvailability`/
  `explUpdateTtsToggle` — voir correctif ci-dessous.
- Distinction respectée : `expl*`/`_expl*` (écran Opening Explorer, déplacé) jamais confondu avec
  `explore*`/`_explore*` (Outil 3 Polyglot, déjà déplacé dans `app_outils.js` à #463).

### Piège de chargement (#462) — gestionnaire `config_data` d'`app.js`

- `server.py::on_connect()` émet `app_state` dès la connexion, avec l'état serveur courant. Si
  cet état est `"menu"`, le handler `app_state` d'`app.js` (bloc "menu") réémet aussitôt
  `config_get` — donc potentiellement AVANT que le navigateur ait fini de charger les balises
  `<script>` suivantes (même risque identifié à #462 : les messages socket peuvent être traités
  entre le chargement de deux balises `<script>`). La réponse `config_data` (toujours dans
  `app.js`, bloc Paramètres) écrivait directement `_explHasApiKey`/`_explTtsEnabled` et appelait
  `explUpdateChatAvailability()`/`explUpdateTtsToggle()` — tous définis dans
  `app_opening_explorer.js`, chargé après. `let`/fonctions d'un fichier pas encore exécuté ne
  sont purement et simplement pas déclarés (pas une zone morte temporaire : un script chargé
  après n'a pas encore pu entamer son hoisting) → `ReferenceError` possible, rare, dépendant du
  timing réseau.
- Correctif minimal (`app.js`, ~ligne 9522) : les 6 lignes concernées sont désormais protégées par
  `if (typeof explUpdateChatAvailability === "function") { ... }`. `typeof` sur un nom non encore
  déclaré ne lève jamais (contrairement à le lire/l'assigner directement), et puisque la fonction
  et les variables `_expl*` sont toutes déclarées en tête du même fichier, exécuté de façon
  atomique (un script `<script src>` s'exécute entièrement avant qu'aucun autre JS ne puisse
  s'intercaler), ce test est un indicateur fiable que tout le fichier est déjà chargé. Aucune
  perte d'info dans le cas (rare) où la garde empêche la mise à jour : une entrée réelle sur
  l'écran Opening Explorer réémet déjà son propre `config_get` (`socket.on("app_state")` dans
  `app_opening_explorer.js`), à un moment où ce fichier est nécessairement déjà chargé (l'entrée
  suppose un clic utilisateur, donc un chargement de page terminé).
- Les autres points de contact `expl*` d'`app.js` (dispatcher `data-action`, lignes ~314-324)
  sont exécutés uniquement au clic (après chargement complet) — aucun risque, confirmé sans
  correctif nécessaire.
- Sens inverse vérifié : aucune ligne de premier niveau du bloc déplacé (hors `let`/`function`/
  `socket.on`/l'unique `DOMContentLoaded`) n'appelle quoi que ce soit d'`app.js` qui n'existerait
  pas encore — `app.js` est chargé avant, sans risque.

### Chargement et version anti-cache

- `templates/index.html` : `<script src="/static/app_opening_explorer.js?v={{ app_opening_explorer_js_version }}">`
  ajouté juste après la balise d'`app_outils.js` (ordre : `i18n.js` → `app.js` → `app_exercices.js`
  → `app_retranscription.js` → `app_outils.js` → `app_opening_explorer.js`).
- `nicsoft/web/server.py::index()` : nouveau
  `app_opening_explorer_js_version=_static_file_version("app_opening_explorer.js")` passé au
  template — même mécanisme que les versions précédentes.

### Tests

- `nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py` : nouvelle entrée `SCENARIOS`
  ("opening_explorer") — ouvre Menu → Ouvertures → Opening Explorer, choisit la première ouverture
  du catalogue réel (lecture seule, peu importe laquelle), avance et recule de deux coups
  (`explNext`/`explPrev` appelés directement et attendus individuellement — jamais un clic sur les
  boutons Précédent/Suivant, désactivables selon le nombre réel de coups de l'ouverture, ce qui
  ferait échouer un `.click()` Playwright par timeout d'actionabilité), retourne l'échiquier
  (appel direct à `explBuildBoard()`, aucun bouton dédié sur cet écran, restauré juste après),
  revient à la sélection puis au menu (harnais générique du fichier). Jamais le chat
  (`explChatSend`) ni la synthèse vocale (`explSpeak`/TTS) : aucun appel réel à un LLM ni à un
  service TTS. Les livres Polyglot binaires (`data/books/*.bin`) ne sont pas dans le dépôt
  (déposés manuellement par Alain, absents de cet environnement de test) — sans conséquence :
  `ExplorerSession.load/next_move` rejoue les `init_moves` du catalogue (toujours ≥ 2 par
  ouverture dans les données actuelles) coup par coup, indépendamment du livre
  (`PolyglotSource._entries` avale silencieusement l'absence de fichier et renvoie une liste
  vide) — suffisant pour un aller-retour socket réel sans toucher au réseau ni à un LLM.
- Version intermédiaire corrigée en cours de tâche : un premier essai enchaînait
  `explNext()`/`explNext()`/`explPrev()`/`explPrev()` sans attendre chaque réponse, avec un
  `wait_for_function` final à 5000ms — stable isolément (répété 5×) mais écroulé une fois (`1
  failed`, timeout) dans la suite complète (charge CPU après ~6 min d'exécution continue). Corrigé
  en attendant CHAQUE appel individuellement (`_expl_wait_coup_apres`, budget 8000ms par étape,
  condition bornée — jamais un sleep fixe, voir "Attente d'un état produit par un autre fil" dans
  `docs/contexte/architecture.md`) — stable sur 5 répétitions supplémentaires puis sur les deux
  exécutions complètes ci-dessous.
- `test_issue457_js_loading_guard.py` / `test_issue369_startup_js_guard.py` : repassent sans
  modification nécessaire (générique, prend en compte `app_opening_explorer.js` automatiquement
  via `templates/index.html`).

### Documentation

- `docs/contexte/architecture.md` : liste des fichiers JS de l'application et leur ordre de
  chargement actuel (`i18n.js` → `app.js` → `app_exercices.js` → `app_retranscription.js` →
  `app_outils.js` → `app_opening_explorer.js`), plus le piège de chargement #465 et son correctif
  (nouvelle phrase dans le même point d'architecture que #457/#459/#462/#463).

### Suite de tests (`pytest nicsoft/tests -m "not hardware"`, deux exécutions, priorité basse)

- Exécution 1 : 3298 passed, 97 skipped, 1 deselected, 0 failed (459.65s).
- Exécution 2 : 3298 passed, 97 skipped, 1 deselected, 0 failed (395.81s).
- Aucune instabilité des tests connus (`test_issue366`, `test_issue412`,
  `test_les_quatre_lanceurs_restent_tous_daemon`, `test_labo_loading_affiche_le_spinner_en_mode_physique`)
  sur les deux exécutions — aucun relancement nécessaire.
