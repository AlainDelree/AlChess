# Changelog — Issue #398

## Interface : taille d'échiquier uniforme, remplissage de la hauteur et centrage (retouche de #397)

Après #397 (mise à l'échelle continue), l'interface restait incohérente sur un grand écran (page ~2480×1290) : échiquier ~820-900px en partie libre/analyse/Lichess, ~620px au laboratoire, ~575px en retranscription/ouvertures — tous plafonnés bien en-dessous de la hauteur réellement disponible (~1027px) — mal centré (panneau collé au bord droit de la page avec un grand vide avant l'échiquier sur l'écran des problèmes Lichess), et vertical-centré au laboratoire (vide au-dessus de l'échiquier).

### Causes identifiées

1. **Plafonds (`--bd-max`) très inégaux et trop bas par écran** : `41.25rem` (partie/analyse/Lichess/mise en place) vs `31.25rem` (labo) vs `28.75rem` (retranscription/ouvertures/exercices) — chacun bien en-dessous de la hauteur disponible sur un grand écran, donc jamais héritée malgré #397.
2. **`.screen-board-layout` (mise en place, problème/attente Lichess) basculait en `display:flex` côté JS (`index.html::socket.on("app_state")`) alors que son CSS ne définissait qu'un `grid-template-columns`**, donc jamais appliqué — sa colonne gauche vide (`<div></div>`, pensée comme repère de centrage pour une grille) n'avait aucune largeur réelle sous flex : le groupe échiquier+panneau restait collé à gauche, tout le vide à droite.
3. **`.labo-col-center` avait `justify-content: center`** sur une colonne de hauteur figée (`100vh - 3.75rem`) : l'échiquier flottait au milieu au lieu d'aligner son haut sur les panneaux.
4. **Rangées propres à certains écrans en plus du bloc joueur-haut/échiquier/joueur-bas** (rangée Précédent/Suivant sous l'échiquier de l'explorateur d'ouvertures, texte d'aide sous l'échiquier de retranscription) : chacune nécessitait un `--bd-vh-offset` différent, cassant l'uniformité avec l'écran de jeu.
5. **`calc(100vh - 3.75rem)` des colonnes latérales du labo/exercices/explorateur** oubliait le padding haut/bas du grid de l'écran (`1rem 1.25rem` → 2rem vertical) : léger débordement vertical (~31px) à 1366×768, non détecté par #397 (qui ne vérifiait que l'horizontal).

### Règle retenue

