"""
nicsoft/tests/test_issue542_drill_detail_lignes.py — AlChess

Issue #542 : pour CHAQUE ligne jouée dans une séance de Drill, savoir à
quels passages (numérotés DANS cette ligne) elle a été ratée — complète la
courbe des erreurs de la séance (#541) sans la modifier.

Couverture :
  - DrillSession._on_drill_line_result transmet EN PLUS, au callback
    distinct `on_line_point`, {"key", "flawless"} — même gate que
    on_curve_point (jamais sur abandon ni passage "non compté"), jamais
    fusionné dans le point de la courbe elle-même.
  - nicsoft.core.game_manager_modes.exercices : accumulation en mémoire
    (_drill_line_points), remise à zéro à CHAQUE lancement de Drill, même
    pattern que _drill_curve (voir test_issue541_drill_courbe.py).
  - stats._drill_session_lines() : regroupement par ligne, filtrage sur
    mes_lignes, tri "ratées d'abord".
  - stats.build_report()/_render_clipboard_text : section "Dernière séance
    de Drill" du texte copiable — absente sans séance en mémoire ou sans
    ligne du groupe copié dans la séance, à jour à chaque appel.

Même pattern que test_issue541_drill_courbe.py (_RecordingBackend +
VirtualBoard + thread, isole_stats pour ne jamais écrire dans le vrai
fichier de statistiques de l'utilisateur).
"""
import queue
import threading
import time

import pytest

from nicsoft.core import ihm_port
from nicsoft.modes.exercices import stats as ex_stats
from nicsoft.modes.exercices.exercices import DrillSession, ExerciceSession
from nicsoft.niclink.virtual_board import VirtualBoard


@pytest.fixture
def isole_stats(tmp_path, monkeypatch):
    path = tmp_path / "mes_lignes_stats.json"
    monkeypatch.setattr(ex_stats, "STATS_JSON", path)
    return path


def _ligne(source, nom, line, camp="white", init=None, titre=None):
    d = {
        "id": source.replace(".pgn", ""), "eco": "", "nom": nom, "desc": "",
        "init": init or [], "line": line, "camp_suggere": camp, "book": "",
        "source": source,
    }
    if titre:
        d["titre"] = titre
    return d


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
def backend(monkeypatch):
    b = _RecordingBackend()
    monkeypatch.setattr(ihm_port, "_backend", b)
    return b


def _run_and_wait(session):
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


# ── Le callback on_line_point reçoit la clé de la ligne tirée ──────────────

def test_ligne_sans_faute_point_avec_cle(isole_stats, backend):
    line_points = []
    ligne_a = _ligne("a.pgn", "Groupe", ["d2d4", "d7d5"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white",
                            on_line_point=line_points.append)

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "d2d4", 1.5)
    finally:
        _abandon(backend, thread)

    assert line_points == [{"key": "a.pgn", "flawless": True}]


def test_ligne_avec_erreur_point_flawless_false(isole_stats, backend):
    line_points = []
    ligne_a = _ligne("a.pgn", "Groupe", ["d2d4", "d7d5"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white",
                            on_line_point=line_points.append)

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4")        # hors théorie
        _play_and_settle(session.nl_inst, "d2d4", 1.5)   # bon coup, fin de ligne
    finally:
        _abandon(backend, thread)

    assert line_points == [{"key": "a.pgn", "flawless": False}]


def test_plusieurs_lignes_un_point_chacune_avec_sa_cle(isole_stats, backend):
    line_points = []
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    ligne_b = _ligne("b.pgn", "Groupe", ["d2d4", "d7d5"])
    session = DrillSession(VirtualBoard(), [ligne_a, ligne_b], "white",
                            on_line_point=line_points.append)
    picks = [ligne_a, ligne_b]
    calls = []

    def fake_pick():
        calls.append(1)
        return picks[len(calls) - 1]

    session._pick_drill_line = fake_pick

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)
        backend.action_queue.put({"type": "exercice_retry"})
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(0.3)
        _play_and_settle(session.nl_inst, "c2c4")
        _play_and_settle(session.nl_inst, "d2d4", 1.5)
    finally:
        _abandon(backend, thread)

    assert line_points == [
        {"key": "a.pgn", "flawless": True},
        {"key": "b.pgn", "flawless": False},
    ]


