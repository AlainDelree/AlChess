"""
nicsoft/tests/test_issue415_lichess_unclear_end.py — AlChess

Issue #415 : le 14/12/2026 vers 18:02, une partie classée toujours en
cours sur Lichess (confirmée par la suite — l'adversaire Talat9090 avait
29 minutes restantes, la partie a été terminée normalement sur le site) a
été affichée par AlChess comme « Partie annulée — Partie annulée par
Lichess. » après le coup 8. Cause réelle (niclink.log) : le flux de
partie s'est fermé SILENCIEUSEMENT (aucune exception, aucun statut de fin
reçu) juste après un état « coups=8, statut=started » — code alors en
vigueur (game.py::_handle_stream_closed) : tout flux fermé alors que
self._status valait encore "created"/"started" posait artificiellement
self._status = "unknownFinish" et terminait la partie SANS AUCUNE
VÉRIFICATION, affichée comme une annulation (message_key par défaut
"lichess.annulee_cause_inconnue"). Second défaut : aucun signal (bip/LED)
n'accompagnait cette fin inattendue — Alain n'avait rien perçu.

Corrections testées ici (voir game.py::_resolve_unclear_stream_closure) :
  1. un flux fermé sans statut de fin confirmé déclenche désormais une
     vérification directe en lecture seule (peek_game_full, fair-play
     inchangé) avant toute conclusion :
       a) partie confirmée TOUJOURS EN COURS -> suivi repris (flux
          rouvert, position/pendules resynchronisées), JAMAIS de fenêtre
          d'annulation ;
       b) partie confirmée RÉELLEMENT TERMINÉE -> statut/résultat RÉELS
          (jamais "unknownFinish" deviné par défaut) ;
       c) vérification elle-même IMPOSSIBLE (réseau) -> message
          d'incertitude explicite, jamais une annulation affirmée à tort.
  2. "annulée" n'est plus affiché que pour une vraie annulation confirmée
     (aborted/noStart) — "unknownFinish" confirmé obtient un texte ET un
     titre neutres distincts (lichess.fin_cause_inconnue/fin_inconnue_titre).
  3. toute fin de partie INATTENDUE déclenche désormais un signal bip+LED
     dédié (jamais signalée avant cette issue).

Entièrement sans réseau (FakeTransport) et sans matériel (FakeBoard), même
conventions que test_issue309_lichess_l2a.py / test_issue392_point3_lichess_resync.py.
Non-régression de #309 (séquencement de base), #325 (une seule partie à la
fois) et du balayage des parties orphelines (#383/#392 point 2, inchangés
par cette issue — voir rapport de clôture) : couverts par les suites
existantes, relancées sans modification dans le cadre de cette issue.
"""
import threading
import time as real_time

import nicsoft.modes.lichess.game as game_mod
from nicsoft.modes.lichess.game import _DOUBLE_BEEP_GAP_S, _UNEXPECTED_END_SIG_NUM
from nicsoft.modes.lichess.transport import TransportNetworkError
from nicsoft.tests.test_issue309_lichess_l2a import (
    FakeTransport,
    _events_of,
    _line,
    _make_game,
    _make_recorder,
)
from nicsoft.tests.test_issue331_lichess_opponent_alerts import _AlertBoard


class _SignalRecordingBoard(_AlertBoard):
    """Comme _AlertBoard, mais enregistre aussi les appels à
    signal_lights() (jamais fait par _AlertBoard elle-même) — nécessaire
    pour vérifier le signal de fin de partie inattendue (issue #415,
    point 3), même motif que test_issue344_lichess_rated.py::_SignalRecordingBoard."""

    def __init__(self):
        super().__init__()
        self.signal_calls = []

    def signal_lights(self, sig_num, stop=None):
        self.signal_calls.append(sig_num)


def _gamefull(moves, status="started", winner="", white=None, black=None):
    return _line({
        "type": "gameFull", "id": "gid1", "rated": False,
        "white": white or {"id": "alain"}, "black": black or {"aiLevel": 1},
        "state": {"status": status, "moves": moves, "winner": winner, "wtime": 500000, "btime": 500000},
    })


