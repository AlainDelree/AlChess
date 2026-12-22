# Changelog — Issue #487

## Finales, étape 3a : disposition du panneau comme dans ChessCoach, indice et défenses variées

### Contexte

Après #484, Alain voulait retrouver la disposition de ChessCoach (réglages sous la liste des
coups, regroupés sous un titre, chacun avec une courte explication) et deux nouvelles aides :
un indice (coup à jouer) et des défenses variées de l'adversaire. Étape 3 du portage coupée en
deux : cette issue (3a) fait la disposition, l'indice et les défenses variées ; la 3b (plus
tard) fera « Montrer le coup que j'aurais dû jouer » et « gagnant mais inutile ».

### Disposition du panneau (`#screen-finale-playing`)

- Nouvel ordre de haut en bas : titre, messages (réflexion/50 coups/fin de partie), boutons
  (Reprendre/Autre finale/Retour menu), « Coups » (hauteur limitée, défilement interne qui suit
  le dernier coup), « Camps inversés » seul, puis « Aides » (Hachures/Indice/Défenses variées,
  chacune avec une courte explication grisée dessous).
- Indicateur « L'ordinateur réfléchit » : place réservée (CSS `min-height`), pilotée par
  `visibility` (jamais `display`) — n'écarte plus les boutons à chaque coup.
- « Camps inversés » gardé SANS la parenthèse « (je joue la défense) » suggérée par l'issue :
  pas garanti vrai pour toute finale fournie (ex. une future entrée Philidor où Alain défend
  déjà au départ).
- Futur sélecteur « Étape d'entraînement » (étape 4) : emplacement réservé entre « Camps
  inversés » et « Aides », pas encore affiché.

### Indice : coup à jouer (case décochée par défaut)

- Nouveau module `nicsoft/modes/finales/finale_indice.py` (logique pure, même principe que
  `finale_adversaire_varie.py`) : avec les tables Syzygy, le coup le plus rapide si Alain gagne,
  le plus lent s'il perd, un coup qui garde la nulle sinon ; sans les tables, le même moteur
  pleine force que l'adversaire déterministe (jamais un second moteur).
- Calcul en arrière-plan (`_IndiceCoordinator`, `core/game_manager_modes/finales.py`) : jeton de
  génération propre, invalidé à chaque nouvelle position — un calcul encore en cours pour une
  position dépassée (coup joué, coup repris, camps inversés, fin de partie) n'est jamais envoyé
  ni affiché. Active/effet immédiat via l'action dédiée `finale_indice_toggle` ; case décochée :
  aucun calcul, aucun envoi.

### Défenses variées de l'adversaire (case cochée par défaut)

- Branché sur le module existant `finale_adversaire_varie.py`, avec `EngineManager.get_multipv`
  comme source hors tables. `config.json::finales_adversaire_varie` relu frais à chaque coup de
  l'ordinateur (y compris son coup d'ouverture) — jamais mémorisé au lancement. Case décochée, ou
  module sans réponse : repli sur le coup déterministe, comme avant cette issue.

### Réglages et tests

- Deux nouvelles clés `config.json` (`finales_indice`, `finales_adversaire_varie`), mêmes règles
  que `finales_hachures`/`finales_camps_inverses` (#484) : `config_save`, jamais `localStorage`,
  relues fraîches à la reconnexion.
- Garde de test globale (`conftest.py::_guard_no_real_syzygy_tables`) : bloque toute ouverture
  réelle de `chess.syzygy.open_tablebase` pendant la suite de tests, maintenant que l'Adversaire
  varié/l'Indice sondent `syzygy_tables.py` par défaut.
- Nouveaux tests Python (`test_issue487_finales_aides.py`) et extension du scénario e2e Finales
  existant (`test_issue459_exercices_js_console_e2e.py`).
