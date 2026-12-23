# Changelog — Issue #489

## Finales, étape 3b : montrer le coup qu'il fallait jouer et les coups gagnants mais inutiles

### Contexte

Entrée manquante (constaté par l'issue #490) : le commit de l'issue #489 n'avait jamais été
accompagné d'un `CHANGELOG-489.md`. Ajoutée ici a posteriori, avec celle de l'issue #490.

### Fonctionnalité

Nouvelle case « Montrer le coup que j'aurais dû jouer » (cochée par défaut, entre « Indice » et
« Défenses variées »), jugement du dernier coup d'Alain par `finale_coup_du.py::juger_coup_alain` :

- Position couverte par les tables Syzygy locales : un coup qui dégrade le résultat théorique
  (gagnant → nulle/perte, nulle → perte) est une faute — le bon coup est celui de l'indice. Un
  coup qui garde le gain mais dont la distance corrigée dépasse celle du meilleur de plus de
  `FINALE_SEUIL_GAGNANT_INUTILE_DEMI_COUPS` (6) demi-coups est « gagnant mais inutile ».
- Hors tables : classification existante d'AlChess (`EngineManager.evaluate_move`) —
  imprécision/erreur/gaffe, meilleur coup de la même recherche.
- Jamais le coup joué proposé comme « bon coup » ; en cas de doute, rien.

Calcul en deux temps côté `PartieFinale` (`jouer_coup_alain_seul` affiche le coup d'Alain SANS
jugement, `juger_dernier_coup_alain()` appelé juste après par `_run_finale`) pour ne jamais
retarder l'affichage de son coup ; jeton à usage unique, jamais appliqué si la partie a changé
entre-temps (coup repris, camps inversés). Affichage : case rouge dédiée sur l'échiquier
(`.finale-coup-du`) et parenthèse (avec infobulle) dans la liste des coups.

