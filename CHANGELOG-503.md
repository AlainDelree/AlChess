# Changelog — Issue #503

## Finales, liste des coups : prendre toute la hauteur restante du panneau de droite

### Contexte

L'issue #501 avait rapproché les panneaux de l'échiquier et rendu la carte « Aides »
visible en entier, mais avait fixé la liste des coups (`.finale-moves-list`) à 3rem
(deux lignes environ) au lieu de lui laisser toute la place restante sous la carte
« Aides » — mesuré dans un navigateur sur le code de #501 : 55 px de liste à
1912×958 et 63 px à 2490×1290, pour respectivement 136 px et 335 px inutilisés sous
la carte « Aides ».

### Correctif

- `.finale-moves-list` (`main.css`) passe de `height:3rem` à `flex:1 1 auto;
  min-height:3rem` — 3rem devient un plancher, plus un plafond.
- `.finale-card-jeu` devient elle-même une colonne flex (`display:flex;
  flex-direction:column; flex:1 1 auto; min-height:0`) : seule
  `.finale-moves-list` (dernier enfant) absorbe l'espace disponible ou manquant,
  les autres enfants (boutons, titre, messages, panneaux de résumé) gardent leur
  taille naturelle (`.finale-card-jeu > *:not(.finale-moves-list) {
  flex-shrink:0 }`).
- `.finale-col-right` passe de `max-height:calc(100vh - 5.75rem);
  overflow-y:auto` (sur TOUTE la colonne) à `height:calc(100vh - 5.75rem)` (hauteur
  fixe, sans overflow) — un `flex-grow` à l'intérieur d'un conteneur en
  `max-height` n'a aucun espace libre à distribuer, et un `overflow-y:auto` sur
  toute la colonne aurait masqué « Aides » en cas de dépassement plutôt que de la
  garder visible.
- `.finale-card-aides` passe à `flex-shrink:0` : garde sa taille naturelle,
  ancrée en bas de la colonne, toujours entièrement visible.
- `res-small` (fenêtre étroite, colonne unique) : `.finale-moves-list` et
  `.finale-card-jeu` reviennent explicitement à leur comportement figé d'avant
  cette issue (pas de hauteur imposée, défilement naturel de la page).

Mesuré après correctif (navigateur réel, Playwright, voir captures) : liste de
~195 px à 1912×958, ~393 px à 2490×1290 et ~98 px à 1366×768 en partie libre ;
~153, ~344 et ~61 px en démonstration (navigation en plus dans la carte « jeu ») —
aucun débordement, « Aides » toujours visible en entier, aucun mouvement avec une
liste de 60 coups.

### Tests

Complété `nicsoft/tests/e2e/test_issue498_finale_layout_e2e.py` (section
« Issue #503 ») : la liste dépasse largement son ancien plancher de 3rem aux 3
résolutions imposées, grandit avec la fenêtre, diffère selon l'étape
(démonstration vs partie libre) mais jamais selon le nombre de coups ni le
message affiché, « Aides » reste entièrement visible pendant le résumé de fin de
ligne (liste masquée), et la fenêtre étroite (`res-small`) garde la taille fixe
d'avant cette issue.

### Documentation

`docs/contexte/finales.md` et `docs/contexte/interface.md` mis à jour (règle de
mise en page : faire grandir un bloc dans tout l'espace restant d'une colonne
exige une hauteur FIXE sur le parent, jamais `max-height`).
