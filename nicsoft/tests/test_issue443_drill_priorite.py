"""
nicsoft/tests/test_issue443_drill_priorite.py — NicLink

Tests issue #443 : case « Jouer en priorité les lignes ratées » du Drill
(tirage pondéré, basé sur les statistiques d'erreurs de l'issue #442).

Règle de poids testée : à chaque embranchement où l'adversaire choisit, un
coup qui mène vers une ligne récemment ratée reçoit un poids entre 1.0
(normal) et _DRILL_PRIORITY_CAP (plafond), calculé par une moyenne mobile
sur les derniers passages de cette ligne — jamais toute l'historique, donc
des réussites répétées le font redescendre progressivement vers 1.0.

Tout le tirage est testé sans dépendre du hasard réel : soit en appelant
directement DrillSession._fork_weight (pur, aucun aléa), soit en
monkeypatchant le module random (singleton global — un `import random`
local dans exercices.py référence le même objet).

Aucun test n'écrit dans le vrai fichier de statistiques de l'utilisateur :
STATS_JSON est redirigé vers tmp_path (fixture `isole_stats`, même pattern
que test_exercices_stats.py).
"""
import random

import chess
import pytest

from nicsoft.modes.exercices import stats as ex_stats
from nicsoft.modes.exercices.exercices import DrillSession, _DRILL_PRIORITY_CAP
from nicsoft.niclink.virtual_board import VirtualBoard


@pytest.fixture
def isole_stats(tmp_path, monkeypatch):
    """Redirige STATS_JSON vers un fichier temporaire — jamais le vrai
    fichier de statistiques de l'utilisateur."""
    path = tmp_path / "mes_lignes_stats.json"
    monkeypatch.setattr(ex_stats, "STATS_JSON", path)
    return path


def _ligne(source, nom, line, camp="white", init=None):
    return {
        "id": source.replace(".pgn", ""), "eco": "", "nom": nom, "desc": "",
        "init": init or [], "line": line, "camp_suggere": camp, "book": "",
        "source": source,
    }


def _make_drill(lignes, prioritize_missed=True):
    """Construit un DrillSession prêt pour _fork_weight/_pick_book_move,
    sans passer par run() (pas de thread, pas de plateau réel)."""
    session = DrillSession(VirtualBoard(), lignes, "white", prioritize_missed=prioritize_missed)
    session._stats = ex_stats.ExerciceStats.load()
    return session


# ── Lignes utilisées par les tests ───────────────────────────────────────────
# Fork sur la réponse adverse après 1.d4 (coup humain) : d7d5 (ligne "a.pgn")
# contre Cf6 (ligne "b.pgn"). Chacune continue par un coup humain testé
# (c2c4), pour qu'une position réellement enregistrée existe après le fork.
_LIGNE_A = _ligne("a.pgn", "Groupe A", ["d2d4", "d7d5", "c2c4"])
_LIGNE_B = _ligne("b.pgn", "Groupe B", ["d2d4", "g8f6", "c2c4"])


def _board_after_d4():
    board = chess.Board()
    board.push(chess.Move.from_uci("d2d4"))
    return board


def _record_passages(stats, pos_key, line_key, n, missed):
    """Enregistre n passages identiques (ratés si missed, réussis sinon)."""
    for _ in range(n):
        stats.record_passage(pos_key, ["d2d4"], "c2c4" if missed else "c2c4",
                              ["e2e4"] if missed else [], [line_key])


# ── Poids normal sans historique ─────────────────────────────────────────────

def test_poids_normal_quand_aucune_stat_enregistree(isole_stats):
    session = _make_drill([_LIGNE_A, _LIGNE_B])
    board = _board_after_d4()
    assert session._fork_weight(board, chess.Move.from_uci("d7d5")) == pytest.approx(1.0)
    assert session._fork_weight(board, chess.Move.from_uci("g8f6")) == pytest.approx(1.0)


# ── Poids plus fort pour une ligne ratée, jamais nul pour l'autre ──────────────

def test_poids_plus_fort_pour_la_ligne_ratee(isole_stats):
    session = _make_drill([_LIGNE_A, _LIGNE_B])
    board = _board_after_d4()
    pos_key_a = ex_stats.position_key(_apply(board, "d7d5"))
    _record_passages(session._stats, pos_key_a, "a.pgn", n=3, missed=True)

    poids_a = session._fork_weight(board, chess.Move.from_uci("d7d5"))
    poids_b = session._fork_weight(board, chess.Move.from_uci("g8f6"))

    assert poids_a > poids_b
    assert poids_b == pytest.approx(1.0)  # jamais ratée → poids normal, jamais nul
    assert poids_a > 1.0


def _apply(board, uci):
    b = board.copy()
    b.push(chess.Move.from_uci(uci))
    return b


# ── Poids plafonné même après de nombreux ratés d'affilée ───────────────────

