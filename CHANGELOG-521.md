# Changelog — Issue #521

## Partie A — Main, Drill : la barre déborde et les compteurs sont illisibles

### Point 1 — Barre du Drill sur 2 rangées, boutons à largeur bornée

`#ex-drill-bar` (`index.html`/`main.css`) était une rangée flex UNIQUE sans
`flex-wrap` : ajouté par #519, le compteur « N / M lignes sélectionnées »
portait la paire compteur+bouton « 🎲 Drill » hors du cadre dès que le texte
(français ou allemand) + les 7 autres contrôles dépassaient la largeur
disponible — mesuré jusqu'à ~134px de dépassement à 2490×1290 avant
correctif (voir rapport de clôture pour le détail par résolution/langue).

Un simple `flex-wrap:wrap` n'était pas une option (déjà écarté lors de
#519) : un `.btn` (width:100% par défaut) y a pour flex-basis la largeur du
conteneur, donc wrapper ferait retomber chaque bouton sur sa propre ligne.

Corrigé par 2 rangées DÉLIBÉRÉES (`.ex-drill-bar-row`, `.ex-drill-bar`
passé en `flex-direction:column`) : rangée 1 = boutons + compteur + 🎲
Drill, rangée 2 = les 2 cases de priorité + l'aide « ? ». Tous les boutons
de la barre bornés par un sélecteur unique (`.ex-drill-bar button { flex:0
0 auto; width:auto; white-space:nowrap; }`) plutôt qu'un override répété
par bouton — garantit aussi que « 🎲 Drill »/« ← Menu » restent sur une
seule ligne de texte quelle que soit la langue.

### Point 2 — Contraste des compteurs du Drill en cours

`.exr-run-drill-line` (texte « Lignes jouées »/« Lignes vues ») était en
`#8aa` sur le fond réel `#c2d4e8` de la carte PROGRESSION — contraste
~1,7:1, quasi illisible. Remplacé par `#1a2a3a`, déjà utilisé par les
autres indications fortes de cette même carte (`.exr-run-status`/
`.exr-run-moves-count`) — contraste ~9,7:1, bien au-delà des 4,5:1 requis.

### Point 3 — Lignes en double : « Lignes jouées » comptait 2 au lieu de 1

`ExerciceSession._finalize_line_stats` bouclait sur `_lignes_for_stats` et
appelait `_on_line_completed(key)` une fois PAR ligne personnelle dont les
coups correspondaient exactement à `played_ucis` — si 2 lignes
sélectionnées étaient des doublons exacts (mêmes coups, sources
différentes), terminer cette ligne UNE fois ajoutait 2 à « Lignes jouées »
au lieu de 1. `_on_line_completed` prend désormais la LISTE des clés
correspondantes et n'est appelée qu'UNE fois par `_finalize_line_stats` :
« Lignes jouées » avance de 1, « Lignes vues » reçoit toutes les clés
(chaque doublon compte bien comme vu séparément). Les statistiques
PERSISTÉES de chaque ligne (`ExerciceStats.record_line`, par clé "source")
restent appelées pour chacune, inchangées.

### Tests

- `nicsoft/tests/e2e/test_issue521_drill_bar_overflow_e2e.py` (nouveau) :
  aucun élément de la barre ne dépasse le cadre, à 1912×958/2490×1290/
  1366×768, en fr et en de, police normale et police volontairement large
  (monospace + letter-spacing, pour ne jamais dépendre de la police du
  navigateur) ; « 🎲 Drill »/« ← Menu » restent sur une seule ligne de
  texte. Vérifié manuellement : échoue aux 3 résolutions avec le code
  d'avant #521 (barre en 1 rangée), passe avec le correctif.
- `nicsoft/tests/test_issue521_drill_lignes_doublons.py` (nouveau) :
  2 lignes aux coups identiques → « played »=1/« seen »=2 à la fin de
  l'unique ligne réelle, et les 2 lignes restent enregistrées séparément
  dans les statistiques persistées. Vérifié : échoue (played=2) avec le
  code d'avant ce correctif.

### Docs

`docs/contexte/exercices.md` (signature `_on_line_completed(keys: list[str])`,
doublons) et `docs/contexte/interface.md` (motif « barre à 2 rangées
délibérées + sélecteur unique pour borner les boutons ») mis à jour.

## Partie B — Retranscription

### Point 4 — Promotion jamais demandée

`_rtOnClick` (`app_retranscription.js`) avait deux défauts indépendants,
chacun suffisant pour casser la promotion :

