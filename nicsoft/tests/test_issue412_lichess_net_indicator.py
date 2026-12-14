"""
nicsoft/tests/test_issue412_lichess_net_indicator.py — AlChess

Issue #412 : indicateur permanent "baromètre" de connexion Lichess (couleur
+ mot), fenêtre de détails au clic, bouton "Copier". Réutilise le mécanisme
de vérification réseau existant (#368/#375 : check_lichess_network_status ;
#410 : _lichess_quick_network_check / _seek_network_watchdog) — ce fichier
couvre : l'alimentation de la fenêtre glissante partagée par les
vérifications existantes, le résumé de détails (get_lichess_network_indicator_snapshot,
aucune donnée personnelle), le câblage du nouveau handler socketio, et le
câblage HTML/JS/i18n.

Issue #413 : les anciens états "good"/"slow"/"unstable"/"offline" de #412
ont été REMPLACÉS par une échelle de qualité à 7 niveaux (voir
test_issue413_lichess_net_quality_scale.py pour compute_network_indicator_state
et sa calibration) — ce fichier n'utilise donc plus que "excellente" (bon
équivalent) et "pas_de_connexion" (reprend exactement la règle "hors ligne"
d'origine, seuil inchangé) pour continuer à vérifier le reste du mécanisme
#412 sans dupliquer les tests de l'échelle.

Entièrement sans réseau (test_token() toujours monkeypatché, comme le reste
de la suite Lichess) et sans matériel.
"""
import json
import logging
from pathlib import Path

import pytest

import nicsoft.core.game_manager_modes.lichess as lichess_launcher
import nicsoft.modes.lichess.client as lichess_client
import nicsoft.web.server as server

REPO_ROOT = Path(__file__).resolve().parents[2]
NICSOFT_DIR = REPO_ROOT / "nicsoft"
APP_JS = NICSOFT_DIR / "web" / "static" / "app.js"
SERVER_PY = NICSOFT_DIR / "web" / "server.py"
GAME_MANAGER_PY = NICSOFT_DIR / "core" / "game_manager.py"
HTML_PATH = NICSOFT_DIR / "web" / "templates" / "index.html"
CSS_PATH = NICSOFT_DIR / "web" / "static" / "css" / "main.css"
I18N_DIR = NICSOFT_DIR / "web" / "static" / "i18n"


@pytest.fixture(autouse=True)
def _reset_indicator_history():
    lichess_launcher._indicator_history.clear()
    lichess_launcher._indicator_last_logged_state = None
    yield
    lichess_launcher._indicator_history.clear()
    lichess_launcher._indicator_last_logged_state = None


# ═══════════════════════════════════════════════════════════════════════
# 1. compute_network_indicator_state — garde minimale de non-régression
#    (checking + pas_de_connexion, règle "hors ligne" #412 inchangée).
#    L'échelle de qualité complète (#413) est testée dans
#    test_issue413_lichess_net_quality_scale.py.
# ═══════════════════════════════════════════════════════════════════════

def _m(ok, elapsed_ms=50.0):
    return {"ok": ok, "elapsed_ms": elapsed_ms}


def test_etat_checking_si_aucune_mesure():
    assert lichess_launcher.compute_network_indicator_state([]) == "checking"


def test_etat_pas_de_connexion_si_echecs_consecutifs():
    seuil = lichess_launcher._INDICATOR_OFFLINE_CONSECUTIVE_FAILURES
    history = [_m(True, 30.0)] * 3 + [_m(False, None)] * seuil
    assert lichess_launcher.compute_network_indicator_state(history) == "pas_de_connexion"


def test_echecs_consecutifs_mais_pas_a_la_toute_fin_reste_excellente():
    """Les échecs consécutifs doivent être les PLUS RÉCENTS — une série
    ancienne, sortie de la fenêtre récente par des mesures bonnes depuis,
    n'est jamais "pas_de_connexion"."""
    seuil = lichess_launcher._INDICATOR_OFFLINE_CONSECUTIVE_FAILURES
    window = lichess_launcher._INDICATOR_RECENT_WINDOW
    history = [_m(False, None)] * seuil + [_m(True, 20.0)] * window
    assert lichess_launcher.compute_network_indicator_state(history) == "excellente"


# ═══════════════════════════════════════════════════════════════════════
# 2. _indicator_record — fenêtre glissante en mémoire seulement, jamais
#    sur disque ; journalisation uniquement sur un vrai changement d'état.
# ═══════════════════════════════════════════════════════════════════════

