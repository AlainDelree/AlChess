# Changelog — Issue #445

## Erreurs inattendues : inventaire des retours au menu non expliqués et filet de sécurité générique

### Contexte

L'utilisateur subissait des retours au menu principal (ou des blocages) sans explication,
sans savoir s'il s'agissait d'une erreur ou d'un comportement normal. Aucun mécanisme
général n'existait côté page pour une erreur JavaScript imprévue (muette), et le
comportement serveur face à une exception non prévue dans un gestionnaire d'action ou un
fil de jeu n'avait jamais été vérifié.

### Inventaire (diagnostic)

Classement en trois catégories : **expliqué** (message précis déjà affiché, comportement
normal) / **fin de partie normale** (retour menu attendu) / **silencieux ou inexpliqué**.

| Déclencheur | Message existant ? | Classement |
|---|---|---|
| `BackMenuExit`/`ExitNicLink` (retour demandé par l'utilisateur, tous modes) | Aucun nécessaire — action utilisateur | Normal, expliqué par le geste lui-même |
| Fin de partie (mat/pat/nulle/abandon), tous modes | `popup`/`game_over` avec résultat | Normal, expliqué |
| `SystemExit("board connection error")` (driver.py) intercepté par `_run_pedagogique`/`_run_humain`/`_run_lichess*`/`explorer.py` | `board_error` + message précis | Expliqué |
| Déconnexion USB détectée en cours de session (`driver.py`, fil `_fen_reader_thread`) | `board_error`/`board_reconnecting` | Expliqué |
| Déconnexion USB détectée au menu (`alchess.py::_board_menu_watcher`) | `board_error` (`error.board.deconnecte`) | Expliqué |
| Exception générique dans `_run_pedagogique`/`_run_humain` (`except Exception`) | `send_event("popup"/"board_error", ...)` — message non traduit (texte brut de l'exception) mais **affiché** | Expliqué (imprécis mais pas silencieux) — hors périmètre de ce correctif (ne pas toucher un message déjà précis) |
| Exception générique dans `_run_exercice`/`_run_drill` (`except Exception`) | `board_error`, message fixe "Échiquier non détecté." (parfois trompeur si la cause est autre) | Expliqué (message pas toujours exact) — hors périmètre |
| **`labo_session.py::_run_labo_session()` — échec de `_make_labo_session()`** | **Aucun** : `logger.error(...)` puis `return` — le fil meurt, aucun `send_event`, aucun retour au menu | **Silencieux — corrigé par le filet (voir ci-dessous) : au moins journalisé+notifié désormais, écran toujours figé (pas de retour menu — hors périmètre, proposé en suite)** |
| **`labo_session.py::_run_labo_session()` — boucle d'actions (`while web_server._app_state == "labo"`)** | **Aucun try/except englobant** : une exception dans `session.do_best_move()`/`do_engine_play()`/`do_analyse()`/`do_undo()`/`sync_from_physical()` qui s'échapperait de ces méthodes tuerait le fil en silence | **Silencieux — seul fil de jeu sans try/except de haut niveau identifié. Filet `threading.excepthook` (#445) : désormais journalisé + message générique affiché, mais écran toujours figé (pas de retour menu automatique) — proposé en suite** |
| `labo.py::do_best_move()`/`do_analyse()` — exception interne (déjà catchée localement) | `logger.error(...)` seul, **aucun `send_event`** | **Silencieux (échec d'une action ponctuelle, pas un retour menu)** — hors périmètre de ce correctif (modification d'un `except` local précis, cas par cas, voir "Suite proposée") |
| Exception dans un gestionnaire `@socketio.on(...)` (ex. `on_action`, `on_analyser_pgn`, etc.) | **Aucun** avant #445 : `flask_socketio` relève l'exception (`logger=False` implicite → aucune trace), le navigateur ne reçoit rien | **Silencieux — corrigé par #445** (`@socketio.on_error_default`) |
| Exception dans le traitement d'une action du menu (`alchess.py`, boucle `main()`, ex. `gm.start_exercice`, `rename_file`...) | **Aucun** avant #445 : l'exception remonte hors de `main()`, tout le process backend s'arrête (crash complet, pas seulement un retour au menu) | **Silencieux et grave — corrigé par #445** (try/except autour de `_handle_menu_action`) |
| Erreur JS non attrapée / promesse rejetée côté page | **Aucun** avant #445 (ni `window.onerror`, ni `unhandledrejection`) | **Silencieux — corrigé par #445** |
| Perte de connexion socket.io (navigateur ↔ serveur, ex. backend arrêté/planté) | `status-dot`/`status-text` dans l'en-tête (`"Application déconnectée"`) | Expliqué, mais **peu visible** (voir ci-dessous) |

Le chantier dépasse nettement le cadre d'une seule issue pour les deux cas marqués
« hors périmètre » ci-dessus (messages déjà existants mais imprécis/manquants dans des
`except` locaux très nombreux, à traiter au cas par cas) — voir "Suite proposée".

### Visibilité de « Application déconnectée »

L'indicateur existe (`#status-dot` + `#status-text`, en-tête) et change bien de texte/couleur
à la déconnexion socket.io (ex. arrêt du serveur, Ctrl+C, crash). Mais c'est un petit point de
10px + un texte de 0.85rem dans l'en-tête, sans couleur d'alerte (le fond de l'en-tête perd
juste sa teinte verte "connecté" pour redevenir neutre — pas de rouge/orange). Facilement
manqué si l'utilisateur regarde l'échiquier plutôt que l'en-tête. **Non modifié dans cette
issue** (demande explicite) — à reconsidérer dans une suite si le besoin se confirme.

### Filet de sécurité ajouté (sans changer le déroulement normal)

Un seul évènement générique, `"unexpected_error"` (clé i18n `toast.erreur_inattendue`,
fr/en/de), avec 4 points d'ancrage :

- **`server.py::_on_socketio_unexpected_error`** (`@socketio.on_error_default`) : toute
  exception non prévue dans un gestionnaire `@socketio.on(...)` (ex. `on_action`) — trace
  complète consignée (`logger.error(..., exc_info=True)`), `emit("unexpected_error", ...)`
  au client concerné. Avant #445, cette exception était relevée (`raise`) par
  `flask_socketio._handle_event()` sans aucune trace (logger socket.io désactivé par défaut)
  ni réponse au navigateur.
- **`alchess.py::_thread_excepthook`** (`threading.excepthook`) : filet de dernier recours
  pour toute exception qui s'échappe malgré tout d'un fil daemon (ex. la boucle d'actions du
  labo ci-dessus) — `SystemExit` explicitement ignoré (signal de contrôle de flux délibéré du
  driver USB, pas un crash).
- **`alchess.py::_handle_menu_action`** : le dispatch des actions du menu (anciennement en
  ligne dans `main()`) est désormais appelé sous try/except par `main()` — une exception n'y
  arrête plus tout le processus backend (c'était le cas avant #445 : toute exception non
  prévue dans cette boucle terminait le process, pas seulement l'affichage).
- **`app.js`** : `window.addEventListener("error"/"unhandledrejection", ...)` — toast
  générique (`#toast.toast-error`, classe CSS ajoutée), jamais de changement d'écran/état,
  limité en fréquence (8s entre deux toasts) et sans doublons (30s de dédoublonnage par
  signature message+fichier+ligne) ; journalisé côté serveur via `socket.emit("client_error",
  ...)` (`server.py::on_client_error`, message tronqué à 500 caractères — un message/fichier/
  ligne d'erreur JS ne contient ni donnée personnelle ni jeton, ceux-ci n'étant de toute façon
  jamais envoyés au navigateur).

Aucune erreur déjà précise n'a été touchée (règle respectée) ; aucun retour au menu normal
(fin de partie, demande utilisateur) ni l'arrêt volontaire par Ctrl+C ne déclenche ce filet
(vérifié par les tests ci-dessous et par relecture du code).

### Tests ajoutés

- `nicsoft/tests/test_issue445_erreur_inattendue.py` : exception simulée dans le gestionnaire
  `on_action` (`set_app_state` monkeypatché pour lever) — vérifie l'émission de
  `"unexpected_error"`, la trace consignée, et que `_app_state` n'est pas modifié ; un test
  compagnon retire le filet (`default_exception_handler = None`) et vérifie que l'exception se
  propage alors sans trace ni évènement (confirme que le test principal échouerait sans #445).
- `nicsoft/tests/test_issue445_thread_excepthook.py` : `threading.excepthook` consigne et
  notifie pour une exception générique, ignore silencieusement `SystemExit`.
- `nicsoft/tests/e2e/test_issue445_erreur_inattendue_e2e.py` : UNE page Playwright, UNE
  session socket.io (fixture `at_menu` partagée) — erreur JS réellement non attrapée
  (`ReferenceError` asynchrone) et promesse rejetée non gérée affichent le message générique
  sans changer d'écran ; un troisième test vérifie le même comportement pour l'évènement
  serveur `"unexpected_error"`. Vérifié manuellement que les 3 tests échouent si le bloc ajouté
  à `app.js` est retiré (erreur Playwright "aucun listener pour unexpected_error"/timeout sur
  `#toast.show`), puis restauré.

### Fichiers touchés

- `nicsoft/web/server.py` : `@socketio.on_error_default` + `@socketio.on("client_error")`.
- `nicsoft/web/alchess.py` : `threading.excepthook` (`_thread_excepthook`), extraction de
  `_handle_menu_action` (même contenu que l'ancien corps de boucle, juste déplacé dans une
  fonction) + try/except dans `main()`.
- `nicsoft/web/static/app.js` : filet `window.onerror`/`unhandledrejection` + handler
  `socket.on("unexpected_error", ...)`.
- `nicsoft/web/static/css/main.css` : `.toast.toast-error`.
- `nicsoft/web/static/i18n/{fr,en,de}.json` : clé `toast.erreur_inattendue`.
- `docs/contexte/architecture.md` : invariant du filet + pointeur vers cet inventaire +
  gap connu (labo sans retour menu automatique).
- Tests : voir section précédente.

### Suite proposée (hors périmètre de cette issue)

Le diagnostic confirme que le chantier dépasse le cadre d'une seule issue pour les cas
« silencieux » restants qui nécessitent un traitement au cas par cas (pas un filet
générique) :

1. **`game_manager_modes/labo_session.py::_run_labo_session()`** : ajouter un retour au menu
   explicite (avec message) quand la boucle d'actions ou `_make_labo_session()` échoue —
   aujourd'hui l'écran reste figé (expliqué par le filet #445, mais sans reprise possible
   sans recharger la page).
2. **Messages d'erreur non traduits** dans `_run_pedagogique`/`_run_humain`
   (`send_event("popup", {"message": f"Erreur : {e}"})`) : remplacer par une clé i18n (le
   texte brut de l'exception Python n'est jamais traduit, parfois peu clair pour
   l'utilisateur).
3. **Échecs silencieux d'actions ponctuelles du labo** (`do_best_move`, `do_analyse` —
   `logger.error` seul, aucun `send_event`) : décider au cas par cas s'il faut notifier
   l'utilisateur (ex. "⚠ Calcul du meilleur coup impossible") plutôt que de laisser le bouton
   sans effet apparent.
4. **Visibilité de l'indicateur « Application déconnectée »** : évaluer un renforcement visuel
   (couleur d'alerte plus marquée, ou bandeau plus visible) si Alain confirme l'avoir manqué
   en usage réel — non traité ici sur demande explicite de l'issue.
