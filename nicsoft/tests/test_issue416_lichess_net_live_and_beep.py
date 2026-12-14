"""
nicsoft/tests/test_issue416_lichess_net_live_and_beep.py — AlChess

Issue #416 : le 14/12/2026, Alain a copié le résumé de la fenêtre de
détails de l'indicateur de connexion Lichess (#412/#413) et n'y a trouvé
qu'UNE SEULE mesure (20:15:20 — OK, 3714 ms) alors que des vérifications
auraient dû avoir lieu à 20:15:40 et 20:16:00 (minuterie de 20s). Deux
causes réelles, cumulées :

  1. la fenêtre de détails ne se rafraîchissait JAMAIS après son
     ouverture (remplie une seule fois, au clic) — couvert par les tests
     e2e dédiés (test_issue416_lichess_net_live_refresh_e2e.py) ;
  2. une vérification ignorée parce qu'une autre était déjà en cours
     (verrou non bloquant, #368) ne renvoyait AVANT cette issue aucun
     évènement au navigateur — `app.js::_lichessNetworkCheckPending`
     restait alors bloqué à `true` pour toujours, empêchant la minuterie
     de déclencher la moindre vérification suivante. Ce fichier couvre la
     correction de cette seconde cause (`_send_cached_network_status`),
     la journalisation par vérification (point 4), l'explication du
     plafond de stabilité (point 6, incident réel du 14/12/2026 20:19 —
     « Connexion lente » avec dernier temps 118 ms mais maximum récent
     5776 ms, médiane 130 ms) et le triple bip de fin de partie (point 7,
     sans rapport avec l'indicateur).

Entièrement sans réseau (test_token()/transport monkeypatchés) et sans
matériel, mêmes conventions que le reste de la suite Lichess.
"""
import json
import time as real_time
from pathlib import Path

import pytest

import nicsoft.core.game_manager_modes.lichess as lichess_launcher
import nicsoft.modes.lichess.client as lichess_client
from nicsoft.modes.lichess.game import _DOUBLE_BEEP_GAP_S
from nicsoft.tests.test_issue309_lichess_l2a import FakeTransport, _ok
from nicsoft.tests.test_issue331_lichess_opponent_alerts import (
    _AlertBoard, _make_game, _started, isolated_config,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
NICSOFT_DIR = REPO_ROOT / "nicsoft"
APP_JS = NICSOFT_DIR / "web" / "static" / "app.js"
HTML_PATH = NICSOFT_DIR / "web" / "templates" / "index.html"
I18N_DIR = NICSOFT_DIR / "web" / "static" / "i18n"


@pytest.fixture(autouse=True)
def _reset_indicator_history():
    lichess_launcher._indicator_history.clear()
    lichess_launcher._indicator_last_logged_state = None
    yield
    lichess_launcher._indicator_history.clear()
    lichess_launcher._indicator_last_logged_state = None


def _m(ok, elapsed_ms=50.0):
    return {"ok": ok, "elapsed_ms": elapsed_ms}


# ═══════════════════════════════════════════════════════════════════════
# 1-2. Diagnostic — plusieurs vérifications consécutives s'accumulent,
#      une vérification ignorée garde la précédente (pas de trou) ET
#      renvoie quand même un évènement (jamais de navigateur bloqué).
# ═══════════════════════════════════════════════════════════════════════

def test_plusieurs_verifications_consecutives_donnent_plusieurs_entrees(monkeypatch):
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {"lichess_token": "lip_x"})
    monkeypatch.setattr(lichess_launcher, "send_event", lambda *a, **k: None)
    monkeypatch.setattr(lichess_client, "test_token", lambda t, timeout_s=None: {"status": "ok"})
    for _ in range(3):
        lichess_launcher.check_lichess_network_status()
    assert len(lichess_launcher._indicator_history) == 3


def test_verification_ignoree_ne_cree_pas_de_trou_et_garde_la_precedente(monkeypatch):
    """Issue #416, point 2 : une vérification ignorée (verrou déjà pris)
    ne doit ni ajouter une mesure inventée, ni faire disparaître les
    mesures précédentes."""
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {"lichess_token": "lip_x"})
    captured = []
    monkeypatch.setattr(lichess_launcher, "send_event", lambda etype, data=None: captured.append((etype, data)))
    monkeypatch.setattr(lichess_client, "test_token", lambda t, timeout_s=None: {"status": "ok"})
    lichess_launcher.check_lichess_network_status()
    assert len(lichess_launcher._indicator_history) == 1

    lichess_launcher._lichess_network_check_lock.acquire()
    try:
        captured.clear()
        lichess_launcher.check_lichess_network_status()
    finally:
        lichess_launcher._lichess_network_check_lock.release()

    # Aucune mesure ajoutée (pas de trou, pas d'invention) — mais un
    # évènement est quand même parti, pour ne jamais bloquer le navigateur.
    assert len(lichess_launcher._indicator_history) == 1
    assert len(captured) == 1
    etype, data = captured[0]
    assert etype == "lichess_network_status"
    assert data["state"] == "excellente"
    assert data["available"] is True


