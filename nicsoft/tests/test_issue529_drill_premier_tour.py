"""
nicsoft/tests/test_issue529_drill_premier_tour.py — AlChess

Issue #529 : Drill — jouer toutes les lignes une fois avant d'en répéter.

Avant ce correctif, chaque passage tirait sa ligne au hasard parmi TOUTES
les lignes du Drill (DrillSession._pick_drill_line), sans tenir compte de
celles déjà vues dans CE Drill — avec 29 lignes et 90 tirages, il restait
en moyenne une ligne jamais sortie, même case « jamais jouées » cochée
(celle-ci ne regarde que les statistiques PERSISTÉES d'un Drill précédent,
pas la session en cours).

Correctif : DrillSession._drill_round_remaining (ensemble d'index dans
_lignes_for_stats pas encore vus UNE FOIS dans CE Drill) restreint le pool
de _pick_drill_line tant qu'il n'est pas vide — même logique de poids,
appliquée à ce seul sous-ensemble, donc les 2 cases de priorité gardent
leur effet SUR L'ORDRE du 1er tour (issue, point 2). Dès que vide,
_pick_drill_line retombe pour toujours sur le tirage d'avant cette issue
(point 3). _on_real_line_end (appelé par _finalize_line_stats, jamais sur
abandon ni passage "non compté" — même garde que _on_line_completed) retire
la ligne réellement tirée par IDENTITÉ (_current_line_index — couvre une
ligne sans "source" ou dont la fin n'est reconnue par aucune entrée de
_lignes_for_stats, point 5) ET toute ligne au contenu identique (doublons
"vus ensemble", point 4).

Comportement toujours actif (pas de nouvelle case) : le compteur "Lignes
vues" (_drill_lines_seen/_on_line_completed, issue #519) n'est pas touché
par ce fichier, déjà couvert par test_issue519_drill_progress.py et
test_issue521_drill_lignes_doublons.py (passent toujours, voir rapport).

Aucun test n'écrit dans le vrai fichier de statistiques de l'utilisateur :
STATS_JSON redirigé vers tmp_path (même pattern que les autres tests de ce
module).
"""
import queue
import random
import threading
import time

import pytest

from nicsoft.core import ihm_port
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
        "id": source.replace(".pgn", "") if source else "", "eco": "", "nom": nom,
        "desc": "", "init": init or [], "line": line, "camp_suggere": camp,
        "book": "", "source": source,
    }


def _make_drill(lignes, prioritize_missed=False, prioritize_new=False):
    session = DrillSession(VirtualBoard(), lignes, "white",
                            prioritize_missed=prioritize_missed, prioritize_new=prioritize_new)
    session._stats = ex_stats.ExerciceStats.load()
    return session


def _joue_jusqua_la_fin(session, ligne):
    """Simule, au niveau logique (sans plateau réel), le passage complet de
    la ligne tirée — exactement ce que fait _finalize_line_stats à une vraie
    fin de ligne comptée : marque la ligne vue dans le tour en cours."""
    session._current_line_ligne = ligne
    full = ligne.get("line", ligne.get("init", []))
    session._on_real_line_end(full)


# ── Point 1/3 : toutes les lignes vues en exactement N tirages ─────────────

@pytest.mark.parametrize("prioritize_missed,prioritize_new", [
    (False, False), (True, False), (False, True), (True, True),
])
def test_29_lignes_toutes_vues_en_exactement_29_tirages(isole_stats, prioritize_missed, prioritize_new):
    lignes = [_ligne(f"l{i}.pgn", "Groupe", [f"m{i}"]) for i in range(29)]
    session = _make_drill(lignes, prioritize_missed=prioritize_missed, prioritize_new=prioritize_new)

    vues = []
    tirages = 0
    while session._drill_round_remaining:
        tirages += 1
        assert tirages <= 29, "le 1er tour ne doit jamais tirer plus de fois qu'il n'y a de lignes"
        ligne = session._pick_drill_line()
        assert ligne["source"] not in vues, "une ligne ne doit jamais ressortir avant la fin du tour"
        vues.append(ligne["source"])
        _joue_jusqua_la_fin(session, ligne)

    assert tirages == 29
    assert set(vues) == {l["source"] for l in lignes}


