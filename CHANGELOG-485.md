# Changelog — Issue #482

## Finales — coup d'Alain séparé de la réponse, toast illisible corrigé, lisibilité écran

(Entrée manquante, ajoutée a posteriori par #485, à partir du commit fusionné 1adc0cc.)

Le coup d'Alain est désormais envoyé (évènement `finale_etat`, `reflexion=true`) AVANT que
l'adversaire ne réponde, au lieu d'attendre les deux coups dans le même évènement —
`PartieFinale.jouer_coup_alain()` se décompose en `jouer_coup_alain_seul()`/`jouer_coup_adversaire()`.
Pendant la réflexion, "Reprendre mon coup"/"Accepter la nulle" sont ignorés en silence, et tout
coup reçu est jeté par `VirtualBoard.discard_pending_moves()` au lieu d'être rejoué plus tard contre
une position différente puis signalé illégal à tort (cause du défaut rapporté). Corrige aussi deux
races latentes : jointure du fil manquante dans `launch_finales_menu()` et réémission tardive de
"menu" par le fil mourant.

`app.js` : `virtual_move_illegal` appelait `showToast` (jamais défini) au lieu d'`afficherToast` —
touchait tous les modes virtuels, pas seulement Finales. `app_finales.js`/`main.css` : contraste du
texte des coups corrigé, numérotation quand les Noirs ouvrent, hachures en classe dédiée.

# Changelog — Issue #485

## Correction d'une explication fausse sur l'envoi en « mélange » des problèmes Lichess (commentaires/doc seulement)

Les commentaires affirmaient que l'angle envoyé à `POST /api/puzzle/batch/mix` (toujours "mix",
même quand Alain choisit un thème ou une phase dans AlChess) n'avait aucun effet sur la mise à
jour de cote ni sur le tableau de bord. C'est faux : le code source public de Lichess
(lichess-org/lila, `modules/puzzle/src/main/PuzzleFinisher.scala`, objet `ponder`, lu le
22/12/2026) réduit le poids de variation de cote selon l'angle réellement envoyé — poids plein
pour "mix" (gain comme perte), poids réduit pour un thème/une phase précis qui aide à trouver la
solution (réduit encore si la cote du problème est provisoire). Envoyer "mix" sans condition reste
donc un choix délibéré d'Alain (poids plein), pas une absence d'effet — alors que le tableau de
bord, lui, s'appuie bien sur les thèmes RÉELS du problème résolu, jamais sur l'angle envoyé : cette
partie de l'ancienne explication restait juste.

Corrigé dans `nicsoft/modes/lichess/puzzle_themes.py` (docstring module), `puzzle_client.py`
(passage correspondant) et `docs/contexte/lichess.md`. Aucun changement de comportement : l'adresse
d'envoi reste `/api/puzzle/batch/mix`.

Au passage : commentaire obsolète de `nicsoft/tests/e2e/conftest.py` (timer de déconnexion annoncé
à 5s, porté à 30s par #483) corrigé ; entrée manquante de l'historique pour #482 ajoutée ci-dessus.
