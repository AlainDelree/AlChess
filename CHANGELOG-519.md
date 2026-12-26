# Changelog — Issue #519

## Main, Drill : nombre de lignes à côté du bouton, compteurs pendant le Drill, flèche pour remonter

### Contexte

Trois petites frictions pour Alain sur l'écran Exercices/Drill avec de
longues listes de lignes personnelles : le compteur de sélection, trop loin
du bouton « 🎲 Drill » pour être vu ; devoir tout remonter à la main pour
relancer un Drill depuis le bas de la liste ; et, pendant un Drill, aucune
indication de ce qui a déjà été joué/vu.

### 1 — Compteur de sélection juste à côté du bouton Drill

Le compteur « N / M lignes sélectionnées » (`#ex-drill-count`) est déplacé
juste avant le bouton `#ex-drill-btn` dans la barre, et mis en gras/agrandi
pour rester lisible. `flex-wrap: wrap` ajouté à `.ex-drill-bar` pour que la
barre ne déborde jamais à largeur réduite (aucun bouton hors cadre, aucun
texte coupé). Logique de mise à jour inchangée (`exDrillUpdateCount`).

### 2 — Flèche « ↑ » pour remonter en haut de la page

Bouton fixe `#ex-scroll-top-btn`, bas-droite de `#screen-exercices` (les 3
onglets, même écran) — masqué par défaut, affiché dès que `window.scrollY`
dépasse 200px (`_exUpdateScrollTopBtn`), clic = `window.scrollTo({top:0,
behavior:'smooth'})`. Enfant de `#screen-exercices` (jamais visible sur un
autre écran) ; masqué explicitement par-dessus l'overlay « Mes statistiques ».
Ne touche pas au mécanisme existant de restitution du défilement au retour
d'un Drill (issue #497, `_exSavedScrollY`).

### 3 — Compteurs pendant le Drill

Panneau « PROGRESSION » de l'écran d'exercice : « Lignes jouées : N » et
« Lignes vues au moins une fois : M / T (P %) », visibles en permanence
pendant un Drill, à zéro dès le lancement, jamais pour une ligne seule ou le
catalogue.

Calcul côté serveur, propre à la session (`DrillSession
._drill_lines_played/_drill_lines_seen/_drill_total_lines`, jamais lu depuis
l'historique persisté de « Mes statistiques »). Deux nouveaux hooks no-op
sur `ExerciceSession` (même pattern que `_drill_line_source`, issue #491) :
`_on_line_completed`/`_drill_progress`, surchargés sur `DrillSession`.
`_on_line_completed` n'est appelé que depuis `_finalize_line_stats`, au même
point que l'écriture persistée (`ExerciceStats.record_line`) — donc jamais
sur abandon ni passage « non compté » (bouton « Recommencer cette ligne »),
et jamais deux fois pour la même fin de ligne (les deux points d'appel de
`_play_line_loop` partagent ce code). « Continuer avec Stockfish » n'appelle
jamais `_finalize_line_stats` : les compteurs n'en sont jamais affectés.

Snapshot `{played, seen, total}` joint à `exercice_init` (à zéro) et
`exercice_end_of_line` (après chaque fin de ligne comptée) sous la clé
`drill_progress` — absente pour une ligne seule/le catalogue
(`ExerciceSession._drill_progress()` renvoie `None`). Le pourcentage
(arrondi vers le bas, pour n'afficher 100 % que si tout a été vu) est
calculé côté client (`_exUpdateDrillProgress`, app_exercices.js) à partir
des comptes bruts, seule donnée dont la définition devait rester celle du
serveur.

### Choix faits sur un doute

- Le pourcentage « vues » est calculé en JS (`Math.floor`), pas côté
  serveur — seuls les comptes bruts (played/seen/total) viennent du
  serveur, cohérent avec le reste de l'écran (ex. `_exFormatDuree`, déjà
  formaté côté client à partir d'une durée brute du serveur).
- Seuil d'apparition de la flèche : 200px de défilement (arbitraire, non
  spécifié par l'issue) — ajustable sans impact sur le reste si jugé trop
  bas/haut à l'usage.
- La flèche reste un enfant DOM de `#screen-exercices` (masquée avec lui) ;
  masquée EN PLUS explicitement pendant l'overlay « Mes statistiques »
  (`exOpenWeakpoints`/`exCloseWeakpoints`) plutôt que de compter seulement
  sur l'empilement CSS (`z-index`), plus simple à garantir que de bien
  régler les z-index relatifs des deux écrans.

### Tests

- `nicsoft/tests/test_issue519_drill_progress.py` (8 tests, sans
  navigateur) : même ligne terminée deux fois, ligne abandonnée, passage non
  compté, toutes les lignes vues, fin après un coup d'Alain et après un coup
  de l'adversaire, second Drill reparti de zéro, ligne seule sans
  `drill_progress`, « Continuer avec Stockfish » sans effet.
- `nicsoft/tests/e2e/test_issue519_exercices_ui_e2e.py` (11 tests) : position
  du compteur, flèche (absente/visible/clic/absente ailleurs/masquée sous
  l'overlay), rendu des compteurs du Drill (zéro, mise à jour, arrondi vers
  le bas, disparition hors Drill/catalogue).
- `nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py` : nouveau
  scénario `exercices_drill_running` + extension du scénario `exercices`
  existant (défilement/remontée), pour couvrir ces nouveaux états sans
  erreur JS console.
