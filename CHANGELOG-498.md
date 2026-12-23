# Changelog — Issue #498

## Finales, étape 4a (suite) : réglages répartis de part et d'autre de l'échiquier

### Contexte

L'issue #496 avait mis le panneau de l'écran de jeu des Finales en deux colonnes, toutes
deux à droite de l'échiquier. À 1912×958, la deuxième colonne (9rem) était trop étroite :
le titre « Étape d'entraînement » et le bouton « Recommencer l'étape » débordaient du cadre,
les explications s'étiraient sur de nombreuses lignes et les aides sortaient du bas de
l'écran — pendant qu'environ 300px restaient vides à gauche de l'échiquier.

### Correctif

`#screen-finale-playing` passe d'un panneau unique (`.screen-board-layout`, flex) à une
grille à 3 colonnes comme `#screen-exercice-running` (`display:grid`, `app.js`) :

- **À gauche** (`.finale-col-left`) : étape d'entraînement — titre, choix (Démonstration /
  Partie libre, avec leurs explications), menu « Ligne » (si affiché), Camps inversés,
  Recommencer l'étape.
- **Au centre** : l'échiquier (structure reprise telle quelle de `#screen-pos-init`).
- **À droite** (`.finale-col-right`, deux cartes empilées) : en haut, `.finale-card-jeu`
  (boutons de sortie tout en haut dans `.finale-quit-btns`, nom de la finale, messages,
  « Reprendre mon coup », navigation de démonstration + « Jouer à partir d'ici » près des
  coups, liste des coups) ; en bas, `.finale-card-aides`.

Aucun `--bd-vw-offset`/`--bd-vh-offset` dédié n'est nécessaire : la largeur réelle des deux
colonnes latérales (15rem + 18.75rem + gaps/padding, soit 38.75rem) reste sous le budget par
défaut (47.5rem/12.5rem, déjà partagé par `#screen-pos-init` etc.) — l'échiquier des Finales
est donc désormais strictement identique à celui des autres écrans à offset par défaut, à
1920×1080, 1912×958 et 1366×768 (mesuré, pas seulement calculé). Fenêtre trop étroite pour
les deux panneaux (`res-small`, même palier unique que les autres écrans à 3 colonnes,
remplace l'ancienne classe `html.finale-2col` à seuil dédié de #496) : un seul panneau, dans
l'ordre jeu / échiquier / étape / aides — `.finale-col-right` passe en `display:contents`
pour que ses deux cartes redeviennent réordonnables indépendamment via `order` CSS.

**Correctif supplémentaire (point 4, immobilité des boutons/aides)** : `.finale-messages`
et `.finale-moves-list` avaient seulement un `max-height` (avec un `min-height` pour la
première) — un simple plafond laisse la zone grandir entre son plancher et ce plafond selon
le message réellement affiché (ex. le bandeau des 50 coups, plus haut que le seul indicateur
de réflexion réservé) ou le nombre de coups déjà joués, ce qui décalait « Reprendre mon
coup »/la liste et la carte « Aides » voisine à chaque apparition ou à chaque coup — bug
pré-existant depuis #487/#496, jamais détecté faute d'un test de rendu réel avant cette
issue. Les deux zones ont désormais une hauteur FIXE (toujours avec `overflow-y:auto`).

### Tests

`nicsoft/tests/e2e/test_issue498_finale_layout_e2e.py` (nouveau) : mesure le rendu réel dans
un navigateur Playwright (jamais une simulation de la formule CSS) — taille de l'échiquier
identique à `#screen-pos-init` aux 3 résolutions demandées, absence de défilement de page à
1912×958 en « Partie libre », disposition gauche/centre/droite, immobilité des boutons et
des aides quand un message apparaît et quand la liste des coups s'allonge, ordre du panneau
unique en fenêtre étroite, absence de débordement en fr/en/de.

Deux tests pré-existants mis à jour pour refléter la nouvelle disposition (ordre attendu des
blocs, désormais sur deux colonnes plutôt qu'une seule) : `test_issue487_finales_aides.py`
(`test_ordre_des_blocs_du_panneau`, `test_css_moves_list_hauteur_limitee_et_defilement`) et
`test_issue459_exercices_js_console_e2e.py` (`test_ecran_sans_erreur_js_console[finales]`).

### Fichiers modifiés

`nicsoft/web/templates/index.html`, `nicsoft/web/static/css/main.css` (disposition et
réglage fin des hauteurs), `nicsoft/web/static/app.js` (une ligne : bascule d'affichage de
`#screen-finale-playing` en `grid` au lieu de `flex`) — `app_finales.js` inchangé (mêmes
identifiants, mêmes fonctions). `docs/contexte/finales.md` et `docs/contexte/interface.md`
mis à jour.
