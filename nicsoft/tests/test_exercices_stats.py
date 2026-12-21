"""
nicsoft/tests/test_exercices_stats.py — NicLink

Tests issue #442 : statistiques d'erreurs par ligne et par coup (Drill et
lignes personnelles), nicsoft/modes/exercices/stats.py +
instrumentation de ExerciceSession/DrillSession dans exercices.py.

Deux familles de tests :
  (a) purs, contre ExerciceStats/build_report directement (rapides) ;
  (b) intégration, en pilotant une vraie session (ExerciceSession ou
      DrillSession) avec un VirtualBoard — même pattern que
      test_exercices_book_missing.py (_RecordingBackend), sans navigateur
      ni matériel.

Aucun test n'écrit dans le vrai fichier de statistiques de l'utilisateur :
STATS_JSON est systématiquement redirigé vers tmp_path (fixture `isole_stats`).
"""
import queue
import statistics
import threading
import time

import chess
import pytest

from nicsoft.core import ihm_port
from nicsoft.modes.exercices import stats as ex_stats
from nicsoft.modes.exercices.exercices import DrillSession, ExerciceSession
from nicsoft.niclink.virtual_board import VirtualBoard


@pytest.fixture
def isole_stats(tmp_path, monkeypatch):
    """Redirige STATS_JSON vers un fichier temporaire — jamais le vrai
    fichier de statistiques de l'utilisateur (voir data/mes_lignes_stats.json)."""
    path = tmp_path / "mes_lignes_stats.json"
    monkeypatch.setattr(ex_stats, "STATS_JSON", path)
    return path


class _RecordingBackend(ihm_port._NullBackend):
    """Backend de test — trace tous les send_event(), sert les actions
    utilisateur depuis action_queue (comme web/server.py:get_action)."""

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


def _ligne(source, nom, line, camp="white", init=None):
    return {
        "id": source.replace(".pgn", ""), "eco": "", "nom": nom, "desc": "",
        "init": init or [], "line": line, "camp_suggere": camp, "book": "",
        "source": source,
    }


def _run_and_wait(session, backend):
    """Démarre session.run() dans un thread et le retourne (déjà démarré)."""
    thread = threading.Thread(target=session.run, daemon=True)
    thread.start()
    return thread


def _abandon(backend, thread, timeout=3.0):
    backend.action_queue.put({"type": "exercice_back"})
    thread.join(timeout=timeout)
    assert not thread.is_alive(), "la session ne s'est pas terminée après exercice_back"


# ── (a) Tests purs — ExerciceStats / build_report ───────────────────────────

def test_fichier_absent_renvoie_structure_vide(isole_stats):
    assert not isole_stats.exists()
    data = ex_stats.load_stats()
    assert data == {"reset_at": None, "positions": {}, "lines": {}}


def test_fichier_abime_repart_a_zero_et_journalise(isole_stats, caplog):
    isole_stats.parent.mkdir(parents=True, exist_ok=True)
    isole_stats.write_text("{ceci n'est pas du JSON", encoding="utf-8")
    with caplog.at_level("WARNING", logger="NL exercices.stats"):
        data = ex_stats.load_stats()
    assert data == {"reset_at": None, "positions": {}, "lines": {}}
    assert any("abîmé" in r.message for r in caplog.records)


def test_persistance_apres_rechargement(isole_stats):
    es = ex_stats.ExerciceStats.load()
    es.record_line("l1.pgn", "Chigorine", True, 42.0)
    es.record_passage("posA", ["d2d4"], "d7d5", ["c2c4"], ["l1.pgn"])

    es2 = ex_stats.ExerciceStats.load()
    assert es2.data["lines"]["l1.pgn"]["played"] == 1
    assert es2.data["lines"]["l1.pgn"]["durations_sec"] == [42.0]
    assert es2.data["positions"]["posA"]["passages"][0]["attempts"] == 2
    assert es2.data["positions"]["posA"]["passages"][0]["wrong_uci"] == ["c2c4"]


