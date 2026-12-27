"""
nicsoft/modes/finales/finale_partie.py — AlChess (issue #466, étape 2a)
Déroulement d'une partie de finale (bibliothèque, FEN de départ), en Python
pur, sans AUCUN branchement écran/serveur (étape 2b plus tard — voir
docs/contexte/finales.md). Comportement attendu décrit dans
~/NicLink/data/import_chesscoach/Finales_dossier_conceptuel_et_fonctionnel_pour_le_portage_vers_AlChess.md
(sections « Concepts et vocabulaire », « Fin de partie », « Adversaire », et
point 2 du « Plan de portage ») ; reference/app.py (ChessCoach) lu comme
RÉFÉRENCE de comportement seulement — jamais recopié.

Règles respectées, toutes citées par le dossier de portage comme pièges déjà
corrigés au moins une fois dans ChessCoach :

- **Fin de partie décidée par le SERVEUR SEUL** (jamais par réclamation) :
  mat, pat, matériel insuffisant, triple répétition déjà survenue
  (`board.is_repetition(3)` — contrairement à la référence ChessCoach, qui
  utilise `can_claim_threefold_repetition()` et anticipe donc aussi un coup
  à venir ; ici on ne regarde que ce qui a RÉELLEMENT été joué), 75 coups
  sans prise ni coup de pion (`is_seventyfive_moves`). L'historique complet
  (`board.move_stack`) est seul gardé — jamais `chess.Board(fen)` reconstruit
  en cours de partie, sinon la répétition devient indétectable.
- **Règle des 50 coups** : jamais automatique (contrairement à
  `board.outcome(claim_draw=True)`) ni réclamable par Alain. Un signal reste
  actif tant que `halfmove_clock` est à 100 ou plus (50 coups complets sans
  prise ni coup de pion, jusqu'au 75e où la partie se termine) — « proposition »
  si le camp perdant (qui a intérêt à la nulle) est l'ordinateur, « rappel »
  si c'est Alain. Volontairement PERSISTANT (plutôt qu'un flash au seul coup
  où le seuil est franchi) : comme ChessCoach, qui relit en continu le
  compteur de la FEN côté client (voir reference/app.py), sans quoi le coup
  de l'adversaire, joué automatiquement juste après celui d'Alain, effacerait
  le signal avant que l'appelant (étape 2b) n'ait eu l'occasion de le lire,
  si c'est le coup d'Alain qui atteint exactement le seuil.
- **Adversaire** : coup fourni par `jouer_fn` (injecté par l'appelant —
  `EngineManager.get_move_full_strength`, PLEINE FORCE, tables Syzygy
  comprises via `finale_engine_options()`, voir docs/contexte/finales.md).
  Ce module n'importe et n'appelle aucun moteur réel : il se teste
  entièrement avec un faux `jouer_fn`.
- **« Reprendre mon coup »** : annule le dernier coup complet d'Alain (son
  coup, puis la réponse de l'adversaire si elle a été jouée) — refusé s'il
  n'y a encore aucun coup d'Alain à annuler.
- **« Camps inversés »** (issue #484) : modifiable tant qu'Alain n'a joué
  AUCUN coup — un coup d'ouverture de l'adversaire (trait de départ) ne
  bloque PAS le changement, seul un coup d'Alain le bloque (compteur dédié
  `_coups_alain_joues`, jamais déduit de `coups_san` qui contient aussi les
  coups de l'adversaire). Un changement accepté relance la finale depuis sa
  position de DÉPART (`_fen_depart`) avec les camps échangés : historique
  vidé, et l'adversaire rejoue son éventuel coup d'ouverture si, après
  l'échange, c'est lui qui a le trait. `camp_perdant` reste inchangé
  (propriété du matériel, voir determiner_camp_perdant).
- **Hachures** : cases ADJACENTES au roi du camp perdant (déterminé une
  fois pour toutes depuis la position de DÉPART, indépendant des camps
  inversés — propriété du matériel, pas du camp d'Alain) qui lui sont
  interdites : occupées par une pièce alliée, ou attaquées par l'autre camp
  (indépendant du trait, même principe que `_finale_restricted_king_squares`
  côté ChessCoach, réimplémenté ici à partir de `chess.BB_KING_ATTACKS`,
  une constante publique de python-chess). Issue #512, point 10 : si AUCUN
  camp n'est réduit à son seul roi (`camp_perdant` vaut None — la case à
  cocher restait alors sans aucun effet visible), les hachures ciblent à la
  place le roi de l'ADVERSAIRE D'ALAIN (`camp_alain`, propriété tenant
  compte des camps inversés, CELLE-LÀ — voir `cases_hachurees`) — `camp_perdant`
  lui-même reste inchangé partout ailleurs (règle des 50 coups notamment).
- **« Montrer le coup que j'aurais dû jouer »** (issue #489) : jugement du
  dernier coup d'Alain (`juger_coup_fn`, injecté — voir finale_coup_du.py),
  calculé en DEUX TEMPS pour ne jamais retarder l'affichage de son coup
  (voir `jouer_coup_alain_seul`/`juger_dernier_coup_alain` ci-dessous).
  Trace permanente par coup (`coup_du`, parallèle à `coups_san`) ET
  affichage courant (`dernier_coup_du`, persiste pendant la réflexion de
  l'ordinateur, jamais au-delà du coup SUIVANT d'Alain) — les deux sont
  vidés par « Reprendre mon coup »/« Camps inversés », même comportement
  que ChessCoach (`_finaleApplyRevert` y appelle aussi
  `_finaleClearHintEtCoupDu()`) plutôt que celui qu'on pourrait attendre
  d'un simple "reste affiché pour qu'Alain puisse le rejouer" (voir
  docs/contexte/finales.md).
- **Fin « promotion confirmée gagnante »** (issue #492, catégorie
  "finale" SEULEMENT, jamais "mat") : juste après une promotion (Alain OU
  l'ordinateur), si aucune fin "dure" ne la précède déjà (mat/pat propres
  à ce coup, prioritaires) et que les tables Syzygy LOCALES (jamais le
  service en ligne, jamais un appel moteur) confirment que le camp qui
  vient de promouvoir gagne dans la position obtenue, la partie s'arrête
  là, SANS la réponse de l'ordinateur (voir `_fin_promotion_confirmee`,
  `_pousser_coup`) — une dame aussitôt reprise ou un pat ne compte alors
  jamais comme une réussite, puisque le gain n'est confirmé qu'à cet
  instant précis. Tables absentes/position hors périmètre (plus de 5
  pièces) : repli silencieux, la partie continue comme avant cette issue.

Notation : `san_ep()` partout (coups en anglais, prise en passant notée).
"""