def _start_game(transport, moves="e2e4", nl_inst=None):
    game, client, _ = _make_game(nl_inst=nl_inst, transport=transport, game_id="gid1")
    game._apply_game_full({
        "white": {"id": "alain"}, "black": {"aiLevel": 1},
        "state": {"status": "started", "moves": moves},
    })
    # Dernier état réellement reçu avant la coupure, comme dans l'incident
    # réel (niclink.log : "coups=8, statut=started" juste avant la
    # fermeture silencieuse du flux) — _apply_game_full() seul ne fait
    # transiter self._status que sur un statut déjà terminal.
    game._status = "started"
    return game, client


# ═══════════════════════════════════════════════════════════════════════
# 1. Flux fermé, partie confirmée TOUJOURS EN COURS — jamais de fenêtre
#    d'annulation, suivi repris (reproduit l'incident réel du 14/12/2026).
# ═══════════════════════════════════════════════════════════════════════

def test_flux_ferme_partie_toujours_en_cours_reprend_sans_fenetre_dannulation(monkeypatch):
    events, _, _ = _make_recorder(monkeypatch)
    transport = FakeTransport(stream_batches=[[_gamefull("e2e4", status="started")]])
    game, _client = _start_game(transport)
    events.clear()

    reopened = threading.Event()
    monkeypatch.setattr(game, "_stream_reader_loop", lambda: reopened.set())

    game._handle_stream_closed()

    assert game.game_over is False
    assert game._status == "started"  # jamais basculé sur "unknownFinish"
    assert reopened.wait(timeout=1.0), "le flux de partie n'a jamais été rouvert"
    assert _events_of(events, "lichess_aborted") == []
    toasts = _events_of(events, "lichess_toast")
    assert any(d["message_key"] == "lichess.reprise_apres_coupure" for d in toasts)
    # Jamais le toast générique "réseau indisponible" : la vérification a
    # réussi du premier coup, aucune coupure réelle n'est à signaler.
    assert not any(d["message_key"] == "lichess.erreur_reseau" for d in toasts)


def test_flux_ferme_coups_adverse_manque_est_rattrape_avant_la_reprise(monkeypatch):
    """La vérification applique aussi un éventuel coup adverse joué
    pendant que le flux était fermé (chemin normal _apply_game_state,
    comme la resynchronisation #392) — jamais escamoté."""
    events, _, _ = _make_recorder(monkeypatch)
    transport = FakeTransport(stream_batches=[[_gamefull("e2e4 e7e6", status="started")]])
    game, _client = _start_game(transport, moves="e2e4")
    monkeypatch.setattr(game, "_stream_reader_loop", lambda: None)

    game._handle_stream_closed()

    assert game.game_over is False
    assert game.board.move_stack[-1].uci() == "e7e6"
    move_events = _events_of(events, "lichess_move")
    assert move_events and move_events[-1]["uci"] == "e7e6"


# ═══════════════════════════════════════════════════════════════════════
# 2. Flux fermé, partie confirmée RÉELLEMENT TERMINÉE — statut/résultat
#    RÉELS, jamais "unknownFinish" deviné par défaut.
# ═══════════════════════════════════════════════════════════════════════

def test_flux_ferme_partie_confirmee_terminee_par_mat_affiche_la_vraie_fin(monkeypatch):
    """Si la vérification directe révèle que la partie s'est en fait
    terminée normalement (ici un mat manqué pendant la coupure), le vrai
    statut/résultat est appliqué — jamais la fenêtre d'annulation."""
    events, _, _ = _make_recorder(monkeypatch)
    transport = FakeTransport(stream_batches=[[_gamefull("e2e4", status="mate", winner="white")]])
    game, _client = _start_game(transport)

    game._handle_stream_closed()
    assert game.game_over is True
    assert game._status == "mate"
    assert game._winner == "white"

    game._finalize()
    assert _events_of(events, "lichess_aborted") == []  # jamais l'écran d'annulation
    game_over_events = _events_of(events, "game_over")
    assert game_over_events and game_over_events[-1]["skip"] is False
    assert game_over_events[-1]["title_key"] == "game.titre_victoire"