def test_moyenne_exclut_passage_anormalement_long(isole_stats):
    es = ex_stats.ExerciceStats.load()
    for d in (80, 85, 90, 5000):
        es.record_line("l1.pgn", "Nom", True, d)
    summary = es.line_summary("l1.pgn")
    assert summary["played"] == 4
    assert summary["avg_duration_sec"] == pytest.approx(statistics.mean([80, 85, 90]), rel=1e-6)


def test_reset_tout_et_date(isole_stats):
    es = ex_stats.ExerciceStats.load()
    es.record_line("l1.pgn", "Nom", True, 10)
    es.record_passage("posA", ["d2d4"], "d7d5", [], ["l1.pgn"])
    assert es.data["reset_at"] is None

    es.reset(None)
    assert es.data == {"reset_at": es.data["reset_at"], "positions": {}, "lines": {}}
    assert es.data["reset_at"] is not None

    # Persisté : un rechargement voit bien la remise à zéro et sa date.
    es2 = ex_stats.ExerciceStats.load()
    assert es2.data["lines"] == {}
    assert es2.data["reset_at"] == es.data["reset_at"]


def test_reset_groupe_partiel_ne_touche_pas_les_autres(isole_stats):
    es = ex_stats.ExerciceStats.load()
    es.record_line("a.pgn", "Groupe A", True, 10)
    es.record_line("b.pgn", "Groupe B", True, 20)
    # Position partagée par A seul, et une autre partagée par A et B.
    es.record_passage("pos_a_only", ["d2d4"], "d7d5", ["e2e4"], ["a.pgn"])
    es.record_passage("pos_shared", ["d2d4", "d7d5"], "c2c4", ["e2e4"], ["a.pgn", "b.pgn"])

    es.reset({"a.pgn"})

    assert "a.pgn" not in es.data["lines"]
    assert "b.pgn" in es.data["lines"]
    # Position uniquement liée à A : entièrement retirée.
    assert "pos_a_only" not in es.data["positions"]
    # Position partagée (A ET B à l'époque du passage) : conservée, car B
    # — hors du groupe remis à zéro — était encore une ligne possible.
    assert "pos_shared" in es.data["positions"]
    # Une remise à zéro partielle ne modifie jamais la date globale.
    assert es.data["reset_at"] is None


def test_line_top_errors_isole_par_ligne_et_trie(isole_stats):
    """Issue #448 : les erreurs agrégées par ligne ne comptent, pour une
    position donnée, que les passages où CETTE ligne — et SEULEMENT elle —
    était en cours (`line_keys == [line_key]`, issue #456 : depuis cette
    issue, le Drill tire UNE ligne entière par passage, donc `line_keys`
    n'a plus jamais qu'une seule entrée pour les nouveaux passages). Un
    passage ambigu hérité d'avant l'issue #456 (`line_keys` à plusieurs
    entrées — l'ancien tirage coup par coup ne savait plus laquelle des
    lignes partageant la position était réellement jouée) est ignoré pour
    cet affichage plutôt que compté pour chacune de ses lignes : jamais
    dupliqué (voir ExerciceStats._line_error_rows, choix documenté dans
    docs/contexte/exercices.md)."""
    es = ex_stats.ExerciceStats.load()
    es.record_passage("posA", ["d2d4"], "d7d5", ["g8f6"], ["a.pgn"])
    es.record_passage("posA", ["d2d4"], "d7d5", ["g8f6", "e7e5"], ["a.pgn", "b.pgn"])  # ambigu, legacy
    es.record_passage("posB", ["d2d4", "d7d5"], "c2c4", ["g1f3"], ["a.pgn"])

    top_a, total_a = es.line_top_errors("a.pgn")
    assert total_a == 2  # le passage ambigu (legacy) n'est jamais compté ici
    assert top_a[0]["wrong_san"] == "Nf6" and top_a[0]["count"] == 1
    assert top_a[0]["move_no"] == "1..."

    top_b, total_b = es.line_top_errors("b.pgn")
    assert total_b == 0  # b.pgn n'a aucun passage NON ambigu → jamais affichée, jamais dupliquée
    assert top_b == []