import chess

from nicsoft.engine.board_utils import san_ep
from nicsoft.modes.finales import syzygy_tables

# Raisons de fin de partie (voir etat_fin_partie) — décidée par ce module
# seul, jamais par chess.Board.outcome(claim_draw=True) (qui traiterait la
# règle des 50 coups comme automatique).
RAISON_ECHEC_ET_MAT = "echec_et_mat"
RAISON_PAT = "pat"
RAISON_MATERIEL_INSUFFISANT = "materiel_insuffisant"
RAISON_TRIPLE_REPETITION = "triple_repetition"
RAISON_75_COUPS = "75_coups"
# Issue #492 : promotion confirmée gagnante par les tables Syzygy locales
# (voir _fin_promotion_confirmee ci-dessous) — jamais produite pour une
# finale de catégorie "mat" (voir PartieFinale._categorie).
RAISON_PROMOTION = "promotion"

_NOM_PIECE_PROMUE = {
    chess.QUEEN: "dame",
    chess.ROOK: "tour",
    chess.BISHOP: "fou",
    chess.KNIGHT: "cavalier",
}


def camp_depuis_str(camp: str) -> bool:
    """"blancs"/"noirs" -> chess.WHITE/chess.BLACK (même convention que les
    autres modules du paquet finales)."""
    return chess.WHITE if camp == "blancs" else chess.BLACK


def camp_vers_str(couleur: bool) -> str:
    return "blancs" if couleur == chess.WHITE else "noirs"


