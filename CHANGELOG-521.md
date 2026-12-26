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