def test_journalisation_d_une_verification_reussie(monkeypatch, caplog):
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {"lichess_token": "lip_x"})
    monkeypatch.setattr(lichess_launcher, "send_event", lambda *a, **k: None)
    monkeypatch.setattr(lichess_client, "test_token", lambda t, timeout_s=None: {"status": "ok"})
    with caplog.at_level("INFO", logger="niclink.lichess"):
        lichess_launcher.check_lichess_network_status()
    messages = "\n".join(r.message for r in caplog.records)
    assert "vérification réseau" in messages
    assert "résultat=ok" in messages


def test_journalisation_d_une_verification_ignoree(monkeypatch, caplog):
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {"lichess_token": "lip_x"})
    monkeypatch.setattr(lichess_launcher, "send_event", lambda *a, **k: None)
    lichess_launcher._lichess_network_check_lock.acquire()
    try:
        with caplog.at_level("INFO", logger="niclink.lichess"):
            lichess_launcher.check_lichess_network_status()
    finally:
        lichess_launcher._lichess_network_check_lock.release()
    messages = "\n".join(r.message for r in caplog.records)
    assert "ignorée" in messages
    assert "déjà en cours" in messages


def test_delai_dedie_passe_a_test_token(monkeypatch):
    """Issue #416, point 2 : délai d'abandon dédié (plus court que le
    défaut de test_token) — jamais le délai par défaut pour cette
    vérification périodique."""
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {"lichess_token": "lip_x"})
    monkeypatch.setattr(lichess_launcher, "send_event", lambda *a, **k: None)
    seen = []

    def fake_test_token(token, timeout_s=None):
        seen.append(timeout_s)
        return {"status": "ok"}

    monkeypatch.setattr(lichess_client, "test_token", fake_test_token)
    lichess_launcher.check_lichess_network_status()
    assert seen == [lichess_launcher._INDICATOR_CHECK_TIMEOUT_S]


def test_verification_lente_puis_ignoree_puis_reussie_aucune_perdue(monkeypatch):
    """Scénario proche de l'incident réel (14/12/2026) : une vérification
    lente en cours, une seconde ignorée pendant ce temps (verrou), puis la
    première se termine — une seule mesure réelle enregistrée, aucune
    exception, le verrou reste utilisable ensuite."""
    import threading

    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {"lichess_token": "lip_x"})
    monkeypatch.setattr(lichess_launcher, "send_event", lambda *a, **k: None)
    release = threading.Event()
    entered = threading.Event()

    def slow_test_token(token, timeout_s=None):
        entered.set()
        release.wait(timeout=2)
        return {"status": "ok"}

    monkeypatch.setattr(lichess_client, "test_token", slow_test_token)
    t = threading.Thread(target=lichess_launcher.check_lichess_network_status, daemon=True)
    t.start()
    assert entered.wait(timeout=2)
    lichess_launcher.check_lichess_network_status()  # ignorée
    release.set()
    t.join(timeout=2)
    assert len(lichess_launcher._indicator_history) == 1

    # Le verrou est bien relâché : une vérification suivante fonctionne normalement.
    lichess_launcher.check_lichess_network_status()
    assert len(lichess_launcher._indicator_history) == 2


# ═══════════════════════════════════════════════════════════════════════
# 6. Explication du plafond de stabilité — chiffres réels, jamais un
#    texte générique ; absente quand le plafond ne change rien.
# ═══════════════════════════════════════════════════════════════════════

def test_stability_cap_absent_connexion_stable():
    history = [_m(True, 40.0)] * 10
    assert lichess_launcher._stability_cap_info(history) is None


def test_stability_cap_absent_sans_historique():
    assert lichess_launcher._stability_cap_info([]) is None


