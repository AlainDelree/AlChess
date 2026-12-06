# Changelog — Issue #403

## Menu : les cases « Mode virtuel » suivent désormais l'état de l'échiquier (remplace la mémorisation #400)

### Constat initial

#400 avait verrouillé les cases « Mode virtuel » (`.menu-card-chk`, cartes Pédagogique/Laboratoire/Exercices) tant qu'aucun échiquier n'est connecté, avec une règle de mémorisation : à la connexion, la case gardait l'état qu'elle avait avant la déconnexion, sauf si l'utilisateur l'avait explicitement décochée juste avant — ce choix était alors mémorisé et restauré à la connexion suivante. Alain a jugé cette règle trop imprévisible.

### Correction

Nouvelle règle, plus simple : la case SUIT l'état de connexion de l'échiquier. À la connexion ou à la reconnexion, toutes les cases sont décochées et déverrouillées (l'utilisateur peut ensuite les recocher à la main s'il veut jouer en virtuel malgré l'échiquier branché). À la déconnexion, elles sont cochées et verrouillées, comme avant.

`_syncVirtualCheckboxes()` (`app.js`) ne force plus l'état de la case à chaque appel : elle compare l'état de verrouillage (`!_boardOk`) à celui appliqué au dernier appel (`_virtualChkLastLocked`, nouvelle variable de module) et ne force la case QUE lors d'un changement réel (connecté ↔ déconnecté) ou au tout premier appel (qui correspond au premier affichage du menu, `board_ok`/`board_error`/`board_reconnecting` étant toujours émis une fois à la connexion socket.io). Sur un évènement redondant signalant un état déjà connu (ex. `board_ok` alors que l'échiquier était déjà connecté), rien n'est forcé — le choix manuel de l'utilisateur pendant que l'échiquier reste connecté n'est jamais écrasé.

Mécanisme de mémorisation de #400 (`dataset.preLockChecked`/`dataset.locked` posés sur chaque case) entièrement supprimé — remplacé par la seule variable de module `_virtualChkLastLocked`.

Protection côté serveur de #400 (`nicsoft/web/alchess.py` : `virtual` forcé à vrai dès que `web_server._board_status != "ok"` pour "pedagogique"/"labo"/"exercices") et infobulle `menu.mode_virtuel_verrouille` inchangées — aucune modification de logique de jeu, de LED, de détection ni de reconnexion de l'échiquier.

### Tests

`nicsoft/tests/e2e/test_issue400_laboratoire_flip_et_virtuel_verrouille_e2e.py` adapté (partie 2, case « Mode virtuel ») :
- démarrage/état sans échiquier : cases cochées et verrouillées (inchangé) ;
- connexion : cases décochées et modifiables (changé — avant, l'état précédent était restauré) ;
- connexion → déconnexion → reconnexion : la règle s'applique à chaque transition, sans jamais restaurer un choix mémorisé ;
- choix manuel de recocher conservé tant que l'état de connexion ne change pas (nouveau test, évènement `board_ok` redondant) ;
- ancien test de la mémorisation #400 (`test_reconnexion_restaure_le_decochage_explicite_precedent`) retiré, remplacé par les deux tests de transition ci-dessus.

Non-régression vérifiée : `test_issue400_laboratoire_flip_et_virtuel_verrouille_e2e.py` (point 1, retournement labo, et garde-fou serveur, inchangés), `test_issue365_lichess_sans_echiquier_e2e.py`, `test_issue366_regrisage_echiquier_e2e.py`, `test_issue366_puzzle_mode_autobascule_e2e.py`, `test_issue368_lichess_network_e2e.py`.

### Fichiers modifiés

`nicsoft/web/static/app.js` (`_syncVirtualCheckboxes()`) ; `nicsoft/tests/e2e/test_issue400_laboratoire_flip_et_virtuel_verrouille_e2e.py` ; `docs/contexte/interface.md`.
