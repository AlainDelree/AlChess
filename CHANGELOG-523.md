# Changelog — Issue #523

## Retranscription : roque après lecture physique, orientation, Annuler, bouton + bande des lettres a-h (#521)

### Partie A — Lecture de l'échiquier physique

1. **Roque autorisé après une lecture** : `read_physical_board_position()`
   posait systématiquement `- -` (aucun droit de roque), interdisant
   définitivement tout roque dans la partie retranscrite. Nouvelle fonction
   `_compute_castling_rights()` (`modes/retranscription/retranscription.py`) :
   chaque roque (K/Q/k/q) est autorisé séparément dès que le roi ET la tour
   concernée sont présents, de la bonne couleur, sur leur case de départ —
   une tour adverse sur cette case, ou le roi/la tour absent, interdit ce
   roque précis sans toucher aux trois autres. Même fonction pour l'écran
   de configuration et le bouton en cours de partie (inchangé).

2. **Orientation gardée après une lecture en cours de partie** : une lecture
   physique réussie PENDANT la partie remettait toujours l'échiquier à
   l'orientation par défaut, même si Alain l'avait retourné. `app_retranscription.js`
   garde désormais `_rtFlipped` inchangé dans ce cas précis
   (`_retransKeepOrientationNextInit`) — une VRAIE nouvelle retranscription
   garde, elle, son calcul d'orientation habituel.

3. **« Annuler » dans la fenêtre « Qui a le trait sur l'échiquier ? »** : absente
   jusqu'ici (seul un clic Blancs/Noirs lançait la lecture) — ajoutée,
   présente que des coups aient déjà été saisis ou non.

4. **Bouton « Position de l'échiquier physique » recoloré** : manquait la
   classe `.retrans-game-btn-physical` (style déjà présent dans `main.css`,
   jamais posé sur le bouton) — a maintenant le même aspect bleu-gris que
   « Retourner l'échiquier », juste au-dessus.

### Partie B — Bande des lettres a-h décalée vers la gauche

Suite de #501 : deux mécanismes de décalage identifiés, même correction
(`align-self: flex-end` sur `.coord-file`, déjà validée pour
`#screen-finale-playing` depuis #501).

1. `.pos-init-board-col` (`align-items:center`, partagée) centre `.coord-file`
   dans sa rangée coord-rank+échiquier, pas dans l'échiquier seul (~9px de
   décalage à 1912×958) — généralisé en `.pos-init-board-col .coord-file { align-self: flex-end; }`,
   couvre désormais `#screen-pos-init` (mise en place, problèmes Lichess),
   `#screen-lichess-puzzle` et le panneau position de « Nouvelle position »
   des Finales, en plus de `#screen-finale-playing`.
2. `.exr-coord-file`/`.labo-coord-file`/`.expl-play-coord-file` avaient un
   `width:100%` qui ne corrigeait pas le décalage (~18px à 1912×958) —
   remplacé par le même `align-self: flex-end`.

Écrans déjà bons, non touchés : jeu (partie en cours/analyse), retranscription
(structure imbriquée différente, jamais affectée par ce bug).

Mesures (centre de la 1re/8e lettre vs centre attendu de la colonne
correspondante, écart avant → après en px, à 1912×958) :

| Écran | Avant (gauche / droite) | Après |
|---|---|---|
| Jeu (partie en cours) | 0 / 0 (déjà bon) | 0 / 0 |
| Mise en place (puzzle Lichess) | -7 / -11 | 0 / 0 |
| Puzzles Lichess (jeu) | -7 / -11 | 0 / 0 |
| Exercice/Drill | -15 / -3 | 0 / 0 |
| Laboratoire | -16 / -20 | 0 / 0 |
| Finales — Nouvelle position | -7 / -11 | 0 / 0 |
| Finales — jeu | 0 / 0 (déjà bon, #501) | 0 / 0 |
| Retranscription | 0 / 0 (déjà bon) | 0 / 0 |
| Explorateur d'ouvertures | -15 / -3 | 0 / 0 |

(écarts résiduels ≤3px après correction : padding propre de `.coord-file`,
`0 0.125rem`, sans rapport avec le bug — identique sur les écrans toujours
restés bons.) Confirmé identique à 2490×1290 et 1366×768, en fr et en de, et
avec l'échiquier retourné là où l'écran le permet.

Tests : `test_issue523_retrans_castling.py` (droits de roque, les quatre
séparément, roi/tour absents, tour adverse sur la case de la tour, un roque
réellement joué après lecture présent dans le PGN), mises à jour de
`test_issue404_retrans_physical_read.py` (FEN attendu avec `KQkq`) et
`test_issue521_retrans_copy_physical_mid_game_e2e.py` (Annuler présent sans
coup saisi, orientation gardée/normale), nouveau
`test_issue523_coord_file_alignment_e2e.py` (alignement mesuré sur les 9
écrans, à l'endroit et retourné).