def test_poids_plafonne_meme_apres_beaucoup_de_rates(isole_stats):
    session = _make_drill([_LIGNE_A, _LIGNE_B])
    board = _board_after_d4()
    pos_key_a = ex_stats.position_key(_apply(board, "d7d5"))
    _record_passages(session._stats, pos_key_a, "a.pgn", n=50, missed=True)

    poids_a = session._fork_weight(board, chess.Move.from_uci("d7d5"))

    assert poids_a < _DRILL_PRIORITY_CAP          # jamais dépassé (asymptote)
    assert poids_a > _DRILL_PRIORITY_CAP - 0.1     # mais s'en approche fortement


# ── Retour progressif au poids normal après des réussites ───────────────────

def test_retour_progressif_apres_reussites_repetees(isole_stats):
    session = _make_drill([_LIGNE_A, _LIGNE_B])
    board = _board_after_d4()
    pos_key_a = ex_stats.position_key(_apply(board, "d7d5"))
    _record_passages(session._stats, pos_key_a, "a.pgn", n=5, missed=True)
    poids_apres_rates = session._fork_weight(board, chess.Move.from_uci("d7d5"))
    assert poids_apres_rates > 2.0

    poids_precedent = poids_apres_rates
    for _ in range(8):
        _record_passages(session._stats, pos_key_a, "a.pgn", n=1, missed=False)
        poids_courant = session._fork_weight(board, chess.Move.from_uci("d7d5"))
        assert poids_courant < poids_precedent  # redescend à CHAQUE réussite, jamais d'un coup
        poids_precedent = poids_courant

    # Après plusieurs réussites d'affilée, retour proche de la normale.
    assert poids_precedent == pytest.approx(1.0, abs=0.1)


# ── Poids égaux après une remise à zéro des statistiques ────────────────────

def test_poids_egaux_apres_remise_a_zero(isole_stats):
    session = _make_drill([_LIGNE_A, _LIGNE_B])
    board = _board_after_d4()
    pos_key_a = ex_stats.position_key(_apply(board, "d7d5"))
    _record_passages(session._stats, pos_key_a, "a.pgn", n=10, missed=True)
    assert session._fork_weight(board, chess.Move.from_uci("d7d5")) > 1.0

    session._stats.reset(None)

    assert session._fork_weight(board, chess.Move.from_uci("d7d5")) == pytest.approx(1.0)
    assert session._fork_weight(board, chess.Move.from_uci("g8f6")) == pytest.approx(1.0)


# ── Case décochée : tirage inchangé (poids égaux, random.choice) ────────────

def test_case_decochee_tirage_inchange(isole_stats, monkeypatch):
    session = _make_drill([_LIGNE_A, _LIGNE_B], prioritize_missed=False)
    board = _board_after_d4()
    pos_key_a = ex_stats.position_key(_apply(board, "d7d5"))
    _record_passages(session._stats, pos_key_a, "a.pgn", n=10, missed=True)  # ratée, sans effet

    def _refuse_uniform(a, b):
        raise AssertionError("random.uniform ne doit jamais être appelé case décochée")
    monkeypatch.setattr(random, "uniform", _refuse_uniform)

    chosen = []
    real_choice = random.choice
    def _tracking_choice(seq):
        chosen.append(list(seq))
        return real_choice(seq)
    monkeypatch.setattr(random, "choice", _tracking_choice)

    move = session._pick_book_move(board)
    assert move is not None
    assert len(chosen) == 1  # bien passé par le tirage à poids égaux d'origine


# ── Case cochée : tirage pondéré, vérifié sans dépendre du hasard réel ──────

def test_case_cochee_tirage_pondere_sans_alea(isole_stats, monkeypatch):
    session = _make_drill([_LIGNE_A, _LIGNE_B], prioritize_missed=True)
    board = _board_after_d4()
    pos_key_a = ex_stats.position_key(_apply(board, "d7d5"))
    _record_passages(session._stats, pos_key_a, "a.pgn", n=10, missed=True)

    weight_a = session._fork_weight(board, chess.Move.from_uci("d7d5"))
    weight_b = session._fork_weight(board, chess.Move.from_uci("g8f6"))
    total = weight_a + weight_b

    captured_bounds = {}
    def _fake_uniform(a, b):
        captured_bounds["bounds"] = (a, b)
        return b - 0.001  # juste sous la borne haute → doit retomber dans le dernier intervalle
    monkeypatch.setattr(random, "uniform", _fake_uniform)
    monkeypatch.setattr(random, "choice", lambda seq: (_ for _ in ()).throw(
        AssertionError("random.choice ne doit jamais être appelé case cochée")))

    move = session._pick_book_move(board)

    assert captured_bounds["bounds"] == pytest.approx((0.0, total))
    # Entrées dans l'ordre du livre virtuel : d7d5 (a.pgn) ou g8f6 (b.pgn) — le
    # tirage "juste sous la borne haute" doit retomber sur la DERNIÈRE entrée
    # parcourue (celle dont le cumul atteint `total`), peu importe laquelle.
    entries = session._get_book_moves(board)
    assert move == entries[-1].move