def test_ordre_du_premier_tour_reste_random(isole_stats):
    """L'ordre du 1er tour n'est pas déterministe (point 1 : « l'ordre reste
    au hasard ») — deux exécutions indépendantes doivent pouvoir différer."""
    random.seed(1)
    lignes = [_ligne(f"l{i}.pgn", "Groupe", [f"m{i}"]) for i in range(10)]

    def _un_tour():
        session = _make_drill(lignes)
        ordre = []
        while session._drill_round_remaining:
            ligne = session._pick_drill_line()
            ordre.append(ligne["source"])
            _joue_jusqua_la_fin(session, ligne)
        return ordre

    ordres = {tuple(_un_tour()) for _ in range(5)}
    assert len(ordres) > 1, "le 1er tour doit varier d'une exécution à l'autre"


# ── Point 2 : les 2 cases gardent leur effet sur l'ordre du 1er tour ──────

def test_poids_favorise_lordre_dans_le_premier_tour(isole_stats):
    """Case « jamais jouées » cochée, une ligne déjà jouée lors d'un Drill
    PRÉCÉDENT (statistiques persistées) contre une ligne neuve — la ligne
    neuve, favorisée au max, doit sortir EN PREMIER nettement plus souvent
    que l'autre, même restreinte au 1er tour (point 2 de l'issue)."""
    ligne_dejajouee = _ligne("a.pgn", "Groupe", ["m0"])
    ligne_neuve      = _ligne("b.pgn", "Groupe", ["m1"])

    premiers = {"a.pgn": 0, "b.pgn": 0}
    for _ in range(200):
        session = _make_drill([ligne_dejajouee, ligne_neuve], prioritize_new=True)
        session._stats.record_line("a.pgn", "Groupe", True, 10)  # déjà jouée, pas b.pgn
        premier = session._pick_drill_line()
        premiers[premier["source"]] += 1

    assert premiers["b.pgn"] > premiers["a.pgn"]


# ── Point 3 : tirage inchangé une fois le 1er tour terminé ────────────────

def test_tirage_redevient_celui_dauhourdhui_apres_le_premier_tour(isole_stats, monkeypatch):
    lignes = [_ligne(f"l{i}.pgn", "Groupe", [f"m{i}"]) for i in range(3)]
    session = _make_drill(lignes)

    # Épuiser le 1er tour.
    while session._drill_round_remaining:
        ligne = session._pick_drill_line()
        _joue_jusqua_la_fin(session, ligne)
    assert session._drill_round_remaining == set()

    pools_vus = []
    real_choice = random.choice
    def _tracking_choice(seq):
        pools_vus.append(list(seq))
        return real_choice(seq)
    monkeypatch.setattr(random, "choice", _tracking_choice)

    for _ in range(20):
        session._pick_drill_line()

    # Après le 1er tour, le pool redevient systématiquement TOUTES les
    # lignes — jamais restreint à un sous-ensemble.
    for pool in pools_vus:
        assert pool == lignes
    assert session._drill_round_remaining == set()  # jamais réinitialisé (pas de 2e tour)


# ── Point 4 : doublons vus ensemble dans le tour, comme le compteur actuel ─

def test_doublons_vus_ensemble_dans_le_tour(isole_stats):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    ligne_b = _ligne("b.pgn", "Groupe", ["e2e4"])   # doublon exact de ligne_a
    ligne_c = _ligne("c.pgn", "Groupe", ["d2d4"])   # ligne distincte
    session = _make_drill([ligne_a, ligne_b, ligne_c])
    assert session._drill_round_remaining == {0, 1, 2}

    session._current_line_index = 0
    session._on_real_line_end(["e2e4"])  # fin de ligne_a (tirée)

    # a.pgn ET b.pgn sortent du tour ensemble ; c.pgn reste à voir.
    assert session._drill_round_remaining == {2}


