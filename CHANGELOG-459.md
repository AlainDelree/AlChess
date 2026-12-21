# Changelog — Issue #459

## Découpage d'app.js, étape 1 : écran Exercices sorti dans app_exercices.js

### Contexte

Suite de l'étape 0 (#457) : `static/app.js` (~13 600 lignes avant cette étape) se découpe
progressivement en un fichier par écran. Cette étape sort le bloc contigu de l'écran Exercices /
Drill / Mes lignes / Mes points faibles — pur déplacement, aucune modification de contenu.

### Déplacement

- Bloc déplacé : lignes 8586–9964 d'`app.js` (en-tête `// ── Exercices ───` jusqu'au
  `socket.on("exercice_back", ...)` inclus) → 1379 lignes, toutes les fonctions `ex*`/`_ex*` et
  les `let`/`const` associés, tous les `socket.on("exercice_*", ...)`.
- Vérification « pur déplacement » : texte extrait par `sed -n '8586,9964p'` comparé par `diff`
  au contenu d'`app_exercices.js` une fois son en-tête de 7 lignes retiré — `diff` ne rapporte
  aucune différence (identique octet pour octet). Seul ajout : un bref en-tête de fichier
  (commentaire, 7 lignes) au-dessus du contenu déplacé.
- Non déplacé (laissé dans `app.js`, conformément à la consigne) : le dispatcher `data-action`
  (appelle `exSelectTab`/`exLancerDrill`/`exOuvrirAideDrillPriorite` par leur nom global, sans
  dépendance d'ordre — ces appels s'exécutent dans un gestionnaire de clic, jamais au chargement),
  le bloc Virt (`_virtActivateExBoard`/`_virtOnExSquareClick`, qui lit `_exHumanColor` — déclarée
  dans `app_exercices.js` mais seulement utilisée au clic, jamais au chargement), le panier et le
  tronc commun (`socket.on("app_state", ...)`, `socket.on("position_ok"/"position_error", ...)`
  partagés avec d'autres écrans).
- Fonctions en bordure de bloc laissées dans `app.js` (appelées PAR l'écran Exercices mais
  partagées avec d'autres écrans, donc hors périmètre de ce découpage) : `esc`, `sendAction`,
  `playBeep`, `t`/`i18n` — et, dans l'autre sens, le handler `socket.on("position_ok"/
  "position_error", ...)` qui APPELLE `exRenderBoard`/`exSetSyncBtn` (désormais dans
  `app_exercices.js`) selon l'écran visible, laissé dans `app.js` car partagé avec Labo.
- Code exécuté au chargement : aucun cas trouvé où `app.js` utiliserait, au premier niveau et
  avant son exécution, une variable désormais déclarée dans `app_exercices.js` — tous les points
  de contact identifiés (dispatcher `data-action`, `socket.on("app_state"/"position_ok", ...)`,
  `_virtOnExSquareClick`) sont des callbacks exécutés après le chargement complet des deux
  scripts, jamais au parsing.

### Chargement et version anti-cache

- `templates/index.html` : `<script src="/static/app_exercices.js?v={{ app_exercices_js_version }}">`
  ajouté juste après la balise d'`app.js` (qui déclare `const socket = io();`).
- `nicsoft/web/server.py::index()` : nouveau `app_exercices_js_version=_static_file_version("app_exercices.js")`
  passé au template — même mécanisme que `app_js_version`, calculé automatiquement.

### Tests

- Aucun test ajouté depuis #457 (notamment #456, purement backend/Python) ne lisait `app.js`
  directement — rien à migrer vers `app_scripts_text()`.
- Nouveau test e2e réutilisable `nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py` :
  ouvre l'écran Exercices (Menu → Ouvertures → carte Exercices), son onglet ★ Mes lignes, son
  overlay 📉 Mes points faibles (aller-retour socket réel `exercice_bilan_get`/`exercice_bilan_data`),
  puis vérifie qu'aucune erreur JS (`console.error`, `pageerror`/`ReferenceError`) n'a été émise.
  Structuré en table `SCENARIOS` (nom, fonction d'ouverture d'écran, fonction d'ouverture de ses
  onglets) pour ajouter facilement un écran à chaque étape suivante du découpage.
- `test_issue457_js_loading_guard.py` repasse inchangé (garde générique via `js_source.py`).

### Documentation

- `docs/contexte/architecture.md` : liste des fichiers JS de l'application et leur ordre de
  chargement actuel (`i18n.js` → `app.js` → `app_exercices.js`).
- `docs/contexte/exercices.md` : pointeur vers `app_exercices.js` pour le code front de l'écran.

### Suite de tests (`pytest nicsoft/tests -m "not hardware"`, deux exécutions)

- Exécution 1 : 3141 passed, 91 skipped, 1 deselected, 1 failed.
- Exécution 2 : 3141 passed, 91 skipped, 1 deselected, 1 failed.
- Échec identique aux deux exécutions : `test_issue309_lichess_l2a.py::test_partie_complete_jusqu_au_mat_sans_aucun_moteur`
  — relancé seul une 3e fois (toujours en échec, timing sous charge selon le propre commentaire
  du test), instabilité connue listée dans la tâche, sans aucun rapport avec ce découpage
  (chemin Lichess L2A, aucun fichier touché par cette issue).
- Aucune erreur dans la console du navigateur sur l'écran Exercices (vérifié par le nouveau test
  e2e ci-dessus).
