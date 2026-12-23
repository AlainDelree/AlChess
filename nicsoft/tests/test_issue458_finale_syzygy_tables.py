"""
nicsoft/tests/test_issue458_finale_syzygy_tables.py — AlChess (issue #458)

Socle du mode Finales (portage ChessCoach, voir docs/contexte/finales.md) :
sondage direct des tables Syzygy (nicsoft/modes/finales/syzygy_tables.py).

Aucune vraie table Syzygy ni accès réseau ici (consigne de l'issue) : une
fausse table (``_FauxTablebase``) est injectée directement sur le singleton
du module — ses valeurs DTZ sont choisies à la main pour vérifier la
convention de signe (point de vue du camp AU TRAIT) sans dépendre de
``~/NicLink/data/syzygy``. Un test dédié vérifie séparément le repli
silencieux quand le dossier est absent/vide (cas Windows de l'issue).
"""

import chess
import pytest

from nicsoft.modes.finales import syzygy_tables as st


@pytest.fixture(autouse=True)
def _reset_singleton():
    """Le singleton paresseux (_tablebase) ne doit jamais fuiter d'un test
    à l'autre — chaque test choisit explicitement son propre état."""
    ancien_tb = st._tablebase
    ancien_path = st.SYZYGY_PATH
    yield
    st._tablebase = ancien_tb
    st.SYZYGY_PATH = ancien_path


class _FauxTablebase:
    """Remplace chess.syzygy.Tablebase — probe_dtz(board) renvoie une
    valeur fixée par FEN (clé = board.board_fen() + trait), jamais un vrai
    fichier .rtbw/.rtbz lu."""

    def __init__(self, valeurs: dict, defaut: int | None = None):
        self._valeurs = valeurs
        self._defaut = defaut

    def probe_dtz(self, board):
        cle = (board.board_fen(), board.turn)
        if cle not in self._valeurs:
            if self._defaut is None:
                raise KeyError(f"position non préparée par le test : {cle}")
            return self._defaut
        return self._valeurs[cle]


# ── Convention de signe DTZ (point de vue du camp au trait) ────────────────

def test_probe_dtz_positif_si_le_camp_au_trait_gagne():
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    st._tablebase = _FauxTablebase({(board.board_fen(), board.turn): 43})
    assert st.probe_dtz(board) == 43


def test_probe_dtz_negatif_si_le_camp_au_trait_perd():
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    st._tablebase = _FauxTablebase({(board.board_fen(), board.turn): -8})
    assert st.probe_dtz(board) == -8


def test_probe_dtz_nul_si_nulle():
    board = chess.Board("8/8/8/8/8/k7/P7/K7 w - - 0 1")
    st._tablebase = _FauxTablebase({(board.board_fen(), board.turn): 0})
    assert st.probe_dtz(board) == 0


# ── Convention WDL : vérifiée via finale_tablebase._resultat_depuis_dtz,
# même fonction que celle réutilisée par le reste du mode (issue #458) —
# dtz > 0 => gagnant, < 0 => perdant, 0 => nulle, DU POINT DE VUE DU CAMP
# AU TRAIT (même convention que probe_dtz ci-dessus).

def test_convention_dtz_vers_resultat_gagnant_perdant_nulle():
    from nicsoft.modes.finales.finale_tablebase import _resultat_depuis_dtz
    assert _resultat_depuis_dtz(5) == "gagnant"
    assert _resultat_depuis_dtz(-5) == "perdant"
    assert _resultat_depuis_dtz(0) == "nulle"


# ── dans_le_perimetre / MAX_PIECES ──────────────────────────────────────

def test_dans_le_perimetre_jusqu_a_5_pieces():
    board4 = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")  # K+N+B vs K, 4 pièces
    assert chess.popcount(board4.occupied) == 4
    assert st.dans_le_perimetre(board4)


def test_hors_perimetre_au_dela_de_5_pieces():
    board6 = chess.Board("7k/4p3/8/8/4K3/3N1B2/4Q3/8 w - - 0 1")
    assert chess.popcount(board6.occupied) == 6
    assert not st.dans_le_perimetre(board6)
    # Jamais sondé, même avec une "table" qui exploserait si on l'interrogeait.
    st._tablebase = _FauxTablebase({})
    assert st.probe_dtz(board6) is None


