# Changelog — Issue #412

## Lichess : indicateur clair de l'état de la connexion internet (couleur + mot), avec fenêtre de détails et bouton « Copier »

### Avant

Alain ne disposait d'aucun indicateur permanent, nuancé et lisible d'un coup d'œil de l'état de sa connexion à Lichess. L'application ne signalait un problème réseau que par un bandeau quand le réseau était franchement absent sur l'écran de configuration Lichess (#368/#375), et, depuis #410, par une vérification ponctuelle avant une recherche d'adversaire, un avertissement de connexion lente, et un bandeau pendant la recherche. Aucun de ces mécanismes ne donnait une vue d'ensemble continue (bonne/lente/instable/hors ligne) ni de détails exploitables à copier pour demander de l'aide.

### Après

- **Mécanisme réutilisé, jamais dupliqué** : les vérifications réseau existantes (`check_lichess_network_status` #368/#375, `_lichess_quick_network_check`/`_seek_network_watchdog` #410) alimentent désormais toutes une même fenêtre glissante en mémoire (`_indicator_history`, 30 mesures maximum, jamais écrite sur disque) via `_indicator_record()` (`nicsoft/core/game_manager_modes/lichess.py`). Aucun appel réseau supplémentaire n'est déclenché par cette issue.
- **État pur et testable** : `compute_network_indicator_state(history)` (fonction pure) déduit un état parmi `good`/`slow`/`unstable`/`offline`/`checking` à partir de la fenêtre récente, avec des seuils en constantes nommées : `_INDICATOR_OFFLINE_CONSECUTIVE_FAILURES` (3 échecs consécutifs → hors ligne), `_INDICATOR_UNSTABLE_MIN_FAILURES`/`_INDICATOR_RECENT_WINDOW` (2 échecs sur les 10 dernières mesures, ou le dernier échec isolé → instable), et le seuil de connexion lente déjà existant de #410 (`_SEEK_SLOW_CONNECTION_THRESHOLD_MS`, jamais dupliqué) pour l'état lent.
- **Indicateur permanent** : pastille `#lichess-net-pill` dans l'en-tête de l'application (`index.html`), visible uniquement sur les écrans `config_lichess` et `lichess_seeking` (jamais pendant une partie en cours — voir "Décisions" ci-dessous), composée d'une couleur ET d'un mot (`common.verification` ou nouvelles clés `lichess.net.etat.*`), jamais la couleur seule. Bouton natif (`<button>`), donc Entrée/Espace l'activent sans gestionnaire clavier dédié. Le navigateur hors ligne (`navigator.onLine`) force l'état "hors ligne" côté client immédiatement, sans attendre une vérification serveur.
- **Fenêtre de détails** : clic (ou Entrée/Espace) sur la pastille → `socket.emit("lichess_network_indicator_details")` → nouveau handler direct `@socketio.on("lichess_network_indicator_details")` (`server.py`, sur le modèle de `lichess_test_connection` : aucune file d'actions, aucun verrou nécessaire, purement en mémoire) → `get_lichess_network_indicator_snapshot()` renvoie état courant, heure et temps de réponse de la dernière vérification, médiane/maximum et nombre d'échecs sur la fenêtre récente, et la version d'AlChess. Fermeture par Échap, clic à l'extérieur, ou bouton « Fermer ». Aucune donnée personnelle (jeton, pseudo Lichess, adresse IP) nulle part dans ce payload.
- **Bouton « Copier »** : place un résumé texte brut daté dans le presse-papiers (heure, état, temps de réponse, médiane/maximum, échecs récents, navigateur, version, et la liste horodatée des dernières vérifications) — même repli que « Copier le PGN » (#408) en cas de refus du presse-papiers (zone de texte visible, contenu déjà sélectionné).
- Journalisation INFO uniquement sur un vrai changement d'état de l'indicateur, jamais à chaque mesure, et jamais de donnée personnelle dedans.
- Contraste ≥4,5:1 vérifié par calcul pour chacun des 5 états (règle de #411).

### Décision : pas d'indicateur pendant une partie en cours

L'issue proposait de l'afficher "si cela ne gêne pas la disposition ni l'échiquier" pendant une partie Lichess — formulation conditionnelle. Aucun sondage périodique n'existe aujourd'hui pendant une partie (#410 ne couvre que l'avant/pendant la recherche d'adversaire) : afficher l'indicateur à ce stade l'aurait figé sur sa dernière valeur connue (potentiellement périmée de plusieurs minutes), ce qui aurait pu induire Alain en erreur plus sûrement qu'une absence d'indicateur. Ajouter un nouveau sondage périodique pendant une partie réelle aurait par ailleurs étendu le périmètre réseau pendant le jeu, contrairement à la consigne de ne rien changer à la logique de jeu. L'indicateur reste donc limité aux écrans `config_lichess`/`lichess_seeking`.

### Non-régression

- `check_lichess_network_status()` émet toujours `available` avec exactement la même sémantique qu'avant (#368/#375) — `state`/`elapsed_ms` sont des champs additifs, jamais un changement de comportement du bandeau `#lichess-network-banner` ni du grisage des contrôles.
- `_seek_network_watchdog` continue d'émettre `lichess_seek_network` UNIQUEMENT au changement réel (comportement #410 inchangé) ; le nouvel évènement `lichess_network_status`, émis à chaque sondage pour l'indicateur, est un évènement distinct qui ne modifie ni la cadence ni le contenu de `lichess_seek_network`.
- Aucune modification de la logique de jeu, des LED, de `driver.py`, ni des vérifications de fair-play Lichess.

### Tests

- `nicsoft/tests/test_issue412_lichess_net_indicator.py` (nouveau, 34 tests) : `compute_network_indicator_state` pour chaque état via des séries simulées (jamais de vrai réseau) ; fenêtre glissante (taille maximale, journalisation uniquement sur changement, aucune donnée personnelle journalisée) ; alimentation partagée par `check_lichess_network_status`/`_lichess_quick_network_check` ; `get_lichess_network_indicator_snapshot` (médiane/maximum/échecs, aucune donnée personnelle) ; réexport façade `game_manager.py` ; handler socketio (jamais d'appel réseau) ; câblage HTML/JS/CSS/i18n ; parité fr/en/de.
- `nicsoft/tests/e2e/test_issue412_lichess_net_indicator_e2e.py` (nouveau, 19 tests) : chaque état affiché avec couleur+mot et contraste ≥4,5:1 calculé ; état "Vérification…" et "hors ligne" forcé par le navigateur ; visibilité limitée aux écrans concernés ; ouverture de la fenêtre par clic ET clavier (Entrée, Espace) ; fermeture par Échap, clic extérieur, bouton Fermer ; contenu de la fenêtre ; bouton Copier (contenu sans donnée personnelle, repli sur refus du presse-papiers comme #408) ; chaque test restaure l'état de base (réseau "bon", fenêtre fermée, retour au menu) à la fin, y compris en cas d'échec.
- `nicsoft/tests/test_issue368_lichess_network.py` : assertions adaptées pour tolérer les nouveaux champs additifs `state`/`elapsed_ms` du payload `lichess_network_status` (toujours `available` vérifié à l'identique).
- `nicsoft/tests/test_issue410_lichess_seek_network.py` : une attente de test basée sur le nombre total d'évènements adaptée pour ne compter que `lichess_seek_network` (le nouvel évènement additif `lichess_network_status`, émis à chaque sondage, faisait sinon sortir la boucle d'attente trop tôt) — comportement vérifié inchangé.
- Suite complète `pytest nicsoft/tests -m "not hardware"` : verte deux fois de suite.

### Fichiers modifiés

- `nicsoft/core/game_manager_modes/lichess.py` (fenêtre glissante, états, snapshot, hooks dans les vérifications existantes)
- `nicsoft/core/game_manager.py` (réexport façade)
- `nicsoft/web/server.py` (nouveau handler `lichess_network_indicator_details`)
- `nicsoft/web/static/app.js` (indicateur, fenêtre de détails, copie)
- `nicsoft/web/templates/index.html` (pastille d'en-tête, fenêtre de détails)
- `nicsoft/web/static/css/main.css` (5 états de la pastille, styles de la fenêtre)
- `nicsoft/web/static/i18n/fr.json`, `en.json`, `de.json` (nouvelles clés)
- `docs/contexte/lichess.md` (note sur l'indicateur, états, seuils)
- `nicsoft/tests/test_issue412_lichess_net_indicator.py` (nouveau)
- `nicsoft/tests/e2e/test_issue412_lichess_net_indicator_e2e.py` (nouveau)
- `nicsoft/tests/test_issue368_lichess_network.py`, `nicsoft/tests/test_issue410_lichess_seek_network.py` (assertions adaptées, non-régression)