def determiner_camp_perdant(board: chess.Board) -> bool | None:
    """Camp qui n'a, sur `board`, que son roi (aucune autre pièce) — à
    appeler UNE SEULE FOIS, sur la position de DÉPART de la finale, avant
    tout coup : c'est une propriété du matériel de la finale, fixée même
    si les camps sont inversés (voir docstring de module). Retourne None si
    aucun camp ou les deux camps sont dans ce cas (ex. position K vs K,
    hors périmètre réel de la bibliothèque)."""
    camps_roi_seul = []
    for couleur in (chess.WHITE, chess.BLACK):
        a_autre_piece = any(
            piece.color == couleur and piece.piece_type != chess.KING
            for piece in board.piece_map().values()
        )
        if not a_autre_piece:
            camps_roi_seul.append(couleur)
    if len(camps_roi_seul) == 1:
        return camps_roi_seul[0]
    return None


def cases_hachurees(board: chess.Board, camp_perdant: bool | None, camp_alain: bool | None = None) -> list[str]:
    """Cases adjacentes au roi du camp CIBLE qui lui sont interdites :
    occupées par une pièce alliée, ou attaquées par l'autre camp
    (indépendamment du trait). Camp cible : `camp_perdant` (roi seul au
    départ) s'il est connu — propriété du matériel, inchangée par cette
    issue, toujours utilisée telle quelle ailleurs (règle des 50 coups
    notamment, voir docstring de module). Issue #512, point 10 : quand
    AUCUN camp n'est réduit à son seul roi (`camp_perdant is None`), la
    case à cocher restait sans aucun effet visible, prise par Alain pour
    un bug — les hachures ciblent alors le roi de l'ADVERSAIRE D'ALAIN
    (`not camp_alain`, fourni par l'appelant, jamais déduit ici). Liste
    vide si aucun camp cible ne peut être déterminé (camp_alain absent
    aussi) ou si ce roi est absent du plateau (ne devrait pas arriver en
    pratique)."""
    camp_cible = camp_perdant
    if camp_cible is None:
        if camp_alain is None:
            return []
        camp_cible = not camp_alain
    case_roi = board.king(camp_cible)
    if case_roi is None:
        return []
    restreintes = []
    for case in chess.SquareSet(chess.BB_KING_ATTACKS[case_roi]):
        piece = board.piece_at(case)
        if piece is not None and piece.color == camp_cible:
            restreintes.append(chess.square_name(case))
        elif board.is_attacked_by(not camp_cible, case):
            restreintes.append(chess.square_name(case))
    return restreintes


def etat_fin_partie(board: chess.Board) -> dict | None:
    """Fin de partie décidée par le SERVEUR SEUL (jamais par réclamation) :
    mat, pat, matériel insuffisant, triple répétition déjà survenue, 75
    coups sans prise ni coup de pion. None tant que la partie continue,
    sinon {"gagnant": "blancs" | "noirs" | None (nulle), "raison": str}."""
    if board.is_checkmate():
        return {"gagnant": camp_vers_str(not board.turn), "raison": RAISON_ECHEC_ET_MAT}
    if board.is_stalemate():
        return {"gagnant": None, "raison": RAISON_PAT}
    if board.is_insufficient_material():
        return {"gagnant": None, "raison": RAISON_MATERIEL_INSUFFISANT}
    if board.is_repetition(3):
        return {"gagnant": None, "raison": RAISON_TRIPLE_REPETITION}
    if board.is_seventyfive_moves():
        return {"gagnant": None, "raison": RAISON_75_COUPS}
    return None


def _fin_promotion_confirmee(board: chess.Board, promotion: int) -> dict | None:
    """Issue #492 : `board` = position obtenue juste après une promotion
    (camp adverse au trait, aucune fin "dure" déjà détectée par
    etat_fin_partie — l'appelant ne doit jamais appeler cette fonction
    sinon). Sonde les tables Syzygy LOCALES SEULES (jamais le service en
    ligne, jamais un appel moteur) : retourne la fin de partie si elles
    confirment que le camp qui vient de promouvoir GAGNE dans cette
    position précise, sinon None (tables absentes, position hors
    périmètre, ou gain non confirmé — nulle ou perte, ex. une dame
    aussitôt prise par le roi adverse n'est alors jamais une réussite) :
    la partie continue alors normalement, comme avant cette issue.

    `probe_dtz` est du point de vue du camp AU TRAIT dans `board`, donc
    l'ADVERSAIRE du camp qui vient de promouvoir (voir syzygy_tables.py) —
    négatif : ce camp au trait PERD, donc le camp qui a promu GAGNE."""
    dtz = syzygy_tables.probe_dtz(board)
    if dtz is None or dtz >= 0:
        return None
    camp_qui_a_promu = not board.turn
    return {
        "gagnant": camp_vers_str(camp_qui_a_promu),
        "raison": RAISON_PROMOTION,
        # Jamais "dame" en dur (#492) : la même règle vaut pour une
        # promotion en tour/fou/cavalier — repli "dame" uniquement
        # défensif (ne devrait jamais arriver, promotion toujours l'une
        # des quatre, move.promotion déjà vérifié non None par l'appelant).
        "piece_promue": _NOM_PIECE_PROMUE.get(promotion, "dame"),
    }