def test_line_top_errors_limite_a_cinq(isole_stats):
    es = ex_stats.ExerciceStats.load()
    for i, wrong in enumerate(["g8f6", "e7e5", "c7c5", "c7c6", "e7e6", "g8h6"]):
        es.record_passage(f"pos{i}", ["d2d4"], "d7d5", [wrong], ["a.pgn"])

    top, total = es.line_top_errors("a.pgn")
    assert total == 6
    assert len(top) == 5


def test_contenu_texte_copie_en_et_fr(isole_stats):
    es = ex_stats.ExerciceStats.load()
    es.record_line("l1.pgn", "Chigorine", True, 75)
    es.record_line("l1.pgn", "Chigorine", False, 80)
    # Position après 1.d4 d5, coup attendu c4, un mauvais coup (e4) joué avant.
    es.record_passage(
        ex_stats.position_key(chess.Board("rnbqkbnr/ppp1pppp/8/3p4/3P4/8/PPP1PPPP/RNBQKBNR w KQkq - 0 2")),
        ["d2d4", "d7d5"], "c2c4", ["e2e4"], ["l1.pgn"],
    )
    mes_lignes = [_ligne("l1.pgn", "Chigorine", ["d2d4", "d7d5", "c2c4"])]

    report_en = ex_stats.build_report(es, mes_lignes, locale="en")
    text_en = report_en["clipboard_text"]
    assert "Chigorine: 2 attempt(s), 1 flawless" in text_en
    assert "1.d4 d5 2.c4 — passed 1 out of 2 attempt(s)" in text_en
    assert "2. expected c4 — played e4" in text_en

    report_fr = ex_stats.build_report(es, mes_lignes, locale="fr")
    text_fr = report_fr["clipboard_text"]
    assert "Chigorine : 2 passage(s), 1 sans faute" in text_fr
    assert "1.d4 d5 2.c4 — réussie 1 fois sur 2 essai(s)" in text_fr
    assert "2. attendu c4 — joué e4" in text_fr


def test_nom_piege_traverse_le_bilan_sans_erreur(isole_stats):
    """Un nom de groupe/ligne piégé (venu d'un PGN utilisateur) ne doit
    jamais faire planter le bilan — l'échappement HTML se fait côté JS au
    rendu (voir test_issue303_html_escaping.py), jamais ici : le texte
    produit ici est du texte BRUT pour le presse-papiers, pas du HTML."""
    es = ex_stats.ExerciceStats.load()
    nom_piege = '<script>alert(1)</script> & "guillemets"'
    es.record_line("x.pgn", nom_piege, True, 10)
    mes_lignes = [_ligne("x.pgn", nom_piege, ["d2d4"])]

    report = ex_stats.build_report(es, mes_lignes, locale="fr")
    assert report["groups"][0]["nom"] == nom_piege
    assert nom_piege in report["clipboard_text"]


def test_aucune_ligne_terminee_message_quand_rien_n_est_fini(isole_stats):
    """Issue #448, point 2 : si des positions sont enregistrées (données
    d'avant cette issue, ou passages bufférisés jamais finalisés) mais
    qu'aucune ligne n'a jamais été comptée "jouée", le bilan l'affiche
    clairement plutôt que de laisser croire à un bug."""
    es = ex_stats.ExerciceStats.load()
    es.record_passage("posA", ["d2d4"], "d7d5", ["g8f6"], ["a.pgn"])
    mes_lignes = [_ligne("a.pgn", "Groupe", ["d2d4", "d7d5"])]

    report = ex_stats.build_report(es, mes_lignes, locale="fr")
    assert report["groups"] == []
    assert "aucune ligne terminée sur cette période" in report["clipboard_text"]


