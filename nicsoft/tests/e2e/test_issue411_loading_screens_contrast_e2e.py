"""
nicsoft/tests/e2e/test_issue411_loading_screens_contrast_e2e.py — AlChess

Issue #411 : sur l'écran "Connexion à l'échiquier…" (#screen-connecting),
le titre (#connecting-msg) était en gris très pâle (#e0e0e0) et le
sous-titre (#connecting-sub) en gris moyen (#888) — tous deux sur le fond
bleu clair de la page (#d8e4f0, body). Calculé (pas constaté à l'œil), le
rapport de contraste WCAG réel était de 1,02:1 pour le titre (quasi
invisible) et 2,75:1 pour le sous-titre — tous deux bien sous le minimum
de 4,5:1. Aucune opacité ni animation en cause : seules les couleurs de
texte étaient trop claires. Le même défaut existait sur le titre du
splash de démarrage (#startup-overlay, rouge de marque #e94560 directement
sur le même fond bleu clair, 2,97:1).

Correctif (main.css + templates/index.html) : couleurs de texte foncées
déjà utilisées comme texte principal/secondaire ailleurs dans l'appli
(#1a2a3a / #3a5a7a), jamais une nouvelle couleur inventée.

Ce test calcule le VRAI rapport de contraste (couleur CSS *calculée* du
texte et du fond effectif réellement rendu par le navigateur, pas la
valeur lue dans le fichier CSS) pour le titre et le sous-titre de chaque
écran de chargement/attente partageant ce risque — les trois écrans
`.screen-connecting` (#screen-connecting, #screen-lichess-seeking,
#screen-lichess-puzzle-summary) et le splash de démarrage — et exige au
moins 4,5:1 pour chacun, y compris ceux qui n'avaient pas le défaut
d'origine (garde de non-régression).

Les écrans de chargement cités par l'issue mais déjà stylés en texte
foncé sur fond clair/sombre contrasté (laboratoire #402, retranscription
#404, Exercices) ne sont pas repris ici : leur contraste a été vérifié à
la main pendant l'investigation (voir le rapport de clôture de l'issue) et
n'a pas été modifié par ce correctif.
"""
import re

import pytest

pytestmark = pytest.mark.slow

_WCAG_MIN_CONTRAST = 4.5


# ── Calcul du rapport de contraste WCAG 2.x ──────────────────────────────

def _parse_rgb(css_color):
    """"rgb(r, g, b)" / "rgba(r, g, b, a)" (sortie de getComputedStyle,
    toujours sous cette forme, jamais en #hex) → (r, g, b) en 0-255."""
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
    """Couleur de texte CALCULÉE de l'élément + couleur de fond EFFECTIVE,
    en remontant les ancêtres tant que le fond rencontré est transparent —
    les titres/sous-titres testés ici n'ont pas de fond propre, ils
    héritent de celui de leur carte/écran/page (comme à l'écran)."""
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
        f"Contraste insuffisant pour {selector} : {ratio:.2f}:1 "
        f"(texte {fg}, fond {bg}) — minimum {_WCAG_MIN_CONTRAST}:1"
    )


# ── Déclenchement des écrans — même motif que test_issue398 (page/session
# socket.io partagée par toute la suite e2e, voir conftest.py) ───────────

def _geler_app_state_reseau(page):
    """Voir test_issue398_board_uniform_size_e2e.py::_geler_app_state_reseau
    (même motif, copié ici pour garder ce fichier autonome) : empêche un
    "app_state" réseau réel tardif de changer d'écran pendant/après la
    simulation ci-dessous."""
    page.evaluate(
        "() => {"
        "  if (window.__appStateGele) return;"
        "  window.__appStateGele = true;"
        "  window.__appStateHandlersReels = socket.listeners('app_state').slice();"
        "  socket.off('app_state');"
        "  socket.on('app_state', (data) => {"
        "    if (!data || !data.__test_synthetic) return;"
        "    const propre = Object.assign({}, data);"
        "    delete propre.__test_synthetic;"
        "    window.__appStateHandlersReels.forEach((cb) => cb(propre));"
        "  });"
        "}"
    )


