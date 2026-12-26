# Changelog — Issue #520

## Partie A — « Bon coup aussi » (Main, Drill) ne se déclenchait jamais

### Cause

`EngineAnalysisMixin.evaluate_move_loss_vs()` (`nicsoft/engine/engine_analysis.py`,
issue #450) demandait au moteur seulement le score (`info=chess.engine.INFO_SCORE`)
pour chacun des deux coups comparés, mais lisait ensuite `info.get("pv")` pour
savoir à quel coup chaque score correspondait. Sans `INFO_PV`, python-chess ne
fournit jamais cette variante : la boucle ignorait systématiquement les deux
lignes, la fonction renvoyait toujours `None`, et l'appelant
(`ExerciceSession._is_bon_coup_aussi`) retombait silencieusement sur « erreur »
— comportement prévu pour un moteur absent/en échec, jamais pour ce cas.

### Correction

`info=chess.engine.INFO_SCORE | chess.engine.INFO_PV` — seuil (0,3 pion),
limite de temps et repli sur « erreur » inchangés.

### Faux moteur des tests rendu fidèle

`_FakeEngineEval` (`nicsoft/tests/test_issue450_bon_coup_aussi.py`) renvoyait
`pv`/`score` sans condition, quel que soit `info=` demandé — masquant le bug
ci-dessus. Il filtre désormais ces deux clés selon les bits réellement
demandés (comme python-chess) ; avec l'ancien code, 2 des 17 tests du fichier
échouent alors (`test_evaluate_move_loss_vs_calcule_la_perte_en_pions` et
`..._coup_meilleur_que_la_reference_est_negatif`, `perte` attendue au lieu de
`None`).

### Nouveau test d'intégration

`test_drill_bon_coup_aussi_chemin_complet_moteur_fidele` exerce pour la
première fois le chemin complet d'un « bon coup aussi » en Drill à travers le
VRAI `evaluate_move_loss_vs` (plus `_FakeEngineLoss`, qui court-circuitait ce
calcul) : évènement `bon_coup_aussi=True`, coup préparé toujours exigé pour
continuer, ligne comptée « sans faute », et coup listé à part (« bon aussi »)
dans le bilan copié, jamais parmi les erreurs.

### Autres appels moteur vérifiés

Tous les autres appels `self._engine_eval.analyse(..., info=...)` de
`nicsoft/engine/` (`evaluate`, `_evaluate_move_full` côté `root_moves`,
`get_punishment_line`, `get_multipv`) ne lisent que les clés correspondant
aux bits `info=` qu'ils demandent déjà — aucun autre cas identique trouvé.
