"""
nicsoft/tests/e2e/test_issue412_lichess_net_indicator_e2e.py — AlChess

Issue #412 : indicateur permanent "baromètre" de connexion Lichess (pastille
colorée + mot) sur les écrans de configuration/recherche Lichess, fenêtre de
détails au clic (ou clavier Entrée/Espace), bouton "Copier".

Sans réseau ni échiquier réels (serveur lancé avec ALCHESS_SKIP_BOARD=1, voir
conftest.py) : états de l'indicateur simulés en invoquant directement les
callbacks socket.io déjà enregistrés par app.js — même technique que
test_issue368_lichess_network_e2e.py / test_issue411_loading_screens_contrast_e2e.py
— jamais un vrai réseau ni un vrai jeton. Seul "lichess_network_status" est
détaché (comme #368 : sinon une vraie vérification tardive du serveur de
test, réseau réellement disponible, écraserait l'état simulé) —
"lichess_network_indicator_snapshot" reste réel : il ne part jamais tout
seul, uniquement en réponse à un clic explicite, donc sans risque de
réponse tardive parasite pendant ces tests.

`page` est partagée par toute la session e2e (conftest.py) : chaque test
restaure l'état de base (réseau "bon", fenêtre fermée, retour au menu) avant
de rendre la main.

Lancer : pytest nicsoft/tests/e2e/test_issue412_lichess_net_indicator_e2e.py -v
"""
import re

import pytest

pytestmark = pytest.mark.slow

_WCAG_MIN_CONTRAST = 4.5


# ── Calcul du contraste WCAG réel (copié de test_issue411, pour rester
# autonome — voir ce fichier pour la justification détaillée) ────────────

def _parse_rgb(css_color):
    m = re.match(r"rgba?\(([^)]+)\)", css_color)
    assert m, f"Couleur CSS inattendue : {css_color!r}"
    parts = [p.strip() for p in m.group(1).split(",")]
    return tuple(float(parts[i]) for i in range(3))


