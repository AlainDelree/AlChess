"""
nicsoft/tests/e2e/test_issue413_lichess_cadence_fit_e2e.py — AlChess

Issue #413 : mention non bloquante d'adéquation à la cadence près du
bouton de lancement (#btn-start-lichess), table d'adéquation complète dans
la fenêtre de détails de l'indicateur (#412), version AlChess jamais
"0.0.0" dans cette même fenêtre/le résumé copié.

Sans réseau ni échiquier réels (serveur lancé avec ALCHESS_SKIP_BOARD=1,
voir conftest.py) : états simulés en invoquant directement les callbacks
socket.io déjà enregistrés par app.js — même technique que
test_issue412_lichess_net_indicator_e2e.py. "lichess_network_status" est
détaché (comme #412) pour éviter qu'une vraie vérification tardive du
serveur de test n'écrase l'état simulé.

`page` est partagée par toute la session e2e (conftest.py) : chaque test
restaure l'état de base (réseau "excellente", fenêtre fermée, cadence par
défaut, retour au menu) avant de rendre la main.

Lancer : pytest nicsoft/tests/e2e/test_issue413_lichess_cadence_fit_e2e.py -v
"""
import pytest

pytestmark = pytest.mark.slow


def _declencher_evenement_socket_client(page, event, data):
    page.evaluate(
        "([event, data]) => { "
        "const attaches = socket.listeners(event) || []; "
        "const cbs = attaches.length ? attaches : (window['__real413_' + event] || []); "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


@pytest.fixture(scope="module", autouse=True)
def _detacher_network_status_reel(page):
    page.evaluate(
        "() => { "
        "window.__real413_lichess_network_status = socket.listeners('lichess_network_status').slice(); "
        "socket.off('lichess_network_status'); "
        "}"
    )
    yield
    page.evaluate(
        "() => { "
        "(window.__real413_lichess_network_status || []).forEach((cb) => socket.on('lichess_network_status', cb)); "
        "delete window.__real413_lichess_network_status; "
        "}"
    )


def go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _fermer_modal_si_ouverte(page):
    """Vraie fonction de fermeture (issue #480, même défaut que #412) : un
    simple retrait de la classe "open" laisse `_lichessNetModalOpen` à vrai
    si un test a ouvert la fenêtre réellement entre-temps — une réponse
    tardive de "lichess_network_indicator_details" pourrait alors la
    rouvrir toute seule au test suivant."""
    page.evaluate("() => { if (typeof lichessNetIndicatorClose === 'function') lichessNetIndicatorClose(); }")


_CADENCE_FIT_EXCELLENTE = {"longue": "convient", "rapide": "convient", "blitz": "convient", "bullet": "convient"}
_CADENCE_FIT_LENTE = {"longue": "convient", "rapide": "deconseille", "blitz": "a_eviter", "bullet": "a_eviter"}
_CADENCE_FIT_EXECRABLE = {"longue": "a_eviter", "rapide": "a_eviter", "blitz": "a_eviter", "bullet": "a_eviter"}


def _reset_base(page):
    _fermer_modal_si_ouverte(page)
    page.evaluate("() => { const s = document.getElementById('cfg-lichess-cadence'); if (s) s.value = '15+10'; }")
    _declencher_evenement_socket_client(page, "lichess_network_status", {
        "available": True, "state": "excellente", "elapsed_ms": 30.0, "cadence_fit": _CADENCE_FIT_EXCELLENTE,
    })
    go_menu(page)


@pytest.fixture
def at_config_lichess(at_menu):
    page = at_menu
    page.evaluate("sendAction({type: 'mode', value: 'lichess'})")
    page.wait_for_selector("#screen-config-lichess", state="visible", timeout=5000)
    _declencher_evenement_socket_client(page, "lichess_network_status", {
        "available": True, "state": "excellente", "elapsed_ms": 30.0, "cadence_fit": _CADENCE_FIT_EXCELLENTE,
    })
    yield page
    _reset_base(page)


# ── 1. Mention près du bouton de lancement — non bloquante, fr/en/de ────

def test_mention_cachee_quand_la_cadence_convient(at_config_lichess):
    page = at_config_lichess
    note = page.locator("#lichess-cadence-fit-note")
    assert not note.is_visible()


def test_mention_deconseillee_pour_une_cadence_rapide_avec_connexion_lente(at_config_lichess):
    page = at_config_lichess
    # "15+10" est classé "rapide" (speed_key_for_clock) — "lente" le rend
    # "déconseillé" selon la table (_CADENCE_FIT_TABLE).
    _declencher_evenement_socket_client(page, "lichess_network_status", {
        "available": True, "state": "lente", "elapsed_ms": 1500.0, "cadence_fit": _CADENCE_FIT_LENTE,
    })
    note = page.locator("#lichess-cadence-fit-note")
    assert note.is_visible()
    assert note.inner_text().strip() != ""
    assert "lichess-banner-warning" in (note.get_attribute("class") or "")


def test_mention_a_eviter_pour_une_cadence_rapide_avec_connexion_execrable(at_config_lichess):
    page = at_config_lichess
    _declencher_evenement_socket_client(page, "lichess_network_status", {
        "available": True, "state": "execrable", "elapsed_ms": 20145.0, "cadence_fit": _CADENCE_FIT_EXECRABLE,
    })
    note = page.locator("#lichess-cadence-fit-note")
    assert note.is_visible()
    assert "lichess-banner-danger" in (note.get_attribute("class") or "")


def test_mention_jamais_bloquante_bouton_de_lancement_reste_tel_quel(at_config_lichess):
    """La mention ne doit JAMAIS désactiver #btn-start-lichess — seule la
    vérification bloquante de #410 (position/réseau) le fait, inchangée."""
    page = at_config_lichess
    start_btn = page.locator("#btn-start-lichess")
    avant = start_btn.get_attribute("disabled")
    _declencher_evenement_socket_client(page, "lichess_network_status", {
        "available": True, "state": "execrable", "elapsed_ms": 20145.0, "cadence_fit": _CADENCE_FIT_EXECRABLE,
    })
    apres = start_btn.get_attribute("disabled")
    assert avant == apres


def test_mention_se_met_a_jour_au_changement_de_cadence(at_config_lichess):
    """"30+0" est classé "longue" — toujours "convient" même en connexion
    "lente" (#413 : une partie longue peut rester raisonnable en "Lente")."""
    page = at_config_lichess
    _declencher_evenement_socket_client(page, "lichess_network_status", {
        "available": True, "state": "lente", "elapsed_ms": 1500.0, "cadence_fit": _CADENCE_FIT_LENTE,
    })
    assert page.locator("#lichess-cadence-fit-note").is_visible()
    page.evaluate("() => { const s = document.getElementById('cfg-lichess-cadence'); s.value = '30+0'; s.dispatchEvent(new Event('change')); }")
    assert not page.locator("#lichess-cadence-fit-note").is_visible()
    # Remet "15+10" avant _reset_base (cohérence de l'état de base).
    page.evaluate("() => { const s = document.getElementById('cfg-lichess-cadence'); s.value = '15+10'; s.dispatchEvent(new Event('change')); }")


def test_mention_traduite_en_anglais_et_allemand(at_config_lichess):
    """Locale de départ du navigateur de test non garantie — même motif que
    test_issue341_review_eval_bar_e2e.py::test_libelles_trois_langues :
    capture puis restaure la locale initiale, jamais une langue codée en
    dur comme état de base."""
    page = at_config_lichess
    locale_initiale = page.evaluate("() => i18n.locale()")
    _declencher_evenement_socket_client(page, "lichess_network_status", {
        "available": True, "state": "lente", "elapsed_ms": 1500.0, "cadence_fit": _CADENCE_FIT_LENTE,
    })
    try:
        textes = {}
        for locale in ("fr", "en", "de"):
            page.evaluate("(l) => i18n.load(l)", locale)
            texte = page.locator("#lichess-cadence-fit-note").inner_text().strip()
            assert texte, f"mention vide en locale {locale}"
            textes[locale] = texte
        assert len(set(textes.values())) == 3, textes
    finally:
        page.evaluate("(l) => i18n.load(l)", locale_initiale)


# ── 2. Table d'adéquation dans la fenêtre de détails ─────────────────────

_SNAPSHOT_LENTE = {
    "state": "lente",
    "last_check_ts": 1700000000.0,
    "last_elapsed_ms": 1500.0,
    "median_elapsed_ms": 1200.0,
    "max_elapsed_ms": 1500.0,
    "failures_recent": 0,
    "recent_window": 10,
    "history": [{"ts": 1700000000.0, "ok": True, "elapsed_ms": 1500.0}],
    "app_version": "1.3.2+devabc1234",
    "cadence_fit": _CADENCE_FIT_LENTE,
}


def _afficher_modal_simule(page, data):
    page.evaluate(
        "(data) => { _lichessNetModalSnapshot = data; _lichessNetRenderModal(data); "
        "document.getElementById('lichess-net-modal-overlay').classList.add('open'); }",
        data,
    )


def test_table_adequation_affiche_les_quatre_familles(at_config_lichess):
    page = at_config_lichess
    _afficher_modal_simule(page, _SNAPSHOT_LENTE)
    try:
        assert page.locator("#lichess-net-modal-cadence-longue").inner_text().strip() != ""
        assert page.locator("#lichess-net-modal-cadence-rapide").inner_text().strip() != ""
        assert page.locator("#lichess-net-modal-cadence-blitz").inner_text().strip() != ""
        assert page.locator("#lichess-net-modal-cadence-bullet").inner_text().strip() != ""
        # "longue" convient en "lente" ; "blitz"/"bullet" à éviter (#413).
        assert page.locator("#lichess-net-modal-cadence-longue").inner_text().strip() != \
            page.locator("#lichess-net-modal-cadence-bullet").inner_text().strip()
    finally:
        _fermer_modal_si_ouverte(page)


# ── 3. Version AlChess — jamais "0.0.0" ──────────────────────────────────

def test_version_jamais_0_0_0_dans_la_fenetre_de_details(at_config_lichess):
    page = at_config_lichess
    page.locator("#lichess-net-pill").click()
    page.wait_for_selector("#lichess-net-modal-overlay.open", timeout=5000)
    version = page.locator("#lichess-net-modal-version").inner_text().strip()
    assert version != "0.0.0"
    assert version != "—"  # une vraie valeur, pas le repli d'absence de donnée
    page.locator("#lichess-net-modal-close").click()


def test_version_jamais_0_0_0_dans_le_resume_copie(at_config_lichess):
    page = at_config_lichess
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    _afficher_modal_simule(page, _SNAPSHOT_LENTE)
    try:
        page.locator("#lichess-net-modal-copy").click()
        page.wait_for_function(
            "async () => (await navigator.clipboard.readText()).length > 0", timeout=5000,
        )
        resume = page.evaluate("() => navigator.clipboard.readText()")
        assert "0.0.0" not in resume
        assert "1.3.2+devabc1234" in resume
    finally:
        _fermer_modal_si_ouverte(page)


def test_resume_copie_reprend_le_niveau_et_la_table_d_adequation(at_config_lichess):
    """Vérifications locale-agnostiques (la locale par défaut du navigateur
    de test n'est pas garantie fr) : compare au texte réellement résolu par
    t(), jamais un texte français codé en dur."""
    page = at_config_lichess
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    _afficher_modal_simule(page, _SNAPSHOT_LENTE)
    try:
        page.locator("#lichess-net-modal-copy").click()
        page.wait_for_function(
            "async () => (await navigator.clipboard.readText()).length > 0", timeout=5000,
        )
        resume = page.evaluate("() => navigator.clipboard.readText()")
        etat_attendu = page.evaluate("() => t('lichess.net.etat.lente')")
        longue_attendue = page.evaluate("() => t('lichess.net.cadence.longue')")
        bullet_attendue = page.evaluate("() => t('lichess.net.cadence.bullet')")
        assert etat_attendu in resume
        assert longue_attendue in resume
        assert bullet_attendue in resume
    finally:
        _fermer_modal_si_ouverte(page)