def test_flux_ferme_unknown_finish_confirme_affiche_texte_neutre_jamais_annule(monkeypatch):
    """Issue #415, point 2 : "unknownFinish" CONFIRMÉ (Lichess lui-même
    ne connaît pas la cause) n'est jamais présenté comme une annulation —
    texte ET titre neutres, distincts de "aborted"/"noStart"."""
    events, _, _ = _make_recorder(monkeypatch)
    transport = FakeTransport(stream_batches=[[_gamefull("e2e4", status="unknownFinish")]])
    game, _client = _start_game(transport)

    game._handle_stream_closed()
    assert game.game_over is True
    assert game._status == "unknownFinish"

    game._finalize()
    aborted = _events_of(events, "lichess_aborted")
    assert aborted, "lichess_aborted jamais émis — fin de partie silencieuse"
    assert aborted[-1]["message_key"] == "lichess.fin_cause_inconnue"
    assert aborted[-1]["title_key"] == "lichess.fin_inconnue_titre"
    assert aborted[-1]["message_key"] != "lichess.annulee_cause_inconnue"


def test_flux_ferme_vraie_annulation_confirmee_garde_le_texte_annulee(monkeypatch):
    """Non-régression : une VRAIE annulation confirmée (aborted) garde son
    texte/titre d'annulation existant — seul "unknownFinish" change."""
    events, _, _ = _make_recorder(monkeypatch)
    transport = FakeTransport(stream_batches=[[_gamefull("", status="aborted")]])
    game, _client = _start_game(transport, moves="")

    game._handle_stream_closed()
    assert game.game_over is True
    assert game._status == "aborted"
    assert game._aborted is True

    game._finalize()
    aborted = _events_of(events, "lichess_aborted")
    assert aborted
    assert aborted[-1]["message_key"] == "lichess.annulee_avant_debut"
    assert aborted[-1]["title_key"] == "lichess.annulee_titre"


# ═══════════════════════════════════════════════════════════════════════
# 3. Vérification elle-même IMPOSSIBLE (réseau) — message d'incertitude,
#    jamais une annulation affirmée à tort ; réessai en arrière-plan.
# ═══════════════════════════════════════════════════════════════════════

def test_flux_ferme_verification_impossible_affiche_un_message_dincertitude(monkeypatch):
    events, _, _ = _make_recorder(monkeypatch)
    transport = FakeTransport(stream_batches=[[TransportNetworkError("réseau toujours indisponible")]])
    game, _client = _start_game(transport)
    # Réessai en arrière-plan couvert par le test suivant — neutralisé ici
    # pour ne vérifier que la première vérification (pas de fil résiduel).
    monkeypatch.setattr(game, "_start_unclear_end_retry_loop", lambda reason: None)

    game._handle_stream_closed()

    assert game.game_over is False  # jamais une fin affirmée à tort
    assert game._status == "started"
    toasts = _events_of(events, "lichess_toast")
    assert toasts and toasts[-1]["persistent"] is True
    assert toasts[-1]["message_key"] == "lichess.fin_verification_impossible"
    assert _events_of(events, "lichess_aborted") == []


