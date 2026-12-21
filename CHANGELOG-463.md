# Changelog — Issue #463

## Découpage d'app.js, étape 3 : écran Outils Exercices sorti dans app_outils.js

### Contexte

Suite de l'étape 2 (#462) : `static/app.js` continue de se découper progressivement en un
fichier par écran. Cette étape sort le bloc contigu de l'écran « Outils Exercices » (import PGN,
conversion SAN→UCI, Outils 1 à 5) — pur déplacement, aucune modification de contenu.

### Déplacement

- Bloc déplacé : lignes 9313–10140 d'`app.js` (en-tête `// ── Outils Exercices ───` jusqu'à la
  fin de `socket.on("outils_wiki_done", ...)` inclus) → 828 lignes : `_outilsPgnFiles`,
  `outilsPgnDrop/FilesSelected`, `_outilsPgnPreviewAll/RenderPreview`, `outilsPgnImport/Clear`,
  `outilsSanToUci` (Outil conversion), `outilsAddAutoId/Reset/Verify/Save` + `_outilsAddContext`
  (Outil 1), `_exploreBook/_exploreMoves` et toutes les fonctions `explore*`/`_explore*`
  (Outil 3, explorateur Polyglot), `_editOuvertures/_editSelected` et `outilsEditFilter/
  Render/Select/Save` (Outil 4), `_ecoResults` et `outilsEcoSearch/ToggleAll/UpdateCount/Import`
  (Outil 2), `outilsWikiUpdate` (Outil 5), et tous les `socket.on("outils_*"/"explore_*", ...)`
  correspondants.
- Vérification « pur déplacement » : reconstruction (réinsertion du bloc retiré dans `app.js`
  actuel, à la ligne de coupe, puis comparaison `diff`/`md5sum` avec `app.js` d'avant
  modification, `git show HEAD:...`) — identique octet pour octet. Seul ajout : un bref en-tête
  de fichier (commentaire, 7 lignes), même forme que #459/#462.
- Non déplacé (laissé dans `app.js`, conformément à la consigne) : le dispatcher `data-action`
  (appelle les fonctions `outils*`/`explore*` par leur nom global, dans des gestionnaires de clic
  exécutés après le chargement complet des scripts), `basketLoadToOutilsPgn`/
  `basketLoadToOutilsUci` (panier, partagés, utilisent `_outilsPgnFiles`/`_outilsPgnPreviewAll` à
  l'exécution — jamais au chargement), l'affichage de l'écran `screen-outils-exercices` dans le
  gestionnaire `app_state` principal, le bloc d'initialisation générique
  (`buildBoard(); renderBoard(...); _setNavControls(false); toggleVirtualMode(false);`)
  immédiatement avant l'ancien emplacement du bloc, le peuplement des sélecteurs de personnalité
  Rodent et `_firstAvailableEngine` ainsi que les gestionnaires `stockfish_status`/`maia_status`/
  `rodent_status`/`rodent_download_*` immédiatement après — tronc commun/Paramètres, pas Outils.
- Fonctions en bordure de bloc laissées dans `app.js` (appelées PAR l'écran Outils mais
  partagées avec d'autres écrans) : `esc`, `t`/`i18n`, `afficherToast`, `socket`.
- Distinction respectée : `explore*` (Outil 3, explorateur Polyglot, déplacé) jamais confondu
  avec `expl*` (écran Opening Explorer, resté dans `app.js` pour une étape ultérieure).

### Code exécuté au chargement — aucune anomalie trouvée

- Recherche statique des lignes à la colonne 0 (top-level) du bloc déplacé : uniquement des
  `let`/`const`/`function` (déclarations, hoistées ou non exécutées avant appel) et des
  `socket.on(...)` (callback différé à l'événement, jamais exécuté à l'enregistrement) — aucune
  exécution immédiate de code qui lirait/appellerait quoi que ce soit d'un fichier chargé après.
- Recherche inverse (app.js → bloc déplacé) : les seules références trouvées hors du bloc sont
  dans le dispatcher `data-action` (exécuté au clic, après chargement complet) et dans
  `basketLoadToOutilsPgn`/`basketLoadToOutilsUci` (callback `socket.once`, exécuté à la
  réception d'un événement, jamais au chargement).
- `_refreshDynamicLabels()` (rappelée via `window.i18nReady`/`DOMContentLoaded`, piège identifié
  en #462 pour la Retranscription) ne contient aucune référence à l'écran Outils — contrairement
  à Retranscription/Exercices, cet écran n'a pas de bloc de re-rendu conditionnel « si l'écran est
  visible » dans cette fonction. Aucun correctif nécessaire pour cette étape.

### Chargement et version anti-cache

- `templates/index.html` : `<script src="/static/app_outils.js?v={{ app_outils_js_version }}">`
  ajouté juste après la balise d'`app_retranscription.js` (ordre : `i18n.js` → `app.js` →
  `app_exercices.js` → `app_retranscription.js` → `app_outils.js`).
- `nicsoft/web/server.py::index()` : nouveau `app_outils_js_version=_static_file_version("app_outils.js")`
  passé au template — même mécanisme que les versions précédentes.

### Tests

- `nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py` : nouvelle entrée `SCENARIOS`
  ("outils") — ouvre Menu → Outils Exercices, visite chaque outil : génération d'ID cliente
  (Outil 1, puis Effacer), conversion SAN→UCI (lecture python-chess pure, puis Effacer),
  liste de livres Polyglot déjà chargée automatiquement à l'entrée (Outil 3, lecture seule),
  filtre d'édition purement client (Outil 4), recherche ECO sur les `eco_*.tsv` locaux
  (Outil 2, jamais l'import), bouton Wikipedia seulement vérifié visible, jamais cliqué
  (Outil 5, vrai réseau). Le catalogue d'ouvertures (`nicsoft/modes/exercices/_catalogue.py`)
  est en réalité `exercices.py`, un fichier source du dépôt (pas une donnée isolée par
  `_build_isolated_alchess_dir`) : aucune action d'écriture (`outils_add_save`,
  `outils_edit_save`, `outils_eco_import`) n'est donc déclenchée par ce scénario. Revient au
  menu, aucun `console.error`/`pageerror`.
- `test_issue457_js_loading_guard.py` / `test_issue369_startup_js_guard.py` : repassent sans
  modification nécessaire (aucun correctif de chargement requis cette fois).

### Documentation

- `docs/contexte/architecture.md` : liste des fichiers JS de l'application et leur ordre de
  chargement actuel (`i18n.js` → `app.js` → `app_exercices.js` → `app_retranscription.js` →
  `app_outils.js`).

### Suite de tests (`pytest nicsoft/tests -m "not hardware"`, deux exécutions, priorité basse)

- Exécution 1 : 3297 passed, 97 skipped, 1 deselected, 0 failed (424.28s).
- Exécution 2 : 3297 passed, 97 skipped, 1 deselected, 0 failed (475.11s).
- Aucune instabilité des tests connus (`test_issue366`, `test_issue412`,
  `test_les_quatre_lanceurs_restent_tous_daemon`, `test_labo_loading_affiche_le_spinner_en_mode_physique`)
  sur les deux exécutions — aucun relancement nécessaire.

### Remarque process (hors périmètre du code)

- Un autre processus `python -m pytest nicsoft/tests -m "not hardware"` (PID 483795, lancé par
  une session tierce, horodatage `21:07:01`) tournait en parallèle dans ce même worktree juste
  après la fin de mes deux exécutions — non lancé par cette tâche, non arrêté (pas le mien).
  Signalé ici par prudence (consigne « un seul lancement lourd à la fois »), sans action de ma
  part au-delà du constat.
