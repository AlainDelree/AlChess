"""
nicsoft/tests/e2e/test_issue414_lichess_cadence_style_e2e.py — AlChess

Issue #414 : dans la fenêtre de détails de l'indicateur de connexion
Lichess (#412/#413), le titre de section "Adéquation à la cadence"
(<h3 class="lichess-net-cadence-title">) et la phrase d'avertissement qui
le suit (<p class="lichess-net-cadence-note">) n'avaient AUCUNE règle CSS
dédiée dans main.css — ils retombaient donc sur la taille par défaut du
navigateur pour <h3>/<p> (nettement plus grande, en px effectifs, que les
tailles en rem utilisées partout ailleurs dans cette fenêtre), donnant
l'impression visuelle d'un bloc importé d'une autre fenêtre.

Correctif (main.css uniquement, aucun texte/valeur changé) :
- `.lichess-net-cadence-title` reprend EXACTEMENT la règle `.card h2`
  (0.75rem, majuscules, espacement de lettres, couleur #2a3a4a, gras) —
  même taille calculée que le titre principal `#lichess-net-modal-title`,
  discret et cohérent avec lui par construction.
- `.lichess-net-cadence-note` reprend la taille/couleur des autres
  libellés de la fenêtre (0.85rem, #1a2a3a — déjà utilisée par
  `#lichess-net-modal-explain` et `.lichess-net-modal-details`).
- `#lichess-net-modal-overlay .card` gagne un plafond `max-height:90vh` +
  défilement (`overflow-y:auto`), comme `.pe-box` ailleurs dans l'appli —
  la fenêtre a 7 libellés + 4 familles de cadence, un petit viewport ne
  doit jamais la couper sans moyen de faire défiler.

Ce fichier ne retouche ni les textes, ni les seuils, ni la table de
correspondance, ni les familles de cadence affichées (toujours les 4 :
longue/rapide/blitz/bullet, voulues par Alain même si AlChess ne propose
pas blitz/bullet) — uniquement la présentation visuelle.

Sans réseau ni échiquier réels (serveur lancé avec ALCHESS_SKIP_BOARD=1,
voir conftest.py) — même technique de simulation socket.io que
test_issue412_lichess_net_indicator_e2e.py / test_issue413_lichess_cadence_fit_e2e.py.

`page` est partagée par toute la session e2e (conftest.py) : chaque test
restaure l'état de base (fenêtre fermée, retour au menu, viewport par
défaut) avant de rendre la main.

Lancer : pytest nicsoft/tests/e2e/test_issue414_lichess_cadence_style_e2e.py -v
"""
import re

import pytest

pytestmark = pytest.mark.slow

_WCAG_MIN_CONTRAST = 4.5
_VIEWPORT_DEFAUT = {"width": 1366, "height": 768}


# ── Contraste WCAG (copié de test_issue411/412, autonome par convention) ─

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


def _computed_font_size_px(page, selector):
    value = page.evaluate(
        "(sel) => { const el = document.querySelector(sel); "
        "return el ? getComputedStyle(el).fontSize : null; }",
        selector,
    )
    assert value is not None, f"{selector} introuvable"
    assert value.endswith("px")
    return float(value[:-2])


_SNAPSHOT_SIMULE = {
    "state": "lente",
    "last_check_ts": 1700000000.0,
    "last_elapsed_ms": 1500.0,
    "median_elapsed_ms": 1200.0,
    "max_elapsed_ms": 1500.0,
    "failures_recent": 0,
    "recent_window": 10,
    "history": [{"ts": 1700000000.0, "ok": True, "elapsed_ms": 1500.0}],
    "app_version": "1.3.2+devabc1234",
    "cadence_fit": {"longue": "convient", "rapide": "deconseille", "blitz": "a_eviter", "bullet": "a_eviter"},
}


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


def _afficher_modal_simule(page, data=None):
    page.evaluate(
        "(data) => { _lichessNetModalSnapshot = data; _lichessNetRenderModal(data); "
        "document.getElementById('lichess-net-modal-overlay').classList.add('open'); }",
        data or _SNAPSHOT_SIMULE,
    )


def _reset_base(page):
    _fermer_modal_si_ouverte(page)
    page.set_viewport_size(_VIEWPORT_DEFAUT)
    go_menu(page)


@pytest.fixture
def modal_ouverte(at_menu):
    page = at_menu
    page.evaluate("sendAction({type: 'mode', value: 'lichess'})")
    page.wait_for_selector("#screen-config-lichess", state="visible", timeout=5000)
    _afficher_modal_simule(page)
    yield page
    _reset_base(page)


