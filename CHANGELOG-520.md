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

## Partie B — Bilan de séance Lichess : bouton « Copier le bilan »

### Mémorisation côté serveur (au moment même où chaque problème se termine)

`PuzzleGame._evaluate_user_move` (`nicsoft/modes/lichess/puzzle_game.py`)
mémorise désormais, en plus de `_fail_point_fen` (déjà existant) : le coup
joué en SAN anglais (`_fail_move_san`, via `san_ep`) et la suite de la
solution à partir de ce point (`_fail_remaining_sans`, nouvel helper
`_solution_sans()`, tolérant comme `_show_solution`). Rien n'est calculé en
plus (pas de nouvel appel Lichess, pas de moteur) : tout provient de données
déjà en mémoire pour le problème en cours.

`_PuzzleSessionTracker.record()` (`nicsoft/core/game_manager_modes/lichess.py`)
capture ces deux champs plus `themes` et `solver_color` dans chaque entrée de
`failed_puzzles`, uniquement après le retour de `game.run()` — donc jamais
pendant qu'un problème est en cours. Vérifié par un test dédié
(`test_result_payload_ne_revele_jamais_les_nouveaux_champs`) que
`_result_payload()`, envoyé pendant la partie, ne contient aucun de ces
champs. Vérifié aussi que boucle physique (`PuzzleGame`) et boucle virtuelle
(`VirtualPuzzleGame`) mémorisent des détails identiques pour un même
scénario (`test_physique_et_virtuel_memorisent_les_memes_details`). Format de
l'historique local des parties inchangé.

### Bouton et texte copié

Nouveau bouton compact « 📋 Copier le bilan » à côté de « ← Retour aux
réglages » sur l'écran de fin de séance (`index.html`,
`.lichess-puzzle-summary-actions` dans `main.css`). `app_lichess_puzzles.js`
construit le texte entièrement côté client à partir des données déjà reçues
pour l'affichage (aucune requête supplémentaire), dans la langue courante, et
le copie via le mécanisme générique existant
(`navigator.clipboard.writeText` + repli `_copyFenFallback`, déjà utilisé
pour « Copier le FEN »). Toute information absente est simplement omise.
14 nouvelles clés i18n ajoutées en fr/en/de ; les lignes de série, compteurs,
durée et variation de cote réutilisent les clés existantes du même écran.

### Tests

Nouveaux tests unitaires (`test_issue520_puzzle_bilan_copie.py`, 5 tests) et
e2e (`test_issue520_lichess_puzzle_bilan_copie_e2e.py`, 4 tests, dont mesure
réelle du bouton à 1912×958, 2490×1290 et 1366×768 en fr et de, avec et sans
problèmes ratés) couvrant : séance sans échec, plusieurs échecs, deux séries
chaînées, variation de cote inconnue, promotion comme coup raté, échec dès le
premier coup et plus loin dans le problème, et absence de fuite d'information
pendant un problème en cours. Écran de bilan ajouté aux `SCENARIOS` de
`test_issue459_exercices_js_console_e2e.py` (requis par l'issue). Les doubles
(`_FakeGame`) de `test_issue387/390/409` ont dû être complétés avec les
nouveaux attributs lus par `record()`.