def test_indicator_record_respecte_la_taille_maximale_de_la_fenetre():
    maxlen = lichess_launcher._INDICATOR_HISTORY_MAXLEN
    for i in range(maxlen + 10):
        lichess_launcher._indicator_record(True, float(i))
    assert len(lichess_launcher._indicator_history) == maxlen


def test_indicator_record_journalise_seulement_un_vrai_changement_d_etat(caplog):
    with caplog.at_level(logging.INFO, logger="niclink.lichess"):
        lichess_launcher._indicator_record(True, 30.0)
        lichess_launcher._indicator_record(True, 35.0)
        lichess_launcher._indicator_record(True, 32.0)
    messages = [r.message for r in caplog.records if "indicateur de connexion" in r.message]
    assert len(messages) == 1, messages


def test_indicator_record_journalise_un_vrai_changement(caplog):
    with caplog.at_level(logging.INFO, logger="niclink.lichess"):
        lichess_launcher._indicator_record(True, 30.0)  # excellente
        for _ in range(lichess_launcher._INDICATOR_OFFLINE_CONSECUTIVE_FAILURES):
            lichess_launcher._indicator_record(False, None)  # tres_lente, puis pas_de_connexion
    messages = [r.message for r in caplog.records if "indicateur de connexion" in r.message]
    # excellente -> tres_lente (dès le 1er échec) -> pas_de_connexion (au Nème
    # échec consécutif) : trois VRAIS changements d'état, jamais un de plus
    # (pas de répétition).
    assert messages == [
        "Lichess : indicateur de connexion -> excellente",
        "Lichess : indicateur de connexion -> tres_lente",
        "Lichess : indicateur de connexion -> pas_de_connexion",
    ], messages


def test_indicator_record_aucune_donnee_personnelle_dans_le_journal(caplog):
    with caplog.at_level(logging.INFO, logger="niclink.lichess"):
        lichess_launcher._indicator_record(False, None)
    for record in caplog.records:
        assert "lip_" not in record.message  # jamais un fragment de jeton
        assert "@" not in record.message


# ═══════════════════════════════════════════════════════════════════════
# 3. check_lichess_network_status / _lichess_quick_network_check /
#    _seek_network_watchdog — chacun alimente la même fenêtre partagée,
#    jamais un second appel réseau.
# ═══════════════════════════════════════════════════════════════════════

def test_check_network_status_alimente_la_fenetre_partagee(monkeypatch):
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {"lichess_token": "lip_x"})
    monkeypatch.setattr(lichess_client, "test_token", lambda t, timeout_s=None: {"status": "ok"})
    monkeypatch.setattr(lichess_launcher, "send_event", lambda *a, **k: None)
    assert len(lichess_launcher._indicator_history) == 0
    lichess_launcher.check_lichess_network_status()
    assert len(lichess_launcher._indicator_history) == 1
    assert lichess_launcher._indicator_history[0]["ok"] is True


def test_quick_network_check_alimente_la_fenetre_partagee(monkeypatch):
    monkeypatch.setattr(lichess_client, "test_token", lambda token, timeout_s=None: {"status": "network_error"})
    lichess_launcher._lichess_quick_network_check("lip_x")
    assert len(lichess_launcher._indicator_history) == 1
    assert lichess_launcher._indicator_history[0]["ok"] is False


def test_sans_jeton_ne_touche_jamais_la_fenetre_partagee(monkeypatch):
    """Écran normalement inaccessible sans jeton (issue #365) — rien à
    mesurer, donc rien enregistré pour l'indicateur non plus."""
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {"lichess_token": ""})
    monkeypatch.setattr(lichess_launcher, "send_event", lambda *a, **k: None)
    called = []
    monkeypatch.setattr(lichess_client, "test_token", lambda *a, **k: called.append(1) or {"status": "ok"})
    lichess_launcher.check_lichess_network_status()
    assert called == []
    assert len(lichess_launcher._indicator_history) == 0


# ═══════════════════════════════════════════════════════════════════════
# 4. get_lichess_network_indicator_snapshot — détails pour la fenêtre
#    ouverte au clic : médiane/max/échecs récents, aucune donnée
#    personnelle, aucun appel réseau (purement en mémoire).
# ═══════════════════════════════════════════════════════════════════════

