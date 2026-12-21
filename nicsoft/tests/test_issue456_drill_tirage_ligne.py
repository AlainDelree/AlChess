"""
nicsoft/tests/test_issue456_drill_tirage_ligne.py — AlChess

Issue #456 : Drill et « Mes points faibles » — rapport de clôture : point 1
(tirage déséquilibré, avec en indice supplémentaire les lignes jamais
finies) et point 2 (erreur dupliquée) de l'issue, séparés ici en 3
mécanismes de correction distincts pour plus de clarté.

1) Tirage déséquilibré : l'ancien DrillSession._pick_book_move (devenu
   DrillSession._get_book_moves + random.choice/_fork_weight) choisissait
   un coup adverse indépendamment À CHAQUE embranchement — un groupe qui se
   ramifie tôt en 2 branches puis tard en 5 donnait donc 1 chance sur 2 à
   chacune des 2 lignes courtes, contre 1 chance sur 10 à chacune des 5
   lignes longues. La correction tire désormais UNE ligne entière par
   passage (DrillSession._pick_drill_line, appelée une seule fois par
   DrillSession._reset_stats_passage_state), à poids égaux par défaut —
   la forme de l'arbre n'intervient plus.

2) Lignes jamais finies : une ligne courte dont la position finale est
   partagée (transposition d'ordre de coups) avec une ligne plus longue ne
   déclenchait jamais `exercice_end_of_line` à SA fin — le livre virtuel
   d'avant cette issue était indexé par POSITION, donc une fois cette
   position atteinte il continuait avec les coups de la ligne longue,
   quelle que soit la ligne réellement tirée. La correction indexe
   désormais DrillSession._get_book_moves sur la ligne tirée elle-même
   (son N-ième coup), jamais sur la position.

3) Erreurs dupliquées : ExerciceSession._stats_possible_lines (classe de
   base) renvoie toutes les lignes dont le préfixe correspond encore aux
   coups joués — correct pour une ligne perso seule (une seule ligne
   possible), mais pour un Drill multi-lignes cela listait TOUTES les
   lignes du groupe encore possibles à une position partagée, dupliquant
   une même erreur sous chacune d'elles dans « Mes points faibles ». La
   correction (DrillSession._stats_possible_lines, surchargée) renvoie
   toujours EXACTEMENT la ligne tirée pour ce passage.

Anciennes données (`line_keys` à plusieurs entrées, enregistrées avant
cette issue) : ExerciceStats.line_top_errors/line_top_good_moves/
line_recent_miss_score ignorent désormais ces passages ambigus plutôt que
de les compter pour chaque ligne qu'ils listent — on ne peut plus savoir
de façon fiable laquelle était réellement en cours, et les dupliquer
reproduirait le bug n°3. Voir docs/contexte/exercices.md.

Aucun test n'écrit dans le vrai fichier de statistiques de l'utilisateur :
STATS_JSON redirigé vers tmp_path (fixture `isole_stats`, même pattern que
les autres tests de ce module).
"""
import queue
import threading
import time

import pytest

from nicsoft.core import ihm_port
from nicsoft.modes.exercices import stats as ex_stats
from nicsoft.modes.exercices.exercices import DrillSession
from nicsoft.niclink.virtual_board import VirtualBoard


@pytest.fixture
def isole_stats(tmp_path, monkeypatch):
    path = tmp_path / "mes_lignes_stats.json"
    monkeypatch.setattr(ex_stats, "STATS_JSON", path)
    return path


def _ligne(source, nom, line, camp="white", init=None):
    return {
        "id": source.replace(".pgn", ""), "eco": "", "nom": nom, "desc": "",
        "init": init or [], "line": line, "camp_suggere": camp, "book": "",
        "source": source,
    }


# ── Bug n°1 : tirage équitable par ligne, quelle que soit la forme de l'arbre ─

def test_tirage_equitable_sur_arbre_deseqilibre(isole_stats):
    """2 lignes « courtes » (embranchement précoce) et 5 lignes « longues »
    (embranchement tardif, même préfixe commun) — même forme de
    déséquilibre que le groupe « Slave prépa 3.cxd5 » de l'issue (2 lignes
    7.Qb3, 5 lignes 7.Nf3). Sans pondération (cases décochées), chaque
    ligne doit être tirée à peu près aussi souvent que les autres, jamais
    plus souvent pour les lignes du côté le moins peuplé de l'arbre."""
    courtes = [_ligne(f"court{i}.pgn", "Groupe", ["d2d4", "d7d5", f"courtN{i}"]) for i in range(2)]
    longues = [_ligne(f"long{i}.pgn", "Groupe", ["d2d4", "d7d5", f"longN{i}"]) for i in range(5)]
    lignes = courtes + longues
    session = DrillSession(VirtualBoard(), lignes, "white")
    session._stats = ex_stats.ExerciceStats.load()

    n = 7000
    counts = {l["source"]: 0 for l in lignes}
    for _ in range(n):
        tiree = session._pick_drill_line()
        counts[tiree["source"]] += 1

    expected = n / len(lignes)
    for source, count in counts.items():
        assert count == pytest.approx(expected, rel=0.25), (
            f"{source} : {count} tirages sur {n}, attendu ~{expected:.0f} "
            f"(tirage par ligne, pas par embranchement)"
        )


# ── Bug n°2 : une ligne courte se termine à SA fin, même position partagée ──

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


