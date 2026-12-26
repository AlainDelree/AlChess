"""
nicsoft/tests/test_issue450_bon_coup_aussi.py — AlChess

Issue #450 : Drill — reconnaître un « bon coup aussi » avec Stockfish (perte
sous BON_COUP_AUSSI_SEUIL_PIONS, voir nicsoft/modes/exercices/exercices.py)
sans le compter comme une erreur. La ligne préparée reste exigée pour
continuer ; seules les statistiques (poids des lignes, « Mes points
faibles », « réussie sans faute ») ne doivent pas être gonflées par un coup
qui n'était pas vraiment une faute.

Trois familles de tests, même esprit que test_issue424_engine_analysis_lines.py
et test_exercices_stats.py :
  (a) EngineAnalysisMixin.evaluate_move_loss_vs() — aucun vrai moteur, un
      faux `_engine_eval.analyse()` (binaires tiers jamais exécutés).
  (b) ExerciceSession._is_bon_coup_aussi() — faux moteur factice assigné à
      self._engine, sans navigateur ni échiquier.
  (c) Intégration — session réelle (VirtualBoard) avec un faux moteur, même
      pattern que test_exercices_stats.py (_RecordingBackend, isole_stats).
      Aucun test n'écrit dans le vrai fichier de statistiques de
      l'utilisateur (fixture `isole_stats`, STATS_JSON redirigé).
"""
import queue
import threading
import time

import chess
import chess.engine
import pytest

from nicsoft.core import ihm_port
from nicsoft.engine.engine_analysis import EngineAnalysisMixin
from nicsoft.modes.exercices import stats as ex_stats
from nicsoft.modes.exercices.exercices import (
    BON_COUP_AUSSI_SEUIL_PIONS,
    DrillSession,
    ExerciceSession,
)
from nicsoft.niclink.virtual_board import VirtualBoard


# ═══════════════════════════════════════════════════════════════════════
# (a) EngineAnalysisMixin.evaluate_move_loss_vs() — faux moteur
# ═══════════════════════════════════════════════════════════════════════

class _FakeLock:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _FakeEngineEval:
    """Imite chess.engine.SimpleEngine — jamais de vrai process Stockfish.

    Fidèle à python-chess sur un point précis (cause réelle du bug de
    l'issue #520) : une clé ("pv"/"score") n'est présente dans l'info
    renvoyée QUE si le bit correspondant a été demandé via `info=` — un
    faux moteur qui la renverrait toujours, quelles que soient les
    informations demandées, masquerait un oubli de bit dans le code
    appelant, comme avant cette issue."""

    def __init__(self, infos=None, exc=None):
        self._infos = infos
        self._exc = exc
        self.calls = []

    def analyse(self, board, limit, multipv=None, root_moves=None,
                info=chess.engine.INFO_ALL):
        self.calls.append({"limit": limit, "multipv": multipv, "root_moves": root_moves, "info": info})
        if self._exc is not None:
            raise self._exc
        return self._filtered(self._infos, info)

    @staticmethod
    def _filtered(infos, info):
        if infos is None:
            return infos

        def _one(d):
            d = dict(d)
            if not (info & chess.engine.INFO_SCORE):
                d.pop("score", None)
            if not (info & chess.engine.INFO_PV):
                d.pop("pv", None)
            return d

        if isinstance(infos, list):
            return [_one(d) for d in infos]
        return _one(infos)


class _Analyser(EngineAnalysisMixin):
    """N'override pas evaluate_move_loss_vs() : exerce le vrai code, seul
    `_engine_eval.analyse()` est remplacé (même patron que
    test_issue424_engine_analysis_lines.py::_RealGetMultipv)."""

    def __init__(self, fake_engine):
        self._fake_engine = fake_engine

    @property
    def _lock_eval(self):
        return _FakeLock()

    @property
    def _engine_eval(self):
        return self._fake_engine