def test_snapshot_vide_sans_mesure():
    snap = lichess_launcher.get_lichess_network_indicator_snapshot()
    assert snap["state"] == "checking"
    assert snap["last_check_ts"] is None
    assert snap["median_elapsed_ms"] is None
    assert snap["max_elapsed_ms"] is None
    assert snap["failures_recent"] == 0
    assert snap["history"] == []
    assert snap["app_version"]


def test_snapshot_mediane_et_maximum():
    for ms in (10.0, 20.0, 30.0, 1000.0):
        lichess_launcher._indicator_record(True, ms)
    snap = lichess_launcher.get_lichess_network_indicator_snapshot()
    assert snap["median_elapsed_ms"] == 25.0
    assert snap["max_elapsed_ms"] == 1000.0
    assert snap["failures_recent"] == 0


def test_snapshot_compte_les_echecs_sur_la_fenetre_recente():
    window = lichess_launcher._INDICATOR_RECENT_WINDOW
    for _ in range(window - 2):
        lichess_launcher._indicator_record(True, 10.0)
    lichess_launcher._indicator_record(False, None)
    lichess_launcher._indicator_record(False, None)
    snap = lichess_launcher.get_lichess_network_indicator_snapshot()
    assert snap["failures_recent"] == 2
    assert snap["recent_window"] == window


def test_snapshot_aucune_donnee_personnelle():
    lichess_launcher._indicator_record(True, 42.0)
    snap = lichess_launcher.get_lichess_network_indicator_snapshot()
    blob = json.dumps(snap, default=str)
    assert "lip_" not in blob
    assert "token" not in blob.lower()
    assert "username" not in blob.lower()
    assert "@" not in blob


# ═══════════════════════════════════════════════════════════════════════
# 5. game_manager.py (façade) — réexporte bien la nouvelle fonction.
# ═══════════════════════════════════════════════════════════════════════

def test_game_manager_reexporte_get_lichess_network_indicator_snapshot():
    import nicsoft.core.game_manager as gm
    assert hasattr(gm, "get_lichess_network_indicator_snapshot")
    assert gm.get_lichess_network_indicator_snapshot is lichess_launcher.get_lichess_network_indicator_snapshot


# ═══════════════════════════════════════════════════════════════════════
# 6. Handler socketio "lichess_network_indicator_details" — jamais de
#    jeton ni d'appel réseau, même motif de test que on_config_save/
#    on_lichess_test_connection (monkeypatch de `emit`).
# ═══════════════════════════════════════════════════════════════════════

def test_handler_renvoie_le_snapshot_sans_jamais_toucher_au_reseau(monkeypatch):
    captured = []
    monkeypatch.setattr(server, "emit", lambda event, data: captured.append((event, data)))
    called = []
    monkeypatch.setattr(lichess_client, "test_token", lambda *a, **k: called.append(1) or {"status": "ok"})

    server.on_lichess_network_indicator_details({})

    assert called == [], "le handler ne doit jamais déclencher d'appel réseau lui-même"
    assert len(captured) == 1
    event, data = captured[0]
    assert event == "lichess_network_indicator_snapshot"
    assert data["state"] == "checking"


def test_handler_reflete_bien_l_historique_deja_accumule(monkeypatch):
    captured = []
    monkeypatch.setattr(server, "emit", lambda event, data: captured.append((event, data)))
    lichess_launcher._indicator_record(True, 50.0)
    lichess_launcher._indicator_record(True, 60.0)

    server.on_lichess_network_indicator_details({})

    _event, data = captured[0]
    assert data["state"] == "excellente"
    assert len(data["history"]) == 2


# ═══════════════════════════════════════════════════════════════════════
# 7. Câblage server.py — handler bien enregistré.
# ═══════════════════════════════════════════════════════════════════════

def test_serverpy_route_lichess_network_indicator_details():
    src = SERVER_PY.read_text(encoding="utf-8")
    assert '@socketio.on("lichess_network_indicator_details")' in src
    bloc = src[src.index('@socketio.on("lichess_network_indicator_details")'):]
    assert "get_lichess_network_indicator_snapshot" in bloc[:600]


# ═══════════════════════════════════════════════════════════════════════
# 8. Câblage app.js — garde #359 (tout évènement émis a un gestionnaire),
#    indicateur visible seulement sur les écrans concernés, jamais la
#    couleur seule, modal clavier/souris, bouton Copier.
# ═══════════════════════════════════════════════════════════════════════

def test_appjs_gere_le_nouvel_evenement_snapshot():
    js = APP_JS.read_text(encoding="utf-8")
    assert 'socket.on("lichess_network_indicator_snapshot"' in js


