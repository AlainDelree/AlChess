# Changelog — Issue #483

## Fermeture automatique d'AlChess à la fermeture de la page (correctif) + fiabilisation du test fair-play 1766

### Contexte

Journal d'Alain, 22/12/2026 : exception non gérée dans le gestionnaire socket.io "disconnect"
(`on_disconnect() takes 0 positional arguments but 1 was given`). Avec Flask-SocketIO 5.6.1 /
python-socketio 5.16.x, une vraie déconnexion transmet toujours un motif au gestionnaire
(`socketio.Server._handle_disconnect` → `_trigger_event('disconnect', ..., reason)`) — l'ancien
`on_disconnect()` sans paramètre levait donc systématiquement un `TypeError`, intercepté en
silence par le filet générique #445 (`@socketio.on_error_default`) : la minuterie de fermeture
automatique n'était alors jamais armée, et AlChess restait ouvert en arrière-plan après fermeture
de la page. Les tests de #337 ne voyaient pas le défaut car ils appellent `on_disconnect()`
directement, sans passer par un vrai paquet socket.io.

### Correctif (`nicsoft/web/server.py`)

- `on_disconnect(reason=None)` accepte désormais le motif transmis (consigné au journal :
  "Navigateur déconnecté (motif : ...)") et reste appelable sans argument (chemin direct existant).
- Nouveau compteur `_connected_pages` (incrémenté par `on_connect`, décrémenté par `on_disconnect`,
  jamais sous 0), protégé par le même verrou `_disconnect_timer_lock` que `_disconnect_timer` — la
  minuterie de fermeture ne s'arme désormais qu'au départ de la **dernière** page connue : fermer un
  onglet pendant qu'un autre reste ouvert ne ferme plus jamais AlChess à tort.
- `_DISCONNECT_TIMEOUT` porté de 5s à 30s — 5s était trop court pour une reconnexion simplement
  lente (réveil de l'ordinateur, redémarrage du navigateur).
- Chemin de sortie (SIGTERM, #337) et verrouillage contre les connexions/déconnexions presque
  simultanées inchangés.
- Vérifié : tous les autres gestionnaires `@socketio.on(...)` du projet reçoivent systématiquement
  un objet `data` envoyé explicitement par `app.js` (`socket.emit(event, {...})`, jamais sans
  argument) — seuls `connect`/`disconnect` sont des événements socket.io internes à convention
  d'appel particulière ; `connect` était déjà protégé par le repli `handler(auth)`/`handler()` de
  Flask-SocketIO. Aucun autre gestionnaire n'avait ce défaut.

### Tests

- `nicsoft/tests/test_issue483_disconnect_close_timer.py` (nouveau) : passe par une vraie
  déconnexion socket.io (`flask_socketio.SocketIO.test_client()`, comme #445) — reproduit le
  `TypeError` d'origine si on revient à l'ancienne signature (vérifié manuellement, test rétabli
  après coup). Couvre : motif consigné, dernière page fermée → minuterie armée → SIGTERM après le
  délai, une page encore ouverte → jamais de fermeture, reconnexion pendant le délai → minuterie
  annulée.
- `nicsoft/tests/test_issue337_disconnect_shutdown_signal.py` : fixture de reset étendue à
  `_connected_pages` (nouvel état de module) pour ne pas contaminer les autres tests.

## Test 1766 fragile (`nicsoft/tests/e2e/test_issue390_puzzle_fairplay_e2e.py`)

### Contexte

Le test cherchait la sous-chaîne "1766" (cote du problème, censée rester masquée pendant la
résolution) dans toute la page rendue — y compris les `?v=<empreinte sha256 tronquée à 8
caractères hexadécimaux>` ajoutés par `server.py::_static_file_version()` sur chaque
`<script src=...>`/`<link href=...>`. Ces empreintes sont des chaînes hexadécimales : "1766" (tous
chiffres valides en hexadécimal) peut y apparaître par pur hasard, faisant échouer le test sans
aucun rapport avec une fuite réelle de la cote.

### Correctif (test seul — aucun code applicatif modifié)

Nouvelle fonction `_contenu_sans_versions_fichiers()` : neutralise uniquement les `?v=<hex>` situés
juste avant le guillemet fermant d'un attribut (motif `\?v=[0-9a-fA-F]+(?=["'])`) — jamais un texte
ou attribut arbitraire de la page. Utilisée à la place de `page.content()` brut dans les deux
assertions concernées. Nouveau test
`test_regex_version_fichier_ignore_son_propre_numero_mais_detecte_une_vraie_fuite` (sans
navigateur) prouvant sur des échantillons synthétiques que le filtre neutralise un "?v=" contenant
"1766" tout en détectant toujours "1766" dans un texte ou un attribut `data-*`.

## Documentation

`docs/contexte/architecture.md` : ligne ajoutée sur la fermeture automatique (dernière page,
30s, cause du défaut #483).