def test_evaluate_move_loss_vs_calcule_la_perte_en_pions():
    board = chess.Board()
    played    = chess.Move.from_uci("g1f3")
    reference = chess.Move.from_uci("e2e4")
    infos = [
        {"pv": [played],    "score": chess.engine.PovScore(chess.engine.Cp(20), chess.WHITE)},
        {"pv": [reference], "score": chess.engine.PovScore(chess.engine.Cp(50), chess.WHITE)},
    ]
    fake = _FakeEngineEval(infos)
    analyser = _Analyser(fake)

    perte = analyser.evaluate_move_loss_vs(board, played, reference, time_limit=0.5)

    assert perte == pytest.approx(0.3)
    # Recherche limitée en TEMPS (jamais en profondeur fixe), restreinte
    # aux deux coups — jamais la recherche complète de l'écran d'analyse.
    assert fake.calls[0]["limit"] == chess.engine.Limit(time=0.5)
    assert fake.calls[0]["multipv"] == 2
    assert set(fake.calls[0]["root_moves"]) == {played, reference}


def test_evaluate_move_loss_vs_coup_meilleur_que_la_reference_est_negatif():
    board = chess.Board()
    played    = chess.Move.from_uci("g1f3")
    reference = chess.Move.from_uci("e2e4")
    infos = [
        {"pv": [played],    "score": chess.engine.PovScore(chess.engine.Cp(60), chess.WHITE)},
        {"pv": [reference], "score": chess.engine.PovScore(chess.engine.Cp(50), chess.WHITE)},
    ]
    analyser = _Analyser(_FakeEngineEval(infos))

    perte = analyser.evaluate_move_loss_vs(board, played, reference)

    assert perte == pytest.approx(-0.1)


def test_evaluate_move_loss_vs_moteur_indisponible_renvoie_none():
    class _SansMoteur(_Analyser):
        @property
        def _engine_eval(self):
            return None

    analyser = _SansMoteur(None)
    perte = analyser.evaluate_move_loss_vs(
        chess.Board(), chess.Move.from_uci("g1f3"), chess.Move.from_uci("e2e4"),
    )
    assert perte is None


def test_evaluate_move_loss_vs_exception_moteur_renvoie_none_sans_lever():
    fake = _FakeEngineEval(exc=RuntimeError("moteur mort"))
    analyser = _Analyser(fake)

    perte = analyser.evaluate_move_loss_vs(
        chess.Board(), chess.Move.from_uci("g1f3"), chess.Move.from_uci("e2e4"),
    )
    assert perte is None


def test_evaluate_move_loss_vs_coup_manquant_dans_les_lignes_renvoie_none():
    """Un des deux coups n'apparaît dans aucune "pv" retournée (moteur trop
    lent/capricieux pour le temps imparti) : repli sur None, jamais un
    résultat partiel ou deviné."""
    board = chess.Board()
    played = chess.Move.from_uci("g1f3")
    infos = [{"pv": [played], "score": chess.engine.PovScore(chess.engine.Cp(20), chess.WHITE)}]
    analyser = _Analyser(_FakeEngineEval(infos))

    perte = analyser.evaluate_move_loss_vs(board, played, chess.Move.from_uci("e2e4"))
    assert perte is None


# ═══════════════════════════════════════════════════════════════════════
# (b) ExerciceSession._is_bon_coup_aussi() — moteur factice sur self._engine
# ═══════════════════════════════════════════════════════════════════════

class _FakeEngineLoss:
    """Moteur factice injecté dans session._engine — jamais de vrai
    Stockfish lancé dans les tests (engines/ reste en lecture seule)."""

    def __init__(self, loss=None, exc=None):
        self.loss = loss
        self.exc = exc
        self.calls = []

    def evaluate_move_loss_vs(self, board, move_played, move_reference, time_limit=0.5):
        self.calls.append((move_played.uci(), move_reference.uci(), time_limit))
        if self.exc is not None:
            raise self.exc
        return self.loss