def test_appjs_indicateur_visible_seulement_sur_config_lichess_et_seeking():
    js = APP_JS.read_text(encoding="utf-8")
    assert '_lichessNetIndicatorSetVisible(data.state === "config_lichess" || data.state === "lichess_seeking")' in js


def test_appjs_indicateur_toujours_un_mot_jamais_la_couleur_seule():
    """Échelle de qualité #413 — voir test_issue413_lichess_net_quality_scale.py
    pour la liste complète des 7 niveaux + "checking"."""
    js = APP_JS.read_text(encoding="utf-8")
    for state, key in (
        ("excellente", "lichess.net.etat.excellente"),
        ("pas_de_connexion", "lichess.net.etat.pas_de_connexion"),
        ("checking", "common.verification"),
    ):
        assert f'{state}: "{key}"' in js, f"état {state} sans libellé mot associé"


def test_appjs_indicateur_tient_compte_du_hors_ligne_navigateur():
    js = APP_JS.read_text(encoding="utf-8")
    assert "navigator.onLine" in js
    bloc = js[js.index("_lichessNetIndicatorEffectiveState"):]
    assert "navigator.onLine" in bloc[:300]


def test_appjs_escape_ferme_la_fenetre_de_details():
    js = APP_JS.read_text(encoding="utf-8")
    assert 'e.key !== "Escape"' in js or '"Escape"' in js
    assert "lichessNetIndicatorClose" in js


def test_appjs_copie_a_un_repli_comme_copier_le_pgn_408():
    js = APP_JS.read_text(encoding="utf-8")
    bloc = js[js.index("function lichessNetIndicatorCopy"):]
    assert "lichess-net-modal-fallback" in bloc[:1200]
    assert ".select()" in bloc[:1200]


def test_html_pill_est_un_bouton_natif_pour_entree_espace():
    html = HTML_PATH.read_text(encoding="utf-8")
    assert '<button id="lichess-net-pill"' in html


def test_html_overlay_ferme_au_clic_exterieur():
    html = HTML_PATH.read_text(encoding="utf-8")
    bloc = html[html.index('id="lichess-net-modal-overlay"'):]
    assert "lichessNetIndicatorClose" in bloc[:400]


def test_css_etats_definis_avec_couleur_et_pastille():
    """Échelle de qualité #413 (7 niveaux + "checking") — voir
    test_issue413_lichess_net_quality_scale.py pour le contraste calculé."""
    css = CSS_PATH.read_text(encoding="utf-8")
    for state in (
        "excellente", "bonne", "correcte", "lente", "tres_lente", "execrable",
        "pas_de_connexion", "checking",
    ):
        assert f".pill-lichess-{state}" in css


# ═══════════════════════════════════════════════════════════════════════
# 9. i18n — parité fr/en/de, aucune clé vide.
# ═══════════════════════════════════════════════════════════════════════

NOUVELLES_CLES = [
    "lichess.net.etat.excellente", "lichess.net.etat.bonne", "lichess.net.etat.correcte",
    "lichess.net.etat.lente", "lichess.net.etat.tres_lente", "lichess.net.etat.execrable",
    "lichess.net.etat.pas_de_connexion", "lichess.net.modal_titre",
    "lichess.net.explication.excellente", "lichess.net.explication.bonne",
    "lichess.net.explication.correcte", "lichess.net.explication.lente",
    "lichess.net.explication.tres_lente", "lichess.net.explication.execrable",
    "lichess.net.explication.pas_de_connexion",
    "lichess.net.explication.verification",
    "lichess.net.label_derniere_verif", "lichess.net.label_temps_reponse",
    "lichess.net.label_mediane_max", "lichess.net.label_echecs",
    "lichess.net.label_navigateur", "lichess.net.label_version",
    "lichess.net.navigateur_en_ligne", "lichess.net.navigateur_hors_ligne",
    "lichess.net.copie_ok", "lichess.net.copie_echec",
    "lichess.net.resume_titre", "lichess.net.resume_genere_le", "lichess.net.resume_etat",
    "lichess.net.resume_derniere_verif", "lichess.net.resume_temps_reponse",
    "lichess.net.resume_mediane", "lichess.net.resume_maximum", "lichess.net.resume_echecs",
    "lichess.net.resume_navigateur", "lichess.net.resume_version",
    "lichess.net.resume_liste_titre", "lichess.net.resume_ligne",
    "lichess.net.resume_ok", "lichess.net.resume_echec",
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