# ── 1. Cohérence des tailles de caractères ───────────────────────────────

def test_titre_cadence_meme_taille_que_titre_principal(modal_ouverte):
    """Titre de section discret et cohérent avec le titre principal
    "État de la connexion Lichess" (#lichess-net-modal-title) — même
    taille calculée, pas seulement une valeur proche choisie au jugé."""
    page = modal_ouverte
    titre_principal = _computed_font_size_px(page, "#lichess-net-modal-title")
    titre_cadence = _computed_font_size_px(page, ".lichess-net-cadence-title")
    assert titre_cadence == pytest.approx(titre_principal, abs=0.1)


def test_note_cadence_meme_taille_que_libelles_fenetre(modal_ouverte):
    """La phrase d'avertissement doit avoir la même taille calculée que les
    autres libellés de la fenêtre (dt/dd de .lichess-net-modal-details,
    et le texte explicatif #lichess-net-modal-explain)."""
    page = modal_ouverte
    note = _computed_font_size_px(page, ".lichess-net-cadence-note")
    libelle_dt = _computed_font_size_px(page, "#lichess-net-modal-cadence-fit dt")
    explain = _computed_font_size_px(page, "#lichess-net-modal-explain")
    assert note == pytest.approx(libelle_dt, abs=0.1)
    assert note == pytest.approx(explain, abs=0.1)


def test_titre_et_note_cadence_plus_petits_que_la_taille_par_defaut_navigateur(modal_ouverte):
    """Garde de non-régression explicite sur le défaut d'origine : sans
    règle CSS dédiée, un <h3>/<p> hérite d'une taille bien supérieure à
    0.85rem effectif (~13-14px au viewport de test) — si cette garde
    échoue à nouveau, c'est que la règle CSS dédiée a disparu."""
    page = modal_ouverte
    titre_cadence = _computed_font_size_px(page, ".lichess-net-cadence-title")
    note = _computed_font_size_px(page, ".lichess-net-cadence-note")
    racine = _computed_font_size_px(page, "html")
    assert titre_cadence < racine
    assert note <= racine


# ── 2. Contraste conservé (règle #411) ───────────────────────────────────

def test_titre_cadence_contraste_suffisant(modal_ouverte):
    page = modal_ouverte
    _assert_contraste_suffisant(page, ".lichess-net-cadence-title")


def test_note_cadence_contraste_suffisant(modal_ouverte):
    page = modal_ouverte
    _assert_contraste_suffisant(page, ".lichess-net-cadence-note")


# ── 3. Pas de débordement de la fenêtre, toutes sections affichées ──────

@pytest.mark.parametrize("width,height", [(320, 600), (1024, 700), (1366, 768), (2560, 1440)])
def test_fenetre_details_sans_debordement_horizontal(modal_ouverte, width, height):
    page = modal_ouverte
    page.set_viewport_size({"width": width, "height": height})
    try:
        sans_debordement = page.evaluate(
            "() => { const c = document.querySelector('#lichess-net-modal-overlay .card'); "
            "return c.scrollWidth <= c.clientWidth + 1; }"
        )
        assert sans_debordement, f"Débordement horizontal de la fenêtre à {width}x{height}"
        # Les 4 familles de cadence (#414 : à ne jamais masquer) restent
        # toutes présentes dans le DOM, même si l'utilisateur doit
        # éventuellement faire défiler (overflow-y: auto sur .card).
        for famille in ("longue", "rapide", "blitz", "bullet"):
            assert page.locator(f"#lichess-net-modal-cadence-{famille}").count() == 1
    finally:
        page.set_viewport_size(_VIEWPORT_DEFAUT)


def test_section_cadence_reste_sous_les_autres_sections_dans_le_dom(modal_ouverte):
    """Garde simple d'ordre DOM : la section cadence doit rester après les
    libellés "Dernière vérification"/etc., jamais mélangée avec eux."""
    page = modal_ouverte
    ordre_ok = page.evaluate(
        "() => { const card = document.querySelector('#lichess-net-modal-overlay .card'); "
        "const titre = card.querySelector('.lichess-net-cadence-title'); "
        "const dernier_label = card.querySelector('#lichess-net-modal-version'); "
        "return !!(titre && dernier_label && "
        "(dernier_label.compareDocumentPosition(titre) & Node.DOCUMENT_POSITION_FOLLOWING)); }"
    )
    assert ordre_ok