# ── distances_dtz_coups_gagnants / coup_le_plus_rapide ──────────────────

def test_distances_dtz_coups_gagnants_et_coup_le_plus_rapide():
    # Position fictive à 2 coups légaux, tous deux gagnants pour le trait.
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    e4f5 = chess.Move.from_uci("e4f5")
    e4e3 = chess.Move.from_uci("e4e3")
    assert e4f5 in board.legal_moves and e4e3 in board.legal_moves

    valeurs = {(board.board_fen(), board.turn): 10}
    board.push(e4f5)
    valeurs[(board.board_fen(), board.turn)] = -2  # gagnant pour Blancs (4 demi-coups plus vite)
    board.pop()
    board.push(e4e3)
    valeurs[(board.board_fen(), board.turn)] = -10  # gagnant mais plus lent
    board.pop()

    # Tous les autres coups légaux de ce roi : gagnants aussi, mais bien
    # plus lents (valeur par défaut) — n'affecte pas coup_le_plus_rapide.
    st._tablebase = _FauxTablebase(valeurs, defaut=-20)
    distances = st.distances_dtz_coups_gagnants(board)
    assert distances is not None
    assert distances["e4f5"] == 2
    assert distances["e4e3"] == 10

    uci, dist = st.coup_le_plus_rapide(distances)
    assert uci == "e4f5"
    assert dist == 2


def test_distances_dtz_coups_gagnants_none_si_position_de_depart_pas_gagnante():
    board = chess.Board("8/8/8/8/8/k7/P7/K7 w - - 0 1")
    st._tablebase = _FauxTablebase({(board.board_fen(), board.turn): 0})
    assert st.distances_dtz_coups_gagnants(board) is None


def test_distances_dtz_coups_gagnants_repli_total_si_une_seule_sonde_echoue():
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    # Position de départ préparée, mais aucun coup enfant préparé :
    # KeyError levée par le faux tablebase -> doit remonter comme un échec
    # de sonde, jamais une exception propagée (voir contrat probe_dtz).

    class _FauxTablebaseAvecEchecPartiel(_FauxTablebase):
        def probe_dtz(self, board):
            cle = (board.board_fen(), board.turn)
            if cle in self._valeurs:
                return self._valeurs[cle]
            raise RuntimeError("sonde en échec pour ce coup précis")

    st._tablebase = _FauxTablebaseAvecEchecPartiel({(board.board_fen(), board.turn): 10})
    assert st.distances_dtz_coups_gagnants(board) is None


# ── distance_corrigee (issue #488) ───────────────────────────────────────

def test_distance_corrigee_coup_normal_inchange():
    # Ni mat, ni coup de pion/une prise : v inchangé, comportement IDENTIQUE
    # à avant l'issue #488.
    assert st.distance_corrigee(7, zeroing=False, mat=False) == (7, 7)


def test_distance_corrigee_coup_de_pion_ou_prise_vaut_1():
    # Garde le gain, remet le compteur à zéro : distance 1, la DTZ brute
    # (14) ne sert plus qu'à départager (distance_phase_suivante).
    assert st.distance_corrigee(14, zeroing=True, mat=False) == (1, 14)


def test_distance_corrigee_mat_vaut_1_quelle_que_soit_v():
    assert st.distance_corrigee(99, zeroing=False, mat=True) == (1, 99)
    assert st.distance_corrigee(99, zeroing=True, mat=True) == (1, 99)


# ── coup_le_plus_rapide : départage ──────────────────────────────────────

def test_coup_le_plus_rapide_departage_alphabetique_puis_par_coup_moteur():
    distances = {"c4c5": 4, "e8e7": 4, "e8d7": 4}
    uci, _ = st.coup_le_plus_rapide(distances)
    assert uci == "c4c5"
    uci2, _ = st.coup_le_plus_rapide(distances, coup_moteur_uci="e8e7")
    assert uci2 == "e8e7"
    # Coup moteur hors de la liste : repli sur l'ordre alphabétique.
    uci3, _ = st.coup_le_plus_rapide(distances, coup_moteur_uci="a1a2")
    assert uci3 == "c4c5"