def _relative_luminance(rgb):
    def lin(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _contrast_ratio(fg_rgb, bg_rgb):
    l1 = _relative_luminance(fg_rgb)
    l2 = _relative_luminance(bg_rgb)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def _effective_colors(page, selector):
    result = page.evaluate(
        "(sel) => {"
        "  const el = document.querySelector(sel);"
        "  if (!el) return null;"
        "  const fg = getComputedStyle(el).color;"
        "  let node = el, bg = null;"
        "  while (node) {"
        "    const c = getComputedStyle(node).backgroundColor;"
        "    const m = c.match(/rgba?\\(([^)]+)\\)/);"
        "    const alpha = m ? (m[1].split(',').length > 3 ? parseFloat(m[1].split(',')[3]) : 1) : 0;"
        "    if (alpha > 0) { bg = c; break; }"
        "    node = node.parentElement;"
        "  }"
        "  return [fg, bg || 'rgb(255, 255, 255)'];"
        "}",
        selector,
    )
    assert result is not None, f"{selector} introuvable"
    fg_css, bg_css = result
    return _parse_rgb(fg_css), _parse_rgb(bg_css)


def _assert_contraste_suffisant(page, selector):
    fg, bg = _effective_colors(page, selector)
    ratio = _contrast_ratio(fg, bg)
    assert ratio >= _WCAG_MIN_CONTRAST - 0.01, (
        f"Contraste insuffisant pour {selector} : {ratio:.2f}:1 (texte {fg}, fond {bg})"
    )


# ── Déclenchement d'évènements socket.io simulés ────────────────────────

def _declencher_evenement_socket_client(page, event, data):
    page.evaluate(
        "([event, data]) => { "
        "const attaches = socket.listeners(event) || []; "
        "const cbs = attaches.length ? attaches : (window['__real412_' + event] || []); "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


@pytest.fixture(scope="module", autouse=True)
def _detacher_network_status_reel(page):
    """Seul "lichess_network_status" part spontanément (vérification
    périodique réelle côté serveur) — "lichess_network_indicator_snapshot"
    ne répond jamais qu'à un clic explicite, jamais détaché ici."""
    page.evaluate(
        "() => { "
        "window.__real412_lichess_network_status = socket.listeners('lichess_network_status').slice(); "
        "socket.off('lichess_network_status'); "
        "}"
    )
    yield
    page.evaluate(
        "() => { "
        "(window.__real412_lichess_network_status || []).forEach((cb) => socket.on('lichess_network_status', cb)); "
        "delete window.__real412_lichess_network_status; "
        "}"
    )


def go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _fermer_modal_si_ouverte(page):
    """Toujours par la VRAIE fonction de fermeture (issue #480) : une simple
    retrait de la classe "open" laissait `_lichessNetModalOpen` à vrai, la
    page croyant la fenêtre encore ouverte — une réponse tardive de
    "lichess_network_indicator_details" (déclenchée par le rafraîchissement
    en direct de #416 sur le "lichess_network_status" simulé du test
    suivant) la rouvrait alors toute seule, cause réelle de l'instabilité de
    test_echap_ferme_la_fenetre."""
    page.evaluate("() => { if (typeof lichessNetIndicatorClose === 'function') lichessNetIndicatorClose(); }")


def _reset_base(page):
    _fermer_modal_si_ouverte(page)
    _declencher_evenement_socket_client(page, "lichess_network_status", {"available": True, "state": "excellente", "elapsed_ms": 30.0})
    go_menu(page)


@pytest.fixture
def at_config_lichess(at_menu):
    page = at_menu
    page.evaluate("sendAction({type: 'mode', value: 'lichess'})")
    page.wait_for_selector("#screen-config-lichess", state="visible", timeout=5000)
    _declencher_evenement_socket_client(page, "lichess_network_status", {"available": True, "state": "excellente", "elapsed_ms": 30.0})
    yield page
    _reset_base(page)


# ── 1. Visibilité : écrans concernés seulement ───────────────────────────

def test_indicateur_cache_sur_le_menu(at_menu):
    page = at_menu
    assert not page.locator("#lichess-net-pill").is_visible()


def test_indicateur_visible_sur_l_ecran_de_configuration(at_config_lichess):
    page = at_config_lichess
    assert page.locator("#lichess-net-pill").is_visible()


def test_indicateur_visible_pendant_la_recherche_d_adversaire(at_config_lichess):
    page = at_config_lichess
    _declencher_evenement_socket_client(page, "app_state", {"state": "lichess_seeking"})
    page.wait_for_selector("#screen-lichess-seeking", state="visible", timeout=5000)
    assert page.locator("#lichess-net-pill").is_visible()
    # Retour à l'écran de configuration pour laisser _reset_base() cohérent.
    _declencher_evenement_socket_client(page, "app_state", {"state": "config_lichess"})
    page.wait_for_selector("#screen-config-lichess", state="visible", timeout=5000)


# ── 2. Chaque état : couleur + mot (jamais la couleur seule) + contraste ──

_ETATS = [
    ("excellente", "pill-lichess-excellente"),
    ("bonne", "pill-lichess-bonne"),
    ("correcte", "pill-lichess-correcte"),
    ("lente", "pill-lichess-lente"),
    ("tres_lente", "pill-lichess-tres_lente"),
    ("execrable", "pill-lichess-execrable"),
    ("pas_de_connexion", "pill-lichess-pas_de_connexion"),
]


@pytest.mark.parametrize("etat,classe", _ETATS)
def test_etat_affiche_bonne_classe_texte_non_vide_et_contraste_suffisant(at_config_lichess, etat, classe):
    page = at_config_lichess
    _declencher_evenement_socket_client(page, "lichess_network_status", {"available": etat != "pas_de_connexion", "state": etat, "elapsed_ms": 30.0})
    pill = page.locator("#lichess-net-pill")
    assert classe in (pill.get_attribute("class") or "")
    texte = page.locator("#lichess-net-pill-text").inner_text().strip()
    assert texte, "jamais la couleur seule : un mot doit toujours accompagner la pastille"
    _assert_contraste_suffisant(page, "#lichess-net-pill")


def test_etat_verification_par_defaut_avant_toute_mesure(at_config_lichess):
    """État "Vérification…" (gris) : simulé directement via la fonction de
    rendu (jamais de mesure encore reçue), jamais affiché avec un mot vide."""
    page = at_config_lichess
    page.evaluate("() => { _lichessNetIndicatorState = null; _lichessNetIndicatorRender(); }")
    try:
        pill = page.locator("#lichess-net-pill")
        assert "pill-lichess-checking" in (pill.get_attribute("class") or "")
        assert page.locator("#lichess-net-pill-text").inner_text().strip()
        _assert_contraste_suffisant(page, "#lichess-net-pill")
    finally:
        _declencher_evenement_socket_client(page, "lichess_network_status", {"available": True, "state": "excellente", "elapsed_ms": 30.0})


# ── 3. Navigateur hors ligne : remplace l'état serveur tout de suite ─────

def test_navigateur_hors_ligne_force_l_etat_pas_de_connexion(at_config_lichess):
    page = at_config_lichess
    _declencher_evenement_socket_client(page, "lichess_network_status", {"available": True, "state": "excellente", "elapsed_ms": 30.0})
    try:
        page.evaluate(
            "() => { Object.defineProperty(window.navigator, 'onLine', { value: false, configurable: true }); "
            "_lichessNetIndicatorRender(); }"
        )
        pill = page.locator("#lichess-net-pill")
        assert "pill-lichess-pas_de_connexion" in (pill.get_attribute("class") or "")
    finally:
        page.evaluate(
            "() => { Object.defineProperty(window.navigator, 'onLine', { value: true, configurable: true }); "
            "_lichessNetIndicatorRender(); }"
        )


# ── 4. Fenêtre de détails : ouverture (clic, clavier), fermeture (Échap,
#    clic extérieur, bouton Fermer) ───────────────────────────────────────

_SNAPSHOT_SIMULE = {
    "state": "lente",
    "last_check_ts": 1700000000.0,
    "last_elapsed_ms": 1234.0,
    "median_elapsed_ms": 900.0,
    "max_elapsed_ms": 1500.0,
    "failures_recent": 1,
    "recent_window": 10,
    "history": [
        {"ts": 1700000000.0, "ok": True, "elapsed_ms": 1234.0},
        {"ts": 1699999990.0, "ok": False, "elapsed_ms": None},
    ],
    "app_version": "9.9.9-test",
}


def _afficher_modal_simule(page, data=None):
    page.evaluate(
        "(data) => { _lichessNetModalSnapshot = data; _lichessNetRenderModal(data); "
        "document.getElementById('lichess-net-modal-overlay').classList.add('open'); }",
        data or _SNAPSHOT_SIMULE,
    )


def test_clic_sur_la_pastille_ouvre_une_fenetre_via_le_serveur_reel(at_config_lichess):
    """Vérifie le câblage RÉEL (clic -> emit -> handler serveur -> réponse)
    — contenu non déterministe ici (historique réellement vide côté
    serveur de test), seule l'ouverture est vérifiée."""
    page = at_config_lichess
    page.locator("#lichess-net-pill").click()
    page.wait_for_selector("#lichess-net-modal-overlay.open", timeout=5000)
    assert page.locator("#lichess-net-modal-explain").inner_text().strip() != ""
    page.locator("#lichess-net-modal-close").click()
    page.wait_for_function("() => !document.getElementById('lichess-net-modal-overlay').classList.contains('open')", timeout=5000)


def test_clavier_entree_ouvre_la_fenetre(at_config_lichess):
    page = at_config_lichess
    page.locator("#lichess-net-pill").focus()
    page.keyboard.press("Enter")
    page.wait_for_selector("#lichess-net-modal-overlay.open", timeout=5000)
    _fermer_modal_si_ouverte(page)


def test_clavier_espace_ouvre_la_fenetre(at_config_lichess):
    page = at_config_lichess
    page.locator("#lichess-net-pill").focus()
    page.keyboard.press(" ")
    page.wait_for_selector("#lichess-net-modal-overlay.open", timeout=5000)
    _fermer_modal_si_ouverte(page)


def test_echap_ferme_la_fenetre(at_config_lichess):
    page = at_config_lichess
    _afficher_modal_simule(page)
    assert "open" in (page.locator("#lichess-net-modal-overlay").get_attribute("class") or "")
    page.keyboard.press("Escape")
    page.wait_for_function("() => !document.getElementById('lichess-net-modal-overlay').classList.contains('open')", timeout=5000)


def test_reponse_tardive_apres_fermeture_ne_rouvre_pas_la_fenetre(at_config_lichess):
    """Issue #480 — cause réelle de l'instabilité de
    test_echap_ferme_la_fenetre : app_lichess.js redemandait les détails à
    chaque "lichess_network_status" reçu PENDANT que la fenêtre était
    ouverte (rafraîchissement en direct, #416), mais rouvrait
    inconditionnellement la fenêtre à la réponse — y compris si
    l'utilisateur l'avait déjà fermée entre-temps. Reproduit ici SANS
    dépendre du réseau ni de la charge machine : ouverture réelle (clic),
    fermeture réelle (la vraie fonction `lichessNetIndicatorClose()`, comme
    le bouton Fermer/Échap/clic extérieur), puis simulation directe d'une
    réponse arrivée en retard (même callback socket.io que #416, jamais un
    vrai aller-retour réseau). Doit échouer sans le garde-fou
    `_lichessNetModalOpen` posé dans le handler de
    "lichess_network_indicator_snapshot"."""
    page = at_config_lichess
    page.locator("#lichess-net-pill").click()
    page.wait_for_selector("#lichess-net-modal-overlay.open", timeout=5000)
    page.evaluate("() => { lichessNetIndicatorClose(); }")
    assert "open" not in (page.locator("#lichess-net-modal-overlay").get_attribute("class") or "")
    _declencher_evenement_socket_client(page, "lichess_network_indicator_snapshot", _SNAPSHOT_SIMULE)
    assert "open" not in (page.locator("#lichess-net-modal-overlay").get_attribute("class") or ""), (
        "une réponse tardive a rouvert la fenêtre après sa fermeture"
    )


def test_clic_exterieur_ferme_la_fenetre(at_config_lichess):
    page = at_config_lichess
    _afficher_modal_simule(page)
    # Clic sur l'overlay lui-même (coin, hors de la carte intérieure).
    page.locator("#lichess-net-modal-overlay").click(position={"x": 5, "y": 5})
    page.wait_for_function("() => !document.getElementById('lichess-net-modal-overlay').classList.contains('open')", timeout=5000)


def test_bouton_fermer_ferme_la_fenetre(at_config_lichess):
    page = at_config_lichess
    _afficher_modal_simule(page)
    page.locator("#lichess-net-modal-close").click()
    page.wait_for_function("() => !document.getElementById('lichess-net-modal-overlay').classList.contains('open')", timeout=5000)


# ── 5. Contenu de la fenêtre + aucune donnée personnelle ─────────────────

def test_contenu_de_la_fenetre_reflete_le_snapshot(at_config_lichess):
    page = at_config_lichess
    _afficher_modal_simule(page)
    assert page.locator("#lichess-net-modal-elapsed").inner_text().strip() == "1234 ms"
    assert "900" in page.locator("#lichess-net-modal-median").inner_text()
    assert "1500" in page.locator("#lichess-net-modal-median").inner_text()
    assert page.locator("#lichess-net-modal-failures").inner_text().strip() == "1 / 10"
    assert page.locator("#lichess-net-modal-version").inner_text().strip() == "9.9.9-test"
    _fermer_modal_si_ouverte(page)


# ── 6. Bouton "Copier" : résumé exploitable, aucune donnée personnelle,
#    repli en cas de refus du presse-papiers (motif #408) ────────────────

def test_copier_place_un_resume_sans_donnee_personnelle(at_config_lichess):
    """Même motif que "Copier le PGN" (#408, voir
    test_issue408_retrans_no_random_rename_copy_e2e.py) : vraie permission
    presse-papiers accordée, lu via navigator.clipboard.readText()."""
    page = at_config_lichess
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    _afficher_modal_simule(page)
    page.locator("#lichess-net-modal-copy").click()
    page.wait_for_function(
        "async () => (await navigator.clipboard.readText()).length > 0", timeout=5000,
    )
    resume = page.evaluate("() => navigator.clipboard.readText()")
    assert "lip_" not in resume
    assert "token" not in resume.lower()
    assert "@" not in resume
    assert "9.9.9-test" in resume
    _fermer_modal_si_ouverte(page)


def test_copier_a_un_repli_si_presse_papiers_refuse(at_config_lichess):
    """Repli (motif #408) : zone de texte visible, contenu déjà sélectionné
    — `navigator.clipboard.writeText` restauré après coup, jamais laissé
    monkeypatché pour le reste de la session e2e partagée."""
    page = at_config_lichess
    _afficher_modal_simule(page)
    page.evaluate(
        "() => { window._origClipboardWriteText412 = navigator.clipboard.writeText; "
        "navigator.clipboard.writeText = () => Promise.reject(new Error('refusé')); }"
    )
    try:
        page.locator("#lichess-net-modal-copy").click()
        fallback = page.locator("#lichess-net-modal-fallback")
        page.wait_for_function(
            "() => document.getElementById('lichess-net-modal-fallback').style.display === 'block'",
            timeout=5000,
        )
        assert fallback.input_value().strip() != ""
    finally:
        page.evaluate("() => { navigator.clipboard.writeText = window._origClipboardWriteText412; }")
    _fermer_modal_si_ouverte(page)


# ── 7. Rafraîchissement raisonnable : jamais de rafale ───────────────────

def test_appjs_minuterie_config_lichess_reutilisee_jamais_une_seconde(at_config_lichess):
    """Aucune minuterie dédiée à l'indicateur n'est créée : il suit
    passivement la minuterie déjà existante de #368/#375
    (LICHESS_NETWORK_CHECK_INTERVAL_MS) et le sondage de #410."""
    from nicsoft.tests.js_source import app_scripts_text
    app_js = app_scripts_text()
    assert app_js.count("setInterval(_lichessNetworkCheckNow") == 1