- **`--bd-min`/`--bd-max` communs à TOUS les écrans avec échiquier** (`:root`, `17.5rem`/`50rem`) — plus aucune redéfinition par `#id` d'écran. Seuls `--bd-vw-offset`/`--bd-vh-offset` varient par écran, et uniquement pour refléter la largeur/hauteur RÉELLEMENT occupée par ce qui entoure l'échiquier sur CET écran (panneaux, gaps, padding, barre d'éval, rangées supplémentaires) — jamais pour imposer une taille différente.
- Écrans à offset par défaut (`--bd-vw-offset: 47.5rem`, `--bd-vh-offset: 12.5rem`), donc échiquier strictement identique entre eux à fenêtre égale : `#screen-game` (partie ET analyse, même élément), `#screen-pos-init`, `#screen-lichess-puzzle`, `#screen-lichess-wait-first-move`, `#screen-retrans-game`, `#screen-opening-explorer-play`. Pour ces deux derniers, la rangée Précédent/Suivant (explorateur) et le texte d'aide « Cliquez pour jouer » (retranscription) ont été déplacés dans un panneau latéral — même comportement, juste hors du flux vertical de la colonne échiquier.
- Écrans à offset propre (surcroît de chrome réel) : `#screen-exercice-running` (`--bd-vw-offset: 43.75rem`, `--bd-vh-offset: 13.75rem` — rangée feedback sous l'échiquier), `#screen-labo` (`--bd-vw-offset: 48.75rem`, `--bd-vh-offset: 11.875rem` — barre d'éval verticale à côté de l'échiquier).
- `.screen-board-layout` (2 blocs, pas de panneau gauche réel) : converti en vrai `display:flex` + `justify-content:center` (la colonne gauche vide supprimée du HTML) — centre désormais le groupe échiquier+panneau dans la page. `.pos-init-panel` a reçu une largeur explicite (`18.75rem`) pour rester stable sous flex.
- `.labo-col-center`/`.exr-col-center`/`.expl-play-center` : `justify-content: flex-start` (plus `center`) — aligne le haut de l'échiquier sur celui des panneaux.
- Colonnes latérales labo/exercices/explorateur : `calc(100vh - 5.75rem)` (header + padding vertical du grid, au lieu de `3.75rem` qui oubliait ce dernier).

### Fichiers modifiés

- `nicsoft/web/static/css/main.css` — variables `--bd-min`/`--bd-max`/`--bd-vw-offset`/`--bd-vh-offset` (unifiées + relevées), `.screen-board-layout` (flex + centrage), `.pos-init-panel` (largeur explicite), `.labo-col-center`/`.exr-col-center`/`.expl-play-center` (`justify-content: flex-start`), correction des 8 occurrences de `calc(100vh - 3.75rem)` → `calc(100vh - 5.75rem)`.
- `nicsoft/web/templates/index.html` — suppression de la colonne gauche vide (`#screen-pos-init`, `#screen-lichess-puzzle`, `#screen-lichess-wait-first-move`) ; déplacement de `.expl-play-nav-row` (Précédent/Suivant) de la colonne centre vers le panneau droit de l'explorateur d'ouvertures ; déplacement du texte d'aide `.retrans-game-hint` de la colonne centre vers la carte d'info du panneau gauche de retranscription. Aucun changement de texte, de comportement ni de `data-i18n` (simples déplacements de nœuds DOM existants).
- `docs/contexte/interface.md` — règle commune `--bd-min`/`--bd-max`, distinction centrage "zone entre panneaux" vs "page entière", correction `calc(100vh - 5.75rem)`.

### Tests

- Nouveau `nicsoft/tests/e2e/test_issue398_board_uniform_size_e2e.py` (13 tests) : taille identique entre les écrans jeu/retranscription/ouvertures/problème aux 4 résolutions de #397 (± quelques px, ≥1000px dès 2560×1440) ; centrage de l'échiquier dans sa zone entre panneaux (jeu, retranscription, ouvertures) ; centrage du groupe échiquier+panneau dans la page (mise en place, problème Lichess) ; alignement vertical du laboratoire (plus de vide au-dessus) ; absence de débordement horizontal ET vertical (jeu, retranscription, ouvertures, problème, mise en place, labo) aux 4 résolutions.
- `test_issue397_responsive_scaling_e2e.py` : borne haute de taille d'échiquier relevée (1200px → 1400px, cohérent avec le nouveau `--bd-max` partagé de 50rem/1350px en 4K).
- Non-régression confirmée : `test_issue332_review_nav_stable_position_e2e.py`, `test_issue361_puzzle_board_e2e.py`, `test_issue361_puzzle_camp_e2e.py`, `test_issue361_puzzle_mise_en_place_e2e.py`.
- Suite complète `-m "not hardware"` : 2174 passés / 88 ignorés (matériel) / 1 désélectionné, verte deux fois de suite consécutives. Une exécution intermédiaire (non consécutive, avant la seconde série de deux vertes) a vu `test_aucun_debordement_horizontal_ni_vertical[_montrer_position_initiale-...]` échouer une fois isolément (timeout d'attente de `#screen-pos-init`) puis repasser au vert à la relance immédiate sans aucune modification — flake d'ordre d'exécution entre fichiers de tests (état JS client partagé par la session Playwright), non reproduit à la demande ; à surveiller si récurrent.

### Vérifications manuelles restantes (non automatisées dans cette tâche)

- Sur l'écran actuel d'Alain (page ~2480×1290) : partie libre, partie contre moteur, pédagogique, Lichess (partie et problème, deux panneaux), humain contre humain, laboratoire, retranscription, analyse de partie, ouvertures, exercices — taille/centrage/remplissage visuels, plus menu/paramètres/réglages des problèmes (lisibles et bien remplis, non retouchés par cette tâche).
- Mêmes écrans fenêtre réduite, puis en anglais et en allemand (textes plus longs dans les panneaux déplacés — `.expl-play-nav-row`, `.retrans-game-hint`).
