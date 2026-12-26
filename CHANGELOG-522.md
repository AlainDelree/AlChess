# Changelog — Issue #522

## Finales : bouton de retournement de l'échiquier + 2 correctifs à « Signaler mes erreurs » (#518)

### Points 1-4 — Bouton « ⇅ », retournement d'AFFICHAGE seul

Ajouté sur l'écran de la partie (Finales), même pictogramme/textes de
bulle que le bouton existant de l'écran de jeu principal et du
Laboratoire (`game.flip_blancs`/`game.flip_noirs`, réutilisés tels quels).
Placé sur la rangée du nom du bas, à droite, sans jamais déplacer
l'échiquier ni les noms (bouton sorti du flux, `position:absolute`,
`main.css`).

Change uniquement l'affichage : le camp d'Alain, le trait, la partie et
la case « Camps inversés » restent inchangés, rien n'est envoyé au
serveur. Pièces, coordonnées, noms « Vous »/« Ordinateur » et le petit
pion suivent la nouvelle orientation — corrige au passage un bug
préexistant (petit pion toujours noir en haut/blanc en bas, quel que soit
le camp réel d'Alain).

Les marques déjà posées (hachures, dernier coup en jaune, indice/« Voir
le coup » en bleu, coup dû en rouge) restent sur leurs cases après un
retournement — l'indice n'étant jamais mémorisé ailleurs, le perdre
aurait été définitif. Une pièce sélectionnée au moment du clic est
annulée proprement, sans marque ni sélection fantôme.

Le choix (« mon camp est en haut ») persiste à travers les coups joués,
« Reprendre mon coup », les changements d'étape et « Camps inversés » —
il s'applique alors au NOUVEAU camp d'Alain. Choisir une autre finale ou
recharger la page réinitialise l'orientation normale. L'écran « Nouvelle
position » n'est pas concerné par ce bouton.

### Point 5 — Deux défauts de « Signaler mes erreurs »

- **Message figé après remplacement de la partie** : le message restait
  affiché après « Recommencer l'étape », un changement d'étape ou une
  nouvelle position tirée, alors qu'aucun coup n'avait encore été joué
  dans la nouvelle partie. Effacé désormais à chaque remplacement réel de
  la partie (jamais pour une demande refusée, qui laisse la partie et le
  message intacts). Décocher la case efface aussi tout de suite le
  message et annule un calcul encore en cours — jamais de réapparition,
  y compris après un rechargement de page.
- **Fausse alerte dès le 50ᵉ coup** : le module comparait le résultat
  théorique en utilisant la règle des 50 coups, alors que les Finales
  vont jusqu'à la règle des 75 coups (jamais réclamable par Alain) — un
  coup gagnant entre le 50ᵉ et le 75ᵉ demi-coup était signalé à tort
  comme une erreur. Utilise désormais la même règle de fin de partie que
  la partie elle-même (75 coups).

### Choix faits en cas de doute

- Scénario de câblage dédié écrit pour « Recommencer l'étape »/changement
  d'étape/« Jouer à partir d'ici »/la nouvelle action de bascule — pas
  pour le déclencheur « Autre position » (tirage), dont la mise en place
  (tirage Stockfish/tablebase simulé) est disproportionnée par rapport au
  risque : la ligne ajoutée y est strictement défensive, le chemin
  "Position au hasard" (`id` présent) et « Signaler mes erreurs »
  (`id` absent) étant mutuellement exclusifs.
- Les hachures ne sont pas forcément non vides pour toute entrée de la
  bibliothèque (zone interdite non applicable à la position) : le test
  console JS les compare quand même (égalité avant/après retournement),
  sans exiger qu'elles soient non vides — seul l'indice, toujours présent
  au moment testé, doit l'être.

### Tests

Python : `test_issue518_finales_resultat_erreurs.py` (étendu, 62 passés),
nouveau `test_issue522_finales_erreurs_wiring.py` (8 passés, câblage
direct de `_handle_finale_action`). Console JS : scénario `finales` de
`test_issue459_exercices_js_console_e2e.py` étendu (coup joué sur
l'échiquier retourné, orientation gardée après la réponse de
l'ordinateur/« Reprendre mon coup »/changement d'étape, les 4 marques du
point 3 conservées, sélection annulée proprement, Alain aux Noirs,
orientation normale restaurée par une autre finale).