def test_coup_le_plus_rapide_mat_immediat_avant_tout():
    # Issue #488 : un mat (distance 1) passe avant un autre coup à distance égale qui
    # n'est pas un mat (ici, normalement a1a2 serait choisi alphabétiquement).
    distances = {"a1a2": 1, "b1b2": 1}
    uci, dist = st.coup_le_plus_rapide(distances, mats={"b1b2"})
    assert uci == "b1b2"
    assert dist == 1


def test_coup_le_plus_rapide_departage_coups_de_pion_par_phase_suivante():
    # Issue #488 : e7e8q et e7e8r à distance corrigée égale (1) : départagés par la plus
    # petite distance de la phase suivante (dame mate plus vite que tour).
    distances = {"e7e8q": 1, "e7e8r": 1, "d7d6": 2}
    uci, dist = st.coup_le_plus_rapide(
        distances,
        distances_phase_suivante={"e7e8q": 14, "e7e8r": 24, "d7d6": 2},
        zeroing={"e7e8q", "e7e8r"},
    )
    assert uci == "e7e8q"
    assert dist == 1


def test_coup_le_plus_rapide_sans_parametres_optionnels_comportement_inchange():
    # distances_phase_suivante/zeroing/mats absents (None) : comportement
    # STRICTEMENT identique à avant l'issue #488 (pas de régression pour un
    # appelant qui ne les fournit pas).
    distances = {"e7e8b": 1, "e7e8q": 1}
    uci, _ = st.coup_le_plus_rapide(distances)
    assert uci == "e7e8b"  # ordre alphabétique pur, aucune correction


def test_coup_le_plus_lent_distance_maximale():
    distances = {"h8g8": 10, "h8h7": 42, "h8g7": 20}
    uci, dist = st.coup_le_plus_lent(distances)
    assert uci == "h8h7"
    assert dist == 42


# ── distances_dtz_coups_preservant_resultat ──────────────────────────────

def test_distances_dtz_coups_preservant_resultat_nulle():
    # Position Philidor (nulle théorique, dtz=0) : seuls les coups qui
    # restent nuls sont gardés, jamais celui qui bascule en gagnant.
    board = chess.Board("5r2/5k2/5P2/5K2/8/8/8/3R4 b - - 0 1")
    f8d8 = chess.Move.from_uci("f8d8")
    f8h8 = chess.Move.from_uci("f8h8")
    assert f8d8 in board.legal_moves and f8h8 in board.legal_moves

    valeurs = {(board.board_fen(), board.turn): 0}
    board.push(f8d8)
    valeurs[(board.board_fen(), board.turn)] = 0  # reste nul
    board.pop()
    board.push(f8h8)
    valeurs[(board.board_fen(), board.turn)] = 15  # bascule en gagnant pour les Blancs
    board.pop()

    # Les autres coups de la tour noire : nuls aussi (valeur par défaut),
    # pour isoler f8h8 comme seul coup qui bascule le résultat.
    st._tablebase = _FauxTablebase(valeurs, defaut=0)
    info = st.distances_dtz_coups_preservant_resultat(board)
    assert info is not None
    assert info["resultat"] == 0
    assert "f8d8" in info["distances"]
    assert "f8h8" not in info["distances"]


def test_distances_dtz_coups_preservant_resultat_perdant():
    board = chess.Board("7k/8/8/5K2/8/3N1B2/8/8 b - - 1 1")
    coup = next(iter(board.legal_moves))
    valeurs = {(board.board_fen(), board.turn): -42}
    board.push(coup)
    valeurs[(board.board_fen(), board.turn)] = 41  # toujours perdant (resultat conservé)
    board.pop()
    # Tous les autres coups légaux : toujours perdants aussi (défaut).
    st._tablebase = _FauxTablebase(valeurs, defaut=41)
    info = st.distances_dtz_coups_preservant_resultat(board)
    assert info is not None
    assert info["resultat"] == -1
    assert info["distances"][coup.uci()] == 41


def test_distances_dtz_coups_preservant_resultat_none_hors_perimetre():
    fen = "7k/4p3/8/8/4K3/3N1B2/4Q3/8 w - - 0 1"
    board = chess.Board(fen)
    assert chess.popcount(board.occupied) == 6
    assert st.distances_dtz_coups_preservant_resultat(board) is None