def _degeler_app_state_reseau(page):
    page.evaluate(
        "() => {"
        "  if (!window.__appStateGele) return;"
        "  socket.off('app_state');"
        "  (window.__appStateHandlersReels || []).forEach((cb) => socket.on('app_state', cb));"
        "  window.__appStateGele = false;"
        "}"
    )


def _declencher_app_state(page, data):
    _geler_app_state_reseau(page)
    page.evaluate(
        "(data) => {"
        "const cbs = socket.listeners('app_state') || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour app_state'); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        {**data, "__test_synthetic": True},
    )


def _retour_menu(page):
    _degeler_app_state_reseau(page)
    page.evaluate("sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


@pytest.fixture
def _etat_restaure(at_menu):
    yield at_menu
    # Filet de sécurité (même raison que #405 dans test_issue398) : dégeler
    # même si le corps du test a levé avant son _retour_menu() final, pour
    # ne jamais avaler le VRAI "app_state" de confirmation du test suivant.
    _degeler_app_state_reseau(at_menu)
    if not at_menu.locator("#screen-menu").is_visible():
        at_menu.evaluate("sendAction({type: 'back_menu'})")
        at_menu.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _afficher_connecting(page):
    _declencher_app_state(page, {"state": "connecting"})
    page.wait_for_selector("#screen-connecting", state="visible", timeout=5000)


def _afficher_lichess_seeking(page):
    _declencher_app_state(page, {"state": "lichess_seeking"})
    page.wait_for_selector("#screen-lichess-seeking", state="visible", timeout=5000)


def _afficher_lichess_puzzle_summary(page):
    _declencher_app_state(page, {
        "state": "lichess_puzzle_session_summary",
        "completed": 1, "solved": 1, "failed": 0, "avg_duration_s": 12.0,
        "rating_diff_total": 14, "failed_puzzles": [], "series_angle": "",
    })
    page.wait_for_selector("#screen-lichess-puzzle-summary", state="visible", timeout=5000)


# ── Titre + sous-titre des 3 écrans partageant la classe .screen-connecting
# (issue #411 : défaut trouvé sur #screen-connecting, absent des deux
# autres — vérifié ici pour les trois, non-régression incluse) ──────────

_ECRANS_SCREEN_CONNECTING = [
    ("connecting", _afficher_connecting, "#connecting-msg", "#connecting-sub"),
    ("lichess_seeking", _afficher_lichess_seeking,
     "#screen-lichess-seeking h2.card-title-lg", "#screen-lichess-seeking .outil-desc"),
    ("lichess_puzzle_summary", _afficher_lichess_puzzle_summary,
     "#screen-lichess-puzzle-summary h2.card-title-lg", "#lichess-puzzle-summary-serie"),
]


@pytest.mark.parametrize("nom,montrer,titre_sel,sous_titre_sel", _ECRANS_SCREEN_CONNECTING)
def test_titre_et_sous_titre_contraste_suffisant(_etat_restaure, nom, montrer, titre_sel, sous_titre_sel):
    page = _etat_restaure
    montrer(page)
    _assert_contraste_suffisant(page, titre_sel)
    _assert_contraste_suffisant(page, sous_titre_sel)
    _retour_menu(page)


# ── Splash de démarrage (#startup-overlay) : masqué par app.js 5s après la
# connexion socket.io (voir socket.on("connect", ...)), jamais réaffiché
# ensuite — aucun évènement applicatif ne le pilote. Basculé ici
# directement via son style inline (le seul mécanisme qui le montre déjà,
# côté app.js), puis restauré à "none" dans un finally, qu'il soit vu ou
# non lors de la connexion de `page` (issue #326 : session Playwright
# partagée par toute la suite e2e, déjà masqué à ce stade dans tous les
# autres tests) ───────────────────────────────────────────────────────────

def test_splash_demarrage_titre_et_sous_titre_contraste_suffisant(at_menu):
    page = at_menu
    overlay = page.locator("#startup-overlay")
    try:
        page.evaluate("document.getElementById('startup-overlay').style.display = 'flex'")
        _assert_contraste_suffisant(page, "#startup-overlay [data-i18n=\"startup.demarrage\"]")
        _assert_contraste_suffisant(page, "#startup-overlay [data-i18n=\"startup.chargement\"]")
    finally:
        page.evaluate("document.getElementById('startup-overlay').style.display = 'none'")
    assert overlay.is_hidden()