def test_ligne_abandonnee_aucun_point(isole_stats, backend):
    line_points = []
    ligne_a = _ligne("a.pgn", "Groupe", ["d2d4", "d7d5"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white",
                            on_line_point=line_points.append)

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        session.nl_inst.post_move("d2d4")
        time.sleep(0.2)
    finally:
        _abandon(backend, thread)

    assert line_points == []


def test_passage_non_compte_aucun_point(isole_stats, backend):
    line_points = []
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    session = DrillSession(VirtualBoard(), [ligne_a], "white",
                            on_line_point=line_points.append)

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)
        assert len(line_points) == 1

        backend.action_queue.put({"type": "exercice_retry_same"})
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(0.3)
        _play_and_settle(session.nl_inst, "e2e4", 1.0)
    finally:
        _abandon(backend, thread)

    assert line_points == [{"key": "a.pgn", "flawless": True}]


def test_ligne_sans_source_jamais_de_point(isole_stats, backend):
    """Une ligne tirée sans clé "source" (jamais rencontré pour une ligne
    personnelle réelle, voir docstring de _on_drill_line_result) ne peut
    pas être rattachée de façon fiable à une ligne précise : aucun point
    n'est transmis au callback de détail, contrairement à celui de la
    courbe (qui l'ignore, lui, par construction)."""
    line_points = []
    curve_points = []
    ligne_sans_source = {
        "id": "x", "eco": "", "nom": "Sans source", "desc": "",
        "init": [], "line": ["e2e4"], "camp_suggere": "white", "book": "",
    }
    session = DrillSession(VirtualBoard(), [ligne_sans_source], "white",
                            on_curve_point=curve_points.append,
                            on_line_point=line_points.append)

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)
    finally:
        _abandon(backend, thread)

    assert curve_points == [{"total": 1, "wrong": 0, "flawless": True}]
    assert line_points == []


def test_ligne_seule_jamais_de_callback(isole_stats, backend):
    called = []
    ouverture = {
        "id": "o1", "nom": "Ouverture seule", "init": [], "line": ["e2e4"],
        "camp_suggere": "white", "book": "", "source": "seule.pgn",
    }
    session = ExerciceSession(VirtualBoard(), ouverture, "white")
    session._init_only = True
    session._lignes_for_stats = [dict(ouverture)]
    session._on_drill_line_result = lambda *a, **k: called.append((a, k))

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        _play_and_settle(session.nl_inst, "e2e4", 1.0)
    finally:
        _abandon(backend, thread)

    assert len(called) == 1
    assert called[0][0] == (True, 1, 0)


# ── Module game_manager_modes.exercices : accumulation + remise à zéro ─────

def test_module_accumule_et_reset_au_lancement_suivant(isole_stats, backend, monkeypatch):
    from nicsoft.core.game_manager_modes import exercices as gm_exercices

    monkeypatch.setattr(gm_exercices, "_drill_line_points", [])
    gm_exercices._record_drill_line_point({"key": "a.pgn", "flawless": False})
    gm_exercices._record_drill_line_point({"key": "a.pgn", "flawless": True})
    assert gm_exercices.get_drill_line_points() == [
        {"key": "a.pgn", "flawless": False},
        {"key": "a.pgn", "flawless": True},
    ]

    gm_exercices.get_drill_line_points().append({"key": "zzz", "flawless": False})
    assert len(gm_exercices.get_drill_line_points()) == 2

    gm_exercices._drill_line_points = []
    assert gm_exercices.get_drill_line_points() == []


# ── stats._drill_session_lines() : regroupement, filtrage, tri ─────────────

