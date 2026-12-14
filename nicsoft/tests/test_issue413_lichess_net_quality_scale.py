"""
nicsoft/tests/test_issue413_lichess_net_quality_scale.py — AlChess

Issue #413 : trois défauts constatés par Alain sur l'indicateur de
connexion Lichess (#412) le 13/12/2026 à 22:49 (connexion réellement
dégradée, 20145 ms de temps de réponse) :

1. "Version AlChess" affichait "0.0.0" (fausse — la dernière version
   publiée est toujours strictement supérieure, voir CONTEXTE.md) : cause
   et correctif dans nicsoft/utils/app_version.py (source unique, réutilisée
   par le résumé copié ET l'en-tête User-Agent des appels Lichess).
2. États bon/lent/instable/hors_ligne trop grossiers : remplacés par une
   échelle de qualité à 7 niveaux (excellente/bonne/correcte/lente/
   tres_lente/execrable/pas_de_connexion), fondée sur des seuils de temps
   de réponse NOMMÉS et sur la stabilité (proportion d'échecs, écart
   médiane/maximum) — voir compute_network_indicator_state,
   game_manager_modes/lichess.py.
3. Aucune indication d'adéquation à la cadence choisie : table unique
   niveau x famille de cadence (CADENCE_FAMILIES), purement indicative.

Entièrement sans réseau ni matériel (comme le reste de la suite Lichess).
"""
import json
import subprocess
from pathlib import Path

import pytest

import nicsoft.core.game_manager_modes.lichess as lichess_launcher
import nicsoft.modes.lichess.client as lichess_client
import nicsoft.modes.lichess.transport as lichess_transport
import nicsoft.modes.lichess.puzzle_client as lichess_puzzle_client
import nicsoft.utils.app_version as app_version

REPO_ROOT = Path(__file__).resolve().parents[2]
NICSOFT_DIR = REPO_ROOT / "nicsoft"
APP_JS = NICSOFT_DIR / "web" / "static" / "app.js"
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


def _m(ok, elapsed_ms=50.0):
    return {"ok": ok, "elapsed_ms": elapsed_ms}


# ═══════════════════════════════════════════════════════════════════════
# 1. nicsoft/utils/app_version.py — jamais "0.0.0", avec/sans métadonnées
#    de paquet installé, avec/sans git disponible.
# ═══════════════════════════════════════════════════════════════════════

def test_get_app_version_jamais_0_0_0_dans_cet_environnement_de_dev():
    """Essai réel : ce dépôt n'est jamais installé par pip dans ce worktree
    (copie de développement, voir CONTEXTE.md) — importlib.metadata.version
    échoue donc naturellement ici, reproduisant exactement le défaut
    constaté par Alain si ce test échouait."""
    assert app_version.get_app_version() != "0.0.0"


def test_get_app_version_utilise_la_version_installee_si_disponible(monkeypatch):
    monkeypatch.setattr(app_version, "_pyproject_version", lambda: None)
    monkeypatch.setattr(app_version, "_git_short_hash", lambda: None)
    import importlib.metadata as im
    monkeypatch.setattr(im, "version", lambda name: "1.3.2")
    assert app_version.get_app_version() == "1.3.2"


def test_get_app_version_repli_pyproject_plus_hash_git_sans_paquet_installe(monkeypatch):
    import importlib.metadata as im

    def _raise(name):
        raise im.PackageNotFoundError(name)
    monkeypatch.setattr(im, "version", _raise)
    monkeypatch.setattr(app_version, "_pyproject_version", lambda: "1.3.2")
    monkeypatch.setattr(app_version, "_git_short_hash", lambda: "abc1234")
    assert app_version.get_app_version() == "1.3.2+devabc1234"


def test_get_app_version_repli_pyproject_seul_sans_git(monkeypatch):
    import importlib.metadata as im

    def _raise(name):
        raise im.PackageNotFoundError(name)
    monkeypatch.setattr(im, "version", _raise)
    monkeypatch.setattr(app_version, "_pyproject_version", lambda: "1.3.2")
    monkeypatch.setattr(app_version, "_git_short_hash", lambda: None)
    assert app_version.get_app_version() == "1.3.2+dev"


