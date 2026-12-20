# Changelog — Issue #441

## Exercices ouverture, Drill : titre « undefined » et message « Bravo » qui reste affiché sur la ligne suivante

### Contexte

En lançant un Drill de 16 lignes personnelles (groupe « Slave prépa », camp Noirs), sans échiquier : le cadre en haut à gauche affichait « UNDEFINED — DRILL (16 LIGNES) », et après la fin d'une ligne, le message « 🎉 Bravo ! Vous avez complété la ligne théorique. » restait affiché pendant toute la ligne suivante (même quand celle-ci était « hors théorie »).

### Cause

1. **Titre** : `app.js` construisait toujours `${o.eco} — ${o.nom}` pour le titre d'un exercice (`#ex-run-nom`). L'ouverture synthétique d'un Drill, construite côté serveur (`_run_drill`, `nicsoft/core/game_manager_modes/exercices.py`), n'a jamais eu de champ `eco` — `o.eco` vaut alors `undefined` en JS, affiché littéralement. Une ligne personnelle importée d'un PGN sans en-tête `[ECO]` a un `eco` vide (`""`), donnant un tiret seul en tête.
2. **Message de fin** : le handler `socket.on("exercice_end_of_line")` affiche le message « Bravo » dans `#ex-run-instructions`, mais `socket.on("exercice_wait_position")` — émis quand une nouvelle ligne démarre (Drill suivant après « Recommencer », « Continuer »...) — ne le remplaçait jamais. Le panneau « Coups du livre » (`#ex-run-book-moves`) avait le même défaut (contenu de la ligne précédente visible au début de la suivante tant que ce n'est pas encore le tour du joueur).

### Correction

- `app.js` : nouvelle fonction `_exTitre(o)` — préfixe `eco — ` seulement si `o.eco` est non vide ; pour un Drill (`o.drill_lignes`), titre dédié avec le nom du groupe/ouverture (`o.drill_groupe`) si toutes les lignes sélectionnées en viennent, sinon titre générique. Nouvelles clés i18n `exercices.drill_titre`/`exercices.drill_titre_groupe` (fr/en/de).
- `nicsoft/modes/exercices/exercices.py` : nouvelle fonction `drill_groupe_unique(lignes)` — nom du groupe si unique, sinon `None` (jamais une chaîne vide).
- `nicsoft/core/game_manager_modes/exercices.py` (`_run_drill`) : l'ouverture envoyée au client porte désormais `drill_lignes`/`drill_groupe`.
- `app.js`, handler `exercice_wait_position` : réinitialise `#ex-run-instructions` (texte de début de ligne, virtuel ou non) et vide `#ex-run-book-moves` à chaque nouvelle ligne.

### Vérifié sans régression

Le compteur de progression (« Coup N ») repart déjà correctement à chaque nouvelle ligne (basé sur `move_num` de l'évènement `exercice_position`, jamais un état résiduel côté client) — pas de défaut à corriger de ce côté.

### Tests

- `nicsoft/tests/test_issue441_drill_titre.py` : `drill_groupe_unique` (groupe unique / deux groupes / nom vide / liste vide) ; câblage `_run_drill` → évènement `exercice_init` (`drill_lignes`/`drill_groupe`, cas un groupe et deux groupes).
- `nicsoft/tests/e2e/test_issue441_drill_titre_bravo_e2e.py` : titre Drill un groupe / deux groupes / ligne sans ECO / ouverture normale (non-régression) ; message « Bravo » qui disparaît à la ligne suivante ; panneau « Coups du livre » qui repart à vide ; compteur « Coup N » qui repart correctement.