def test_drill_session_lines_regroupe_dans_l_ordre_d_apparition():
    mes_lignes = [_ligne("a.pgn", "Groupe", ["d2d4"]), _ligne("b.pgn", "Groupe", ["e2e4"])]
    points = [
        {"key": "a.pgn", "flawless": True},
        {"key": "b.pgn", "flawless": False},
        {"key": "a.pgn", "flawless": False},
    ]
    result = ex_stats._drill_session_lines(mes_lignes, points)
    # Les deux lignes sont ratées au moins une fois ici : tri stable, ordre
    # de 1re apparition conservé au sein de ce sous-groupe ("a.pgn" avant
    # "b.pgn", comme dans `points` ci-dessus) — voir le test dédié au tri
    # "ratées d'abord" ci-dessous pour un cas où l'ordre change réellement.
    assert [l["key"] for l in result] == ["a.pgn", "b.pgn"]
    a = next(l for l in result if l["key"] == "a.pgn")
    assert a["played"] == 2
    assert a["missed"] == [2]
    b = next(l for l in result if l["key"] == "b.pgn")
    assert b["played"] == 1
    assert b["missed"] == [1]


def test_drill_session_lines_ratees_avant_sans_faute_meme_jouees_avant():
    """"b.pgn" est jouée AVANT "a.pgn" dans la séance (1re apparition),
    mais jamais ratée — "a.pgn", ratée à son 2e passage, doit malgré tout
    passer devant elle dans le détail copiable (lignes ratées en premier,
    jamais l'ordre de la séance)."""
    mes_lignes = [_ligne("a.pgn", "Groupe", ["d2d4"]), _ligne("b.pgn", "Groupe", ["e2e4"])]
    points = [
        {"key": "b.pgn", "flawless": True},
        {"key": "a.pgn", "flawless": True},
        {"key": "a.pgn", "flawless": False},
    ]
    result = ex_stats._drill_session_lines(mes_lignes, points)
    assert [l["key"] for l in result] == ["a.pgn", "b.pgn"]
    assert result[0]["missed"] == [2]
    assert result[1]["missed"] == []


def test_drill_session_lines_ignore_cle_absente_de_mes_lignes():
    mes_lignes = [_ligne("a.pgn", "Groupe", ["d2d4"])]
    points = [{"key": "a.pgn", "flawless": True}, {"key": "supprimee.pgn", "flawless": False}]
    result = ex_stats._drill_session_lines(mes_lignes, points)
    assert [l["key"] for l in result] == ["a.pgn"]


def test_drill_session_lines_vide_si_aucun_point():
    mes_lignes = [_ligne("a.pgn", "Groupe", ["d2d4"])]
    assert ex_stats._drill_session_lines(mes_lignes, []) == []


def test_drill_session_lines_ligne_sans_faute_missed_vide():
    mes_lignes = [_ligne("a.pgn", "Groupe", ["d2d4"])]
    points = [{"key": "a.pgn", "flawless": True}, {"key": "a.pgn", "flawless": True}]
    result = ex_stats._drill_session_lines(mes_lignes, points)
    assert result == [{"key": "a.pgn", "label": result[0]["label"], "played": 2, "missed": []}]


# ── build_report()/_render_clipboard_text : section "Dernière séance" ─────

def test_build_report_sans_points_aucune_section_drill(isole_stats):
    es = ex_stats.ExerciceStats.load()
    es.record_line("a.pgn", "Groupe", True, 10)
    mes_lignes = [_ligne("a.pgn", "Groupe", ["d2d4"])]

    report = ex_stats.build_report(es, mes_lignes, locale="fr")
    assert "Dernière séance de Drill" not in report["clipboard_text"]

    report2 = ex_stats.build_report(es, mes_lignes, locale="fr", drill_line_points=[])
    assert "Dernière séance de Drill" not in report2["clipboard_text"]


