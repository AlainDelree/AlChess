"""
nicsoft/tests/test_issue558_finale_resultat_actuel.py — AlChess (issue #560,
point 6)

L'issue #558 (verdict de la position ACTUELLE, « Maintenant : … »,
`core/game_manager_modes/finales.py::_ResultatActuelCoordinator`) n'avait
ajouté AUCUN test (vérifié : aucune occurrence de "resultat_actuel"/
"_ResultatActuelCoordinator" dans nicsoft/tests/ avant cette issue, à part
la liste blanche de noms de fils de conftest.py). Couvre ici ce qui manquait,
demandé explicitement par #560 :

- verdict SÛR (fausse table, `finale_tablebase.verdict_pour_alain` patché)
  ET estimation (repli Stockfish factice, table "hors périmètre") ;
- mise à jour après un coup (`notifier()` appelé comme le fait la boucle
  principale de `_run_finale`) et après « Reprendre mon coup »
  (`_handle_finale_action`, comme test_issue522_finales_erreurs_wiring.py) ;
- absence (aucun évènement "finale_resultat_actuel") quand « Montrer le
  résultat » (config.json::finales_montrer_resultat) est décochée.

Testé directement sur `_ResultatActuelCoordinator`/`_handle_finale_action`
— jamais `_run_finale` complet (aucun vrai moteur/thread/serveur), même
procédé que test_issue522_finales_erreurs_wiring.py."""

import threading
import time
from unittest.mock import patch

import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft.core.config_manager import load_config, save_config
from nicsoft.modes.finales import finale_partie, finale_verdict_estime


def _premier_coup_legal(board):
    moves = list(board.legal_moves)
    return moves[0] if moves else None


class _FakeVb:
    class kill_switch:
        @staticmethod
        def set():
            pass

    @staticmethod
    def discard_pending_moves():
        pass


class _FakeBackend(ihm_port._NullBackend):
    def __init__(self):
        super().__init__()
        self.events = []

    def send_event(self, event_type, data):
        self.events.append((event_type, data))