def test_get_app_version_jamais_0_0_0_meme_sans_rien_du_tout(monkeypatch):
    """pyproject.toml illisible ET git absent — dernier filet, jamais
    "0.0.0" : "dev" (ou "dev+dev", peu importe le détail), jamais une
    fausse version numérique."""
    import importlib.metadata as im

    def _raise(name):
        raise im.PackageNotFoundError(name)
    monkeypatch.setattr(im, "version", _raise)
    monkeypatch.setattr(app_version, "_pyproject_version", lambda: None)
    monkeypatch.setattr(app_version, "_git_short_hash", lambda: None)
    result = app_version.get_app_version()
    assert result != "0.0.0"
    assert result  # jamais vide non plus


def test_pyproject_version_lit_bien_le_fichier_reel():
    assert app_version._pyproject_version() == "1.3.0"


def test_git_short_hash_coherent_avec_git_rev_parse():
    # Commande fixe, lecture seule, aucune entrée utilisateur ici.
    reel = subprocess.run(  # nosec B603 B607
        ["git", "rev-parse", "--short", "HEAD"], cwd=str(REPO_ROOT),
        capture_output=True, text=True, timeout=5,
    ).stdout.strip()
    # Sur une copie sans historique git (ex. crochet de push), git rev-parse
    # renvoie une chaîne vide alors que _git_short_hash() renvoie None — les
    # deux signifient "aucun hash disponible", traités comme équivalents
    # (issue #414) sans changer le comportement de la fonction elle-même.
    assert (app_version._git_short_hash() or "") == reel


@pytest.mark.parametrize("module", [lichess_client, lichess_transport, lichess_puzzle_client])
def test_user_agent_des_trois_clients_lichess_jamais_0_0_0(module):
    ua = module._user_agent()
    assert ua.startswith("AlChess/")
    assert "0.0.0" not in ua


def test_alchess_version_gestionnaire_lichess_jamais_0_0_0():
    assert lichess_launcher._alchess_version() != "0.0.0"


def test_aucune_autre_occurrence_de_0_0_0_comme_repli_de_version_dans_le_code():
    """Garde (issue #413) : aucun `return "0.0.0"` (ou équivalent) ne doit
    plus traîner dans le code applicatif — seules les mentions en
    commentaire/docstring documentant l'ancien défaut restent permises
    (ex. game_manager_modes/lichess.py, nicsoft/utils/app_version.py)."""
    import re
    motif = re.compile(r"""return\s+["']0\.0\.0["']""")
    for path in NICSOFT_DIR.rglob("*.py"):
        if "tests" in path.parts:
            continue
        src = path.read_text(encoding="utf-8")
        assert not motif.search(src), f"{path} contient encore un repli \"0.0.0\""


# ═══════════════════════════════════════════════════════════════════════
# 2. Échelle de qualité (compute_network_indicator_state) — seuils
#    nommés + stabilité (proportion d'échecs, écart médiane/maximum).
# ═══════════════════════════════════════════════════════════════════════

#  Historiques UNIFORMES (même valeur répétée) — jamais de mélange avec une
#  base à 50 ms : un grand écart entre deux mesures déclencherait à tort
#  l'instabilité (_INDICATOR_UNSTABLE_SPREAD_RATIO, voir section suivante)
#  et fausserait ces tests de bornes, qui ne visent que les seuils de
#  vitesse purs.

def test_excellente_sous_le_seuil_excellente():
    seuil = lichess_launcher._INDICATOR_THRESHOLD_EXCELLENTE_MS
    history = [_m(True, seuil - 10.0)] * 5
    assert lichess_launcher.compute_network_indicator_state(history) == "excellente"


def test_bonne_entre_excellente_et_bonne():
    seuil = lichess_launcher._INDICATOR_THRESHOLD_BONNE_MS
    history = [_m(True, seuil - 1.0)] * 5
    assert lichess_launcher.compute_network_indicator_state(history) == "bonne"


def test_correcte_entre_bonne_et_le_seuil_410():
    seuil_410 = lichess_launcher._SEEK_SLOW_CONNECTION_THRESHOLD_MS
    history = [_m(True, seuil_410)] * 5
    assert lichess_launcher.compute_network_indicator_state(history) == "correcte"


