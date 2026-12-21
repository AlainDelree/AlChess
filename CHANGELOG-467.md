# Changelog — Issue #467

## Découpage d'app.js, étape transversale : connexion socket.io différée à DOMContentLoaded

### Contexte

Le découpage d'`app.js` en un fichier par écran (#459, #462, #463, #465) a fait réapparaître
deux fois le même piège : `socket.io` se connectait dès l'exécution d'`app.js`, avant que les
fichiers `app_*.js` suivants (chargés après lui dans `index.html`) n'aient fini de s'exécuter.
Le serveur émet `app_state` dès la connexion (`server.py::on_connect`), dont le gestionnaire
JS peut réémettre `config_get` — la réponse pouvait alors arriver entre deux balises
`<script>` et toucher une fonction/variable pas encore déclarée (`ReferenceError`, dépend du
timing réseau). #465 avait contourné un cas avec une garde `typeof`.

### Correctif

- `static/app.js` : `const socket = io();` → `const socket = io({ autoConnect: false });` +
  `document.addEventListener("DOMContentLoaded", () => socket.connect());`, juste à côté
  (même emplacement qu'avant). Tous les `socket.on(...)` de tous les fichiers s'enregistrent
  normalement avant cette connexion ; les `emit` éventuels avant connexion restent mis en
  file par le client (comportement socket.io par défaut, inchangé). Aucun changement côté
  serveur ; reconnexion automatique après coupure inchangée (comportement par défaut du
  client, non affecté par `autoConnect`).
- Contournement #465 retiré : la garde `typeof explUpdateChatAvailability === "function"`
  dans le gestionnaire `socket.on("config_data")` est devenue inutile (la connexion, donc
  toute réponse serveur, ne peut plus survenir avant `DOMContentLoaded`, qui garantit tous les
  scripts synchrones déjà exécutés) — retirée, code exécuté inconditionnellement.
- Recherche d'autres contournements du même genre (`typeof ... === "function"` dans `app.js`
  et les `app_*.js`) : aucun autre trouvé. Le correctif #462 (`_refreshDynamicLabels` différé
  via `window.i18nReady` puis `DOMContentLoaded`) est resté intact : il répond à un problème
  d'ordre i18n/réseau différent, indépendant du socket.
- `docs/contexte/architecture.md` : paragraphe « Découpe d'app.js par écran » mis à jour —
  le piège #465 est corrigé à la source, nouvelle règle documentée (connexion socket différée
  à DOMContentLoaded, un gestionnaire `socket.on` peut donc utiliser n'importe quelle fonction
  de n'importe quel `app_*.js`).
- `nicsoft/tests/test_issue457_js_loading_guard.py` : deux tests de garde ajoutés —
  `test_socket_n_est_pas_connecte_automatiquement_a_sa_creation` (vérifie `autoConnect: false`
  sur `io(...)`) et `test_socket_connect_est_lance_sur_dom_content_loaded` (vérifie
  `socket.connect()` dans un gestionnaire `DOMContentLoaded`). Les tests existants du fichier
  n'ont pas eu besoin d'être adaptés (leurs regex sur `const socket = io\(` matchent toujours
  avec l'argument d'options ajouté).

### Vérifications

- Aucun code ne lisait `socket.connected`/`socket.id` avant `DOMContentLoaded` (recherché,
  rien trouvé) : pas d'autre point d'attention de ce côté.
- `test_issue369_startup_js_guard.py` (e2e) : passe toujours — overlay de démarrage masqué,
  aucune erreur JS.
- `test_issue459_exercices_js_console_e2e.py` (e2e, 4 scénarios : exercices, retranscription,
  outils, opening_explorer) : 3 lancements consécutifs, tous verts, aucune erreur console.
- Suite complète (`pytest nicsoft/tests -m "not hardware"`) : 2 lancements, chacun
  **3443 passed, 102 skipped, 1 deselected**, aucun échec, aucune instabilité observée (pas eu
  besoin de relancer individuellement test_issue366/test_issue412/
  test_les_quatre_lanceurs_restent_tous_daemon/test_labo_loading_affiche_le_spinner_en_mode_physique).
