# Changelog — Issue #397

## Interface : adaptation automatique à la taille et à la résolution de l'écran

Après un changement d'écran (grande résolution, largeur de page ~2480px), toute l'interface restait minuscule (échiquier ~540px, textes/boutons/panneaux minuscules, grandes zones vides) : les tailles étaient fixées en pixels et le seul mécanisme de résolution existant (`_updateResClass`, `index.html`) appliquait trois paliers figés par résolution (`res-large`/`res-medium`/`res-small`, bornes en px), chacun avec les mêmes tailles qu'un portable 1366px dès 1360px de largeur — un écran 4K recevait donc exactement la même disposition qu'un petit portable.

### Approche retenue

Une seule unité de base continue, dépendant de la largeur ET de la hauteur disponibles, remplace les trois paliers fixes :

- `html { font-size: clamp(14px, calc(9px + 0.32vw + 0.32vh), 27px); }` (`main.css`, en tête de fichier) — borné [14px, 27px], ≈16px sur un portable 1366×768 (référence de conception inchangée), ≈27px en 4K.
- **Toutes** les dimensions structurelles de `main.css` (panneaux, boutons, cartes, marges, polices, grilles, badges, schéma de connexion, `--bd-min`/`--bd-max`/`--bd-vw-offset`/`--bd-vh-offset`) sont désormais exprimées en `rem` (converties depuis leur valeur `px` d'origine, base 16px) plutôt qu'en `px` fixe — exceptions délibérées, conservées en `px` : `border*`, `outline*`, `box-shadow`, `text-shadow` (épaisseur de trait nette à toute échelle) et les seuils `@media (max-width: …px)` (comparés au viewport réel, donc déjà compatibles zoom/HiDPI). Même conversion appliquée aux attributs `style="…"` statiques de `index.html` (modales, panneau IA de l'écran d'analyse, écran de recherche Lichess).
- Mécanisme de l'échiquier inchangé dans sa logique (`--bd-size: clamp(--bd-min, 100vh - --bd-vh-offset, min(100vw - --bd-vw-offset, --bd-max))` par écran — déjà « le plus grand carré qui tient dans l'espace restant, borné »), mais ses bornes passent en `rem` : elles grossissent donc avec l'unité de base au lieu de rester figées (ex. plafond par défaut 41.25rem — 660px à 16px de racine comme avant, mais ≈1115px à 27px de racine en 4K).
- Le palier `res-small` (`index.html::_updateResClass`, < 1024px de largeur, sur `resize`) ne gère plus que la bascule de DISPOSITION (grille à 3 colonnes → colonne unique) ; le palier intermédiaire `res-medium` (1024–1359px, qui ne faisait que rétrécir les tailles d'un cran) est supprimé — la mise à l'échelle continue s'en charge.
- L'interaction avec l'échiquier (clics, surbrillances, cases rouges, flèches d'analyse) n'a nécessité aucun changement : lecture du code (`app.js`) confirme que le ciblage se fait déjà par identifiant DOM de case (`closest(".square")`, `sq.id`), jamais par coordonnée pixel figée, et que les flèches d'analyse relisent `getBoundingClientRect()` en direct (`drawReviewArrows`) — ce point de l'issue était déjà satisfait par l'architecture existante.

### Fichiers modifiés

- `nicsoft/web/static/css/main.css` — unité de base, conversion px→rem de l'ensemble des déclarations structurelles (hors exceptions ci-dessus), suppression de `res-medium` et du `@media (max-width: 1000px)` redondant avec `res-small`.
- `nicsoft/web/templates/index.html` — simplification de `_updateResClass` (un seul palier de disposition), conversion px→rem des attributs `style="…"` statiques (modales, panneau IA, écran de recherche Lichess).
- `CONTEXTE.md` — ligne d'index ajoutée pour `docs/contexte/interface.md` (3684/3700 caractères).

### Documentation

- Nouveau `docs/contexte/interface.md` : unité de base, formule `--bd-size`, palier `res-small`, garantie d'interaction indépendante de la taille — à lire avant toute tâche future sur les dimensions/la disposition du frontend.

### Tests

- Nouveau `nicsoft/tests/e2e/test_issue397_responsive_scaling_e2e.py` (7 tests) : aux 4 résolutions demandées par l'issue (1366×768, 1920×1080, 2560×1440, 3840×2160) — écran menu sans débordement horizontal ; échiquier carré et croissant avec la fenêtre (écrans « position initiale » et « laboratoire »), toujours dans des bornes raisonnables, sans débordement ; pavage exact des 64 cases sans trou ni chevauchement (condition géométrique suffisante pour que Playwright, qui clique toujours au centre visuel d'un élément, vise la bonne case à n'importe quelle taille d'échiquier).
- Non-régression confirmée : `test_issue332_review_nav_stable_position_e2e.py` (petite fenêtre 1024×700), `test_issue361_puzzle_board_e2e.py` (échiquier carré/dimensionné), `test_issue357_contexte_guard.py` (limite de taille de CONTEXTE.md).
- Suite complète `-m "not hardware"` : 2160 passés / 88 ignorés (matériel) / 1 désélectionné + les 7 nouveaux tests, verte deux fois de suite.

### Vérifications manuelles restantes (non automatisées dans cette tâche)

- Ouvrir le menu, une partie libre, le laboratoire, les ouvertures, l'analyse et un problème Lichess sur l'écran actuel d'Alain, puis réduire la fenêtre et utiliser le zoom du navigateur (Ctrl +/-) ; vérifier aussi en anglais et en allemand (textes plus longs).
- Les paddings/tailles inline injectés dynamiquement par `app.js` dans certains écrans secondaires (tableaux "Outils Exercices", listes de lignes personnelles, bulles de chat) restent en `px` fixe (quelques pixels, purement cosmétiques) — non convertis dans cette tâche : risque/bénéfice jugé défavorable (très nombreuses occurrences dispersées dans du HTML généré côté JS, impact visuel marginal comparé à la disposition structurelle déjà corrigée). À reprendre si un écran secondaire précis est signalé comme disproportionné.