def _ligne(source, nom, line, camp="white", init=None):
    return {
        "id": source.replace(".pgn", ""), "eco": "", "nom": nom, "desc": "",
        "init": init or [], "line": line, "camp_suggere": camp, "book": "",
        "source": source,
    }


def test_is_bon_coup_aussi_sous_le_seuil():
    session = ExerciceSession(VirtualBoard(), _ligne("l1.pgn", "Test", ["d2d4", "d7d5"]), "white", 1)
    session._engine = _FakeEngineLoss(loss=BON_COUP_AUSSI_SEUIL_PIONS - 0.01)
    assert session._is_bon_coup_aussi(chess.Move.from_uci("g1f3"), chess.Move.from_uci("d2d4")) is True


def test_is_bon_coup_aussi_au_dessus_du_seuil():
    session = ExerciceSession(VirtualBoard(), _ligne("l1.pgn", "Test", ["d2d4", "d7d5"]), "white", 1)
    session._engine = _FakeEngineLoss(loss=BON_COUP_AUSSI_SEUIL_PIONS + 0.01)
    assert session._is_bon_coup_aussi(chess.Move.from_uci("g1f3"), chess.Move.from_uci("d2d4")) is False


def test_is_bon_coup_aussi_exactement_au_seuil_est_une_erreur():
    """< seuil, jamais <= : une perte égale au seuil reste une erreur."""
    session = ExerciceSession(VirtualBoard(), _ligne("l1.pgn", "Test", ["d2d4", "d7d5"]), "white", 1)
    session._engine = _FakeEngineLoss(loss=BON_COUP_AUSSI_SEUIL_PIONS)
    assert session._is_bon_coup_aussi(chess.Move.from_uci("g1f3"), chess.Move.from_uci("d2d4")) is False


def test_is_bon_coup_aussi_moteur_absent_replie_sur_erreur():
    session = ExerciceSession(VirtualBoard(), _ligne("l1.pgn", "Test", ["d2d4", "d7d5"]), "white", 1)
    assert session._engine is None
    assert session._is_bon_coup_aussi(chess.Move.from_uci("g1f3"), chess.Move.from_uci("d2d4")) is False


def test_is_bon_coup_aussi_evaluation_none_replie_sur_erreur():
    session = ExerciceSession(VirtualBoard(), _ligne("l1.pgn", "Test", ["d2d4", "d7d5"]), "white", 1)
    session._engine = _FakeEngineLoss(loss=None)
    assert session._is_bon_coup_aussi(chess.Move.from_uci("g1f3"), chess.Move.from_uci("d2d4")) is False


def test_is_bon_coup_aussi_exception_moteur_replie_sur_erreur_sans_lever():
    session = ExerciceSession(VirtualBoard(), _ligne("l1.pgn", "Test", ["d2d4", "d7d5"]), "white", 1)
    session._engine = _FakeEngineLoss(exc=RuntimeError("moteur mort"))
    assert session._is_bon_coup_aussi(chess.Move.from_uci("g1f3"), chess.Move.from_uci("d2d4")) is False


# ═══════════════════════════════════════════════════════════════════════
# (c) Intégration — session réelle (VirtualBoard), même pattern que
#     test_exercices_stats.py.
# ═══════════════════════════════════════════════════════════════════════

class _RecordingBackend(ihm_port._NullBackend):
    def __init__(self):
        super().__init__()
        self.events = []

    def send_event(self, event_type, data):
        self.events.append((event_type, data))

    def get_action(self, timeout=0.0):
        try:
            return self.action_queue.get(timeout=timeout)
        except queue.Empty:
            return None


@pytest.fixture
def isole_stats(tmp_path, monkeypatch):
    path = tmp_path / "mes_lignes_stats.json"
    monkeypatch.setattr(ex_stats, "STATS_JSON", path)
    return path


@pytest.fixture
def backend(monkeypatch):
    b = _RecordingBackend()
    monkeypatch.setattr(ihm_port, "_backend", b)
    return b