Corrige au passage une course non testée (rapport de clôture de #487) : `EngineManager.quit()`
pouvait fermer un moteur UCI pendant qu'un appel `play()`/`analyse()` était en vol sur un autre
thread — `quit()` prend désormais les verrous correspondants avant de fermer chaque instance.

### Tests

`nicsoft/tests/test_issue489_finale_coup_du.py` (jugement pur, câblage dans `PartieFinale`,
câblage complet via `_run_finale`/config.json, fermeture du moteur pendant un calcul en cours) ;
`nicsoft/tests/test_issue489_finale_engine_shutdown.py` (verrou de fermeture).

# Changelog — Issue #490

## Finales, correctif du coup manqué : les coups gagnants mais inutiles signalés avec la vraie distance au mat

### Contexte

Suite de #489, testée par Alain (« Roi et pion contre roi, colonne e ») : un coup qui éloigne le
roi pour rien (5. Kc8) n'était pas signalé, alors qu'un autre (6. Kb8, une vraie faute) l'était.
Cause vérifiée avec de vraies tables : la DTZ locale mesure la distance jusqu'au prochain coup de
pion/la prochaine prise, pas jusqu'au mat (DTM) — avec un pion, cette distance reste presque
toujours petite, donc l'écart de seuil (en demi-coups DTZ) n'est presque jamais atteint. Position
`8/3K2k1/8/4P3/8/8/8/8 w` : e6 mate en 19 demi-coups, Kd6 en 21, les autres coups de roi en 23 —
Kc8 perd 2 coups entiers, invisible en DTZ corrigée.

### Correction

- `finale_tablebase.py::distances_dtm_coups(fen, timeout=None)` : vraie distance au mat (DTM, en
  demi-coups, CE COUP COMPRIS — `1 + |dtm_enfant|`, un mat immédiat valant 1) de chaque coup légal
  d'une position, via le service Lichess UNIQUEMENT (les tables Syzygy locales n'ont pas la DTM).
  Délai propre à cet appel, borné à 1s (`config.FINALE_TABLEBASE_DTM_TIMEOUT_S`) ; après un échec
  RÉSEAU (service injoignable/trop lent), aucune nouvelle tentative avant ~1 minute
  (`config.FINALE_TABLEBASE_DTM_PANNE_S`, état de process) — pour ne pas ralentir chaque coup
  d'une partie hors connexion. Une réponse jointe mais sans DTM exploitable ne déclenche pas cette
  pause (ce n'est pas un problème de lenteur réseau).
- `finale_coup_du.py::juger_coup_alain` reçoit un nouveau paramètre optionnel `dtm_fn` (injecté
  par l'appelant, comme `jouer_fn`/`evaluer_coup_fn` — aucun appel réseau direct dans ce module,
  `None` par défaut = comportement strictement inchangé). Quand le coup d'Alain garde un gain déjà
  couvert par les tables locales, et que `dtm_fn` renvoie une distance exploitable pour TOUS les
  coups candidats : signalé si la distance du coup joué dépasse celle du meilleur d'AU MOINS
  `config.FINALE_SEUIL_GAGNANT_INUTILE_DTM_DEMI_COUPS` (4) demi-coups — TOUS les coups se
  comparent alors directement entre eux (coups de pion/prises compris, la vraie DTM n'ayant pas
  l'artefact de la DTZ qui nécessitait une comparaison séparée). Le « bon coup » est celui qui
  mate le plus vite ; à égalité, celui que donnerait l'indice s'il en fait partie. `dtm_fn`
  indisponible, ou distance manquante pour au moins un candidat : repli SILENCIEUX sur la règle
  DTZ locale de #489, jamais combinée, jamais un message d'erreur. Les fautes (gagnant → nulle/
  perte, nulle → perte) restent jugées par les tables locales SEULES, sans jamais attendre le
  réseau — `dtm_fn` n'est consulté QUE pour « gagnant mais inutile ».
- `core/game_manager_modes/finales.py::juger_coup_fn` branche `dtm_fn=finale_tablebase.
  distances_dtm_coups` — seul point de câblage réel ; case « Montrer le coup que j'aurais dû
  jouer » décochée : `juger_coup_fn` renvoie `None` avant même d'atteindre `juger_coup_alain`,
  donc aucune requête.
- Nouveaux réglages `config.py` : `FINALE_SEUIL_GAGNANT_INUTILE_DTM_DEMI_COUPS` (4),
  `FINALE_TABLEBASE_DTM_TIMEOUT_S` (1.0), `FINALE_TABLEBASE_DTM_PANNE_S` (60).
- `docs/contexte/finales.md` mis à jour (règle, source, seuil, repli hors connexion).

### Tests

- `nicsoft/tests/test_issue458_finale_tablebase.py` : `distances_dtm_coups` — coup normal
  (`1 + |dtm|`), mat immédiat (vaut 1 même sans champ dtm), coup sans DTM exploitable omis,
  aucune DTM exploitable → `None` sans déclencher la pause, échec réseau → `None` ET pause (aucune
  nouvelle requête tant qu'elle dure), pause expirée → nouvelle tentative, timeout par défaut et
  personnalisé transmis à `_requete_lichess`. Aucun accès réseau réel (service simulé via
  `patch.object` sur `_requete_lichess`, comme le reste du fichier) ; pause manipulée directement
  (`ft._dtm_panne_jusqua`), jamais un vrai `time.sleep`.
- `nicsoft/tests/test_issue489_finale_coup_du.py` : reproduction des distances du tableau de
  l'issue (e6 jamais signalé, Kd6 sous le seuil, Kc8 signalé avec e6 comme bon coup), égalité de
  vraie distance au mat départagée par l'indice, seuil personnalisé, repli sur la règle locale
  DTZ (`dtm_fn` absent, ou incomplet), `dtm_fn` jamais consulté pour une faute ni hors tables.
  Tous les tests existants (branche #489, sans `dtm_fn`) restent inchangés et passent toujours
  (comportement par défaut strictement préservé).
- `nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py::_open_finales_onglets` (complète
  #489, qui n'avait jamais ajouté cette vérification malgré un test e2e Finales déjà existant) :
  `_FakeEngine.evaluate_move` (core/game_manager_modes/finales.py) classe désormais toujours le
  dernier coup d'Alain « gaffe », avec un autre coup légal comme « bon coup » — vérifie
  l'apparition de la case rouge et de la parenthèse après le coup signalé, leur masquage immédiat
  (purement local) quand la case est décochée, et leur disparition après « Reprendre mon coup ».
  Aucune vraie table Syzygy ni aucun appel réseau réel dans ce test (branche « hors tables »).

### Non vérifié

- Le format exact de la réponse `/standard` de Lichess (présence du champ `dtm` par coup,
  `checkmate`, convention de signe point de vue enfant) n'est pas vérifiable depuis ce dépôt
  (aucun accès réseau réel autorisé en test) — supposé identique à celui déjà utilisé par
  `_info_depuis_lichess_json`/`_meilleur_coup_local` (même service, même module), jamais
  confirmé par un vrai appel.