def test_build_report_lignes_triees_de_la_plus_ratee_a_la_moins_ratee(isole_stats):
    """Issue #448, point 1 : au sein d'un groupe, les lignes condensées
    sont triées de la plus ratée à la moins ratée (nombre total d'erreurs),
    jamais par ordre d'enregistrement ni par nom."""
    es = ex_stats.ExerciceStats.load()
    es.record_line("peu_ratee.pgn", "Groupe", True, 10)
    es.record_line("tres_ratee.pgn", "Groupe", False, 10)
    es.record_passage("posA", ["d2d4"], "d7d5", ["g8f6", "e7e5"], ["tres_ratee.pgn"])
    es.record_passage("posB", ["d2d4"], "d7d5", ["g8f6"], ["peu_ratee.pgn"])
    mes_lignes = [
        _ligne("peu_ratee.pgn", "Groupe", ["d2d4", "d7d5"]),
        _ligne("tres_ratee.pgn", "Groupe", ["d2d4", "d7d5"]),
    ]

    report = ex_stats.build_report(es, mes_lignes, locale="fr")
    lignes = report["groups"][0]["lines"]
    assert [l["source"] for l in lignes] == ["tres_ratee.pgn", "peu_ratee.pgn"]
    assert len(lignes[0]["top_errors"]) == 2
    assert len(lignes[1]["top_errors"]) == 1


def test_lignes_summary_map_ne_contient_que_les_lignes_jouees(isole_stats):
    es = ex_stats.ExerciceStats.load()
    es.record_line("a.pgn", "A", True, 10)
    mes_lignes = [_ligne("a.pgn", "A", ["d2d4"]), _ligne("b.pgn", "B", ["e2e4"])]
    m = ex_stats.lignes_summary_map(mes_lignes, es)
    assert set(m.keys()) == {"a.pgn"}
    assert m["a.pgn"]["played"] == 1


# ── (b) Tests d'intégration — session réelle (VirtualBoard) ─────────────────
#
# VirtualBoard impose un sleep(1.0) réel à chaque coup adverse (pour donner
# l'impression que le livre réfléchit, voir exercices.py::run()) : les
# délais choisis ci-dessous (post_move + petite marge, puis abandon) en
# tiennent compte sans dépendre d'un join() qui attendrait inutilement
# jusqu'à son timeout (_wait_action_end() bloque toujours en fin de ligne,
# en attente d'une action utilisateur — jamais de fin de thread spontanée).

def _play_and_settle(nl_inst, uci, delay=0.3):
    nl_inst.post_move(uci)
    time.sleep(delay)


@pytest.fixture
def backend(monkeypatch):
    b = _RecordingBackend()
    monkeypatch.setattr(ihm_port, "_backend", b)
    return b


def test_essais_1er_2e_3e_via_session_reelle(isole_stats, backend):
    """Rejoue l'exemple de l'issue : deux mauvais coups légaux puis le bon
    — UN passage, réussi au 3e essai, les deux mauvais coups enregistrés.
    La ligne est menée jusqu'à son terme naturel (issue #448 : depuis cette
    issue, un passage réussi n'est écrit dans les statistiques qu'à la fin
    réelle de la ligne, jamais avant — voir
    test_ligne_abandonnee_avec_erreurs_ne_laisse_aucune_trace ci-dessous
    pour le cas où elle ne l'atteint pas)."""
    ligne = _ligne("l1.pgn", "Test", ["d2d4", "d7d5"])
    session = ExerciceSession(VirtualBoard(), ligne, "white", 1)
    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session, backend)
    try:
        _play_and_settle(session.nl_inst, "e2e4")   # 1er essai : hors théorie
        _play_and_settle(session.nl_inst, "g1f3")   # 2e essai : hors théorie
        _play_and_settle(session.nl_inst, "d2d4", 1.5)  # 3e essai : bon coup (+ réponse adverse, fin de ligne)
    finally:
        _abandon(backend, thread)

    positions = session._stats.data["positions"]
    assert len(positions) == 1
    start_pos = next(iter(positions.values()))
    assert start_pos["passages"][0]["attempts"] == 3
    assert start_pos["passages"][0]["wrong_uci"] == ["e2e4", "g1f3"]
    # Ligne terminée naturellement : comptée "jouée" (avec faute, donc non "sans faute").
    assert session._stats.data["lines"]["l1.pgn"]["played"] == 1
    assert session._stats.data["lines"]["l1.pgn"]["flawless"] == 0


