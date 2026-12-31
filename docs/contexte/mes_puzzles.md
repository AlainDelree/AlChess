# AlChess — Mode « Mes puzzles » (`nicsoft/modes/puzzles_perso/`)

Lire avant toute tâche sur `modes/puzzles_perso/`, sur
`core/game_manager_modes/mes_puzzles*.py`, ou sur l'écran « Mes puzzles »
(`app_mes_puzzles.js`/`app_mes_puzzles_jouer.js`, `#screen-mes-puzzles`/
`#screen-mes-puzzles-voir`/`#screen-mes-puzzles-edit`/
`#screen-mes-puzzles-jouer`/`#screen-mes-puzzles-jouer-bilan`).

## But

Issue #550 : puzzles personnels préparés par Alain à partir des parties d'un
adversaire précis — liste, ajout/modification/suppression à la main,
import en lot d'un PGN préparé. Issue #552 : jouer ces puzzles à l'écran
(filtrés par adversaire/type/couleur) et compter réussites/ratés (champ
`essais`). Entièrement hors ligne dans les deux cas (aucun réseau, aucun
échiquier physique, aucun moteur) — fonctionne même sans jeton Lichess ni
connexion.

## Menu et écrans (`_app_state`)

Le menu principal garde une seule entrée « Puzzles » (toujours active,
`data-mode="puzzles"`, `data-action="open_puzzles"`) — issue #554 : plus
d'écran de choix intermédiaire (`#screen-puzzles`, retiré) ; `openPuzzlesMenu()`
(app.js) ouvre directement l'onglet le plus récemment utilisé (`_puzzlesLastTab`,
mémorisé dans `data/config.json::puzzles_last_tab` — issue #555, jamais
`localStorage` — "mes_puzzles" par défaut ou si l'onglet Lichess est grisé —
`_lichessHasToken` faux). Onglets « Puzzles Lichess »/« Mes puzzles »
(`.puzzles-tab-lichess`/`data-action="puzzles_tab"`, réutilisent
`.color-btns`/`.color-btn`) dans une `.cfg-hh-titlebar` IDENTIQUE (même place,
même taille) en haut de `#screen-mes-puzzles` ET de
`#screen-config-lichess-puzzle` (comportement de cet écran INCHANGÉ — seul
son point d'entrée a bougé, toujours grisé sans jeton via
`_applyLichessPuzzleCardState()`, qui gère désormais LES DEUX instances de
cet onglet). « Retour » des deux écrans, dans un `.cfg-hh-footer` dédié
(issue #555, hors de la barre d'onglets), ramène au menu principal
(`back_menu`).

- `"mes_puzzles"` : écran liste (`core/game_manager_modes/mes_puzzles.py`,
  `etat_ecran()` = `{"puzzles": [...], "adversaires": [...], "corrompu":
  bool}`) — filtre par adversaire et « voir la position » purement
  côté client (la FEN de chaque puzzle est déjà dans la liste reçue,
  aucun aller-retour serveur). Issue #557 : UN SEUL bouton, « ➕ Ajouter un
  puzzle » (l'ancien « 📥 Importer des puzzles » et son panneau ont
  disparu — tout ce qu'ils faisaient passe désormais par l'écran d'ajout).
  « Voir » (issue #551, retaillé #554) : écran SÉPARÉ
  `#screen-mes-puzzles-voir` (`_app_state` `"mes_puzzles_voir"`,
  `gm.mes_puzzles_voir`/`mes_puzzles_voir_retour`, `_mpv_id` module-level
  pour le rafraîchissement de page) — même échiquier/mise en page que les
  autres écrans de jeu (`.screen-board-layout`, `--bd-size`), un seul
  bouton (retour à la liste). `launch_mes_puzzles()` remet toujours
  `_mpv_id` à `None` : revenir sur « Mes puzzles » retombe donc toujours
  sur la liste, jamais sur une vue restée ouverte (bug #554).
- `"mes_puzzles_edit"` : formulaire d'ajout/modification
  (`core/game_manager_modes/mes_puzzles_edit.py`) — choix de la position en
  réutilisant TEL QUEL `nicsoft.modes.finales.finale_pgn_import` (« Placer
  les pièces », éditeur partagé `app_position_editor.js`, ou PGN générique +
  navigation ply par ply, même module que l'écran « Nouvelle position » des
  Finales, écrit par #505 précisément pour cette réutilisation). AUCUN
  réglage « Je joue »/« Trait » séparé : le camp d'Alain est TOUJOURS celui
  au trait de la FEN affichée (`etat_ecran()["camp_alain"]`/`["trait"]`,
  identiques, dérivés à la volée — jamais mémorisés à part). Changer de
  position (placer/importer/naviguer) efface toujours la solution déjà
  saisie. Échiquiers (position posée/importée, saisie de la solution)
  retaillés par #554 : même taille que les autres écrans de jeu
  (`.screen-board-layout`, `--bd-size`), remplace l'ancienne taille fixe
  20rem. Issue #557 : point d'entrée UNIQUE — l'accueil (avant toute
  position posée) est désormais la zone d'import PGN elle-même (texte ou
  fichier), avec « ✏️ Placer les pièces » à côté ; une seule zone gère les
  deux sens de PGN, reconnus AUTOMATIQUEMENT CÔTÉ NAVIGATEUR par une regex
  sur le texte collé (`/\[FEN\s+"/` → lot de puzzles déjà préparés, sinon
  partie normale à naviguer) — jamais un champ serveur dédié. Lot détecté :
  champs batch (adversaire proposé comme avant, orthographes alternatives)
  affichés, bouton « 📥 Importer » (`mes_puzzles_edit_importer_lot`) ajoute
  directement à la bibliothèque. Issue #559 : lot TRAITÉ (≥1 ajouté) →
  retour automatique SEUL à la liste (`mes_puzzles.launch_mes_puzzles`),
  compte rendu (ajoutés/ignorés/refusés) affiché là en message FIXE
  (`#mes-puzzles-import-lot-resultat`, jamais un toast — mémoire PROCESS
  `_dernier_import_lot`, effacée par tout retour normal à cette liste :
  autre onglet, autre écran, nouvel ajout). Lot refusé EN BLOC (rien
  ajouté, `ajoutes` vide — choix simple retenu pour « rien n'a pu être
  traité », doublons compris) : reste sur CET écran avec le message et le
  texte saisi, comme avant #559. Partie normale détectée : inchangé,
  choix de partie + navigation ply par ply (`mes_puzzles_edit_import_texte`).
  En MODIFICATION d'un puzzle existant (`edit_id` connu), le navigateur ne
  propose jamais le chemin lot — revérifié côté serveur en défense en
  profondeur (`mes_puzzles_edit_importer_lot` refuse silencieusement si
  `edit_id`). Adversaire proposé automatiquement (#551, inchangé dans son
  principe, déplacé ici) : `app_mes_puzzles.js::_mpEditProposerAdversaire`,
  lit les en-têtes White/Black de TOUTES les parties collées, écarte les
  noms d'Alain (`_knownUserNames`, alimenté par « Mes noms de joueur »/
  `config_data`, voir app.js #451/#454) et remplit le champ s'il n'en reste
  qu'un seul ; jamais si le champ a déjà été saisi à la main.

État de session (`_mp`, module-level, mémoire PROCESS, jamais persisté ni
partagé entre connexions — même principe que `_np` de `finale_np.py`).
Aucun thread/arrière-plan nécessaire ici (contrairement à Finales/
Lichess) : tout est synchrone, pas de moteur à attendre.

## « Jouer les coups » (solution)

Même principe que le panneau « Recettes » des Finales (« Jouer les
coups », issues #527/#528, voir `finales.md`) : mini-échiquier dédié,
Alain joue les deux camps avec chess.js côté client. Différence
délibérée : au lieu d'un texte PGN complet, le client envoie directement
la liste UCI des coups (`mes_puzzles_edit_solution_valider`, `{moves:
[uci,...]}`) — le serveur revalide chaque coup depuis la FEN courante et
calcule le SAN anglais (`board_utils.san_ep`) à stocker. Au moins un coup
requis.

## Données (`nicsoft.modes.puzzles_perso.mes_puzzles_data`)

`config.MES_PUZZLES_PATH` (= `DATA_DIR/"mes_puzzles"/"mes_puzzles.json"`,
hors Git) — écriture atomique (fichier temporaire + `os.replace`, même
convention que `finales.py::_save`) précédée d'une sauvegarde datée avant
toute MODIFICATION/SUPPRESSION (jamais pour un simple ajout). **Fichier
abîmé (JSON illisible) : `lister()` renvoie `[]`, `est_corrompu()` devient
vrai, et `ajouter()`/`modifier()`/`supprimer()` refusent toute écriture
tant que cet état persiste — le fichier abîmé n'est donc jamais écrasé**
(restauration à la main par Alain, hors périmètre).

Champs d'une entrée : `id` (slug du nom + suffixe sur collision), `nom`,
`adversaire`, `type` (`"fautes"` = « Ses fautes à punir », `"craintes"` =
« Ses coups à craindre »), `fen`, `camp_alain`, `solution_sans` (SAN
anglais `san_ep`, ≥1), `solution_uci` (consommé par la séance « Jouer »,
#552 ci-dessous), `contexte`/`indice`/`explication`/`lien` (facultatifs),
`date_creation`, `essais` (liste de `{date, reussi, coup}` — un élément par
PASSAGE joué jusqu'à son terme, voir #552 ; `coup` = SAN du coup fautif, ou
`None` si raté via « Voir la solution » sans avoir joué). `modifier()` ne
touche jamais `essais` (`CHAMPS_MODIFIABLES`) : éditer un puzzle conserve
son historique. `ajouter_essai()` écrit directement (pas de sauvegarde
datée à chaque essai, contrairement à `modifier()`/`supprimer()`).
Obligatoires : nom, adversaire, type, ≥1 coup de solution.

## « Jouer » une séance (issue #552, `app_mes_puzzles_jouer.js`,
`core/game_manager_modes/mes_puzzles_jouer.py`)

Bouton « ▶ Jouer » de l'écran liste (filtres adversaire/type/couleur,
mêmes `<select>` que la liste). Séance = file des puzzles filtrés,
mélangée PAR GROUPE (jamais joués, puis dernier essai raté, puis le
reste — `_grouper_et_melanger`), jamais entre les groupes. État de séance
`_mpj` (module-level, mémoire PROCESS, comme `_mp`/`_np`) — entièrement
synchrone, aucun thread, aucun réseau, aucun moteur (même principe que le
reste de ce mode).

Un coup qui mate immédiatement est accepté comme réussite même hors de la
ligne officielle (`board_after.is_checkmate()`, avant comparaison à
`solution_uci`). Un coup faux est repris (position inchangée, aucun coup
joué) : Alain peut continuer à chercher. Le résultat (`outcome`,
réussi/raté) est déterminé UNE SEULE FOIS par passage — au premier coup
faux ou à la réussite — et figé ensuite : continuer à chercher après un
raté, ou faire « Recommencer », ne modifie jamais l'essai déjà enregistré
(`essai_enregistre`). « Indice » n'enregistre rien. « Voir la solution »
enregistre un raté SEULEMENT si `outcome` est encore `None`. Avant la fin
du puzzle (`termine`), l'écran ne montre jamais solution/explication —
seulement nom/adversaire/type/contexte ; à la fin, ajoute explication/
lien/solution navigable (même principe de panneau que la solution des
puzzles Lichess, `_VIRT_BOARDS` réutilisé via l'entrée `mp_play`, jamais
dupliqué). Bilan de séance en fin de file (ou au retour avec ≥1 essai) :
compteurs réussi/raté + liste des ratés, "Copier pour Claude"/"Copier le
bilan" (texte simple, presse-papiers, même forme que le bilan Lichess
#520).

Dernier coup surligné (issue #554) : `_mpj["last_move_uci"]` (coup d'Alain
s'il termine le puzzle, sinon la réponse jouée automatiquement — celle-ci
n'était auparavant marquée nulle part) transmis par `etat_ecran()`,
affiché par `_mpjRenderBoard()` avec les classes `last-move-from`/
`last-move-to` (même convention que l'écran des puzzles Lichess, jamais
`.finale-dernier-coup`, propre aux Finales). Tant qu'aucun coup n'a encore
été joué cette fois-ci (lancement, ou après « Recommencer ») : coup qui a
mené à la position de DÉPART (`entree["dernier_coup_uci"]`, facultatif,
voir ci-dessous), case d'ARRIVÉE SEULE (`onlyTo`) — jamais la case de
départ ; `#screen-mes-puzzles-voir` applique la même règle. Bilan (issue
#556) : chaque raté mémorise aussi `numero_coup`/`total_coups`
(`_numero_coup_alain()`, coups d'Alain = index pairs de `solution_uci`,
toujours impair en longueur totale) — affiché dans la liste des ratés et
« Copier le bilan », jamais sur l'écran de résultat d'un puzzle seul.
« Jouer » d'UN SEUL puzzle depuis la liste (`mes_puzzles_jouer_lancer_un`,
bouton par ligne) : même machine de séance qu'une file filtrée, juste une
file à un seul élément — jamais une copie du code de déroulement/comptage.

`entree["dernier_coup_uci"]` (facultatif, None si inconnu) : coup UCI qui a
mené à `fen` — import en lot, en-tête facultatif `DernierCoup` (case départ
+ arrivée, roque = déplacement du roi), revalidé SEULEMENT par cohérence
structurelle contre `fen` (case départ vide, case arrivée occupée par le
camp qui vient de jouer — `puzzles_import._lire_dernier_coup`), jamais par
rejeu complet ; absent/incohérent → None, jamais un rejet de la partie.
Doublon déjà en bibliothèque sans ce champ, réimporté avec : complété seul
(`mes_puzzles_data.modifier`), signalé par `ignores[i]["coup_complete"]`.
Ajout/modification à la main : mémorisé par `mes_puzzles_edit.py` quand la
position vient de la navigation ply par ply d'un PGN importé (`ucis[ply-1]`,
déjà validé par cette navigation) — absent pour « Placer les pièces ».

## Import en lot (`nicsoft.modes.puzzles_perso.puzzles_import`)

Module INDÉPENDANT de `finale_pgn_import` (sémantique différente : en-tête
FEN obligatoire, Event/Site/White/Black utilisés, contexte/indice/
explication extraits des commentaires) — une partie PGN = un puzzle.
En-têtes lus : `Event` (nom, `"Puzzle N"` si absent), `Site` (lien, gardé
SEULEMENT s'il commence par `"https://"`), `Date` (lue, jamais stockée —
aucun champ ne la porte, choix simple assumé), `White`/`Black`, `FEN`
(OBLIGATOIRE : une partie sans position de départ est refusée — `SetUp`
n'est PAS exigé en plus depuis #551, `chess.pgn.Headers.board()` se fiant
déjà à `FEN` seule). Contexte = commentaire avant le 1er coup
(`game.comment`), coupé à `"Indice :"` (insensible à la casse) pour en
extraire l'indice ; explication = commentaires de chaque coup de la ligne
principale (`game.mainline()`, variantes déjà ignorées par python-chess),
réunis par des retours à la ligne.

Type déduit du camp au trait dans le PGN : `"craintes"` si c'est celui de
l'adversaire (reconnu par normalisation accent/casse de White/Black contre
l'ensemble `{adversaire} ∪ noms_adversaire`, fourni par Alain au moment de
l'import — **choix simple assumé** pour « prévoir plusieurs orthographes
du même nom dans un fichier » : un champ texte libre d'orthographes
alternatives, pas un second aller-retour serveur pour choisir parmi les
noms détectés dans le fichier), `"fautes"` sinon. Alain joue TOUJOURS la
couleur au trait de la position de départ, quel que soit le type (#551 —
même règle que l'ajout à la main, `camp_alain` ne dépend jamais de
`type_`) ; le dernier coup de la solution est retiré s'il n'est pas de
cette couleur (comparaison par couleur du coup, jamais par parité d'index
— la solution peut commencer par les Noirs). Aucune vérification par un
moteur.

Doublon = même adversaire (nom canonique fourni à l'import, comparaison
insensible accent/casse) + même position (`mes_puzzles_data.position_cle`
= disposition des pièces + trait, sans compteurs) — déjà présent dans la
bibliothèque OU plus tôt dans le MÊME lot : ignoré, jamais réécrit. Partie
sans position de départ/position illégale/coup impossible : refusée avec
la raison, sans bloquer les autres. `importer_puzzles()` retourne
toujours `{"ajoutes","ignores","refuses","tronque"}`.
