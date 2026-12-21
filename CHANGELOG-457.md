# Changelog — Issue #457

## Découpage d'app.js, étape 0 : point d'accès unique pour les tests, anti-cache, garde d'ordre

### Contexte

`static/app.js` fait ~13 600 lignes ; l'étude #455 a cartographié le fichier et propose de le
découper par écran (un fichier par issue, avec tests). Deux pièges devaient être réglés avant
toute découpe : ~28 tests lisaient `app.js` comme du texte brut (ils casseraient ou deviendraient
aveugles dès qu'une fonction change de fichier) et aucune balise `<script>` d'`app.js`/`i18n.js`
ne portait de numéro de version anti-cache. Cette issue règle les deux, sans rien découper :
`app.js` n'a été modifié nulle part.

### Mécanisme commun pour les tests

- `nicsoft/tests/js_source.py` (nouveau) : `app_scripts_text()` renvoie le texte concaténé de
  tous les fichiers JS propres à l'application (tiers exclus), dans l'ordre exact de leurs
  balises `<script src="...">` dans `templates/index.html` (paramètre `?v=...` ignoré).
  Aujourd'hui `i18n.js` + `app.js` ; un futur fichier JS d'écran ajouté à `index.html` sera pris
  en compte automatiquement, sans toucher ce module ni les tests qui l'utilisent.
- Tous les tests qui lisaient `app.js` directement (`(.../"app.js").read_text(...)`, ~28
  fichiers — `test_issue359_event_handler_guard`, `test_issue303_html_escaping`,
  `test_issue310_css_layout_guard`, `test_issue315/316/317_lichess_corrections`,
  `test_issue368/410/412/413/416_lichess_*`, `test_issue300/301_hh_board_required_ui`,
  `test_issue299_board_absent_ui`, `test_issue401_position_editor`,
  `test_issue383_point2_stream_close`, `test_issue389/390_puzzle_*`,
  `test_issue309_lichess_l2a`, `test_issue323/333_lichess_resume`,
  `test_issue304_security`, `test_issue306/307_lichess*`, `test_issue431_annotations_coherentes`,
  `test_css_extraction_hidden_elements`, `test_retrans_resume_banner_display`,
  `test_issue412_lichess_net_indicator_e2e` — sont migrés vers `app_scripts_text()`. Aucune
  assertion/regex n'a changé : seule la source du texte analysé change.
- Nouveau garde-fou `nicsoft/tests/test_issue457_js_loading_guard.py` : chaque script local
  d'`index.html` existe sur disque ; tout `socket.on`/`socket.once` de premier niveau se trouve
  après `const socket = io();` une fois les scripts concaténés dans l'ordre de chargement ;
  chaque script propre à l'application porte un `?v=...`.

### Anti-cache

- `nicsoft/web/server.py::_static_file_version()` : empreinte sha256 (8 caractères) du contenu
  d'un fichier de `/static`, recalculée seulement si sa date de modification a changé. La route
  `/` passe `app_js_version`/`i18n_js_version` au template.
- `templates/index.html` : `<script src="/static/app.js?v={{ app_js_version }}">` et
  `<script src="/static/i18n.js?v={{ i18n_js_version }}">` — calculé automatiquement, jamais à
  incrémenter à la main.

### Documentation

- `docs/contexte/architecture.md` : règle d'ordre de chargement des fichiers JS, marche à
  suivre pour ajouter un nouveau fichier JS d'écran, obligation de passer par
  `nicsoft.tests.js_source.app_scripts_text()`.
- `TESTS.md` : nouvelle section « Lecture du JS applicatif comme du texte ».

### Suite de tests (`pytest nicsoft/tests -m "not hardware"`, deux exécutions)

- Avant (commit `fe5402b6c914`) : 3129 passed, 91 skipped, 1 deselected, 1 failed
  (`test_issue309_lichess_l2a.py::test_partie_complete_jusqu_au_mat_sans_aucun_moteur` — flake
  connu, listé dans TESTS.md/la tâche, sans lien avec cette issue).
- Après (deux exécutions identiques) : 3135 passed, 91 skipped, 1 deselected, 0 failed.
- Écart expliqué entièrement par : les 3 nouveaux tests de garde
  (`test_issue457_js_loading_guard.py`) + 2 nouvelles instances paramétrées d'un test existant
  (`test_issue296_security_suppressions.py::test_suppressions_securite_bien_formees`, qui
  parcourt tous les `.py` du dépôt — déclenché automatiquement par les 2 nouveaux fichiers
  Python ajoutés) + la disparition du flake ci-dessus.