1. `_rtSelected` (case de départ) était remis à `null` juste AVANT d'être
   relu (`_rtSelected || coord`) pour savoir si le coup est une
   promotion — comparait donc toujours la case d'arrivée à elle-même.
2. La vérification appelait `_virtIsPromotion` (app.js), qui interroge
   `_chessInstance` — l'échiquier VIRTUEL GÉNÉRAL d'un autre mode, jamais
   `_retransChess` (la position réelle de CETTE retranscription).

Un pion arrivant sur la dernière rangée n'était donc jamais reconnu comme
une promotion : le serveur recevait le coup nu (ex. "a2a1"), le refusait
(python-chess exige la lettre de promotion), et la retranscription restait
bloquée sur ce coup — exactement la position d'Alain signalée dans
l'issue (`8/8/8/8/8/8/pkNK4/8 b - - 0 3`, a2-a1).

Corrigé : `fromAlg`/`toAlg` sont capturées AVANT d'effacer `_rtSelected` ;
nouvelle fonction `_rtIsPromotion(fromAlg, toAlg)` qui interroge
`_retransChess` (jamais le plateau virtuel d'un autre mode).

### Point 5 — Bouton « Copier » le PGN en cours

Nouveau bouton 📋 à côté du titre « Coups », grisé tant qu'aucun coup n'est
joué. Réutilise la construction d'en-têtes de l'export réel : nouvelle
fonction serveur `_current_pgn()` (`retranscription.py`, dans
`run_retranscription`) — mêmes en-têtes que `_export`, mais `Result` toujours
"*" et aucun fichier écrit ni session terminée. Nouvelle action
`retranscription_copy_pgn` → évènement `retranscription_pgn_copie`, copié
côté client avec le même mécanisme que Finales (`navigator.clipboard`, repli
`_copyFenFallback`/`execCommand('copy')`). Fonctionne dans les deux
formulaires (partie et exercice) : le bouton est sur l'écran de jeu partagé
`#screen-retrans-game`, commun aux deux.

### Point 6 — Lire la position physique PENDANT une retranscription

Nouveau bouton 📷 dans les Actions, grisé + infobulle sans échiquier
connecté (même mécanisme générique `data-needs-board`/`_applyBoardBadge`
que les autres boutons de ce type).

Piège signalé par l'issue, vérifié avant de coder : PENDANT une partie
active (`_app_state` ∈ `_ACTIVE_GAME_STATES`, dont `"retrans_playing"`),
`sendAction` route vers `action_queue` (consommée par la boucle de
`run_retranscription` elle-même), jamais vers `menu_queue`
(`alchess.py::_handle_menu_action`) — un simple bouton de plus n'aurait
rien déclenché. Traité par un nouveau `elif atype ==
"retranscription_read_physical"` DANS cette boucle.

Lecture elle-même : centralisée dans une nouvelle fonction partagée
`read_physical_board_position(turn)` (`modes/retranscription/
retranscription.py`) — mêmes contrôles et mêmes messages d'erreur que
l'écran de configuration (position invalide, échiquier absent/muet, délai
dépassé côté client). `alchess.py::_read_physical_fen_once` (écran de
configuration) a été réduit à un simple appel à cette fonction partagée au
lieu de dupliquer ~50 lignes de connexion/lecture/validation — centralisée
dans `modes/` (jamais dans `nicsoft.web`, ARC-001) puisque c'est le SEUL
sens d'import autorisé entre les deux.

Le trait n'est pas lisible sur l'échiquier physique : une boîte dédiée
demande explicitement Blancs/Noirs avant d'appliquer la position. Si des
coups sont déjà saisis, une seconde boîte prévient qu'ils seront effacés
(temps et ajouts d'arbitre compris), avec « Annuler » par défaut et en
premier — jamais « Continuer » par défaut. Joueurs, date, cadence et les
autres renseignements sont gardés, seule la position/les coups changent.
Ces deux boîtes sont des overlays autonomes (même esprit que
`_virtAskPromotion`, app.js) plutôt qu'une réutilisation du modal
générique `#modal-overlay` : ses boutons Blancs/Noirs (`#modal-btn-blanc`/
`noir`) portent un `onclick` figé pour « Abandonner » (humain contre
humain) qu'aucun code existant ne restaure — les détourner ici aurait
risqué de contaminer cette autre fonctionnalité.

Un coup joué pendant la lecture (ou une nouvelle demande) invalide son
résultat : jeton incrémenté (`physical_read_token`) à chaque coup ET à
chaque nouvelle demande, lecture en arrière-plan (thread dédié, jamais de
blocage USB de la boucle de jeu) qui ne fait que déposer son résultat
marqué dans une file (`physical_read_queue`) — seule la boucle principale,
sur son propre fil, consomme et applique un résultat, et seulement si son
jeton correspond encore au jeton courant. Un départ de l'écran arrête
carrément la boucle : le résultat n'est alors plus jamais consommé.

Une fois la position appliquée : même évènement `retranscription_init`
que le vrai démarrage de session (factorisé dans `_send_init()`) — trait,
numérotation, « Annuler coup », copie, enregistrement et reprise d'une
session interrompue repartent tous de cette nouvelle position sans code
dupliqué côté client.

### Tests

- `nicsoft/tests/e2e/test_issue521_retrans_promotion_e2e.py` (nouveau,
  point 4) : clique RÉELLEMENT sur l'échiquier (jamais un `socket.emit`
  direct, qui contournerait le bug côté client), y compris la position
  d'Alain et un échiquier retourné (camp Noirs). Vérifié : 3 des 4 tests
  échouent avec le code d'avant ce correctif (le 4ᵉ, un coup ordinaire,
  passe aussi avant — attendu, sans lien avec le bug).