# ── Point 4 : une ligne "non comptée" ne change rien au tour ───────────────

def test_ligne_non_comptee_ne_change_rien_au_tour(isole_stats):
    """Via _finalize_line_stats (chemin réel), un passage non compté
    (`_uncounted_pass`) ne doit jamais appeler _on_real_line_end — donc
    jamais retirer la ligne du tour par ce chemin (point 4 de l'issue)."""
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    ligne_b = _ligne("b.pgn", "Groupe", ["d2d4"])
    session = _make_drill([ligne_a, ligne_b])
    session._current_line_ligne = ligne_a
    session._current_line_index = 0
    session._uncounted_pass = True
    session.board.push_uci("e2e4")

    session._finalize_line_stats()

    assert 0 in session._drill_round_remaining, "un passage non compté ne doit pas faire sortir la ligne du tour"


# ── Point 5 : une ligne sans clé, ou non reconnue, sort quand même du tour ─

def test_ligne_sans_cle_sort_du_tour(isole_stats):
    ligne_sans_cle = _ligne("", "Groupe", ["e2e4"])
    ligne_normale  = _ligne("b.pgn", "Groupe", ["d2d4"])
    session = _make_drill([ligne_sans_cle, ligne_normale])

    session._current_line_index = 0
    session._on_real_line_end(["e2e4"])

    assert 0 not in session._drill_round_remaining
    assert 1 in session._drill_round_remaining


def test_fin_non_reconnue_par_les_statistiques_sort_du_tour_par_identite(isole_stats):
    """La ligne tirée est jouée jusqu'au bout, mais ses coups réels ne
    correspondent plus exactement à aucune entrée de `_lignes_for_stats`
    (ex. ligne modifiée entre le tirage et la fin) — elle doit quand même
    sortir du tour, par IDENTITÉ (self._current_line_index), jamais par
    correspondance de contenu."""
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4", "e7e5"])
    ligne_b = _ligne("b.pgn", "Groupe", ["d2d4"])
    session = _make_drill([ligne_a, ligne_b])

    session._current_line_index = 0
    # Coups réellement joués, qui ne correspondent au contenu d'AUCUNE ligne.
    session._on_real_line_end(["e2e4", "g1f3"])

    assert 0 not in session._drill_round_remaining
    assert 1 in session._drill_round_remaining


# ── Abandon : la ligne reste à voir ────────────────────────────────────────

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


def test_ligne_abandonnee_reste_a_voir(isole_stats, backend):
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4", "e7e5"])
    ligne_b = _ligne("b.pgn", "Groupe", ["d2d4", "d7d5"])
    session = DrillSession(VirtualBoard(), [ligne_a, ligne_b], "white")
    session._pick_drill_line = lambda: ligne_a

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        time.sleep(0.3)  # laisser run() tirer la ligne (préambule)
        assert session._drill_round_remaining == {0, 1}
        _play_and_settle(session.nl_inst, "e2e4", 0.3)  # 1 coup joué, ligne PAS terminée
    finally:
        _abandon(backend, thread)

    # Abandon avant la fin : aucune des deux lignes n'est sortie du tour.
    assert session._drill_round_remaining == {0, 1}