def _run_and_wait(session, backend):
    thread = threading.Thread(target=session.run, daemon=True)
    thread.start()
    return thread


def _abandon(backend, thread, timeout=3.0):
    backend.action_queue.put({"type": "exercice_back"})
    thread.join(timeout=timeout)
    assert not thread.is_alive(), "la session ne s'est pas terminée après exercice_back"


def _play_and_settle(nl_inst, uci, delay=0.3):
    nl_inst.post_move(uci)
    time.sleep(delay)


def test_bon_coup_aussi_sous_le_seuil_pas_d_erreur_ni_de_poids(isole_stats, backend):
    """Un coup hors théorie mais sous le seuil Stockfish n'est jamais
    compté comme une erreur : wrong_uci reste vide, le coup va dans
    good_uci, et la ligne reste "réussie sans faute" une fois le coup
    préparé finalement joué."""
    ligne = _ligne("l1.pgn", "Test", ["d2d4", "d7d5"])
    session = ExerciceSession(VirtualBoard(), ligne, "white", 1)
    session._engine = _FakeEngineLoss(loss=0.1)  # sous BON_COUP_AUSSI_SEUIL_PIONS
    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session, backend)
    try:
        _play_and_settle(session.nl_inst, "g1f3")        # bon coup aussi (faux moteur)
        _play_and_settle(session.nl_inst, "d2d4", 1.5)    # coup préparé — fin de ligne
    finally:
        _abandon(backend, thread)

    positions = session._stats.data["positions"]
    assert len(positions) == 1
    passage = next(iter(positions.values()))["passages"][0]
    assert passage["attempts"] == 1          # jamais compté comme essai raté
    assert passage["wrong_uci"] == []
    assert passage["good_uci"] == ["g1f3"]

    lines = session._stats.data["lines"]
    assert lines["l1.pgn"]["played"] == 1
    assert lines["l1.pgn"]["flawless"] == 1  # « réussie sans faute » malgré le détour

    # Événement envoyé au front : annoncé comme "bon coup aussi", pas une
    # vraie sortie de théorie.
    out_of_book = [e for e in backend.events if e[0] == "exercice_out_of_book"]
    assert len(out_of_book) == 1
    assert out_of_book[0][1]["bon_coup_aussi"] is True

    # Poids Drill (lignes ratées en priorité) inchangé : un "bon coup
    # aussi" seul ne doit jamais faire monter le score de rate récent.
    assert session._stats.line_recent_miss_score("l1.pgn") == 0.0


def test_au_dessus_du_seuil_reste_une_erreur(isole_stats, backend):
    """Comportement actuel inchangé : au-delà du seuil, le coup hors
    théorie reste une vraie erreur (poids/statistiques gonflés comme
    avant cette issue)."""
    ligne = _ligne("l1.pgn", "Test", ["d2d4", "d7d5"])
    session = ExerciceSession(VirtualBoard(), ligne, "white", 1)
    session._engine = _FakeEngineLoss(loss=0.5)  # au-dessus de BON_COUP_AUSSI_SEUIL_PIONS
    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session, backend)
    try:
        _play_and_settle(session.nl_inst, "g1f3")        # erreur (faux moteur : perte 0.5 pion)
        _play_and_settle(session.nl_inst, "d2d4", 1.5)    # coup préparé — fin de ligne
    finally:
        _abandon(backend, thread)

    positions = session._stats.data["positions"]
    passage = next(iter(positions.values()))["passages"][0]
    assert passage["attempts"] == 2
    assert passage["wrong_uci"] == ["g1f3"]
    assert passage["good_uci"] == []

    lines = session._stats.data["lines"]
    assert lines["l1.pgn"]["flawless"] == 0

    out_of_book = [e for e in backend.events if e[0] == "exercice_out_of_book"]
    assert out_of_book[0][1]["bon_coup_aussi"] is False
    assert session._stats.line_recent_miss_score("l1.pgn") > 0.0


