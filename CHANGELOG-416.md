# Changelog — Issue #416

## Lichess : la fenêtre de détails du baromètre réseau se rafraîchit en direct, les vérifications ignorées ne sont plus perdues, et toute fin de partie sonne désormais un triple bip

### Avant

Après avoir ouvert la fenêtre de détails de l'indicateur réseau Lichess (`#lichess-net-pill`) et laissé l'écran de configuration ouvert plus de 20 s (le minuteur périodique de #368/#410), Alain n'a vu apparaître qu'UNE seule mesure dans le résumé copié, alors que plusieurs vérifications auraient dû se succéder. Par ailleurs, la fin d'une partie Lichess (mat, nulle, abandon) ne déclenchait aucun bip dans la plupart des cas — seule la fin provoquée par l'adversaire ou une fin inattendue (#415) en déclenchait un.

### Cause

Deux causes réelles, cumulatives :

1. **Fenêtre jamais rafraîchie** : `lichess_network_indicator_snapshot` n'était envoyé qu'en réponse directe au clic d'ouverture — jamais renvoyé ensuite, même si de nouvelles mesures arrivaient en arrière-plan (`lichess_network_status`, toutes les 20 s). Le résumé copié ne reflétait donc toujours que l'instant de l'ouverture.
2. **Vérification ignorée totalement silencieuse** : `check_lichess_network_status()` (`game_manager_modes/lichess.py`) abandonnait sans rien envoyer au navigateur dès que le verrou non bloquant (`_lichess_network_check_lock`) était déjà pris par une autre vérification en cours. Or à l'entrée sur l'écran de configuration, DEUX vérifications quasi simultanées sont déclenchées (celle d'`alchess.py` au changement de mode, celle d'`app.js` à l'affichage de l'écran) — si celle du navigateur perdait la course, son drapeau `_lichessNetworkCheckPending` n'était jamais remis à `false` (aucun évènement `lichess_network_status` ne revenait pour elle), bloquant alors SILENCIEUSEMENT toute vérification périodique future pour le reste de la session (`_lichessNetworkCheckNow()` s'arrête tant que ce drapeau est vrai). Une mesure réellement lente (3714 ms, cas réel d'Alain) rend cette course nettement plus probable.

### Correctif

**1. Fenêtre de détails vivante (point 0)** — `app.js` : drapeau `_lichessNetModalOpen` posé à l'ouverture (`lichessNetIndicatorOpen`), retiré à la fermeture ; à chaque `lichess_network_status` reçu, si la fenêtre est ouverte, un nouvel instantané est redemandé (`socket.emit("lichess_network_indicator_details")`) et affiché SANS jamais refermer/rouvrir la fenêtre ni lui voler le focus une seconde fois (seule l'ouverture initiale focalise le bouton Fermer). Liste "Dernières vérifications" et ligne de stabilité (point 6) ajoutées dans la fenêtre elle-même (pas seulement dans le résumé copié). Le bouton Copier lit toujours `_lichessNetModalSnapshot` au moment du clic — donc toujours l'état le plus récent affiché.

**2. Vérification ignorée : plus jamais silencieuse (points 1-2-4)** — `check_lichess_network_status()` : sur verrou déjà pris, renvoie désormais l'état CONNU inchangé (`_send_cached_network_status()`, nouveau — ne fabrique jamais de nouvelle mesure) au lieu de ne rien envoyer, ce qui règle le drapeau `_lichessNetworkCheckPending` bloqué côté navigateur identifié ci-dessus. Délai d'abandon dédié pour les vérifications périodiques (`_INDICATOR_CHECK_TIMEOUT_S` = 8 s, passé à `test_token(..., timeout_s=...)`) pour qu'une vérification lente ne bloque pas les suivantes plus que nécessaire. Chaque vérification (réussie ou ignorée) est désormais journalisée (INFO, `niclink.log`, logger `niclink.lichess`) pour auditer la cadence réelle.

**3. Intervalle adaptatif (point 3)** — `app.js` : nouvel intervalle resserré (`LICHESS_NETWORK_CHECK_INTERVAL_FAST_MS` = 10 s) tant que le dernier état connu est "lente" ou pire (`_lichessNetworkMaybeAdjustInterval`, appelé à chaque mesure reçue), retour automatique à l'intervalle normal (20 s) dès que la connexion redevient correcte — jamais de requêtes en rafale. Point d'entrée unique (`_lichessNetworkSetInterval`) pour (re)démarrer la minuterie, qu'il s'agisse de l'entrée sur l'écran ou de cet ajustement.

