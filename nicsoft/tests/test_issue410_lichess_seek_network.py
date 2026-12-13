"""
nicsoft/tests/test_issue410_lichess_seek_network.py — AlChess

Issue #410 : coupure réseau pendant « Recherche d'un adversaire… » (temps
figé à 0:00, aucun avertissement) et vérification juste avant le lancement.

Constat établi par lecture du code (voir rapport de clôture) :
  - « Temps écoulé » (app.js::socket.on("lichess_seek_tick", ...)) n'est
    JAMAIS un minuteur local — seule une valeur poussée par le serveur
    (game_manager_modes/lichess.py::_run_lichess_human, boucle principale)
    l'avance. Cette boucle ne démarre qu'APRÈS seek_session.start()
    (seek.py), qui ouvre séquentiellement deux flux HTTP : sur une
    connexion déjà coupée à cet instant, ces deux appels peuvent bloquer
    longuement (jusqu'à transport.py::STREAM_READ_TIMEOUT_S=90s chacun)
    SANS qu'aucun tick ni message ne soit envoyé — exactement le « 0:00 »
    figé et silencieux observé par Alain.
  - Une fois dans la boucle, une coupure du flux lui-même n'est détectée
    par construction qu'après ce même délai de 90s (volontairement
    inchangé, voir docs/contexte/lichess.md) — d'où le sondage périodique
    indépendant ajouté ici (_seek_network_watchdog), démarré AVANT
    seek_session.start() pour couvrir aussi cette fenêtre initiale.

Entièrement hors ligne : aucun vrai appel réseau (test_token() toujours
monkeypatché — voir conftest.py::_guard_no_real_lichess_network) et sans
matériel (faux plateau, mêmes doubles que test_issue327_lichess_human.py).
"""
import json
import threading
import time
from pathlib import Path

import pytest