def test_stability_cap_actif_cas_reel_alain_118_130_5776():
    """Essai réel d'Alain (14/12/2026, 20:19) : dernier temps 118 ms,
    médiane 130 ms, maximum récent 5776 ms -> "Connexion lente" affichée
    sans qu'aucun chiffre ne l'explique avant cette issue."""
    history = [_m(True, 130.0)] * 8 + [_m(True, 5776.0), _m(True, 118.0)]
    cap = lichess_launcher._stability_cap_info(history)
    assert cap is not None
    assert cap["active"] is True
    assert cap["reason"] == "ecart"
    assert cap["max_elapsed_ms"] == 5776.0
    assert cap["median_elapsed_ms"] == 130.0
    assert cap["recent_window"] == lichess_launcher._INDICATOR_RECENT_WINDOW


def test_stability_cap_reason_echecs():
    history = [_m(False, None), _m(True, 40.0), _m(False, None)] + [_m(True, 40.0)] * 7
    cap = lichess_launcher._stability_cap_info(history)
    assert cap is not None
    assert cap["reason"] == "echecs"
    assert cap["failures_recent"] == 2


def test_stability_cap_absent_quand_deja_lente_sans_correction():
    """Instable ET déjà "lente" ou pire sans plafond (le dernier temps,
    pris seul, serait déjà "lente") -> rien à expliquer en plus."""
    ratio = lichess_launcher._INDICATOR_UNSTABLE_SPREAD_RATIO
    history = [_m(True, 1000.0)] * 8 + [_m(True, 1000.0 * ratio + 10.0), _m(True, 2000.0)]
    assert lichess_launcher._stability_cap_info(history) is None


def test_snapshot_contient_stability_cap_coherent():
    lichess_launcher._indicator_history.clear()
    for _ in range(8):
        lichess_launcher._indicator_record(True, 130.0)
    lichess_launcher._indicator_record(True, 5776.0)
    lichess_launcher._indicator_record(True, 118.0)
    snap = lichess_launcher.get_lichess_network_indicator_snapshot()
    assert snap["stability_cap"] is not None
    assert snap["stability_cap"]["reason"] == "ecart"
    assert snap["state"] == "lente"


def test_snapshot_stability_cap_absent_connexion_saine():
    lichess_launcher._indicator_record(True, 40.0)
    snap = lichess_launcher.get_lichess_network_indicator_snapshot()
    assert snap["stability_cap"] is None


def test_nouvelles_cles_stabilite_presentes_dans_les_trois_locales():
    for locale in ("fr", "en", "de"):
        data = json.loads((I18N_DIR / f"{locale}.json").read_text(encoding="utf-8"))
        for key in ("lichess.net.stabilite_limite_ecart", "lichess.net.stabilite_limite_echecs"):
            assert key in data, f"{key} absente de {locale}.json"
            assert data[key].strip(), f"{key} vide dans {locale}.json"
            assert "{max}" in data[key] or "{echecs}" in data[key]


def test_appjs_affiche_et_masque_la_ligne_de_stabilite():
    js = APP_JS.read_text(encoding="utf-8")
    assert "_lichessNetRenderStabilityCap" in js
    assert "lichess-net-modal-stability" in js


def test_html_contient_lelement_de_stabilite_et_la_liste_dhistorique():
    html = HTML_PATH.read_text(encoding="utf-8")
    assert 'id="lichess-net-modal-stability"' in html
    assert 'id="lichess-net-modal-history"' in html


# ═══════════════════════════════════════════════════════════════════════
# 3. Intervalle rapproché en cas de connexion dégradée — constantes et
#    câblage statique (comportement dynamique : voir le test e2e dédié).
# ═══════════════════════════════════════════════════════════════════════

def test_appjs_intervalle_rapide_defini_et_plus_court_que_le_normal():
    js = APP_JS.read_text(encoding="utf-8")
    assert "LICHESS_NETWORK_CHECK_INTERVAL_FAST_MS = 10000" in js
    assert "LICHESS_NETWORK_CHECK_INTERVAL_MS = 20000" in js


def test_appjs_etats_degrades_denis_pour_l_intervalle_rapide():
    js = APP_JS.read_text(encoding="utf-8")
    bloc = js[js.index("_LICHESS_NET_SLOW_STATES_FOR_INTERVAL"):]
    for state in ("lente", "tres_lente", "execrable", "pas_de_connexion"):
        assert f'"{state}"' in bloc[:300]
    # "correcte"/"excellente"/"bonne" ne doivent jamais y figurer.
    assert '"excellente"' not in bloc[:300]


# ═══════════════════════════════════════════════════════════════════════
# 7. Triple bip de fin de partie — toute fin réelle, jamais un simple
#    départ de mode/partie non terminée, jamais deux fois pour la même fin.
# ═══════════════════════════════════════════════════════════════════════