def test_lente_juste_au_dessus_du_seuil_410():
    """Le seuil de "Lente" réutilise EXACTEMENT _SEEK_SLOW_CONNECTION_THRESHOLD_MS
    (#410), jamais une constante dupliquée — cohérence explicitement exigée
    par l'issue #413."""
    seuil_410 = lichess_launcher._SEEK_SLOW_CONNECTION_THRESHOLD_MS
    history = [_m(True, seuil_410 + 1.0)] * 5
    assert lichess_launcher.compute_network_indicator_state(history) == "lente"


def test_lente_jusqu_a_son_propre_seuil():
    seuil = lichess_launcher._INDICATOR_THRESHOLD_LENTE_MS
    history = [_m(True, seuil)] * 5
    assert lichess_launcher.compute_network_indicator_state(history) == "lente"


def test_tres_lente_juste_au_dessus():
    seuil = lichess_launcher._INDICATOR_THRESHOLD_LENTE_MS
    history = [_m(True, seuil + 1.0)] * 5
    assert lichess_launcher.compute_network_indicator_state(history) == "tres_lente"


def test_tres_lente_jusqu_a_son_propre_seuil():
    seuil = lichess_launcher._INDICATOR_THRESHOLD_TRES_LENTE_MS
    history = [_m(True, seuil)] * 5
    assert lichess_launcher.compute_network_indicator_state(history) == "tres_lente"


def test_execrable_juste_au_dessus_du_seuil_tres_lente():
    seuil = lichess_launcher._INDICATOR_THRESHOLD_TRES_LENTE_MS
    history = [_m(True, seuil + 1.0)] * 5
    assert lichess_launcher.compute_network_indicator_state(history) == "execrable"


def test_cas_reel_alain_20145ms_tombe_dans_tres_lente_ou_execrable_jamais_lente():
    """Essai réel d'Alain le 13/12/2026 à 22:49 : 20145 ms, classé à tort
    "Connexion lente" avant cette issue — ne doit plus jamais retomber
    dans "lente"."""
    history = [_m(True, 20145.0)] * 5
    etat = lichess_launcher.compute_network_indicator_state(history)
    assert etat in ("tres_lente", "execrable"), etat
    assert etat != "lente"


def test_echec_isole_vaut_au_moins_tres_lente_jamais_meilleur():
    history = [_m(True, 30.0)] * 5 + [_m(False, None)]
    assert lichess_launcher.compute_network_indicator_state(history) == "tres_lente"


def test_connexion_rapide_mais_instable_jamais_excellente_bonne_ou_correcte():
    """Exemple explicite de l'issue #413 : une connexion rapide mais
    instable ne doit jamais être classée "excellente" (ni "bonne"/
    "correcte") — proportion notable d'échecs sur la fenêtre récente,
    malgré une toute dernière mesure très rapide."""
    history = [_m(False, None), _m(True, 40.0), _m(False, None)] + [_m(True, 40.0)] * 7
    etat = lichess_launcher.compute_network_indicator_state(history)
    assert etat not in ("excellente", "bonne", "correcte"), etat


def test_instabilite_par_ecart_mediane_maximum_sans_echec_franc():
    """Issue #413 : un écart médiane/maximum trop large (délais
    occasionnels aberrants) suffit à juger la connexion instable, même
    sans le moindre échec et avec une dernière mesure rapide."""
    ratio = lichess_launcher._INDICATOR_UNSTABLE_SPREAD_RATIO
    history = [_m(True, 40.0)] * 8 + [_m(True, 40.0 * ratio + 10.0), _m(True, 40.0)]
    etat = lichess_launcher.compute_network_indicator_state(history)
    assert etat not in ("excellente", "bonne", "correcte"), etat


def test_stabilite_sous_le_ratio_reste_excellente():
    ratio = lichess_launcher._INDICATOR_UNSTABLE_SPREAD_RATIO
    history = [_m(True, 40.0)] * 8 + [_m(True, 40.0 * ratio - 10.0), _m(True, 40.0)]
    assert lichess_launcher.compute_network_indicator_state(history) == "excellente"