import nicsoft.core.game_manager_modes.lichess as lichess_launcher
import nicsoft.modes.lichess.client as lichess_client
from nicsoft.core.game_manager_modes.state import set_nl_inst_ref, set_virtual_mode
from nicsoft.modes.lichess.transport import TransportNetworkError
from nicsoft.tests.test_issue311_lichess_sequencing import INITIAL_FEN_W, _ScriptedBoard
from nicsoft.tests.test_issue327_lichess_human import (
    _FakeHandleForClient, _gamestart_line, _HumanGameClient,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
NICSOFT_DIR = REPO_ROOT / "nicsoft"
APP_JS = NICSOFT_DIR / "web" / "static" / "app.js"
HTML_PATH = NICSOFT_DIR / "web" / "templates" / "index.html"
I18N_DIR = NICSOFT_DIR / "web" / "static" / "i18n"


@pytest.fixture(autouse=True)
def _reset_shared_state():
    set_nl_inst_ref(None)
    set_virtual_mode(False)
    yield
    set_nl_inst_ref(None)
    set_virtual_mode(False)


# ═══════════════════════════════════════════════════════════════════════
# 1. _lichess_quick_network_check — réutilise test_token() (mécanisme
#    #368/#375), jamais un second.
# ═══════════════════════════════════════════════════════════════════════

def test_quick_check_joignable_si_statut_different_de_network_error(monkeypatch):
    monkeypatch.setattr(lichess_client, "test_token", lambda token, timeout_s=None: {"status": "invalid"})
    reachable, elapsed_ms = lichess_launcher._lichess_quick_network_check("lip_x")
    assert reachable is True
    assert elapsed_ms >= 0.0


def test_quick_check_non_joignable_si_network_error(monkeypatch):
    monkeypatch.setattr(lichess_client, "test_token", lambda token, timeout_s=None: {"status": "network_error"})
    reachable, _elapsed_ms = lichess_launcher._lichess_quick_network_check("lip_x")
    assert reachable is False


def test_quick_check_utilise_bien_le_delai_court_dedie(monkeypatch):
    """Jamais le délai de test_token() par défaut (10s) — le délai court
    dédié (client.py::QUICK_CHECK_TIMEOUT_S, plus petit)."""
    seen = {}

    def _fake_test_token(token, timeout_s=None):
        seen["timeout_s"] = timeout_s
        return {"status": "ok"}

    monkeypatch.setattr(lichess_client, "test_token", _fake_test_token)
    lichess_launcher._lichess_quick_network_check("lip_x")
    assert seen["timeout_s"] == lichess_client.QUICK_CHECK_TIMEOUT_S
    assert lichess_client.QUICK_CHECK_TIMEOUT_S < lichess_client._TIMEOUT_S


# ═══════════════════════════════════════════════════════════════════════
# 2. _launch_lichess_human — vérification juste avant le lancement (point
#    2) : refus clair sans réseau, lancement normal, avertissement non
#    bloquant si lent.
# ═══════════════════════════════════════════════════════════════════════

def _base_human_config():
    return {"cadence": "15+10", "color": "white", "player": "Alain", "rated": False}


def test_lancement_refuse_sans_reseau_aucune_recherche_ni_partie(monkeypatch):
    monkeypatch.setattr(lichess_client, "test_token", lambda token, timeout_s=None: {"status": "network_error"})
    board_opened = []
    monkeypatch.setattr(lichess_launcher, "create_board", lambda **kw: board_opened.append(1))
    run_calls = []
    monkeypatch.setattr(lichess_launcher, "_run_lichess_human", lambda *a, **kw: run_calls.append((a, kw)))
    sent = []
    monkeypatch.setattr(lichess_launcher, "set_app_state", lambda state, data=None: sent.append((state, data)))
    monkeypatch.setattr(lichess_launcher.web_server, "_app_state", "config_lichess", raising=False)

    lichess_launcher._launch_lichess_human(_base_human_config(), "lip_x")

    assert board_opened == [], "aucun échiquier ne doit être ouvert si le réseau est indisponible"
    assert run_calls == [], "aucune recherche (donc aucun fil, aucune partie) ne doit démarrer"
    assert sent, "un message doit être affiché"
    state, data = sent[-1]
    assert state == "config_lichess"
    assert data["toast_message_key"] == "toast.lichess_seek_prelaunch_network_error"
    assert data["toast_persistent"] is True
    assert lichess_launcher.web_server._app_state == "config_lichess"


def test_lancement_normal_avec_reseau_demarre_bien_la_recherche(monkeypatch):
    monkeypatch.setattr(lichess_client, "test_token", lambda token, timeout_s=None: {"status": "ok"})
    run_calls = []

    def _fake_run(token, clock_limit_s, clock_increment_s, chosen_color, cadence_key,
                  player_name, _error=None, rated=False):
        run_calls.append(token)
        if _error is not None:
            _error["occurred"] = True  # court-circuite la suite (écran, réseau...)

    monkeypatch.setattr(lichess_launcher, "_run_lichess_human", _fake_run)
    sent = []
    monkeypatch.setattr(lichess_launcher, "set_app_state", lambda state, data=None: sent.append((state, data)))
    monkeypatch.setattr(lichess_launcher.web_server, "_app_state", "config_lichess", raising=False)

    lichess_launcher._launch_lichess_human(_base_human_config(), "lip_x")

    assert run_calls == ["lip_x"], "la recherche doit bien démarrer quand le réseau est disponible"
    # Aucun avertissement "connexion lente" dans ce cas (réponse immédiate).
    lents = [d for _s, d in sent if isinstance(d, dict) and d.get("toast_message_key") == "toast.lichess_connexion_lente"]
    assert lents == []


def test_avertissement_connexion_lente_non_bloquant(monkeypatch):
    """Point 2 : dépassement du seuil -> avertissement non bloquant, la
    recherche démarre quand même (jamais un test de débit, juste le délai
    mesuré par la vérification rapide elle-même)."""
    monkeypatch.setattr(lichess_client, "test_token", lambda token, timeout_s=None: {"status": "ok"})
    # Seuil forcé à 0 : déterministe, sans dépendre d'un vrai délai mesuré.
    monkeypatch.setattr(lichess_launcher, "_SEEK_SLOW_CONNECTION_THRESHOLD_MS", 0.0)
    run_calls = []

    def _fake_run(token, clock_limit_s, clock_increment_s, chosen_color, cadence_key,
                  player_name, _error=None, rated=False):
        run_calls.append(token)
        if _error is not None:
            _error["occurred"] = True

    monkeypatch.setattr(lichess_launcher, "_run_lichess_human", _fake_run)
    monkeypatch.setattr(lichess_launcher, "set_app_state", lambda *a, **kw: None)
    monkeypatch.setattr(lichess_launcher.web_server, "_app_state", "config_lichess", raising=False)
    events = []
    monkeypatch.setattr(lichess_launcher, "send_event", lambda etype, data=None: events.append((etype, data)))

    lichess_launcher._launch_lichess_human(_base_human_config(), "lip_x")

    assert run_calls == ["lip_x"], "l'avertissement ne doit jamais bloquer le lancement"
    toasts = [d for t, d in events if t == "lichess_toast"]
    assert any(d.get("message_key") == "toast.lichess_connexion_lente" for d in toasts)
    assert all(d.get("persistent", False) is not True for d in toasts if d.get("message_key") == "toast.lichess_connexion_lente")


# ═══════════════════════════════════════════════════════════════════════
# 3. _seek_network_watchdog — sondage périodique pendant la recherche
#    (point 3) : un seul évènement par VRAIE transition, jamais à chaque
#    sondage.
# ═══════════════════════════════════════════════════════════════════════

def test_watchdog_signale_la_perte_puis_le_retour_une_seule_fois_chacun(monkeypatch):
    statuses = iter(["ok", "network_error", "network_error", "ok", "ok", "ok"])
    monkeypatch.setattr(
        lichess_client, "test_token",
        lambda token, timeout_s=None: {"status": next(statuses, "ok")},
    )
    events = []
    monkeypatch.setattr(lichess_launcher, "send_event", lambda etype, data=None: events.append((etype, data)))

    stop_event = threading.Event()
    state = {"lost": False}
    t = threading.Thread(
        target=lichess_launcher._seek_network_watchdog, args=("lip_x", stop_event, state),
    )
    # Sondage quasi immédiat (déterministe) — jamais de vrai délai de
    # plusieurs secondes dans un test (même convention que
    # _ORPHAN_SWEEP_CHECKPOINTS_S ailleurs dans la suite).
    monkeypatch.setattr(lichess_launcher, "_SEEK_NETWORK_POLL_INTERVAL_S", 0.01)
    t.start()
    try:
        deadline = time.monotonic() + 2.0
        # Issue #412 : "lichess_network_status" est désormais aussi émis à
        # CHAQUE sondage (indicateur permanent, voir _seek_network_watchdog)
        # — ne compter ici que "lichess_seek_network" (toujours gatée au
        # changement réel, comportement #410 inchangé), jamais le total.
        while len([d for t_, d in events if t_ == "lichess_seek_network"]) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
    finally:
        stop_event.set()
        t.join(timeout=2)

    network_events = [d for etype, d in events if etype == "lichess_seek_network"]
    assert network_events[:2] == [{"available": False}, {"available": True}], network_events


def test_watchdog_jamais_de_requete_en_rafale_a_chaque_statut_identique(monkeypatch):
    """Jamais un évènement par sondage si le statut ne change pas."""
    calls = []
    monkeypatch.setattr(
        lichess_client, "test_token",
        lambda token, timeout_s=None: calls.append(1) or {"status": "network_error"},
    )
    events = []
    monkeypatch.setattr(lichess_launcher, "send_event", lambda etype, data=None: events.append((etype, data)))
    monkeypatch.setattr(lichess_launcher, "_SEEK_NETWORK_POLL_INTERVAL_S", 0.01)

    stop_event = threading.Event()
    state = {"lost": False}
    t = threading.Thread(target=lichess_launcher._seek_network_watchdog, args=("lip_x", stop_event, state))
    t.start()
    try:
        deadline = time.monotonic() + 1.0
        while len(calls) < 5 and time.monotonic() < deadline:
            time.sleep(0.01)
    finally:
        stop_event.set()
        t.join(timeout=2)

    network_events = [d for etype, d in events if etype == "lichess_seek_network"]
    assert network_events == [{"available": False}]  # un seul évènement malgré plusieurs sondages


def test_watchdog_jamais_interrompu_par_une_exception_du_sondage(monkeypatch):
    """Défense en profondeur : une exception inattendue de test_token() ne
    doit jamais tuer silencieusement le fil de sondage."""
    calls = []

    def _boom(token, timeout_s=None):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("injecté par le test")
        return {"status": "ok"}

    monkeypatch.setattr(lichess_client, "test_token", _boom)
    monkeypatch.setattr(lichess_launcher, "_SEEK_NETWORK_POLL_INTERVAL_S", 0.01)

    stop_event = threading.Event()
    state = {"lost": False}
    t = threading.Thread(target=lichess_launcher._seek_network_watchdog, args=("lip_x", stop_event, state))
    t.start()
    try:
        deadline = time.monotonic() + 1.0
        while len(calls) < 2 and time.monotonic() < deadline:
            time.sleep(0.01)
    finally:
        stop_event.set()
        t.join(timeout=2)

    assert len(calls) >= 2, "le fil doit continuer à sonder après une exception"
    assert t.is_alive() is False


# ═══════════════════════════════════════════════════════════════════════
# 4. Intégration _run_lichess_human — coupure détectée pendant la
#    recherche : message dédié, chrono qui continue, pas de doublon ;
#    annulation pendant une coupure.
# ═══════════════════════════════════════════════════════════════════════

class _CoupureSeekStream:
    """Flux de recherche qui reste ouvert ("waiting") jusqu'à ce que le
    sondage réseau ait bien observé la coupure (synchronisation explicite,
    jamais une course sur un délai arbitraire), puis lève une coupure —
    même famille d'exception que seek.py attend (TransportNetworkError)."""

    def __init__(self, watchdog_observed: threading.Event):
        self._watchdog_observed = watchdog_observed
        self.closed = False

    def close(self):
        self.closed = True

    def lines(self):
        for _ in range(3):
            if self.closed:
                return
            yield ""
        assert self._watchdog_observed.wait(timeout=2), "le sondage réseau n'a jamais tourné"
        raise TransportNetworkError("coupure pendant la recherche")


def test_coupure_pendant_la_recherche_message_dedie_et_chrono_poursuit(monkeypatch):
    board = _ScriptedBoard([INITIAL_FEN_W])
    watchdog_observed = threading.Event()

    def _fake_test_token(token, timeout_s=None):
        watchdog_observed.set()
        return {"status": "network_error"}

    monkeypatch.setattr(lichess_client, "test_token", _fake_test_token)
    monkeypatch.setattr(lichess_launcher, "_SEEK_NETWORK_POLL_INTERVAL_S", 0.01)

    class _CoupureClient(_HumanGameClient):
        def open_event_stream(self):
            return _FakeHandleForClient([""] * 100)

        def open_seek_stream(self, *a, **kw):
            return _CoupureSeekStream(watchdog_observed)

    client = _CoupureClient()
    monkeypatch.setattr(lichess_launcher, "create_board", lambda **kw: board)
    monkeypatch.setattr(lichess_launcher, "GameClient", lambda token: client)
    monkeypatch.setattr(lichess_launcher.web_server, "_app_state", "connecting", raising=False)
    monkeypatch.setattr(lichess_launcher, "get_app_state", lambda: "connecting")  # jamais "menu" : pas d'annulation ici

    events = []
    monkeypatch.setattr(lichess_launcher, "send_event", lambda etype, data=None: events.append((etype, data)))

    _error = {"occurred": False, "toast_key": None, "return_to": "config_lichess"}
    lichess_launcher._run_lichess_human("lip_x", 900, 10, "white", "15+10", "Alain", _error)

    assert _error["occurred"] is True
    assert _error["toast_key"] == "toast.lichess_seek_coupure", (
        "une coupure détectée par le sondage doit porter un message dédié, "
        "jamais le message réseau générique"
    )

    network_events = [d for t, d in events if t == "lichess_seek_network"]
    assert {"available": False} in network_events, "l'écran doit être averti de la coupure"

    tick_events = [d for t, d in events if t == "lichess_seek_tick"]
    assert tick_events, "le chrono (minuterie locale) doit continuer à avancer pendant la coupure"


def test_annulation_pendant_une_coupure_jamais_une_erreur(monkeypatch):
    """Point 3 + respect du balayage de partie orpheline (#392) : annuler
    pendant que le bandeau de coupure est affiché reste une annulation
    normale, jamais classée comme une erreur, et le fil de sondage est
    bien arrêté (jamais de fil de sondage qui continue après la fin de la
    recherche)."""
    board = _ScriptedBoard([INITIAL_FEN_W])
    monkeypatch.setattr(lichess_client, "test_token", lambda token, timeout_s=None: {"status": "network_error"})
    monkeypatch.setattr(lichess_launcher, "_SEEK_NETWORK_POLL_INTERVAL_S", 0.01)

    class _NeverFoundClient(_HumanGameClient):
        def open_event_stream(self):
            return _FakeHandleForClient([""] * 1000)

        def open_seek_stream(self, *a, **kw):
            return _FakeHandleForClient([""] * 1000)

    client = _NeverFoundClient()
    monkeypatch.setattr(lichess_launcher, "create_board", lambda **kw: board)
    monkeypatch.setattr(lichess_launcher, "GameClient", lambda token: client)
    monkeypatch.setattr(lichess_launcher.web_server, "_app_state", "connecting", raising=False)

    sweep_calls = []
    monkeypatch.setattr(
        lichess_launcher, "_start_orphan_sweep_after_cancel",
        lambda token, pre_ids, generation, game_log=None: sweep_calls.append(1),
    )

    states = ["connecting"]

    def _fake_get_app_state():
        if states[-1] == "connecting":
            states.append("lichess_seeking")
            return "connecting"
        return "menu"  # "Annuler la recherche" cliqué pendant la coupure

    monkeypatch.setattr(lichess_launcher, "get_app_state", _fake_get_app_state)

    watchdogs_created = []
    _orig_watchdog = lichess_launcher._seek_network_watchdog

    def _tracked_watchdog(token, stop_event, state):
        watchdogs_created.append(stop_event)
        return _orig_watchdog(token, stop_event, state)

    monkeypatch.setattr(lichess_launcher, "_seek_network_watchdog", _tracked_watchdog)

    _error = {"occurred": False, "toast_key": None, "return_to": "config_lichess"}
    lichess_launcher._run_lichess_human("lip_x", 900, 10, "white", "15+10", "Alain", _error)

    assert _error["occurred"] is False, "une annulation volontaire n'est jamais une erreur"
    assert sweep_calls == [1], "le balayage de partie orpheline (#392) doit rester déclenché à l'annulation"
    assert watchdogs_created and watchdogs_created[0].is_set(), (
        "le fil de sondage réseau doit être arrêté à la fin de la recherche, même annulée"
    )


def test_pas_de_doublon_apres_coupure_partie_ongoing_refuse_relance(monkeypatch):
    """"pas de doublon ni d'orpheline" (point 3) : si une partie est bien
    apparue côté Lichess pendant la coupure, le garde-fou existant "une
    seule partie à la fois" (#325) la détecte et refuse toute RELANCE —
    jamais une seconde recherche créée par-dessus."""
    board = _ScriptedBoard([INITIAL_FEN_W])
    client = _HumanGameClient()
    monkeypatch.setattr(lichess_launcher, "create_board", lambda **kw: board)
    monkeypatch.setattr(lichess_launcher, "GameClient", lambda token: client)
    monkeypatch.setattr(lichess_launcher.web_server, "_app_state", "connecting", raising=False)
    monkeypatch.setattr(lichess_launcher, "get_app_state", lambda: "connecting")
    monkeypatch.setattr(
        lichess_launcher, "_refuse_create_if_games_ongoing",
        lambda token: [{"game_id": "nee_pendant_coupure"}],
    )
    seek_started = []
    monkeypatch.setattr(client, "open_event_stream", lambda: seek_started.append(1) or _FakeHandleForClient([""]))

    _error = {"occurred": False, "toast_key": None, "return_to": "config_lichess"}
    lichess_launcher._run_lichess_human("lip_x", 900, 10, "white", "15+10", "Alain", _error)

    assert _error["occurred"] is True
    assert _error["toast_key"] == "toast.lichess_partie_en_cours_refus"
    assert seek_started == [], "jamais une seconde recherche si une partie est déjà en cours"


# ═══════════════════════════════════════════════════════════════════════
# 5. Câblage HTML/JS/i18n — bandeau de coupure pendant la recherche.
# ═══════════════════════════════════════════════════════════════════════

def test_appjs_gere_levenement_lichess_seek_network():
    js = APP_JS.read_text(encoding="utf-8")
    assert 'socket.on("lichess_seek_network"' in js
    assert 'getElementById("lichess-seeking-network-banner")' in js


def test_appjs_bandeau_coupure_remis_a_cache_a_chaque_entree_en_recherche():
    js = APP_JS.read_text(encoding="utf-8")
    bloc = js[js.index('data.state === "lichess_seeking"'):]
    assert "lichess-seeking-network-banner" in bloc[:600]


def test_html_bandeau_coupure_meme_style_que_les_autres_caches_par_defaut():
    import re
    html = HTML_PATH.read_text(encoding="utf-8")
    bloc = re.search(r'<div[^>]*id="lichess-seeking-network-banner"[^>]*>', html)
    assert bloc, "bandeau #lichess-seeking-network-banner introuvable"
    attrs = bloc.group(0)
    assert "board-warning-banner" in attrs
    assert "hidden" in attrs
    assert 'data-i18n="lichess.recherche.connexion_perdue"' in attrs


NOUVELLES_CLES = [
    "toast.lichess_seek_prelaunch_network_error",
    "toast.lichess_connexion_lente",
    "toast.lichess_seek_coupure",
    "lichess.recherche.connexion_perdue",
]


def _load(locale):
    return json.loads((I18N_DIR / f"{locale}.json").read_text(encoding="utf-8"))


def test_nouvelles_cles_presentes_dans_les_trois_locales():
    for locale in ("fr", "en", "de"):
        data = _load(locale)
        for cle in NOUVELLES_CLES:
            assert cle in data, f"{locale}.json n'a pas la clé {cle}"
            assert data[cle].strip(), f"{locale}.json : {cle} est vide"


def test_json_des_trois_locales_reste_valide():
    for locale in ("fr", "en", "de"):
        _load(locale)  # lève si invalide


def test_cle_fr_reprend_exactement_le_libelle_demande_par_lissue():
    """L'énoncé de l'issue #410 cite le texte exact attendu pour
    l'avertissement non bloquant — vérifié mot pour mot en français."""
    data = _load("fr")
    assert data["toast.lichess_connexion_lente"] == "Connexion lente : risque de retards pendant la partie."