def test_flux_ferme_verification_impossible_reessaie_puis_reprend(monkeypatch):
    """Le réessai en arrière-plan (délais croissants, comme la
    resynchronisation #392) finit par confirmer que la partie est toujours
    en cours et rouvre alors le flux de partie — jamais d'abandon."""
    events, _, _ = _make_recorder(monkeypatch)
    transport = FakeTransport(stream_batches=[
        [TransportNetworkError("coupure persistante")],
        [_gamefull("e2e4", status="started")],
    ])
    game, _client = _start_game(transport)
    monkeypatch.setattr(game_mod, "RECONNECT_DELAYS_S", (0.01, 0.01, 0.01))
    reopened = threading.Event()
    monkeypatch.setattr(game, "_stream_reader_loop", lambda: reopened.set())

    game._handle_stream_closed()
    assert game.game_over is False

    assert reopened.wait(timeout=2.0), "le réessai en arrière-plan n'a jamais abouti"
    toasts = _events_of(events, "lichess_toast")
    assert any(d["message_key"] == "lichess.reprise_apres_coupure" for d in toasts)
    assert game.game_over is False
    assert _events_of(events, "lichess_aborted") == []


# ═══════════════════════════════════════════════════════════════════════
# 4. Journalisation (niclink.log via le logger "niclink.lichess") — statut,
#    résultat, gagnant, nombre de coups du dernier message reçu + résultat
#    de la vérification.
# ═══════════════════════════════════════════════════════════════════════

def test_flux_ferme_journalise_le_dernier_message_et_la_verification(monkeypatch, caplog):
    transport = FakeTransport(stream_batches=[[_gamefull("e2e4", status="started")]])
    game, _client = _start_game(transport)
    monkeypatch.setattr(game, "_stream_reader_loop", lambda: None)

    with caplog.at_level("INFO", logger="niclink.lichess"):
        game._handle_stream_closed()

    messages = "\n".join(r.message for r in caplog.records)
    assert "statut=started" in messages  # dernier message reçu avant la fermeture
    assert "coups=1" in messages
    assert "vérification directe" in messages


# ═══════════════════════════════════════════════════════════════════════
# 5. Signal bip + LED sur fin de partie inattendue (issue #415, point 3) —
#    jamais émis avant cette issue.
# ═══════════════════════════════════════════════════════════════════════

def test_fin_inattendue_confirmee_declenche_bip_et_led_distincts(monkeypatch):
    events, _, _ = _make_recorder(monkeypatch)
    transport = FakeTransport(stream_batches=[[_gamefull("e2e4", status="unknownFinish")]])
    board = _SignalRecordingBoard()
    game, _client = _start_game(transport, nl_inst=board)
    game._handle_stream_closed()
    assert game.game_over is True

    board.beep_count = 0
    board.signal_calls = []
    board.leds_off_count = 0

    game._finalize()

    # Bip TRIPLE (issue #416, point 7 : remplace le bip double d'origine
    # de #415 — toute fin de partie, inattendue ou non, sonne désormais
    # pareil) émis par un fil dédié (_hardware_beep) — laissé le temps de
    # s'exécuter (2 intervalles _DOUBLE_BEEP_GAP_S, même motif que
    # test_issue334_lichess_opponent_claim.py::_wait_double_beep).
    real_time.sleep(2 * _DOUBLE_BEEP_GAP_S + 0.15)
    assert board.beep_count == 3
    assert board.signal_calls == [_UNEXPECTED_END_SIG_NUM]
    # Jamais turn_off_all_leds() juste après : viderait la file LED et
    # annulerait le signal avant même son affichage (voir
    # game.py::_finalize, commentaire sur le point 3).
    assert board.leds_off_count == 0


def test_fin_demandee_par_utilisateur_najamais_le_signal_dedie(monkeypatch):
    """Non-régression : un abandon/une annulation demandés par
    l'utilisateur lui-même ne déclenchent jamais ce signal dédié — il sait
    déjà qu'il a mis fin à la partie (comportement inchangé de #331)."""
    _events, _, _ = _make_recorder(monkeypatch)
    board = _SignalRecordingBoard()
    game, _client = _start_game(FakeTransport(), nl_inst=board)
    game._status = "resign"
    game._winner = "black" if game.user_color == "white" else "white"
    game._user_initiated_end = True
    game.game_over = True
    board.signal_calls = []

    game._finalize()

    assert _UNEXPECTED_END_SIG_NUM not in board.signal_calls