def test_pas_de_connexion_reprend_la_regle_hors_ligne_412_inchangee():
    seuil = lichess_launcher._INDICATOR_OFFLINE_CONSECUTIVE_FAILURES
    history = [_m(True, 30.0)] * 3 + [_m(False, None)] * seuil
    assert lichess_launcher.compute_network_indicator_state(history) == "pas_de_connexion"


def test_pas_de_connexion_prevaut_sur_tout_le_reste():
    seuil = lichess_launcher._INDICATOR_OFFLINE_CONSECUTIVE_FAILURES
    history = [_m(False, None)] * seuil
    assert lichess_launcher.compute_network_indicator_state(history) == "pas_de_connexion"


def test_checking_sans_aucune_mesure():
    assert lichess_launcher.compute_network_indicator_state([]) == "checking"


# ═══════════════════════════════════════════════════════════════════════
# 3. Table d'adéquation par cadence (cadence_fit_for_state) — une entrée
#    par famille à chaque niveau, verdicts cohérents, bullet plus exigeant
#    que longue.
# ═══════════════════════════════════════════════════════════════════════

_VERDICT_RANK = {"convient": 0, "deconseille": 1, "a_eviter": 2}
_LADDER = ("excellente", "bonne", "correcte", "lente", "tres_lente", "execrable")


@pytest.mark.parametrize("state", _LADDER + ("pas_de_connexion", "checking"))
def test_cadence_fit_a_une_entree_pour_chaque_famille(state):
    fit = lichess_launcher.cadence_fit_for_state(state)
    assert set(fit) == set(lichess_launcher.CADENCE_FAMILIES)
    for verdict in fit.values():
        assert verdict in _VERDICT_RANK


def test_cadence_fit_pas_de_connexion_toujours_a_eviter():
    fit = lichess_launcher.cadence_fit_for_state("pas_de_connexion")
    assert all(v == "a_eviter" for v in fit.values())


def test_cadence_fit_bullet_jamais_meilleur_que_longue_au_meme_niveau():
    """Le bullet exige un niveau nettement meilleur que la longue (#413) :
    à chaque niveau de l'échelle, le verdict bullet n'est jamais meilleur
    que celui de la longue."""
    for state in _LADDER:
        fit = lichess_launcher.cadence_fit_for_state(state)
        assert _VERDICT_RANK[fit["bullet"]] >= _VERDICT_RANK[fit["longue"]], state


def test_cadence_fit_longue_convient_jusqu_a_lente_mais_pas_tres_lente():
    """Exemple explicite de l'issue #413 : une partie longue peut rester
    raisonnable avec une connexion "Lente" mais non "Très lente"."""
    assert lichess_launcher.cadence_fit_for_state("lente")["longue"] == "convient"
    assert lichess_launcher.cadence_fit_for_state("tres_lente")["longue"] != "convient"


def test_cadence_fit_jamais_meilleur_quand_le_niveau_se_degrade():
    """Pour une famille donnée, le verdict ne doit jamais s'améliorer
    quand on descend l'échelle (du meilleur au pire niveau)."""
    for famille in lichess_launcher.CADENCE_FAMILIES:
        rangs = [_VERDICT_RANK[lichess_launcher.cadence_fit_for_state(s)[famille]] for s in _LADDER]
        assert rangs == sorted(rangs), (famille, rangs)


def test_cadence_fit_for_state_retourne_une_copie():
    fit = lichess_launcher.cadence_fit_for_state("excellente")
    fit["longue"] = "a_eviter"
    assert lichess_launcher.cadence_fit_for_state("excellente")["longue"] == "convient"


def test_cadence_fit_state_inconnu_replie_sur_checking():
    assert lichess_launcher.cadence_fit_for_state("un_etat_qui_n_existe_pas") == \
        lichess_launcher.cadence_fit_for_state("checking")


# ═══════════════════════════════════════════════════════════════════════
# 4. Famille de cadence par préréglage (cadence_family_for_preset) —
#    dérivée de speed_key_for_clock/CLOCK_PRESETS, jamais Blitz/Bullet
#    pour les préréglages humains existants (#327).
# ═══════════════════════════════════════════════════════════════════════