class PartieFinale:
    """Une partie de finale en cours — voir docstring de module pour le
    détail des règles appliquées. `jouer_fn(board) -> chess.Move | None` est
    injecté par l'appelant (même principe que les autres modules du
    paquet) : jamais aucun moteur réel importé ici."""

    def __init__(
        self, fen: str, camp_alain: str, camps_inverses: bool, jouer_fn, juger_coup_fn=None,
        categorie: str = "finale",
    ) -> None:
        # Conservé pour "Camps inversés" (issue #484) : relance la finale
        # depuis cette même position de départ, jamais recalculé depuis
        # self.board (qui avance au fil de la partie).
        self._fen_depart = fen
        self.board = chess.Board(fen)
        # Position de DÉPART (avant tout coup, y compris l'éventuelle
        # ouverture de l'adversaire ci-dessous) — sert à numéroter l'historique
        # affiché (étape 2b, issue #482) : "1... Kd7 2. Kd5 Ke7" si les Noirs
        # ouvrent, jamais "1. Kd7 Kd5".
        self._camp_depart = self.board.turn
        self._fullmove_depart = self.board.fullmove_number
        # Propriété du matériel de la finale — AVANT tout coup, jamais
        # recalculée ensuite (voir determiner_camp_perdant).
        self.camp_perdant = determiner_camp_perdant(self.board)
        self._camp_alain_base = camp_depuis_str(camp_alain)
        self.camps_inverses = bool(camps_inverses)
        self._jouer_fn = jouer_fn
        # Issue #492 : "finale" (défaut) ou "mat" — seule "finale" applique
        # la fin "promotion confirmée gagnante" (voir _pousser_coup), jamais
        # "mat" (le but y est le mat lui-même, pas la promotion).
        self._categorie = categorie
        # Issue #489 : juger_coup_fn(fen_avant, move) -> dict | None — None
        # par défaut (jamais aucun jugement), pour les appelants/tests
        # antérieurs à cette issue qui ne le fournissent pas.
        self._juger_coup_fn = juger_coup_fn or (lambda fen_avant, move: None)
        self.coups_san: list[str] = []
        # Parallèle à coups_san (même index, même longueur) — None pour
        # tout coup de l'adversaire ou tout coup d'Alain non fautif/non
        # inutile (voir _pousser_coup/jouer_coup_alain_seul).
        self.coup_du: list[dict | None] = []
        # Affichage COURANT (case rouge + ligne d'état) : persiste pendant
        # la réflexion de l'ordinateur, jusqu'au coup SUIVANT d'Alain (voir
        # docstring de module) — distinct de coup_du, qui garde la trace de
        # TOUS les coups passés pour la liste.
        self.dernier_coup_du: dict | None = None
        # Jeton du jugement en attente (issue #489, voir
        # juger_dernier_coup_alain) — (fen_avant, move, index dans coup_du)
        # posé par jouer_coup_alain_seul, consommé UNE SEULE FOIS par
        # l'appelant APRÈS avoir affiché le coup d'Alain (jamais avant,
        # pour ne jamais retarder cet affichage).
        self._jugement_en_attente: tuple[str, chess.Move, int] | None = None
        self.fin: dict | None = None
        self.cinquante_coups: dict | None = None
        # Coups joués par ALAIN seul (jamais ceux de l'adversaire, y compris
        # son coup d'ouverture ci-dessous) — seul compteur qui gouverne si
        # "Camps inversés" reste modifiable (issue #484, voir
        # changer_camps_inverses).
        self._coups_alain_joues = 0
        # Issue #496 (étape 4a) : nombre de coups HÉRITÉS d'une démonstration
        # (« Jouer à partir d'ici », voir depuis_demo ci-dessous) — jamais
        # annulables par « Reprendre mon coup » (voir sa docstring), puisque
        # aucun n'a été réellement joué par Alain. 0 pour une partie normale.
        self._coups_herites = 0

        # Si l'adversaire a le trait dans la FEN de départ, il joue avant
        # qu'Alain ne voie la position (dossier de portage, « Trait »).
        if self.board.turn != self.camp_alain:
            self._jouer_coup_adversaire()

    @classmethod
    def depuis_demo(
        cls, fen_depart: str, camp_alain: str, categorie: str,
        board_actuel: chess.Board, coups_san_herites: list[str],
        jouer_fn, juger_coup_fn=None,
    ) -> "PartieFinale":
        """« Jouer à partir d'ici » (issue #496, étape 4a) : construit une
        PartieFinale de partie libre qui REPREND la position atteinte par une
        démonstration (`board_actuel`, déjà avancée), avec les coups déjà
        montrés (`coups_san_herites`, SAN) conservés dans la liste affichée —
        mais jamais annulables par « Reprendre mon coup » (voir
        reprendre_mon_coup, `_coups_herites` ci-dessus), puisqu'aucun n'a été
        réellement joué par Alain. Toujours du côté NORMAL d'Alain
        (`camp_alain`, jamais inversé — une démonstration ne se regarde que de
        ce côté, voir docs/contexte/finales.md) : si c'est le tour de
        l'adversaire sur `board_actuel`, il joue tout de suite, comme à
        l'ouverture d'une partie normale.

        Construit l'instance par `cls.__new__` (jamais `__init__`, qui
        jouerait à tort l'ouverture de l'adversaire depuis `fen_depart` plutôt
        que depuis `board_actuel`) : TOUT attribut d'instance doit être posé
        ici, à la main — à tenir à jour si `__init__` en gagne un nouveau."""
        partie = cls.__new__(cls)
        partie._fen_depart = fen_depart
        partie.board = board_actuel.copy()
        board_depart = chess.Board(fen_depart)
        partie._camp_depart = board_depart.turn
        partie._fullmove_depart = board_depart.fullmove_number
        partie.camp_perdant = determiner_camp_perdant(board_depart)
        partie._camp_alain_base = camp_depuis_str(camp_alain)
        partie.camps_inverses = False
        partie._jouer_fn = jouer_fn
        partie._categorie = categorie
        partie._juger_coup_fn = juger_coup_fn or (lambda fen_avant, move: None)
        partie.coups_san = list(coups_san_herites)
        partie.coup_du = [None] * len(coups_san_herites)
        partie.dernier_coup_du = None
        partie._jugement_en_attente = None
        partie.fin = etat_fin_partie(partie.board)
        partie.cinquante_coups = None
        partie._coups_alain_joues = 0
        partie._coups_herites = len(coups_san_herites)
        partie._mettre_a_jour_cinquante_coups()
        if partie.fin is None and partie.board.turn != partie.camp_alain:
            partie._jouer_coup_adversaire()
        return partie

    @property
    def camp_alain(self) -> bool:
        return (not self._camp_alain_base) if self.camps_inverses else self._camp_alain_base

    @property
    def fen_depart(self) -> str:
        """Position de DÉPART de la partie (avant tout coup, y compris
        l'éventuel coup d'ouverture forcé de l'adversaire — voir
        __init__/depuis_demo) — accesseur public de `_fen_depart` (issue
        #516, construction du PGN copié, voir core/game_manager_modes/
        finales.py), jamais modifié depuis l'extérieur."""
        return self._fen_depart

    @property
    def coups_herites(self) -> int:
        """Nombre de coups HÉRITÉS (issue #496, « Jouer à partir d'ici » ;
        réutilisé par la répétition sans filet, issue #500, point 16, pour
        détecter qu'un « Reprendre mon coup » est revenu EXACTEMENT à la
        frontière d'avant l'écart — voir core/game_manager_modes/
        finales.py). Accesseur public de `_coups_herites`, jamais modifié
        depuis l'extérieur."""
        return self._coups_herites

    @property
    def coups_alain_joues(self) -> int:
        """Nombre de coups RÉELLEMENT joués par Alain (jamais les coups
        hérités ni l'ouverture automatique de l'adversaire) — accesseur
        public de `_coups_alain_joues`, jamais modifié depuis l'extérieur.
        Issue #528, partie B, point 11 : « Reprendre mon coup » qui ramène
        cette valeur à 0 retire le fichier `partie_N.pgn` de cette partie
        (voir core/game_manager_modes/finales.py)."""
        return self._coups_alain_joues

    def changer_camps_inverses(self, valeur: bool) -> bool:
        """« Camps inversés » (issue #484) : refusé (False, aucun effet) dès
        qu'Alain a joué au moins un coup — un coup d'ouverture de
        l'adversaire (trait de départ) ne bloque PAS le changement. Si
        accepté, relance la finale depuis sa position de DÉPART avec les
        camps échangés : historique vidé, puis l'adversaire rejoue son
        éventuel coup d'ouverture si, une fois les camps échangés, c'est
        lui qui a le trait de départ (jamais Alain, qui n'a par définition
        encore joué aucun coup ici). Issue #496 : refusé aussi si des coups
        hérités d'une démonstration (« Jouer à partir d'ici ») sont déjà
        dans l'historique — ce n'est alors plus la position de départ
        réelle de la finale."""
        if self._coups_alain_joues != 0 or self._coups_herites != 0:
            return False
        self.camps_inverses = bool(valeur)
        self.board = chess.Board(self._fen_depart)
        self.coups_san = []
        self.coup_du = []
        self.dernier_coup_du = None
        self._jugement_en_attente = None
        self.fin = None
        self.cinquante_coups = None
        self._coups_alain_joues = 0
        if self.board.turn != self.camp_alain:
            self._jouer_coup_adversaire()
        return True

    def _pousser_coup(self, move: chess.Move, jugement: dict | None = None) -> None:
        san = san_ep(self.board, move)
        promotion = move.promotion
        self.board.push(move)
        self.coups_san.append(san)
        self.coup_du.append(jugement)
        self.fin = etat_fin_partie(self.board)
        # Issue #492 : seulement si aucune fin "dure" (mat/pat/...) n'a déjà
        # la priorité (voir docstring de module), seulement pour la
        # catégorie "finale" (jamais "mat"), et seulement si CE coup est
        # bien une promotion — _fin_promotion_confirmee ne sonde jamais
        # inutilement sinon.
        if self.fin is None and promotion is not None and self._categorie == "finale":
            self.fin = _fin_promotion_confirmee(self.board, promotion)
        self._mettre_a_jour_cinquante_coups()

    def _mettre_a_jour_cinquante_coups(self) -> None:
        """Signal {"qui_defend", "type"} actif tant que halfmove_clock est
        à 100 ou plus (voir docstring de module : volontairement
        persistant, pas un flash au seul coup où le seuil est franchi)."""
        if self.camp_perdant is not None and self.board.halfmove_clock >= 100:
            qui_defend = "alain" if self.camp_perdant == self.camp_alain else "ordinateur"
            self.cinquante_coups = {
                "qui_defend": qui_defend,
                "type": "rappel" if qui_defend == "alain" else "proposition",
            }
        else:
            self.cinquante_coups = None

    def _jouer_coup_adversaire(self) -> None:
        coup = self._jouer_fn(self.board)
        if coup is None or coup not in self.board.legal_moves:
            # Moteur indisponible/erreur — jamais d'exception ; la partie
            # reste en l'état, en attente (aucun coup factice joué à sa place).
            return
        self._pousser_coup(coup)

    def jouer_coup_alain_seul(self, move: chess.Move) -> dict:
        """Joue SEULEMENT le coup d'Alain, sans la réponse de l'adversaire —
        permet à l'appelant (étape 2b, core/game_manager_modes/finales.py)
        d'afficher ce coup avant que le moteur ne réfléchisse, au lieu
        d'attendre les deux coups pour envoyer le premier évènement d'état
        (issue #482). Retourne l'état (voir etat()), avec une clé "erreur"
        en plus si le coup n'a pas été joué — jamais appelé dans ce cas."""
        if self.fin is not None:
            return {**self.etat(), "erreur": "partie_terminee"}
        if self.board.turn != self.camp_alain:
            return {**self.etat(), "erreur": "pas_le_trait"}
        if move not in self.board.legal_moves:
            return {**self.etat(), "erreur": "coup_illegal"}

        fen_avant = self.board.fen()
        self._pousser_coup(move)
        self._coups_alain_joues += 1
        # Issue #489 : jugement calculé PLUS TARD par
        # juger_dernier_coup_alain (appelant) — jamais ici, un appel moteur
        # à cet endroit retarderait l'affichage de CE coup (etat(),
        # retourné juste en dessous), ce que l'issue interdit explicitement.
        # L'affichage courant de la faute précédente disparaît dès
        # maintenant (coup SUIVANT d'Alain), avant même que le nouveau
        # jugement ne soit prêt.
        self.dernier_coup_du = None
        self._jugement_en_attente = (fen_avant, move, len(self.coup_du) - 1)
        return self.etat()

    def juger_dernier_coup_alain(self) -> dict | None:
        """À appeler par l'appelant APRÈS avoir affiché le coup d'Alain
        (jamais avant — voir jouer_coup_alain_seul ci-dessus), avant la
        réponse de l'adversaire (ou juste après une fin de partie sur son
        coup, qui peut aussi être jugée) : calcule le jugement (tables ou
        moteur, voir finale_coup_du.py) et le mémorise (coup_du ET
        dernier_coup_du). Jeton à usage unique
        (self._jugement_en_attente, posé par jouer_coup_alain_seul) : sans
        effet si la partie a changé depuis (« Reprendre mon coup »/« Camps
        inversés » reçus entre-temps, sous le même partie_lock — l'index
        ne correspond alors plus au même coup, ou a disparu) — jamais un
        jugement recalculé ou réappliqué à une position périmée."""
        attente = self._jugement_en_attente
        self._jugement_en_attente = None
        if attente is None:
            return None
        fen_avant, move, index = attente
        if index >= len(self.coup_du) or self.coup_du[index] is not None:
            return None
        jugement = None
        try:
            jugement = self._juger_coup_fn(fen_avant, move)
        except Exception:
            jugement = None
        self.coup_du[index] = jugement
        self.dernier_coup_du = jugement
        return jugement

    def jouer_coup_adversaire(self) -> dict:
        """Joue la réponse de l'adversaire (pleine force, injecté) si la
        partie continue après le coup d'Alain — ne fait rien si elle est
        déjà terminée (ex. coup de mat d'Alain). Voir jouer_coup_alain_seul
        ci-dessus : les deux méthodes, appelées l'une après l'autre, ont
        exactement le même effet que l'ancien jouer_coup_alain (toujours
        conservé ci-dessous, pour les appelants qui n'ont pas besoin de
        séparer les deux coups)."""
        if self.fin is None:
            self._jouer_coup_adversaire()
        return self.etat()

    def jouer_coup_alain(self, move: chess.Move) -> dict:
        """Joue le coup d'Alain, puis — si la partie continue — le coup de
        l'adversaire (pleine force, injecté). Retourne l'état (voir etat()),
        avec une clé "erreur" en plus si le coup n'a pas été joué. Issue
        #489 : appelle aussi juger_dernier_coup_alain() entre les deux,
        pour que ce raccourci (appelants qui n'ont pas besoin de séparer
        les deux coups, ex. tests) reste cohérent avec jouer_coup_alain_seul
        + jouer_coup_adversaire appelés séparément."""
        etat = self.jouer_coup_alain_seul(move)
        if "erreur" in etat:
            return etat
        self.juger_dernier_coup_alain()
        return self.jouer_coup_adversaire()

    def reprendre_mon_coup(self) -> bool:
        """Annule le dernier coup complet d'Alain (son coup, puis la
        réponse de l'adversaire si elle a suivi) — refusé (False, sans
        effet) s'il n'y a encore aucun coup d'Alain dans l'historique (ex.
        seule l'ouverture de trait de l'adversaire a été jouée). Issue
        #489 : vide aussi la trace du jugement du coup annulé (coup_du) et
        l'affichage courant (dernier_coup_du) — même comportement que
        ChessCoach (voir docstring de module), jamais conservé pour
        qu'Alain le rejoue. Issue #496 : ne remonte JAMAIS avant le premier
        coup réellement joué par Alain — un coup hérité d'une démonstration
        (« Jouer à partir d'ici », `_coups_herites`) n'est pas le sien et
        reste donc définitivement acquis, refusé (False) comme s'il n'y
        avait encore aucun coup à annuler."""
        if not self.coups_san:
            return False
        a_annuler = 2 if self.board.turn == self.camp_alain else 1
        if len(self.board.move_stack) - a_annuler < self._coups_herites:
            return False
        for _ in range(a_annuler):
            self.board.pop()
            self.coups_san.pop()
            self.coup_du.pop()
        self._coups_alain_joues -= 1
        self.fin = None
        self.dernier_coup_du = None
        self._jugement_en_attente = None
        self._mettre_a_jour_cinquante_coups()
        return True

    def etat(self) -> dict:
        """Résultats simples (types natifs seulement) que l'étape 2b
        transmettra à l'écran : position, coups joués (san_ep, notation
        anglaise), état de fin, proposition/rappel de nulle, cases
        hachurées."""
        return {
            "fen": self.board.fen(),
            "camp_alain": camp_vers_str(self.camp_alain),
            "camp_perdant": camp_vers_str(self.camp_perdant) if self.camp_perdant is not None else None,
            "camps_inverses": self.camps_inverses,
            # « Camps inversés » modifiable tant qu'Alain n'a joué aucun
            # coup — voir changer_camps_inverses (issue #484). Issue #496 :
            # aussi indisponible si la partie a hérité de coups d'une
            # démonstration (« Jouer à partir d'ici »).
            "camps_inverses_modifiable": self._coups_alain_joues == 0 and self._coups_herites == 0,
            # Issue #500, correctif A2 : coups RÉELLEMENT joués par Alain
            # lui-même (jamais ceux hérités d'une démonstration, voir
            # "Jouer à partir d'ici") — signal distinct de
            # "camps_inverses_modifiable" ci-dessus, qui mélange à tort les
            # deux (un coup hérité bloque aussi le changement de camps,
            # mais ne doit PAS déclencher la confirmation « partie non
            # terminée » d'un changement d'étape, Alain n'ayant encore rien
            # joué lui-même — voir docs/contexte/finales.md).
            "coups_alain_joues": self._coups_alain_joues,
            "trait": camp_vers_str(self.board.turn),
            # Camp/numéro de la position de DÉPART (avant tout coup) — pour
            # numéroter l'historique affiché (voir __init__, issue #482).
            "camp_depart": camp_vers_str(self._camp_depart),
            "fullmove_depart": self._fullmove_depart,
            "coups": list(self.coups_san),
            "fin": self.fin,
            "cinquante_coups": self.cinquante_coups,
            "hachures": cases_hachurees(self.board, self.camp_perdant, self.camp_alain),
            # Issue #489 : trace permanente par coup (parallèle à "coups",
            # même index) et affichage courant — voir docstring de module.
            "coup_du": list(self.coup_du),
            "dernier_coup_du": self.dernier_coup_du,
            # Issue #512, point 8 : dernier coup joué (Alain OU l'ordinateur),
            # pour le colorer sur l'échiquier — toujours recalculé depuis
            # `self.board.move_stack` (jamais une FEN reconstruite en cours
            # de partie, voir docstring de module), donc déjà à jour après
            # « Reprendre mon coup » et après un rechargement de page.
            "dernier_coup_uci": self.board.move_stack[-1].uci() if self.board.move_stack else None,
        }


def nouvelle_partie(
    entree_finale: dict, camps_inverses: bool, jouer_fn, juger_coup_fn=None,
) -> PartieFinale:
    """Construit une PartieFinale à partir d'une entrée de bibliothèque
    (nicsoft.modes.finales.finales.get_finales(), champs "fen"/"camp_alain",
    "categorie" optionnelle — "finale" par défaut, voir finales.py) — voir
    PartieFinale pour le détail des règles appliquées."""
    return PartieFinale(
        entree_finale["fen"], entree_finale["camp_alain"], camps_inverses, jouer_fn, juger_coup_fn,
        categorie=entree_finale.get("categorie", "finale"),
    )
