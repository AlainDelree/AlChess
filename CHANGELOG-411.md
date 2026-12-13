# Changelog — Issue #411

## Interface : titre « Connexion à l'échiquier… » presque invisible (contraste insuffisant) sur l'écran de connexion

### Avant

Sur l'écran « Connexion à l'échiquier » (`#screen-connecting`), le titre `#connecting-msg` était en gris très pâle (`#e0e0e0`) et le sous-titre `#connecting-sub` en gris moyen (`#888`) — tous deux directement sur le fond bleu clair de la page (`body`, `#d8e4f0`). Calculé par la formule de contraste WCAG (luminance relative des couleurs réellement rendues, pas une estimation à l'œil), le rapport de contraste était de **1,02:1** pour le titre (quasiment invisible) et **2,75:1** pour le sous-titre — tous deux largement sous le minimum recommandé de 4,5:1. Aucune opacité réduite ni animation de fondu n'était en cause (le spinner tourne, mais le texte n'a aucune transition) : seules les couleurs de texte choisies étaient trop proches du fond.

Le même défaut, non cité par l'issue, a été repéré en inspectant les autres écrans de chargement/attente de l'application plutôt que supposé : le titre du splash de démarrage (`#startup-overlay`, texte « Démarrage de AlChess… ») utilisait le rouge de marque (`#e94560`) directement sur le même fond bleu clair — rapport de contraste **2,97:1**, également sous le minimum.

Les autres écrans de chargement/attente cités par l'issue (laboratoire #402, retranscription #404, Exercices, recherche d'adversaire Lichess, bilan de séance de problèmes Lichess) ont été vérifiés par le même calcul et n'avaient pas ce défaut (textes déjà foncés sur fond clair, ou clairs sur overlay sombre) — aucun n'a donc été modifié.

### Après

- `nicsoft/web/static/css/main.css` : `.connecting-msg` passe de `#e0e0e0` à `#1a2a3a` (texte principal déjà utilisé ailleurs dans l'appli, rapport de contraste ≈11,3:1) ; `.connecting-sub` passe de `#888` à `#3a5a7a` (texte secondaire déjà utilisé ailleurs, ≈5,6:1). Aucune nouvelle couleur introduite.
- `nicsoft/web/templates/index.html` : titre du splash de démarrage (`#startup-overlay`) recoloré de `#e94560` à `#1a2a3a` (≈11,3:1), même logique.
- Disposition, textes, logique de connexion, LEDs et `driver.py` inchangés — seules les couleurs ont été modifiées.
- `docs/contexte/interface.md` : nouvelle règle réutilisable (contraste ≥4,5:1 pour les titres d'écrans de chargement/attente, vérifié par calcul).

### Tests

- Nouveau fichier `nicsoft/tests/e2e/test_issue411_loading_screens_contrast_e2e.py` : calcule le rapport de contraste WCAG réel (couleur CSS *calculée* par le navigateur pour le texte et pour le fond effectif, en remontant les ancêtres jusqu'au premier fond non transparent) pour le titre et le sous-titre de chacun des trois écrans partageant la classe `.screen-connecting` (`#screen-connecting`, `#screen-lichess-seeking`, `#screen-lichess-puzzle-summary`) et pour le splash de démarrage — exige ≥4,5:1 partout, y compris pour les écrans qui n'avaient pas le défaut d'origine (garde de non-régression). Chaque test restaure l'état de base (retour au menu via `sendAction`, dégel de `app_state`, ré-masquage du splash) à la fin, y compris en cas d'échec (`try/finally` ou fixture avec filet de sécurité), conformément au partage d'une seule page/session socket.io par toute la suite e2e.
- Vérifié que le test détecte bien le défaut d'origine : repassage temporaire aux couleurs `#e0e0e0`/`#888` → échec exact avec le rapport mesuré de 1,02:1, confirmant que le test est un révélateur réel du bug et pas un test qui passerait de toute façon.
- Suite complète `pytest nicsoft/tests -m "not hardware"` : verte deux fois de suite (2366 passed, 89 skipped, 1 deselected chaque fois), y compris les tests d'interface existants #397/#398 sans régression.

### Fichiers modifiés

- `nicsoft/web/static/css/main.css`
- `nicsoft/web/templates/index.html`
- `docs/contexte/interface.md`
- `nicsoft/tests/e2e/test_issue411_loading_screens_contrast_e2e.py` (nouveau)