@pytest.mark.parametrize("cadence_key", list(lichess_launcher.CLOCK_PRESETS))
def test_cadence_family_for_preset_connue_pour_chaque_preregage(cadence_key):
    famille = lichess_launcher.cadence_family_for_preset(cadence_key)
    assert famille in lichess_launcher.CADENCE_FAMILIES


def test_cadence_family_for_preset_preregage_inconnu_replie_sur_longue():
    assert lichess_launcher.cadence_family_for_preset("inconnu-xyz") == \
        lichess_launcher.cadence_family_for_preset(lichess_launcher.DEFAULT_CLOCK_PRESET)


def test_appjs_table_statique_des_familles_coherente_avec_cadence_family_for_preset():
    """Garde anti-dérive : app.js précalcule la famille par préréglage
    (_LICHESS_CADENCE_KEY_FAMILY, pour afficher la mention près du bouton
    de lancement sans aller-retour serveur) — toute entrée doit rester
    identique à cadence_family_for_preset(), seule source de vérité. Un
    nouveau préréglage ajouté à CLOCK_PRESETS sans mise à jour de app.js
    fait échouer ce test."""
    js = APP_JS.read_text(encoding="utf-8")
    start = js.index("_LICHESS_CADENCE_KEY_FAMILY = {")
    end = js.index("};", start)
    bloc = js[start:end]
    import re
    pairs = re.findall(r'"([^"]+)":\s*"([^"]+)"', bloc)
    assert pairs, "table _LICHESS_CADENCE_KEY_FAMILY introuvable ou vide"
    js_table = dict(pairs)
    assert set(js_table) == set(lichess_launcher.CLOCK_PRESETS)
    for cadence_key, famille_js in js_table.items():
        assert famille_js == lichess_launcher.cadence_family_for_preset(cadence_key), cadence_key


# ═══════════════════════════════════════════════════════════════════════
# 5. get_lichess_network_indicator_snapshot / check_lichess_network_status
#    / _seek_network_watchdog — cadence_fit propagé, version jamais 0.0.0.
# ═══════════════════════════════════════════════════════════════════════

def test_snapshot_contient_cadence_fit_coherent_avec_son_propre_etat():
    lichess_launcher._indicator_record(True, 40.0)
    snap = lichess_launcher.get_lichess_network_indicator_snapshot()
    assert snap["cadence_fit"] == lichess_launcher.cadence_fit_for_state(snap["state"])


def test_snapshot_app_version_jamais_0_0_0():
    snap = lichess_launcher.get_lichess_network_indicator_snapshot()
    assert snap["app_version"] != "0.0.0"
    assert snap["app_version"]


def test_check_network_status_emet_cadence_fit(monkeypatch):
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {"lichess_token": "lip_x"})
    monkeypatch.setattr(lichess_client, "test_token", lambda t, timeout_s=None: {"status": "ok"})
    captured = []
    monkeypatch.setattr(lichess_launcher, "send_event", lambda etype, data=None: captured.append((etype, data)))
    lichess_launcher.check_lichess_network_status()
    assert len(captured) == 1
    _etype, data = captured[0]
    assert "cadence_fit" in data
    assert data["cadence_fit"] == lichess_launcher.cadence_fit_for_state(data["state"])


def test_seek_network_watchdog_emet_cadence_fit(monkeypatch):
    import threading
    import time as time_mod
    monkeypatch.setattr(lichess_client, "test_token", lambda token, timeout_s=None: {"status": "ok"})
    monkeypatch.setattr(lichess_launcher, "_SEEK_NETWORK_POLL_INTERVAL_S", 0.01)
    events = []
    monkeypatch.setattr(lichess_launcher, "send_event", lambda etype, data=None: events.append((etype, data)))

    stop_event = threading.Event()
    state = {"lost": False}
    t = threading.Thread(target=lichess_launcher._seek_network_watchdog, args=("lip_x", stop_event, state))
    t.start()
    try:
        deadline = time_mod.monotonic() + 2.0
        while len(events) < 2 and time_mod.monotonic() < deadline:
            time_mod.sleep(0.01)
    finally:
        stop_event.set()
        t.join(timeout=2)

    status_events = [d for etype, d in events if etype == "lichess_network_status"]
    assert status_events, "aucun évènement lichess_network_status émis"
    for data in status_events:
        assert "cadence_fit" in data
        assert data["cadence_fit"] == lichess_launcher.cadence_fit_for_state(data["state"])