**4. Plafond de stabilité expliqué (point 6)** — `_stability_cap_info()` (nouveau, `game_manager_modes/lichess.py`) : calcule, SEULEMENT quand le plafond "lente" (#413, `_is_unstable`) change réellement le niveau qui aurait été affiché, une explication avec les chiffres réels de la fenêtre récente (pic/médiane ou nombre d'échecs) — règle et seuils de #413 strictement inchangés. Affichée sous l'état dans la fenêtre de détails et dans le résumé copié ; nouvelles clés i18n fr/en/de (`lichess.net.stabilite_limite_ecart`/`_echecs`).

**5. Triple bip de fin de partie (point 7, demande séparée d'Alain)** — `LichessGame._signal_game_end_beep()` (nouveau, inconditionnel — jamais soumis à la case « Bip quand l'adversaire joue ») appelé une seule fois par `_finalize()` pour TOUTE fin RÉELLE de partie (mat, nulle, abandon, temps — causée par l'adversaire, par l'utilisateur ou ambiguë), sauf si l'utilisateur a lui-même quitté le mode/la partie avant qu'elle soit finie (`_back_menu_requested`). La fin inattendue (#415), qui sonnait un double bip, sonne désormais ce même triple bip (garde sa LED transitoire dédiée `signal_lights(6)`, inchangée).

### Fichiers modifiés

- `nicsoft/core/game_manager_modes/lichess.py` : `_INDICATOR_CHECK_TIMEOUT_S` (nouveau), `_stability_cap_info()` (nouveau), `get_lichess_network_indicator_snapshot()` (ajoute `stability_cap`), `_send_cached_network_status()` (nouveau), `check_lichess_network_status()` (journalisation + délai dédié + réponse sur verrou pris).
- `nicsoft/modes/lichess/game.py` : `_hardware_beep` (généralisé à N bips), `_signal_game_end_beep()` (nouveau), `_finalize()` (branche `else` : bip sur toute fin réelle sauf retour menu demandé), `_signal_unexpected_end()` (double → triple bip, via `_signal_game_end_beep`).
- `nicsoft/web/static/app.js` : minuterie adaptative (`_lichessNetworkSetInterval`/`_lichessNetworkMaybeAdjustInterval`/`LICHESS_NETWORK_CHECK_INTERVAL_FAST_MS`), rafraîchissement en direct de la fenêtre (`_lichessNetModalOpen`, handlers `lichess_network_status`/`lichess_network_indicator_snapshot`), ligne de stabilité et liste d'historique dans la fenêtre (`_lichessNetRenderStabilityCap`/`_lichessNetRenderHistoryList`), résumé copié (ligne de stabilité ajoutée).
- `nicsoft/web/templates/index.html` : `#lichess-net-modal-stability`, `#lichess-net-modal-history`.
- `nicsoft/web/static/css/main.css` : styles associés.
- `nicsoft/web/static/i18n/fr.json`/`en.json`/`de.json` : `lichess.net.stabilite_limite_ecart`/`lichess.net.stabilite_limite_echecs`.
- `nicsoft/tests/test_issue416_lichess_net_live_and_beep.py` (nouveau) : diagnostic/correctif points 1-2-4, plafond de stabilité (point 6), contrôles statiques d'intervalle (point 3), triple bip (point 7).
- `nicsoft/tests/e2e/test_issue416_lichess_net_live_e2e.py` (nouveau) : rafraîchissement en direct de la fenêtre et focus (point 0), intervalle adaptatif (point 3).
- `nicsoft/tests/test_issue368_lichess_network.py`, `test_issue412_lichess_net_indicator.py`, `test_issue413_lichess_net_quality_scale.py` : adaptés au nouveau paramètre `timeout_s` de `test_token()` et à la réponse (au lieu du silence) sur vérification ignorée.
- `nicsoft/tests/test_issue311_lichess_sequencing.py`, `test_issue340_lichess_opponent_signal.py`, `test_issue415_lichess_unclear_end.py` : adaptés au triple bip (anciennement double ou absent).
- `docs/contexte/lichess.md` : règles mises à jour/complétées (fenêtre vivante, vérification ignorée non silencieuse, intervalle adaptatif, plafond expliqué, triple bip généralisé).
