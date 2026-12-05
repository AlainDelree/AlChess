# AlChess — Mise à l'échelle de l'interface (`main.css`, `index.html`)

Lire avant toute tâche touchant les dimensions/la disposition du frontend
(tailles, marges, panneaux, échiquier) — pas pour le contenu/texte (i18n)
ni le comportement.

- **Unité de base** : `html { font-size: clamp(14px, calc(9px + 0.32vw + 0.32vh), 27px) }` (`main.css`, tout en haut). Toutes les dimensions structurelles (panneaux, boutons, polices, marges, grilles, `--bd-min/--bd-max/--bd-vw-offset/--bd-vh-offset`) sont exprimées en `rem`/`em`, jamais en `px` fixe — exceptions délibérées : `border*`, `outline*`, `box-shadow`, `text-shadow` (épaisseur de trait nette à toute échelle) et les seuils de `@media (max-width: …px)` (comparés au viewport réel, donc déjà compatibles zoom).
- **Échiquier** : `--bd-size` (par écran) = `clamp(--bd-min, 100vh - --bd-vh-offset, min(100vw - --bd-vw-offset, --bd-max))` — toujours le plus grand carré qui tient dans l'espace restant, borné. Ne pas ajouter de palier fixe par résolution : ajuster `--bd-min/--bd-max/--bd-vw-offset/--bd-vh-offset` (globaux ou par `#id` d'écran) plutôt qu'empiler une règle.
- **Palier `res-small`** (`index.html::_updateResClass`, < 1024px de largeur, sur `resize`) : UNE seule bascule, pour la DISPOSITION seulement (grille 3 colonnes → colonne unique) — jamais pour la taille, qui reste continue. Ne pas réintroduire de palier intermédiaire (`res-medium` supprimé, issue #397) : toute taille intermédiaire doit déjà découler de l'unité de base.
- **Interaction échiquier** (clic, surbrillance, flèches d'analyse) : jamais de coordonnée en pixels figée — ciblage par id de case (`closest(".square")`, `sq.id`) et tailles lues en direct (`getBoundingClientRect()`), donc déjà indépendant de la taille de `--bd-size`. Garde : `test_issue397_responsive_scaling_e2e.py` (pavage des cases, carré, croissance avec la fenêtre, 1366×768 → 4K).
