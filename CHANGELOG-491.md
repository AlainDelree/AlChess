# Changelog — Issue #491

## Drill : afficher le nom de la ligne jouée une fois qu'elle est terminée

### Contexte

Dans un Drill, la ligne est tirée au hasard parmi celles cochées et l'écran n'affiche que le
titre générique du Drill — Alain ne savait jamais laquelle de ses lignes venait d'être jouée. Il
le veut, mais seulement à la fin, pour ne pas être influencé pendant l'exercice.

### Fonctionnalité

À la fin d'une ligne de Drill (grand V, les deux cas — après un coup d'Alain ou de
l'adversaire), le nom de la ligne tirée s'affiche automatiquement sous le titre du Drill, dans la
zone d'information déjà prévue (`#ex-run-info`, vide pendant un Drill) : même nom que sur la
carte « Mes lignes » (« Groupe — Ligne N », numéro identique), puis sa description si elle
existe. Reste affiché tant que la ligne suivante n'a pas commencé — y compris après « Continuer
avec Stockfish » — et disparaît dès le début de la ligne suivante, d'un recommencement ou d'un
nouvel exercice.

Côté serveur, `DrillSession._drill_line_source()` (None sur `ExerciceSession`, qui n'en a pas
besoin : une ligne seule ou une ouverture du catalogue affiche déjà son nom pendant toute la
session) joint la clé `"source"` de la ligne tirée (`_current_line_ligne`) à l'évènement
`exercice_end_of_line` sous `drill_line_source` — jamais à un autre évènement, pour ne rien
révéler pendant la ligne.

Côté client, `_exLigneLabel(o)` (`app_exercices.js`) factorise le calcul du nom affiché (déjà
utilisé par la carte « Mes lignes ») et le réutilise pour ce nouvel affichage, sans le recopier.
Le nom et la description viennent d'un PGN personnel : insérés via `esc()`, jamais en texte brut
non échappé.

Ligne seule et ouvertures du catalogue Polyglot : aucun changement, leur nom est déjà affiché
pendant toute la session.

### Tests

`nicsoft/tests/test_issue491_drill_nom_ligne.py` : clé `drill_line_source` présente et correcte
aux deux fins de ligne possibles (après un coup d'Alain, après un coup de l'adversaire), absente
de tout évènement envoyé avant la fin, absente hors Drill.

`nicsoft/tests/e2e/test_issue448_drill_v_overlay_e2e.py` (complété plutôt que dupliqué, même
« grand V » de fin de ligne) : nom affiché avec le bon numéro quand le groupe a plusieurs lignes,
effacé au début de la ligne suivante, zone inchangée hors Drill.