def _attendre(predicat, timeout=3.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if predicat():
            return True
        time.sleep(0.01)
    return False


def _derniers_evenements(backend, event_type):
    return [data for etype, data in backend.events if etype == event_type]


def _ctx_partie_libre(fen: str, camp_alain: str, resultat_coord) -> dict:
    """`ctx` minimal pour une session en partie libre, position posée SANS
    "id" (seul cas où le verdict ACTUEL a un sens, voir _ResultatActuelCoordinator)."""
    partie = finale_partie.PartieFinale(fen, camp_alain, False, _premier_coup_legal)
    session = {
        "etape": finales_launcher.ETAPE_PARTIE_LIBRE,
        "partie": partie, "demo": None, "repetition": None,
        "erreur_signalee": None,
    }
    return {
        "session": session, "partie_lock": threading.Lock(), "vb": _FakeVb(),
        "indice": finales_launcher._IndiceCoordinator(_premier_coup_legal, False),
        "entree": {"fen": partie.fen_depart, "camp_alain": camp_alain, "categorie": "finale"},
        "jouer_fn": _premier_coup_legal, "jouer_fn_adversaire": _premier_coup_legal,
        "juger_coup_fn": lambda fen_avant, move: None,
        "lignes_demo": [], "ligne_pref": [None],
        "verdict_coord": finales_launcher._RepetitionVerdictCoordinator(),
        "erreur_coord": finales_launcher._ErreurCoordinator(lambda board: None),
        "resultat_coord": resultat_coord,
    }


def _appeler(ctx, action):
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    try:
        finales_launcher._handle_finale_action(
            ctx, action, threading.Event(), threading.Event(), threading.Event(),
        )
    finally:
        ihm_port.register_backend(ihm_port._NullBackend())
    return backend


# ── Verdict SÛR (fausse table) ──────────────────────────────────────────────

def test_notifier_verdict_sur_fausse_table():
    """Une fausse table (finale_tablebase.verdict_pour_alain patché) donne
    un verdict type="sur" — jamais appelé à evaluer_fn dans ce cas (voir
    verdict_estime_pour_alain, déjà garanti par #505/#518, revérifié ici au
    niveau du coordinateur #558)."""
    def _jamais_appele(board):
        raise AssertionError("evaluer_fn ne doit jamais être appelé : table déjà sûre")

    resultat_coord = finales_launcher._ResultatActuelCoordinator(_jamais_appele)
    ctx = _ctx_partie_libre("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", "blancs", resultat_coord)
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    try:
        with patch.object(
            finale_verdict_estime.finale_tablebase, "verdict_pour_alain",
            return_value={"resultat": "gagnant", "source": "fausse_table"},
        ):
            resultat_coord.notifier(ctx["session"]["partie"], ctx["partie_lock"], ctx["entree"])
            assert _attendre(lambda: _derniers_evenements(backend, "finale_resultat_actuel"))
    finally:
        ihm_port.register_backend(ihm_port._NullBackend())
    evenements = _derniers_evenements(backend, "finale_resultat_actuel")
    assert len(evenements) == 1
    verdict = evenements[0]["resultat_actuel"]
    assert verdict == {"type": "sur", "resultat": "gagnant", "cp": None, "source": "fausse_table"}


# ── Estimation (repli Stockfish factice) ────────────────────────────────────

def test_notifier_verdict_estime_stockfish():
    """Position hors périmètre des tables (aucune table ne répond) : repli
    sur `evaluer_fn` factice -> type="estime", jamais confondu avec un
    verdict sûr."""
    def _evaluer_fn(board):
        return {"cp": 500, "mate": None}  # très favorable au camp au trait

    resultat_coord = finales_launcher._ResultatActuelCoordinator(_evaluer_fn)
    ctx = _ctx_partie_libre("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", "blancs", resultat_coord)
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    try:
        with patch.object(finale_verdict_estime.finale_tablebase, "verdict_pour_alain", return_value=None):
            resultat_coord.notifier(ctx["session"]["partie"], ctx["partie_lock"], ctx["entree"])
            assert _attendre(lambda: _derniers_evenements(backend, "finale_resultat_actuel"))
    finally:
        ihm_port.register_backend(ihm_port._NullBackend())
    verdict = _derniers_evenements(backend, "finale_resultat_actuel")[0]["resultat_actuel"]
    assert verdict["type"] == "estime"
    assert verdict["resultat"] == "gagnant"


# ── Mise à jour après un coup ───────────────────────────────────────────────

def test_notifier_apres_un_coup_reflete_la_nouvelle_position():
    """`notifier()` appelé comme le fait la boucle principale de
    `_run_finale` après chaque coup (#558, docstring de `notifier`) : le
    verdict suit la position APRÈS le coup, pas celle d'avant."""
    resultat_coord = finales_launcher._ResultatActuelCoordinator(lambda board: None)
    ctx = _ctx_partie_libre("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", "blancs", resultat_coord)
    partie = ctx["session"]["partie"]
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    try:
        with patch.object(
            finale_verdict_estime.finale_tablebase, "verdict_pour_alain",
            side_effect=lambda fen, camp_alain: {"resultat": "gagnant", "source": "fausse_table"},
        ):
            partie.jouer_coup_alain_seul(_premier_coup_legal(partie.board))
            resultat_coord.notifier(partie, ctx["partie_lock"], ctx["entree"])
            assert _attendre(lambda: _derniers_evenements(backend, "finale_resultat_actuel"))
    finally:
        ihm_port.register_backend(ihm_port._NullBackend())
    # Un seul évènement, pour la position APRÈS le coup — jamais celle
    # d'avant (aucun appel ne l'aurait annoncée de toute façon ici, le test
    # vérifie juste qu'un verdict frais a bien été envoyé pour la partie
    # telle qu'elle est maintenant, board.move_stack non vide).
    assert len(partie.board.move_stack) == 1
    evenements = _derniers_evenements(backend, "finale_resultat_actuel")
    assert len(evenements) == 1
    assert evenements[0]["resultat_actuel"]["resultat"] == "gagnant"


# ── Mise à jour après « Reprendre mon coup » ────────────────────────────────

def test_reprendre_mon_coup_redeclenche_le_verdict():
    """`finale_reprendre_coup` (_handle_finale_action) notifie le
    coordinateur #558 pour la position ramenée en arrière — même garde que
    l'indice (#487), voir la branche dédiée de _handle_finale_action."""
    appels = []

    def _evaluer_fn(board):
        appels.append(board.fen())
        return None

    resultat_coord = finales_launcher._ResultatActuelCoordinator(_evaluer_fn)
    ctx = _ctx_partie_libre("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", "blancs", resultat_coord)
    ctx["generation"] = 0
    partie = ctx["session"]["partie"]
    with patch.object(finale_verdict_estime.finale_tablebase, "verdict_pour_alain", return_value=None):
        partie.jouer_coup_alain(_premier_coup_legal(partie.board))  # coup + réponse adversaire
        fen_apres_coup = partie.board.fen()
        backend = _appeler(ctx, {"type": "finale_reprendre_coup"})
        assert _attendre(lambda: _derniers_evenements(backend, "finale_resultat_actuel"))
    # Le verdict recalculé porte sur la position REVENUE en arrière, jamais
    # celle d'avant la reprise.
    assert _attendre(lambda: fen_apres_coup not in appels and appels)
    assert ctx["session"]["partie"].board.fen() != fen_apres_coup


# ── Absence quand « Montrer le résultat » est décochée ──────────────────────

def test_case_decochee_aucun_evenement_ni_calcul():
    """Case décochée (config.json::finales_montrer_resultat) : AUCUN calcul
    (évaluateur jamais appelé) ni évènement envoyé — voir la garde explicite
    de `notifier()` (#558, point 3 de #560 repris tel quel)."""
    ancienne_valeur = load_config().get("finales_montrer_resultat", True)
    save_config({"finales_montrer_resultat": False})
    try:
        def _jamais_appele(board):
            raise AssertionError("evaluer_fn ne doit jamais être appelé, case décochée")

        resultat_coord = finales_launcher._ResultatActuelCoordinator(_jamais_appele)
        ctx = _ctx_partie_libre("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", "blancs", resultat_coord)
        backend = _FakeBackend()
        ihm_port.register_backend(backend)
        try:
            with patch.object(finale_verdict_estime.finale_tablebase, "verdict_pour_alain", return_value=None):
                resultat_coord.notifier(ctx["session"]["partie"], ctx["partie_lock"], ctx["entree"])
                time.sleep(0.2)  # laisse le temps à un éventuel calcul fautif de se déclencher
        finally:
            ihm_port.register_backend(ihm_port._NullBackend())
        assert _derniers_evenements(backend, "finale_resultat_actuel") == []
    finally:
        save_config({"finales_montrer_resultat": ancienne_valeur})


def test_case_decochee_reprendre_mon_coup_naffiche_rien_non_plus():
    """Même garde via _handle_finale_action("finale_reprendre_coup") —
    l'action reste traitée normalement (coup annulé), seul le verdict #558
    reste absent."""
    ancienne_valeur = load_config().get("finales_montrer_resultat", True)
    save_config({"finales_montrer_resultat": False})
    try:
        def _jamais_appele(board):
            raise AssertionError("evaluer_fn ne doit jamais être appelé, case décochée")

        resultat_coord = finales_launcher._ResultatActuelCoordinator(_jamais_appele)
        ctx = _ctx_partie_libre("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", "blancs", resultat_coord)
        ctx["generation"] = 0
        partie = ctx["session"]["partie"]
        with patch.object(finale_verdict_estime.finale_tablebase, "verdict_pour_alain", return_value=None):
            partie.jouer_coup_alain(_premier_coup_legal(partie.board))
            backend = _appeler(ctx, {"type": "finale_reprendre_coup"})
            time.sleep(0.2)
        assert _derniers_evenements(backend, "finale_resultat_actuel") == []
        # L'action elle-même a bien été traitée (coup annulé) — seule la
        # notification du verdict #558 est absente.
        etat = _derniers_evenements(backend, "finale_etat")
        assert etat and etat[-1]["coups_alain_joues"] == 0
    finally:
        save_config({"finales_montrer_resultat": ancienne_valeur})
