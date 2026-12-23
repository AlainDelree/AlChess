# Changelog — Issue #500

## Finales, étape 4b : répétition guidée, répétition sans filet et résumé de fin de ligne

### Contexte

Après la démonstration et la partie libre (#496/#498), il manquait les deux étapes
d'entraînement où Alain rejoue lui-même une recette connue : « Répétition guidée »
(un coup différent est annulé, avec un verdict nuancé) et « Répétition sans filet »
(un écart est accepté, compté comme une erreur, et la partie continue librement) —
plus un résumé de fin de ligne. L'issue profite aussi de deux défauts repérés dans
l'étape 4a : le retour en arrière suivi d'un ré-avancement dans la démonstration
dupliquait des coups dans la liste affichée, et « Jouer à partir d'ici » déclenchait
à tort la confirmation « partie non terminée » alors qu'Alain n'avait encore joué
aucun coup lui-même.

### Correctifs préalables (étape 4a)

- `SessionDemo.avancer()` (`finale_demo_session.py`) ajoutait la notation du coup à
  `coups_san` même en REJOUANT un coup déjà connu après un retour en arrière — la
  liste affichée, le coup associé au commentaire et les coups transmis par « Jouer à
  partir d'ici » devenaient faux après un ou plusieurs allers-retours. L'ajout n'a
  désormais lieu que sur un coup réellement nouveau.
- La confirmation côté client se basait sur `camps_inverses_modifiable`, qui vaut
  faux dès qu'il existe des coups HÉRITÉS (même si Alain lui-même n'a encore rien
  joué) — nouveau champ serveur dédié `coups_alain_joues` (`PartieFinale.etat()`),
  qui ne compte jamais les coups hérités ni l'ouverture automatique de l'adversaire.

### Nouvelles étapes

`nicsoft/modes/finales/finale_repetition.py` (nouveau module pur Python) :
`SessionRepetition` déroule une recette PGN (mêmes fichiers que la démonstration),
toujours du côté normal d'Alain. L'ouverture éventuelle de l'adversaire est jouée
par l'appelant avec une pause visible (`FINALE_REPETITION_PAUSE_S`, 0.6s, propre à
AlChess). Pendant qu'elle suit la recette : une promotion ne termine jamais la
ligne (seule une fin réelle ou l'épuisement de la recette le fait, comme la
démonstration) ; Indice/« coup que j'aurais dû jouer »/Défenses variées/
« Reprendre mon coup »/50 coups restent grisés.

- **Répétition guidée** : un coup différent de la recette est refusé (rien n'est
  joué), Alain peut réessayer immédiatement et autant de fois qu'il veut. Un
  verdict ("aussi valable" / "moins bon") est calculé en arrière-plan et affiché
  ensuite, sans jamais retarder l'annulation ni le nouvel essai, et jamais affiché
  s'il est déjà périmé par un essai suivant. Deux différences assumées avec
  ChessCoach, demandées par l'issue : le verdict compare la distance CORRIGÉE/la
  vraie distance au mat (jamais deux DTZ brutes, mêmes leçons que #488/#490), et
  seuls les coups "moins bons" comptent comme des erreurs dans le résumé (les
  coups "aussi valables" sont comptés à part). « Voir le coup » (bouton dédié,
  même couleur que l'Indice) révèle le coup attendu sans le jouer, et ne compte
  comme une aide qu'une seule fois par coup. Les commentaires de la recette
  s'affichent après chaque coup, comme en démonstration.
- **Répétition sans filet** : un coup différent est accepté et compté comme une
  erreur tout de suite (un message annonce le coup qu'il fallait jouer, sans
  jamais de commentaire qui pourrait trahir la suite) — la partie continue ensuite
  comme une partie libre ordinaire depuis cette position (même mécanique que
  « Jouer à partir d'ici »). Seul « Camps inversés » reste grisé après l'écart,
  toutes les autres aides redeviennent actives. « Reprendre mon coup » compte
  alors comme une aide ; revenir exactement à la position d'avant l'écart remet
  Alain sur la recette (l'erreur déjà comptée reste comptée).
- **Résumé de fin de ligne** : nom de la ligne, nombre de coups joués par Alain,
  erreurs, aides et (en guidée) coups "aussi valables" — les compteurs à zéro sont
  écrits explicitement. Affiché à la fin de la ligne (guidée) ou à la fin de
  partie après un écart (sans filet), avec deux boutons : « Rejouer » et, s'il
  existe au moins une autre ligne valide, « Autre ligne ».

Le menu « Ligne » et le bouton « Recommencer l'étape » sont désormais partagés par
les 3 étapes qui ont une recette (démonstration + deux répétitions) ; la ligne
choisie est conservée d'une étape à l'autre. Les deux répétitions sont grisées
(avec la raison affichée) quand aucune recette valide n'existe pour la position.

### Correctif de concurrence

Un coup posté juste après une action qui change de session (ex. « Reprendre mon
coup » en répétition sans filet) pouvait être englouti par un appel
`VirtualBoard.await_move()` encore en vol pour l'ANCIEN plateau — `await_move()`
revérifie désormais `kill_switch` juste après avoir dépilé un coup de la file et
le remet dedans s'il est déjà déclenché, au lieu de le valider contre un plateau
périmé puis de le perdre silencieusement.

### Tests

`test_issue500_finale_regression_a.py` (régressions de l'étape 4a, reproduisent
les deux défauts décrits ci-dessus sur l'ancien code), `test_issue500_finale_
repetition_logique.py` (logique pure de `finale_repetition.py`),
`test_issue500_finale_repetition_wiring.py` (câblage serveur complet des deux
répétitions : ouverture avec pause, coup refusé/réessayé, verdict en arrière-plan
jamais périmé, écart au premier/dernier coup, reprise avant l'écart, changement
d'étape pendant la pause de l'adversaire). Extension de
`test_issue498_finale_layout_e2e.py` (mesure réelle du rendu, fr/en/de, aux 4
étapes et au résumé, à 1912×958) et de `test_issue459_exercices_js_console_e2e.py`
(grisage des répétitions sans recette valide).

### Fichiers modifiés/ajoutés

`nicsoft/modes/finales/finale_repetition.py` (nouveau), `nicsoft/modes/finales/
finale_demo_session.py`, `finale_partie.py`, `core/game_manager_modes/finales.py`,
`nicsoft/niclink/virtual_board.py`, `nicsoft/config.py`, `nicsoft/web/static/
app_finales.js`, `nicsoft/web/templates/index.html`, `nicsoft/web/static/css/
main.css`, `nicsoft/web/static/i18n/{fr,en,de}.json`. `docs/contexte/finales.md`
mis à jour.