- `nicsoft/tests/test_issue521_retrans_copy_pgn_physical_read.py`
  (nouveau, points 5/6, sans matériel — `read_physical_board_position`
  mockée) : texte copié identique au fichier enregistré ensuite (même
  résultat "*") ; copie sans coup saisi ; lecture sans coup (trait Blancs
  et Noirs) ; lecture avec coups déjà saisis (effacés, pendules/arbitre
  effacés, joueurs/date/cadence gardés, reflété dans la session
  sauvegardée) ; position invalide (rien ne change) ; échiquier absent/muet
  (message générique) ; un coup joué pendant la lecture annule son
  résultat (jeton) ; reprise de session après changement de position
  (repart bien de la nouvelle position). Vérifié : les 8 tests échouent
  (erreur ou échec) avec le code d'avant ce correctif.
- `nicsoft/tests/e2e/test_issue521_retrans_copy_physical_mid_game_e2e.py`
  (nouveau, points 5/6, côté client — round trip réel + évènements
  simulés pour les cas d'erreur, même procédé que test_issue404) :
  bouton Copier grisé/actif, copie dans le presse-papiers + repli
  `execCommand`, bouton physique grisé/actif selon l'échiquier,
  confirmation d'effacement (« Annuler » en premier), choix du trait
  transmis au serveur, messages d'erreur (position invalide, échiquier
  absent), application réussie (réinitialise la partie, efface le
  statut), round trip réel sans échiquier (`ALCHESS_SKIP_BOARD=1`).
  A détecté un vrai bug pendant son écriture : la rangée de boutons de
  l'overlay (`_retransGamePhysicalOverlay`) était construite mais jamais
  rattachée à la boîte (`box.appendChild(row)` manquant) — corrigé.
  Vérifié : les 13 tests échouent avec le code d'avant ce correctif.
- Nouveaux états ajoutés aux `SCENARIOS` de
  `test_issue459_exercices_js_console_e2e.py` : `"retranscription_game"`
  (partie réelle, joue un coup, copie le PGN, ouvre/annule la demande de
  lecture physique) — aucune erreur console.
- `test_issue404_retrans_physical_read.py` (existant, écran de
  configuration) mis à jour pour cibler le nouvel emplacement de
  `create_board` (`modes/retranscription/retranscription.py`, déplacé en
  import de haut de fichier pour rester moquable — la fonction partagée
  faisait un import LOCAL non intercepté par l'ancien mock, régression
  qui aurait rendu ces 8 tests aveugles sans le remarquer) ; les 8 tests
  continuent de passer après ce déplacement.

### Mesures écran (retranscription en cours, mêmes résolutions/langues que
la Partie A)

Aux 3 résolutions × fr/de, aucun des nouveaux éléments (`#retrans-copy-pgn-
btn`, `.retrans-moves-header`, `#retrans-game-btn-physical`,
`#retrans-game-physical-status`) ne dépasse sa carte (marges de -14,8px à
-19,5px, donc largement à l'intérieur) ; largeur de l'échiquier inchangée
entre fr et de à chaque résolution (730,7px à 1912×958, 1026,3px à
2490×1290, 570,1px à 1366×768).

### Docs

`docs/contexte/architecture.md` : piège `action_queue`/`menu_queue` en
cours de partie active, et motif « fonction partagée centralisée dans
`modes/`, appelée par `nicsoft.web`, jamais l'inverse » (ARC-001).