def _wait_triple_beep():
    real_time.sleep(2 * _DOUBLE_BEEP_GAP_S + 0.2)


def test_victoire_mat_de_l_adversaire_triple_bip(isolated_config, monkeypatch):
    board = _AlertBoard()
    game, client, events, states, _ = _make_game(monkeypatch, nl_inst=board)
    _started(game, "white")
    game._apply_game_state({"status": "mate", "moves": "e2e4 e7e5", "winner": "black"})
    game._finalize()
    _wait_triple_beep()
    assert board.beep_count == 3


def test_mat_delivre_par_l_utilisateur_lui_meme_triple_bip_aussi(isolated_config, monkeypatch):
    """Issue #416, point 7 : même la victoire PAR le propre coup de
    l'utilisateur sonne désormais (non-régression #331 : pas de LED dans
    ce cas, seulement vérifié ici que le bip, lui, est bien présent)."""
    board = _AlertBoard()
    game, client, events, states, _ = _make_game(monkeypatch, nl_inst=board)
    _started(game, "white")
    game._apply_game_state({"status": "mate", "moves": "e2e4", "winner": "white"})
    game._finalize()
    assert game.opponent_caused_end is False
    assert board.all_leds_calls == []
    _wait_triple_beep()
    assert board.beep_count == 3


def test_nulle_acceptee_triple_bip(isolated_config, monkeypatch):
    board = _AlertBoard()
    game, client, events, states, _ = _make_game(monkeypatch, nl_inst=board)
    _started(game, "white")
    game._apply_game_state({"status": "draw", "moves": "e2e4 e7e5"})
    game._finalize()
    _wait_triple_beep()
    assert board.beep_count == 3


def test_abandon_par_bouton_triple_bip(isolated_config, monkeypatch):
    board = _AlertBoard()
    game, client, events, states, actions = _make_game(
        monkeypatch, nl_inst=board, transport=FakeTransport(requests=[_ok({"ok": True})]),
    )
    _started(game, "white", opponent_is_ai=False)
    # Au moins 2 coups joués pour que le bouton Abandonner déclenche bien
    # un VRAI abandon ("resign", statut de fin réel) plutôt qu'une
    # annulation ("aborted", moins de 2 coups — hors is_real_end_status).
    game._apply_game_state({"status": "started", "moves": "e2e4 e7e5"})
    board.beep_count = 0
    actions.put({"type": "lichess_resign"})
    game._process_browser_actions()
    assert game.game_over is True
    game._finalize()
    _wait_triple_beep()
    assert board.beep_count == 3


def test_fin_inattendue_triple_bip(isolated_config, monkeypatch):
    board = _AlertBoard()
    game, client, events, states, _ = _make_game(monkeypatch, nl_inst=board)
    _started(game, "white")
    game._apply_game_state({"status": "started", "moves": ""})
    game._status = "unknownFinish"
    board.beep_count = 0
    game._finalize()
    _wait_triple_beep()
    assert board.beep_count == 3


def test_retour_menu_avant_fin_de_partie_aucun_bip(isolated_config, monkeypatch):
    """Issue #416, point 7 : l'utilisateur quitte lui-même le mode/la
    partie (back_menu) AVANT qu'elle soit finie — même si ce retour
    déclenche un abandon/une annulation côté Lichess, aucun bip."""
    board = _AlertBoard()
    game, client, events, states, actions = _make_game(
        monkeypatch, nl_inst=board, transport=FakeTransport(requests=[_ok({"ok": True})]),
    )
    _started(game, "white", opponent_is_ai=False)
    game._apply_game_state({"status": "started", "moves": "e2e4 e7e5"})
    board.beep_count = 0
    actions.put({"type": "back_menu"})
    game._process_browser_actions()
    assert game._back_menu_requested is True
    game._finalize()
    real_time.sleep(0.1)
    assert board.beep_count == 0


def test_exactement_trois_bips_jamais_plus_pour_une_seule_fin(isolated_config, monkeypatch):
    """`run()` n'appelle `_finalize()` qu'UNE SEULE fois par partie (voir
    son bloc `finally`, inchangé par cette issue) — ici, simplement, que
    le bip déclenché par cet unique appel reste bien à 3, jamais 6 ou plus
    (aucun double déclenchement interne à _finalize elle-même)."""
    board = _AlertBoard()
    game, client, events, states, _ = _make_game(monkeypatch, nl_inst=board)
    _started(game, "white")
    game._apply_game_state({"status": "resign", "moves": "", "winner": "black"})
    game._finalize()
    _wait_triple_beep()
    assert board.beep_count == 3
