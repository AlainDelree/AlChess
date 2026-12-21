# Changelog — Issue #449

## Drill : priorité aux lignes jamais jouées, aide « ? » et remise à zéro d'une ou plusieurs lignes

### Contexte

L'issue #443 a ajouté la case « Jouer en priorité les lignes ratées » (poids pondéré par la
moyenne mobile des ratés récents). Alain voulait une deuxième règle indépendante : favoriser
les lignes jamais encore jouées, pour voir rapidement toutes les lignes d'un groupe — utile
après l'ajout d'un nouveau groupe ou une remise à zéro des statistiques. Il voulait aussi une
aide en langage simple sur les deux règles, et pouvoir remettre à zéro une seule ligne (pas
seulement tout ou un groupe entier).

### Fonctionnement

- **Case `#ex-drill-priorite-neuves`**, à côté de la case existante — indépendante,
  combinable avec elle, décochée par défaut. Même mécanisme de mémorisation
  (`localStorage niclink_drill_prioritize_new`, jamais côté serveur). Transmise au serveur
  dans l'action `start_drill` (`prioritize_new`).
- **`ExerciceStats.line_ever_played()` (`stats.py`)** : vrai si la ligne a déjà été terminée au
  moins une fois (`record_line`) — jamais sur un simple abandon (même notion que le bilan « Mes
  points faibles », #448). Une ligne remise à zéro (seule ou via son groupe) redevient aussitôt
  « jamais jouée ».
- **`DrillSession._fork_weight` (`exercices.py`)** : la case « lignes jamais jouées » donne un
  score net de 1.0 (pas de moyenne mobile) tant qu'aucune des lignes menées par le coup n'a
  jamais été terminée, 0.0 dès la 1ère fin de ligne. Les deux cases cochées ensemble ne
  s'additionnent pas : le score retenu est le MAX des deux (une ligne neuve pèse alors autant
  qu'une ligne très ratée, jamais plus) — poids final toujours
  `1.0 + score × (_DRILL_PRIORITY_CAP - 1.0)`, `_DRILL_PRIORITY_CAP`/`_DRILL_PRIORITY_DECAY`
  (#443) inchangés.
- **Aide « ? » commune aux deux cases** (`exOuvrirAideDrillPriorite`, même pattern que
  `ouvrirAidePanier` du classeur) : modal informatif i18n (`exercices.drill.aide_*`) qui
  explique en langage simple les deux règles (environ 5 à 6 réussites d'affilée pour que le
  poids d'une ligne ratée redescende à la normale, une ligne neuve favorisée seulement jusqu'à
  sa 1ère partie terminée, et ce qui se passe si les deux cases sont cochées).
- **Remise à zéro par ligne** (`exercice_stats_reset` avec `scope: "line", source: <clé>`,
  bouton par ligne dans « Mes points faibles ») : réutilise `ExerciceStats.reset` avec un
  ensemble à une seule clé — mêmes garanties que la remise à zéro par groupe (déjà en place
  depuis #442/#448, positions partagées conservées si une autre ligne les rend encore
  possibles), `reset_at` global jamais modifié. Confirmation nommant la ligne
  (`exercices.points_faibles.reset_ligne_nom`). Le bouton global « Tout remettre à zéro » et le
  bouton par groupe existants sont inchangés.
- **Date « Depuis le … »** : reste celle du dernier `reset(None)` TOTAL — une remise à zéro
  partielle (ligne ou groupe) ne l'a jamais modifiée (comportement du bouton par groupe depuis
  #442, inchangé ; documenté explicitement pour la remise à zéro par ligne).

### Fichiers modifiés

- `nicsoft/modes/exercices/stats.py` : `ExerciceStats.line_ever_played()`.
- `nicsoft/modes/exercices/exercices.py` : `DrillSession.__init__(prioritize_new=...)`,
  `_pick_book_move()`, `_fork_weight()` (combinaison MAX des deux scores).
- `nicsoft/core/game_manager_modes/exercices.py` : `_run_drill()` lit `config["prioritize_new"]`
  et le transmet à `DrillSession`.
- `nicsoft/web/server.py` : `on_exercice_stats_reset()` accepte `scope: "line"` (+`source`).
- `nicsoft/web/templates/index.html` : 2e case + bouton d'aide « ? » (`.aide-panier-icone`)
  dans `#ex-drill-bar`.
- `nicsoft/web/static/app.js` : persistance localStorage de la 2e case, initialisation
  combinée, transmission dans `exLancerDrill()`, `exOuvrirAideDrillPriorite()`, bouton + modal
  de remise à zéro par ligne dans `_exRenderLigneBilan()`/`exResetLineConfirm()`.
- `nicsoft/web/static/i18n/{fr,en,de}.json` : clés `exercices.drill.priorite_neuves*`,
  `exercices.drill.aide_*`, `exercices.points_faibles.reset_ligne*`.
- `docs/contexte/exercices.md` : mécanisme de la 2e case, combinaison des scores, remise à zéro
  par ligne et traitement de la date « Depuis le … ».

### Tests

- `nicsoft/tests/test_issue449_drill_priorite_neuves.py` (pur + intégration `VirtualBoard`,
  sans navigateur) : `line_ever_played` (faux par défaut, vrai après une ligne terminée,
  refaux après remise à zéro) ; poids maximal pour une ligne jamais jouée puis retour à la
  normale après une partie terminée ; case décochée → tirage égal même pour une ligne neuve ;
  les deux cases cochées → une ligne neuve pèse comme une ligne très ratée (jamais plus) ;
  une ligne abandonnée reste « jamais jouée » ; handler `exercice_stats_reset(scope="line")`
  sans effet sur les autres lignes ; remise à zéro d'une ligne puis d'un groupe entier sans
  jamais toucher une ligne tierce.
- `nicsoft/tests/e2e/test_issue449_drill_priorite_neuves_e2e.py` (1 page/1 session
  Playwright+socket.io partagée avec les autres fichiers e2e, lignes personnelles FACTICES) :
  2e case présente et décochée par défaut, indépendante et persistée séparément, transmission
  des deux préférences dans `start_drill`, aide affichée (titre + contenu i18n), bouton de
  remise à zéro par ligne présent, confirmation nommant la ligne, émission de
  `exercice_stats_reset` avec `scope: "line"` et la bonne `source`. État de base restauré en
  fin de test.
- `nicsoft/tests/e2e/test_issue443_drill_priorite_e2e.py` : locator de
  `test_infobulle_sans_jargon_present` précisé (`label.ex-drill-priority:has(#ex-drill-priorite)`)
  — la classe `.ex-drill-priority` n'est plus unique sur l'écran depuis l'ajout de la 2e case.

Suite complète (`pytest nicsoft/tests -m "not hardware"`) lancée deux fois à priorité basse :
3070 passés, 91 ignorés (marqueurs `slow`/hors-portée), 0 échec, les deux fois.
