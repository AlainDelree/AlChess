# Changelog — Issue #529

## Drill : jouer toutes les lignes une fois avant d'en répéter (#529)

Avant ce correctif, chaque passage d'un Drill tirait sa ligne au hasard
parmi TOUTES les lignes sélectionnées, sans tenir compte de celles déjà
vues dans CE Drill — avec 29 lignes et 90 tirages, il manquait en moyenne
une ligne jamais sortie, même avec la case « Jouer en priorité les lignes
jamais jouées » cochée (celle-ci ne regarde que les statistiques
PERSISTÉES d'un Drill précédent, pas la session en cours).

Comportement toujours actif, sans nouvelle case ni réglage : tant que
toutes les lignes du Drill n'ont pas été vues une fois, le tirage se
restreint à celles qui restent à voir (ordre toujours random ; les 2 cases
de priorité existantes gardent leur effet sur cet ordre). Une fois toutes
vues, le tirage redevient exactement celui d'avant cette issue — pas de
second tour, pas de répétition cyclique. Une ligne abandonnée en route
reste à voir ; une ligne rejouée via « Recommencer cette ligne (non
comptée) » ne change rien au tour ; des lignes identiques (doublons) sont
vues ensemble, comme le compteur « Lignes vues » existant ; une ligne sans
clé enregistrée ou dont la fin n'est reconnue par aucune statistique sort
quand même du tour une fois jouée jusqu'au bout. Le compteur « Lignes
vues » n'est pas modifié par ce correctif.

Une phrase a été ajoutée à l'aide « ? » des priorités du Drill (fr/en/de)
pour expliquer ce comportement.

Détail technique : `docs/contexte/exercices.md`.