# ═══════════════════════════════════════════════════════════════════════
# 6. Câblage HTML/JS — mention près du bouton de lancement, table dans la
#    fenêtre de détails, jamais de blocage du lancement.
# ═══════════════════════════════════════════════════════════════════════

def test_html_mention_existe_pres_du_bouton_de_lancement():
    html = HTML_PATH.read_text(encoding="utf-8")
    assert 'id="lichess-cadence-fit-note"' in html
    debut_note = html.index('id="lichess-cadence-fit-note"')
    debut_bouton = html.index('id="btn-start-lichess"')
    assert debut_bouton - debut_note < 1500, "mention trop loin du bouton de lancement"


def test_html_mention_jamais_utilisee_pour_desactiver_le_bouton():
    html = HTML_PATH.read_text(encoding="utf-8")
    bloc = html[html.index('id="lichess-cadence-fit-note"'):html.index('id="btn-start-lichess"') + 40]
    assert "disabled" not in bloc.split('id="btn-start-lichess"')[0]


def test_html_select_cadence_appelle_la_mise_a_jour_de_la_mention():
    html = HTML_PATH.read_text(encoding="utf-8")
    bloc = html[html.index('id="cfg-lichess-cadence"'):]
    assert "_lichessUpdateCadenceMention()" in bloc[:300]


def test_html_modal_contient_la_table_d_adequation_par_cadence():
    html = HTML_PATH.read_text(encoding="utf-8")
    for fam in ("longue", "rapide", "blitz", "bullet"):
        assert f'id="lichess-net-modal-cadence-{fam}"' in html


def test_appjs_mention_jamais_bloquante_sendaction_toujours_disponible():
    """Garde-fou textuel : _lichessUpdateCadenceMention ne doit jamais
    toucher à la propriété disabled du bouton de lancement (#410 reste la
    seule vérification bloquante)."""
    js = APP_JS.read_text(encoding="utf-8")
    bloc = js[js.index("function _lichessUpdateCadenceMention"):]
    fin = bloc.index("\n}\n")
    assert "disabled" not in bloc[:fin]
    assert "btn-start-lichess" not in bloc[:fin]


def test_appjs_cadence_fit_stocke_depuis_lichess_network_status():
    js = APP_JS.read_text(encoding="utf-8")
    bloc = js[js.index('socket.on("lichess_network_status", (data) => {'):]
    assert "_lichessCadenceFit = data.cadence_fit" in bloc[:900]
    assert "_lichessUpdateCadenceMention()" in bloc[:900]


# ═══════════════════════════════════════════════════════════════════════
# 7. i18n — parité fr/en/de pour les nouvelles clés, aucune vide ;
#    paramètre de contrôle : les anciennes clés #412 n'existent plus.
# ═══════════════════════════════════════════════════════════════════════

NOUVELLES_CLES_413 = [
    "lichess.net.etat.excellente", "lichess.net.etat.bonne", "lichess.net.etat.correcte",
    "lichess.net.etat.lente", "lichess.net.etat.tres_lente", "lichess.net.etat.execrable",
    "lichess.net.etat.pas_de_connexion",
    "lichess.net.explication.excellente", "lichess.net.explication.bonne",
    "lichess.net.explication.correcte", "lichess.net.explication.lente",
    "lichess.net.explication.tres_lente", "lichess.net.explication.execrable",
    "lichess.net.explication.pas_de_connexion",
    "lichess.net.cadence.titre", "lichess.net.cadence.indicatif",
    "lichess.net.cadence.longue", "lichess.net.cadence.rapide",
    "lichess.net.cadence.blitz", "lichess.net.cadence.bullet",
    "lichess.net.cadence.convient", "lichess.net.cadence.deconseille", "lichess.net.cadence.a_eviter",
    "lichess.net.cadence.mention_deconseille", "lichess.net.cadence.mention_a_eviter",
    "lichess.net.resume_cadence_titre", "lichess.net.resume_cadence_ligne",
]