def test_moteur_indisponible_replie_sur_erreur_sans_bloquer(isole_stats, backend):
    """Issue #450, point 5 : Stockfish indisponible (self._engine jamais
    affecté, comme pour tout appelant existant sans moteur configuré) —
    repli silencieux sur le comportement actuel, aucun blocage."""
    ligne = _ligne("l1.pgn", "Test", ["d2d4", "d7d5"])
    session = ExerciceSession(VirtualBoard(), ligne, "white", 1)
    assert session._engine is None
    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session, backend)
    try:
        _play_and_settle(session.nl_inst, "g1f3")
        _play_and_settle(session.nl_inst, "d2d4", 1.5)
    finally:
        _abandon(backend, thread)

    positions = session._stats.data["positions"]
    passage = next(iter(positions.values()))["passages"][0]
    assert passage["attempts"] == 2
    assert passage["wrong_uci"] == ["g1f3"]


def test_drill_bon_coup_aussi_sous_le_seuil(isole_stats, backend):
    """Même mécanisme en Drill multi-lignes (périmètre principal de
    l'issue #450)."""
    ligne_a = _ligne("a.pgn", "Groupe", ["d2d4", "d7d5"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white")
    session._engine = _FakeEngineLoss(loss=0.0)
    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session, backend)
    try:
        _play_and_settle(session.nl_inst, "g1f3")        # bon coup aussi
        _play_and_settle(session.nl_inst, "d2d4", 1.5)    # coup préparé — fin de ligne
    finally:
        _abandon(backend, thread)

    lines = session._stats.data["lines"]
    assert lines["a.pgn"]["played"] == 1
    assert lines["a.pgn"]["flawless"] == 1


def test_drill_bon_coup_aussi_chemin_complet_moteur_fidele(isole_stats, backend):
    """Issue #520 : parcours complet d'un « bon coup aussi » en Drill, mais
    cette fois avec le VRAI code `EngineAnalysisMixin.evaluate_move_loss_vs`
    (pas `_FakeEngineLoss`, qui court-circuitait ce calcul) branché sur le
    faux moteur bas niveau FIDÈLE (filtre `info=` comme python-chess) — ce
    chemin n'avait jamais été exercé réellement avant la correction de
    cette issue, puisqu'avec le vrai Stockfish `evaluate_move_loss_vs`
    renvoyait toujours None (bug #520) et retombait silencieusement sur
    "erreur"."""
    played    = chess.Move.from_uci("g1f3")
    reference = chess.Move.from_uci("d2d4")
    infos = [
        {"pv": [played],    "score": chess.engine.PovScore(chess.engine.Cp(30), chess.WHITE)},
        {"pv": [reference], "score": chess.engine.PovScore(chess.engine.Cp(50), chess.WHITE)},
    ]
    fake_low_level = _FakeEngineEval(infos)  # perte réelle : 0.2 pion < seuil 0.3

    class _EngineFidele(_Analyser):
        pass

    ligne_a = _ligne("a.pgn", "Groupe", ["d2d4", "d7d5"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white")
    session._engine = _EngineFidele(fake_low_level)
    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session, backend)
    try:
        _play_and_settle(session.nl_inst, "g1f3")  # bon coup aussi (vrai calcul)

        # Coup de la préparation toujours exigé pour continuer : la ligne
        # n'est pas terminée après le "bon coup aussi" seul, et un AUTRE
        # coup hors théorie est encore refusé (pas d'avancement du board).
        out_of_book_avant = [e for e in backend.events if e[0] == "exercice_out_of_book"]
        end_avant = [e for e in backend.events if e[0] == "exercice_end_of_line"]
        assert len(out_of_book_avant) == 1
        assert out_of_book_avant[0][1]["bon_coup_aussi"] is True
        assert end_avant == []

        _play_and_settle(session.nl_inst, "d2d4", 1.5)  # coup préparé — fin de ligne
    finally:
        _abandon(backend, thread)

    # Appel moteur réellement fait avec SCORE + VARIANTE demandés (la
    # correction elle-même) — jamais seulement le score.
    assert fake_low_level.calls
    info_demande = fake_low_level.calls[0]["info"]
    assert info_demande & chess.engine.INFO_SCORE
    assert info_demande & chess.engine.INFO_PV

    # Ligne comptée « sans faute » malgré le détour.
    lines = session._stats.data["lines"]
    assert lines["a.pgn"]["played"] == 1
    assert lines["a.pgn"]["flawless"] == 1
    positions = session._stats.data["positions"]
    passage = next(iter(positions.values()))["passages"][0]
    assert passage["attempts"] == 1
    assert passage["wrong_uci"] == []
    assert passage["good_uci"] == ["g1f3"]

    # Bilan copié : le coup va dans « bon aussi », jamais dans les erreurs.
    es = ex_stats.ExerciceStats.load()
    mes_lignes = [ligne_a]
    report = ex_stats.build_report(es, mes_lignes, locale="fr")
    ligne_report = report["groups"][0]["lines"][0]
    assert ligne_report["top_errors"] == []
    assert len(ligne_report["top_goods"]) == 1
    assert ligne_report["top_goods"][0]["played_san"] == "Nf3"
    text = report["clipboard_text"]
    assert "bon aussi" in text
    assert "Nf3" in text


# ═══════════════════════════════════════════════════════════════════════
# (d) Affichage du bilan — « bons coups aussi » à part (build_report)
# ═══════════════════════════════════════════════════════════════════════

def test_build_report_separe_bons_coups_aussi_des_erreurs(isole_stats):
    es = ex_stats.ExerciceStats.load()
    es.record_line("l1.pgn", "Chigorine", True, 42.0)
    es.record_passage(
        ex_stats.position_key(chess.Board()),
        [], "d2d4", [], ["l1.pgn"], good_ucis=["g1f3", "g1f3"],
    )
    mes_lignes = [_ligne("l1.pgn", "Chigorine", ["d2d4"])]

    report = ex_stats.build_report(es, mes_lignes, locale="fr")
    ligne_report = report["groups"][0]["lines"][0]

    assert ligne_report["top_errors"] == []
    assert len(ligne_report["top_goods"]) == 1
    assert ligne_report["top_goods"][0]["played_san"] == "Nf3"
    assert ligne_report["top_goods"][0]["count"] == 2

    text = report["clipboard_text"]
    assert "Nf3 (x2)" in text
    assert "bon aussi" in text


def test_line_top_good_moves_isole_par_ligne(isole_stats):
    """Même isolation par ligne que line_top_errors (issue #442/#448),
    renforcée par l'issue #456 : un passage ambigu (`line_keys` à
    plusieurs entrées — l'ancien tirage du Drill, coup par coup, ne savait
    pas laquelle des lignes partageant la position était réellement
    jouée) est ignoré par cet affichage plutôt que compté pour chacune des
    lignes qu'il liste, pour ne jamais dupliquer un « bon coup aussi »
    sous plusieurs lignes."""
    es = ex_stats.ExerciceStats.load()
    es.record_passage("posA", ["d2d4"], "d7d5", [], ["a.pgn"], good_ucis=["g8f6"])
    es.record_passage("posA", ["d2d4"], "d7d5", [], ["a.pgn", "b.pgn"], good_ucis=["g8f6", "e7e6"])  # ambigu, legacy

    top_a, total_a = es.line_top_good_moves("a.pgn")
    assert total_a == 1  # le passage ambigu (legacy) n'est jamais compté ici
    assert top_a[0]["played_san"] == "Nf6" and top_a[0]["count"] == 1

    top_b, total_b = es.line_top_good_moves("b.pgn")
    assert total_b == 0  # b.pgn n'a aucun passage NON ambigu → jamais affichée, jamais dupliquée
    assert top_b == []