def test_build_report_avec_points_section_drill_fr_et_en():
    es = ex_stats.ExerciceStats()
    mes_lignes = [
        _ligne("a.pgn", "Groupe", ["d2d4", "d7d5"], titre="Slave"),
        _ligne("b.pgn", "Groupe", ["e2e4", "e7e5"]),
    ]
    # "b.pgn" jouée (et jamais ratée) AVANT "a.pgn" dans la séance, mais
    # "a.pgn" (ratée à son 2e passage) doit malgré tout apparaître en
    # premier dans le texte (lignes ratées en premier).
    points = [
        {"key": "b.pgn", "flawless": True},
        {"key": "a.pgn", "flawless": True},
        {"key": "a.pgn", "flawless": False},
    ]

    report_fr = ex_stats.build_report(es, mes_lignes, locale="fr", drill_line_points=points)
    text_fr = report_fr["clipboard_text"]
    assert "— Dernière séance de Drill —" in text_fr
    idx_a = text_fr.index("Slave —")
    idx_b = text_fr.index("1.e4 e5")
    assert idx_a < idx_b
    assert "Slave — 1.d4 d5 : 2 passage(s), passage(s) raté(s) : 2" in text_fr
    assert "1.e4 e5 : 1 passage(s), aucune faute" in text_fr

    report_en = ex_stats.build_report(es, mes_lignes, locale="en", drill_line_points=points)
    text_en = report_en["clipboard_text"]
    assert "— Last Drill session —" in text_en
    assert "Slave — 1.d4 d5: 2 attempt(s), missed attempt(s): 2" in text_en
    assert "1.e4 e5: 1 attempt(s), no mistakes" in text_en


def test_build_report_ligne_sans_faute_aucune_faute_texte():
    es = ex_stats.ExerciceStats()
    mes_lignes = [_ligne("a.pgn", "Groupe", ["d2d4", "d7d5"])]
    points = [{"key": "a.pgn", "flawless": True}, {"key": "a.pgn", "flawless": True}]

    report = ex_stats.build_report(es, mes_lignes, locale="fr", drill_line_points=points)
    assert "2 passage(s), aucune faute" in report["clipboard_text"]


def test_build_report_groupe_filtre_ne_reprend_que_ses_lignes():
    """mes_lignes est déjà filtré par groupe AVANT build_report (comme le
    fait server.py::on_exercice_bilan_get) : la section "Dernière séance"
    doit suivre ce même filtre, même si la séance en mémoire contient
    aussi des lignes d'un autre groupe."""
    es = ex_stats.ExerciceStats()
    mes_lignes_groupe_a = [_ligne("a.pgn", "Groupe A", ["d2d4"])]
    points = [
        {"key": "a.pgn", "flawless": True},
        {"key": "b.pgn", "flawless": False},  # ligne du Groupe B, absente ici
    ]

    report = ex_stats.build_report(es, mes_lignes_groupe_a, locale="fr", drill_line_points=points)
    text = report["clipboard_text"]
    assert "Dernière séance de Drill" in text
    assert "Groupe A" not in text  # le libellé d'une ligne ne reprend pas le nom du groupe
    assert "b.pgn" not in text


def test_build_report_aucune_ligne_du_groupe_dans_la_seance_section_absente():
    es = ex_stats.ExerciceStats()
    mes_lignes_groupe_a = [_ligne("a.pgn", "Groupe A", ["d2d4"])]
    points = [{"key": "b.pgn", "flawless": False}]  # uniquement une autre ligne

    report = ex_stats.build_report(es, mes_lignes_groupe_a, locale="fr", drill_line_points=points)
    assert "Dernière séance de Drill" not in report["clipboard_text"]


# ── Handler socketio exercice_bilan_get : câblage réel du détail de séance ──

def test_handler_exercice_bilan_get_inclut_le_detail_de_seance(isole_stats, monkeypatch):
    import nicsoft.web.server as server

    captured = []
    monkeypatch.setattr(server, "emit", lambda event, data: captured.append((event, data)))
    monkeypatch.setattr(
        "nicsoft.modes.exercices.exercices.get_mes_lignes",
        lambda: [_ligne("a.pgn", "Groupe", ["d2d4"])],
    )
    monkeypatch.setattr(
        "nicsoft.core.game_manager_modes.exercices.get_drill_line_points",
        lambda: [{"key": "a.pgn", "flawless": False}],
    )
    es = ex_stats.ExerciceStats.load()
    es.record_line("a.pgn", "Groupe", True, 10)

    server.on_exercice_bilan_get({"locale": "fr"})

    event, data = captured[-1]
    assert event == "exercice_bilan_data"
    assert "Dernière séance de Drill" in data["clipboard_text"]
    assert "passage(s) raté(s) : 1" in data["clipboard_text"]