def test_ligne_jouee_sans_faute_et_duree_moyenne(isole_stats, backend):
    ligne = _ligne("l1.pgn", "Test", ["d2d4", "d7d5"])
    session = ExerciceSession(VirtualBoard(), ligne, "white", 1)
    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session, backend)
    try:
        _play_and_settle(session.nl_inst, "d2d4", 1.5)  # + réponse adverse → fin de ligne
    finally:
        _abandon(backend, thread)

    lines = session._stats.data["lines"]
    assert lines["l1.pgn"]["played"] == 1
    assert lines["l1.pgn"]["flawless"] == 1
    assert len(lines["l1.pgn"]["durations_sec"]) == 1
    assert lines["l1.pgn"]["durations_sec"][0] >= 0


def test_ligne_abandonnee_ne_compte_pas_dans_les_lignes(isole_stats, backend):
    """Issue #448, décision d'Alain : une ligne abandonnée avant sa fin ne
    laisse AUCUNE trace — ni essai de ligne, ni passage de position, même
    pour une position déjà réussie du premier coup avant l'abandon (avant
    cette issue, ce passage était écrit immédiatement — seule la ligne
    restait non comptée)."""
    ligne = _ligne("l1.pgn", "Test", ["d2d4", "d7d5", "c2c4"])
    session = ExerciceSession(VirtualBoard(), ligne, "white", 1)
    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session, backend)
    try:
        _play_and_settle(session.nl_inst, "d2d4")  # correct, mais ligne pas terminée
    finally:
        _abandon(backend, thread)

    assert session._stats.data["lines"] == {}
    assert session._stats.data["positions"] == {}


def test_ligne_abandonnee_avec_erreurs_ne_laisse_aucune_trace(isole_stats, backend):
    """Même décision, avec un mauvais coup avant la réussite sur la
    position abandonnée ensuite : le passage bufférisé (avec son/ses
    mauvais coups) est jeté en bloc, jamais écrit — c'est exactement le
    scénario décrit dans l'issue (ligne quittée avant la fin après une ou
    plusieurs erreurs)."""
    ligne = _ligne("l1.pgn", "Test", ["d2d4", "d7d5", "c2c4", "c7c6"])
    session = ExerciceSession(VirtualBoard(), ligne, "white", 1)
    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session, backend)
    try:
        _play_and_settle(session.nl_inst, "e2e4")        # hors théorie
        _play_and_settle(session.nl_inst, "d2d4", 1.5)    # bon coup (+ réponse adverse) — ligne pas finie
    finally:
        _abandon(backend, thread)

    assert session._stats.data["lines"] == {}
    assert session._stats.data["positions"] == {}


def test_erreur_sur_position_partagee_attribuee_a_la_seule_ligne_tiree(isole_stats, backend):
    """Issue #456 (bug n°2) : une erreur sur une position commune à deux
    lignes du Drill (ici la position de départ, partagée par toutes) n'est
    attribuée QU'À la ligne effectivement tirée et suivie pour cette
    passage (DrillSession._pick_drill_line) — jamais aux deux. Avant cette
    issue, `line_keys` listait TOUTES les lignes dont le préfixe
    correspondait encore (ExerciceSession._stats_possible_lines), ce qui
    dupliquait l'erreur sous chaque ligne du groupe dans « Mes points
    faibles » même quand une seule ligne était réellement en cours
    (comportement couvert avant l'issue #456 par l'ancien
    test_position_partagee_par_plusieurs_lignes_via_drill, qui attendait
    justement ce doublon comme un comportement voulu)."""
    ligne_a = _ligne("a.pgn", "Groupe", ["d2d4", "d7d5"])
    ligne_b = _ligne("b.pgn", "Groupe", ["d2d4", "e7e6"])
    session = DrillSession(VirtualBoard(), [ligne_a, ligne_b], "white")
    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session, backend)
    try:
        _play_and_settle(session.nl_inst, "e2e4")        # hors théorie, légal
        _play_and_settle(session.nl_inst, "d2d4", 1.5)    # bon coup commun, + réponse adverse → fin de ligne
    finally:
        _abandon(backend, thread)

    positions = session._stats.data["positions"]
    assert len(positions) == 1
    passage = next(iter(positions.values()))["passages"][0]
    assert passage["attempts"] == 2
    # UNE seule ligne listée — celle tirée pour cette passage — jamais les
    # deux, même si "a.pgn" et "b.pgn" partagent cette position de départ.
    assert len(passage["line_keys"]) == 1
    tiree = passage["line_keys"][0]
    assert tiree in {"a.pgn", "b.pgn"}

    # La ligne comptée "jouée" est la MÊME que celle attribuée à l'erreur —
    # jamais l'autre, jamais les deux.
    lines = session._stats.data["lines"]
    assert set(lines.keys()) == {tiree}