def test_ligne_courte_sur_position_partagee_s_arrete_a_sa_propre_fin(isole_stats, backend):
    """Ligne courte (1.d4 d5 2.c4 e6) et ligne longue transposant sur LA
    MÊME position après 4 demi-coups par un ordre différent (1.c4 e6 2.d4
    d5), puis continuant (3.Cc3 Cf6) — même situation que les deux lignes
    4.Bf4 de l'issue, qui ne « sortaient » jamais dans les statistiques.
    `_pick_drill_line` est monkeypatché pour forcer le tirage de la ligne
    courte de façon déterministe (le bug n°1 est déjà couvert par le test
    ci-dessus, indépendant de celui-ci)."""
    ligne_courte = _ligne("court.pgn", "Groupe", ["d2d4", "d7d5", "c2c4", "e7e6"])
    ligne_longue = _ligne("long.pgn", "Groupe",
                           ["c2c4", "e7e6", "d2d4", "d7d5", "b1c3", "g8f6"])
    session = DrillSession(VirtualBoard(), [ligne_courte, ligne_longue], "white")
    session._pick_drill_line = lambda: ligne_courte  # tirage forcé, déterministe

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session, backend)
    try:
        _play_and_settle(session.nl_inst, "d2d4", 1.5)  # + réponse adverse (d7d5)
        _play_and_settle(session.nl_inst, "c2c4", 1.5)  # + réponse adverse (e7e6) → fin de LA LIGNE COURTE
    finally:
        _abandon(backend, thread)

    lines = session._stats.data["lines"]
    assert lines.get("court.pgn", {}).get("played") == 1
    # Jamais prolongée par les coups (b1c3, g8f6) de la ligne longue, même
    # si elle partage la position atteinte après 4 demi-coups.
    assert "long.pgn" not in lines


# ── Bug n°3 : une erreur sur un coup commun n'est jamais dupliquée ──────────

def test_erreur_sur_position_partagee_attribuee_a_la_seule_ligne_tiree(isole_stats, backend):
    """Erreur commise sur la position de départ (partagée par toutes les
    lignes du groupe, par construction) : attribuée uniquement à la ligne
    effectivement tirée pour ce passage — jamais aux deux lignes du
    groupe, et elle n'apparaît que sous CETTE ligne dans le bilan
    (build_report), jamais sous l'autre."""
    ligne_a = _ligne("a.pgn", "Groupe", ["d2d4", "d7d5"])
    ligne_b = _ligne("b.pgn", "Groupe", ["d2d4", "e7e6"])
    session = DrillSession(VirtualBoard(), [ligne_a, ligne_b], "white")
    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session, backend)
    try:
        _play_and_settle(session.nl_inst, "e2e4")      # hors théorie, légal
        _play_and_settle(session.nl_inst, "d2d4", 1.5)  # bon coup commun + réponse adverse → fin de ligne
    finally:
        _abandon(backend, thread)

    positions = session._stats.data["positions"]
    passage = next(iter(positions.values()))["passages"][0]
    assert passage["attempts"] == 2
    assert len(passage["line_keys"]) == 1
    tiree = passage["line_keys"][0]
    assert tiree in {"a.pgn", "b.pgn"}
    autre = "b.pgn" if tiree == "a.pgn" else "a.pgn"

    report = ex_stats.build_report(session._stats, [ligne_a, ligne_b], locale="fr")
    groupe = next(g for g in report["groups"] if g["nom"] == "Groupe")
    lignes_report = {l["source"]: l for l in groupe["lines"]}
    assert lignes_report[tiree]["top_errors"], "l'erreur doit apparaître sous la ligne tirée"
    assert autre not in lignes_report, "l'autre ligne n'a jamais été jouée : aucun doublon"


def test_erreurs_sur_meme_position_partagee_restent_isolees_par_passage(isole_stats):
    """Deux passages successifs sur la MÊME position partagée (ex. le coup
    n°5, commun aux 7 lignes du groupe de l'issue) : chaque passage porte
    désormais `line_keys` à une seule entrée (la ligne réellement tirée ce
    jour-là), jamais la liste de toutes les lignes dont le préfixe
    correspondait encore. Chaque ligne ne voit donc que SES PROPRES
    erreurs dans « Mes points faibles », et remettre à zéro l'une d'elles
    n'efface jamais celles de l'autre."""
    es = ex_stats.ExerciceStats.load()
    pos_key = "sharedpos"
    es.record_passage(pos_key, ["d2d4"], "d7d5", ["g8f6"], ["a.pgn"])   # erreur pendant la ligne A
    es.record_passage(pos_key, ["d2d4"], "d7d5", ["e7e5"], ["b.pgn"])   # erreur pendant la ligne B
    es.record_line("a.pgn", "Groupe", False, 10)
    es.record_line("b.pgn", "Groupe", False, 10)

    top_a, total_a = es.line_top_errors("a.pgn")
    top_b, total_b = es.line_top_errors("b.pgn")
    assert total_a == 1 and {e["wrong_san"] for e in top_a} == {"Nf6"}
    assert total_b == 1 and {e["wrong_san"] for e in top_b} == {"e5"}

    es.reset({"a.pgn"})
    assert es.line_ever_played("a.pgn") is False
    top_b_apres, total_b_apres = es.line_top_errors("b.pgn")
    assert total_b_apres == 1  # jamais touchée par la remise à zéro de a.pgn
