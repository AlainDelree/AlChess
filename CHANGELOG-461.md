# Changelog — Issue #461

## test_issue309 (« partie complète jusqu'au mat ») : cause réelle de l'échec systématique, corrigée

### Contexte

`test_issue309_lichess_l2a.py::test_partie_complete_jusqu_au_mat_sans_aucun_moteur` était classé
« instable connu » (échecs occasionnels sous charge, budgets d'attente déjà relevés par #373 et
#427). Depuis les fusions #456/#457, il échouait à quasiment chaque exécution, seul, sur le
même symptôme : « le jeu n'a jamais appliqué le coup IA 'g8f6' » (ou 'b8c6' selon le tirage).

### Reproduction et diagnostic

Lancé seul 10 fois de suite sur le `master` actuel (avant correctif) : 8 échecs sur 10, toujours
~27s (délai d'attente de `game_thread.join`), jamais un vrai blocage mais une désynchronisation
permanente entre le plateau physique simulé par le test et l'état réel du jeu.

Un script de reproduction autonome (hors pytest, mêmes doublons de test) a capturé le journal
dédié de partie (`GameLog`, écrit par défaut dans `logs/lichess/`) au moment précis de l'échec :
la lecture physique du coup adverse en cours de réplication montrait déjà la position du coup
utilisateur SUIVANT, posée par le fil simulateur du test avant même que
`_awaiting_physical_replication` ait été positionné à `True` pour le coup adverse en cours.

Cause : dans `LichessGame._apply_new_moves()` (`nicsoft/modes/lichess/game.py`), chaque coup
adverse déclenchait, ENTRE le `self.board.push(move)` (qui rend `self.board.board_fen()` déjà
à jour) et l'appel à `_start_opponent_replication_wait()` (qui pose `_awaiting_physical_
replication = True` et le FEN cible), une notification (`logger.info`, `send_event`) puis
`_maybe_beep_opponent()` — qui relit **data/config.json à chaque coup adverse**, qu'il y ait
ou non un bip à émettre. Cette lecture disque cède le GIL assez souvent pour qu'un fil
concurrent observant `self.board` (le fil simulateur du test, qui pilote un faux plateau
physique au rythme de ce qu'il observe) voie le coup déjà joué SANS encore voir l'attente de
réplication correspondante — il avance alors sa propre simulation un coup trop tôt, de façon
irréversible pour le reste de la partie.

Confirmé expérimentalement (script de reproduction, 15 essais par mode) :
- comportement normal (avant correctif) : 8/15 passés (53%) ;
- `load_config()` artificiellement ralenti (+50ms) : 0/15 passés (régression accentuée, confirme
  la cause) ;
- `load_config()` remplacé par une valeur fixe sans E/S : 15/15 passés (confirme le correctif).

Aucun défaut de fair-play, aucune cause environnementale pure : c'est un vrai défaut d'ordre des
opérations dans le jeu Lichess (le test n'a fait qu'exposer une fenêtre de course déjà présente
dans le code), avec un effet secondaire réel en production — la lecture disque inutile retardait
aussi l'allumage des LED du coup adverse (posé par `_start_opponent_replication_wait`) à chaque
coup, même quand le bip est désactivé.

### Correction

`_apply_new_moves()` restructuré en deux passes : (1) pousse TOUS les coups du lot sur
`self.board` (aucune E/S), capture `(uci, couleur, san, fen)` par coup appliqué ; (2) fige l'état
faisant foi — `_moves_applied`, horloge du dernier coup, `_human_draw_window_open`/
`_awaiting_piece_reset`, puis `_start_opponent_replication_wait()` pour un coup adverse (pose le
drapeau de réplication ET les LED) ; (3) SEULEMENT ENSUITE, notifie (journal, `send_event`,
`_maybe_beep_opponent()`) pour chaque coup capturé à l'étape 1, dans l'ordre. Comportement
observable inchangé (mêmes événements, même contenu, même ordre entre eux) — seul l'ordre
relatif entre « l'état interne reflète le coup » et « les notifications partent » change,
supprimant la fenêtre de course. Fichier modifié : `nicsoft/modes/lichess/game.py`
(`_apply_new_moves`).

### Vérification

- Test visé seul, 20 fois de suite après correctif : 20/20 passés (c. 2s chacun).
- Script de reproduction (15 essais), comportement normal et avec `load_config()` ralenti : 15/15
  passés dans les deux cas.
- Suite complète `python -m pytest nicsoft/tests -m "not hardware"`, deux fois (priorité basse) :
  - run 1 : 2 failed, 3294 passed, 96 skipped, 1 deselected (892.10s) ;
  - run 2 : 2 failed, 3294 passed, 96 skipped, 1 deselected (688.90s).
  Les 2 échecs (identiques dans les deux suites) sont préexistants et sans rapport avec cette
  tâche : `test_issue369_startup_js_guard.py::test_demarrage_sans_erreur_js_et_overlay_masque`
  (`_exTab is not defined`, écran JS) et `test_rodent.py::test_config_json_contient_defauts_rodent`
  (`data/config.json` local sans les clés Rodent par défaut) — non traités ici (hors périmètre
  de l'issue #461, aucun lien avec Lichess).
- `test_issue309_lichess_l2a.py` n'était pas listé dans `TESTS.md` comme test instable connu :
  rien à y retirer.

### Documentation

`docs/contexte/lichess.md` : nouvelle entrée (#461) documentant la règle d'ordre dans
`_apply_new_moves` (pousser les coups et figer l'état faisant foi avant toute notification),
pour qu'un futur ajout dans cette fonction ne réintroduise pas la fenêtre de course.