# ── (c) Handlers socketio exercice_bilan_get / exercice_stats_reset ────────

def test_handler_exercice_bilan_get_emet_le_rapport(isole_stats, monkeypatch):
    import nicsoft.web.server as server

    captured = []
    monkeypatch.setattr(server, "emit", lambda event, data: captured.append((event, data)))
    monkeypatch.setattr(
        "nicsoft.modes.exercices.exercices.get_mes_lignes",
        lambda: [_ligne("a.pgn", "Groupe", ["d2d4"])],
    )
    es = ex_stats.ExerciceStats.load()
    es.record_line("a.pgn", "Groupe", True, 12)

    server.on_exercice_bilan_get({"locale": "en"})

    assert len(captured) == 1
    event, data = captured[0]
    assert event == "exercice_bilan_data"
    assert data["groups"][0]["nom"] == "Groupe"
    assert "Groupe: 1 attempt(s), 1 flawless" in data["clipboard_text"]


def test_handler_exercice_bilan_get_groupe_limite_le_texte_copie(isole_stats, monkeypatch):
    """Issue #448 : le champ "groupe" (bouton 📋 d'un groupe précis,
    exCopyGroupBilan côté JS) doit limiter le rapport — donc le texte
    copié — à ce seul groupe, jamais au bilan global (avant cette issue,
    ce champ était ignoré par le serveur : le bouton par groupe copiait le
    même texte que le bouton "Copier le bilan" général)."""
    import nicsoft.web.server as server

    captured = []
    monkeypatch.setattr(server, "emit", lambda event, data: captured.append((event, data)))
    monkeypatch.setattr(
        "nicsoft.modes.exercices.exercices.get_mes_lignes",
        lambda: [_ligne("a.pgn", "Groupe A", ["d2d4"]), _ligne("b.pgn", "Groupe B", ["e2e4"])],
    )
    es = ex_stats.ExerciceStats.load()
    es.record_line("a.pgn", "Groupe A", True, 10)
    es.record_line("b.pgn", "Groupe B", True, 20)

    server.on_exercice_bilan_get({"locale": "en", "groupe": "Groupe A"})

    event, data = captured[-1]
    assert event == "exercice_bilan_data"
    assert [g["nom"] for g in data["groups"]] == ["Groupe A"]
    assert "Groupe A" in data["clipboard_text"]
    assert "Groupe B" not in data["clipboard_text"]


def test_handler_exercice_stats_reset_scope_group(isole_stats, monkeypatch):
    import nicsoft.web.server as server

    captured = []
    monkeypatch.setattr(server, "emit", lambda event, data: captured.append((event, data)))
    monkeypatch.setattr(
        "nicsoft.modes.exercices.exercices.get_mes_lignes",
        lambda: [_ligne("a.pgn", "Groupe A", ["d2d4"]), _ligne("b.pgn", "Groupe B", ["e2e4"])],
    )
    es = ex_stats.ExerciceStats.load()
    es.record_line("a.pgn", "Groupe A", True, 10)
    es.record_line("b.pgn", "Groupe B", True, 20)

    server.on_exercice_stats_reset({"scope": "group", "groupe": "Groupe A", "locale": "fr"})

    event, data = captured[-1]
    assert event == "exercice_bilan_data"
    noms = [g["nom"] for g in data["groups"]]
    assert "Groupe A" not in noms
    assert "Groupe B" in noms
    # Remise à zéro partielle : jamais de date globale de remise à zéro.
    assert data["reset_at"] is None