# ── Reproduction exacte de l'issue #488 ──────────────────────────────────
# Position du rapport : le pion est sur le point de promouvoir (e8=Q gagne
# tout de suite), mais la distance DTZ BRUTE de la position obtenue (14
# pour e8=Q, 24 pour e8=R) semblait plus LENTE qu'un simple coup de roi qui
# n'avance à rien (2) — l'indice promenait le roi au lieu de faire dame.
# Ce test échoue AVANT la correction (distances_dtz_coups_preservant_resultat
# renverrait alors {"e7e8q": 14, "e7e8r": 24, ...}) et réussit APRÈS (1, 1,
# départagés par distances_phase_suivante).

FEN_ISSUE488 = "8/3KP3/8/8/8/8/1k6/8 w - - 0 1"


def _position_issue488():
    board = chess.Board(FEN_ISSUE488)
    assert {m.uci() for m in board.legal_moves} == {
        "e7e8q", "e7e8r", "e7e8b", "e7e8n",
        "d7e8", "d7d8", "d7c8", "d7c7", "d7e6", "d7d6", "d7c6",
    }
    valeurs = {(board.board_fen(), board.turn): 15}
    for uci, dtz_enfant in (
        ("e7e8q", -14), ("e7e8r", -24), ("e7e8b", -30), ("e7e8n", -40),
        ("d7e8", -4),
        ("d7d8", -2), ("d7c8", -2), ("d7c7", -2),
        ("d7e6", -2), ("d7d6", -2), ("d7c6", -2),
    ):
        board.push(chess.Move.from_uci(uci))
        valeurs[(board.board_fen(), board.turn)] = dtz_enfant
        board.pop()
    st._tablebase = _FauxTablebase(valeurs)
    return board


def test_distances_dtz_coups_preservant_resultat_corrige_promotion_issue488():
    board = _position_issue488()
    info = st.distances_dtz_coups_preservant_resultat(board)
    assert info is not None
    assert info["resultat"] == 1
    # Distance CORRIGÉE : une promotion qui garde le gain vaut 1, jamais la
    # DTZ brute (14/24/30/40) de la position obtenue.
    assert info["distances"]["e7e8q"] == 1
    assert info["distances"]["e7e8r"] == 1
    assert info["distances"]["e7e8b"] == 1
    assert info["distances"]["e7e8n"] == 1
    assert info["distances"]["d7e8"] == 4
    for uci in ("d7d8", "d7c8", "d7c7", "d7e6", "d7d6", "d7c6"):
        assert info["distances"][uci] == 2
    # Phase suivante : départage entre les 4 promotions à distance égale.
    assert info["distances_phase_suivante"]["e7e8q"] == 14
    assert info["distances_phase_suivante"]["e7e8r"] == 24
    assert info["zeroing"] == {"e7e8q", "e7e8r", "e7e8b", "e7e8n"}
    assert info["mats"] == frozenset()


def test_coup_le_plus_rapide_choisit_la_promotion_dame_issue488():
    board = _position_issue488()
    info = st.distances_dtz_coups_preservant_resultat(board)
    uci, distance = st.coup_le_plus_rapide(
        info["distances"],
        distances_phase_suivante=info["distances_phase_suivante"],
        zeroing=info["zeroing"],
        mats=info["mats"],
    )
    assert uci == "e7e8q"
    assert distance == 1


def test_distances_dtz_coups_gagnants_corrige_promotion_issue488():
    board = _position_issue488()
    distances = st.distances_dtz_coups_gagnants(board)
    assert distances is not None
    assert distances["e7e8q"] == 1
    assert distances["e7e8r"] == 1
    assert distances["d7e8"] == 4
    assert distances["d7d6"] == 2


# ── Repli silencieux quand les tables sont absentes/vides ────────────────

def test_dossier_absent_repli_silencieux_sans_exception(tmp_path):
    st.SYZYGY_PATH = tmp_path / "n_existe_pas"
    st._tablebase = None
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    assert st.probe_dtz(board) is None
    assert st.distances_dtz_coups_gagnants(board) is None
    assert st.distances_dtz_coups_preservant_resultat(board) is None


def test_dossier_vide_repli_silencieux_sans_exception(tmp_path):
    st.SYZYGY_PATH = tmp_path  # dossier réel, mais vide (aucune table dedans)
    st._tablebase = None
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    assert st.probe_dtz(board) is None