ANCIENNES_CLES_412_DISPARUES = [
    "lichess.net.etat.bon", "lichess.net.etat.lent", "lichess.net.etat.instable",
    "lichess.net.etat.hors_ligne",
    "lichess.net.explication.bon", "lichess.net.explication.lent",
    "lichess.net.explication.instable", "lichess.net.explication.hors_ligne",
]


def _load(locale):
    return json.loads((I18N_DIR / f"{locale}.json").read_text(encoding="utf-8"))


def test_nouvelles_cles_413_presentes_dans_les_trois_locales():
    for locale in ("fr", "en", "de"):
        data = _load(locale)
        for cle in NOUVELLES_CLES_413:
            assert cle in data, f"{locale}.json n'a pas la clé {cle}"
            assert data[cle].strip(), f"{locale}.json : {cle} est vide"


def test_anciennes_cles_412_bien_retirees():
    """Remplacement (pas ajout) — les anciennes clés bon/lent/instable/
    hors_ligne ne doivent plus traîner dans aucune locale."""
    for locale in ("fr", "en", "de"):
        data = _load(locale)
        for cle in ANCIENNES_CLES_412_DISPARUES:
            assert cle not in data, f"{locale}.json a encore l'ancienne clé {cle}"


# ═══════════════════════════════════════════════════════════════════════
# 8. Contraste WCAG (≥4,5:1) des 8 nouvelles pastilles + bandeau de
#    cadence — calculé sur les couleurs CSS réelles, jamais à l'œil.
# ═══════════════════════════════════════════════════════════════════════

_WCAG_MIN_CONTRAST = 4.5


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _relative_luminance(rgb):
    def lin(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _contrast_ratio(fg_hex, bg_hex):
    l1 = _relative_luminance(_hex_to_rgb(fg_hex))
    l2 = _relative_luminance(_hex_to_rgb(bg_hex))
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


_PILL_STATES = ("excellente", "bonne", "correcte", "lente", "tres_lente", "execrable", "pas_de_connexion")


@pytest.mark.parametrize("state", _PILL_STATES)
def test_contraste_pastille_niveau_qualite(state):
    import re
    css = CSS_PATH.read_text(encoding="utf-8")
    m = re.search(r"\.pill-lichess-" + state + r"\s*\{\s*background:\s*(#[0-9a-fA-F]{6});\s*color:\s*(#[0-9a-fA-F]{6});", css)
    assert m, f"règle .pill-lichess-{state} introuvable ou format inattendu"
    bg, fg = m.group(1), m.group(2)
    ratio = _contrast_ratio(fg, bg)
    assert ratio >= _WCAG_MIN_CONTRAST - 0.01, f"{state} : contraste {ratio:.2f}:1 (texte {fg}, fond {bg})"


def test_contraste_bandeau_mention_cadence_variante_warning():
    import re
    css = CSS_PATH.read_text(encoding="utf-8")
    m = re.search(r"\.lichess-info-banner\.lichess-banner-warning\s*\{\s*background:\s*(#[0-9a-fA-F]{6});\s*color:\s*(#[0-9a-fA-F]{6});", css)
    assert m
    bg, fg = m.group(1), m.group(2)
    assert _contrast_ratio(fg, bg) >= _WCAG_MIN_CONTRAST - 0.01


def test_contraste_bandeau_mention_cadence_variante_danger_deja_existante():
    """Variante .lichess-banner-danger réutilisée telle quelle (issue
    #321/#413) — recalculée ici pour couvrir le nouvel usage (mention "à
    éviter")."""
    import re
    css = CSS_PATH.read_text(encoding="utf-8")
    m = re.search(r"\.lichess-info-banner\.lichess-banner-danger\s*\{\s*background:\s*(#[0-9a-fA-F]{6});\s*color:\s*(#[0-9a-fA-F]{6});", css)
    assert m
    bg, fg = m.group(1), m.group(2)
    assert _contrast_ratio(fg, bg) >= _WCAG_MIN_CONTRAST - 0.01