def test_ligne_non_comptee_integration_reelle(isole_stats, backend):
    """Même scénario que le test purement logique ci-dessus, mais via une
    vraie session jouée (thread + VirtualBoard) : « Recommencer cette ligne
    (non comptée) » puis fin de ligne ne retire pas la ligne du tour ; un
    recommencement NORMAL ensuite (nouveau tirage, compté) la retire bien."""
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4", "e7e5"])
    # Une seule ligne : le tirage réel de _pick_drill_line (non monkeypatché
    # ici, contrairement aux autres tests de ce fichier) reste déterministe
    # et pose correctement `_current_line_index`, nécessaire pour ce test.
    session = DrillSession(VirtualBoard(), [ligne_a], "white")

    backend.action_queue.put({"type": "exercice_sync"})
    thread = _run_and_wait(session)
    try:
        time.sleep(0.3)
        assert session._drill_round_remaining == {0}
        assert session._current_line_index == 0
        # Clic "non comptée" avant tout coup → no-op, puis on joue la ligne
        # entièrement : ce 1er passage reste COMPTÉ (voir _restart_same_line).
        backend.action_queue.put({"type": "exercice_retry_same"})
        time.sleep(0.3)
        # _restart() rappelle _wait_initial_sync() — simule la resynchro
        # automatique du mode virtuel (app_exercices.js côté client réel).
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(0.3)
        _play_and_settle(session.nl_inst, "e2e4", 1.5)  # fin de ligne comptée
        assert session._drill_round_remaining == set(), "1ère vraie fin comptée : la ligne sort du tour"

        # Un 2e passage, cette fois réellement "non compté" (retry_same
        # après un coup joué) ne doit pas pouvoir faire RE-rentrer la ligne
        # dans le tour (déjà vide, jamais réinitialisé).
        backend.action_queue.put({"type": "exercice_retry_same"})
        time.sleep(0.3)
        backend.action_queue.put({"type": "exercice_sync"})
        time.sleep(0.3)
        _play_and_settle(session.nl_inst, "e2e4", 1.5)
    finally:
        _abandon(backend, thread)

    assert session._drill_round_remaining == set()


# ── Drill d'une seule ligne ─────────────────────────────────────────────────

def test_drill_une_seule_ligne(isole_stats):
    ligne = _ligne("a.pgn", "Groupe", ["e2e4"])
    session = _make_drill([ligne])
    assert session._drill_round_remaining == {0}

    tiree = session._pick_drill_line()
    assert tiree is ligne
    _joue_jusqua_la_fin(session, tiree)
    assert session._drill_round_remaining == set()

    # Toujours la même (et unique) ligne ensuite.
    for _ in range(5):
        assert session._pick_drill_line() is ligne


# ── prime_first_line respecte le tour en cours ─────────────────────────────

def test_prime_first_line_respecte_le_tour(isole_stats):
    lignes = [_ligne(f"l{i}.pgn", "Groupe", [f"m{i}"]) for i in range(3)]
    session = _make_drill(lignes)
    # Simule un tour déjà bien avancé (2 des 3 lignes déjà vues) — vérifie
    # que prime_first_line() passe bien par le même tirage restreint que
    # _reset_stats_passage_state, pas un chemin séparé qui l'ignorerait.
    session._drill_round_remaining = {2}

    session.prime_first_line()

    assert session._current_line_ligne is lignes[2]
    assert session._current_line_index == 2
    assert session._primed is True


def test_prime_first_line_tirage_normal_sur_tour_complet(isole_stats):
    """Cas réel (tout début du Drill) : le tour est encore complet, donc
    prime_first_line peut tirer n'importe laquelle des lignes."""
    lignes = [_ligne(f"l{i}.pgn", "Groupe", [f"m{i}"]) for i in range(3)]
    session = _make_drill(lignes)
    assert session._drill_round_remaining == {0, 1, 2}

    session.prime_first_line()

    assert session._current_line_ligne in lignes
    assert session._current_line_index in {0, 1, 2}
    assert session._primed is True


# ── Non-régression : le poids plafonné reste atteignable dans un tour ─────

def test_poids_plafonne_toujours_atteignable_dans_le_premier_tour(isole_stats):
    """Garde-fou : le 1er tour ne doit jamais empêcher _line_weight
    d'atteindre son plafond normal (aucune interaction cachée entre le
    tirage restreint et le calcul du poids, qui reste calculé par ligne,
    indépendamment du tour)."""
    ligne_a = _ligne("a.pgn", "Groupe", ["e2e4"])
    session = _make_drill([ligne_a], prioritize_new=True)
    assert session._line_weight(ligne_a) == pytest.approx(_DRILL_PRIORITY_CAP)
