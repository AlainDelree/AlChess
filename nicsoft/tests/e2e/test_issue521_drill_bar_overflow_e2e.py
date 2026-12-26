"""
nicsoft/tests/e2e/test_issue521_drill_bar_overflow_e2e.py — AlChess

Issue #521, point 1 — Main, Drill : la barre (#ex-drill-bar, écran
Exercices, onglet "★ Mes lignes") sortait de son cadre : le compteur
"N / M lignes sélectionnées" (#ex-drill-count) dépassait le bord droit et
le bouton "🎲 Drill" (#ex-drill-btn) se retrouvait entièrement hors cadre,
à plusieurs résolutions, en français ET en allemand (textes plus longs).

Ce test vérifie, à chaque résolution mesurée par Alain dans un vrai
navigateur (1912×958, 2490×1290, 1366×768 — voir rapport de clôture) et
dans les 2 langues, qu'AUCUN élément direct de la barre (boutons, cases de
priorité, aide "?", compteur) ne dépasse le cadre (#ex-drill-bar), avec une
police volontairement plus large pour ne jamais dépendre de la police du
navigateur (voir CSS injecté par `_police_large`). Couvre aussi l'absence
de débordement de page (scrollWidth) et le fait que "🎲 Drill"/"← Menu"
restent chacun sur une seule ligne de texte (`white-space:nowrap`, jamais
par un calcul de largeur de texte qui dépendrait lui-même de la police).

Avec le code d'avant #521 (barre en une seule rangée, sans borne de largeur
sur les boutons) : `test_aucun_element_ne_depasse_le_cadre` échoue aux 3
résolutions en allemand (et à 1366×768 en français) — vérifié manuellement
en annulant temporairement le correctif avant de l'écrire ici (voir rapport
de clôture pour le détail des mesures avant/après).
"""
import pytest

pytestmark = pytest.mark.slow

_VIEWPORT_DEFAUT = {"width": 1400, "height": 900}
_RESOLUTIONS = [
    (1912, 958),
    (2490, 1290),
    (1366, 768),
]
_LANGUES = ["fr", "de"]

# ── Assez de lignes pour dépasser la hauteur du viewport et avoir un
# compteur "N / 29" réaliste (issue #521 : mesuré par Alain avec 29 lignes). ──
_LIGNES_29 = [
    {
        "id": f"l{i}", "nom": "Groupe mesure", "eco": "", "desc": "",
        "init": [], "line": ["d2d4", "d7d5"], "camp_suggere": "white", "source": f"l{i}.pgn",
    }
    for i in range(1, 30)
]


def _declencher_evenement_socket_client(page, event, data):
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


def _montrer_mes_lignes_29(page):
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "exercices", "ouvertures": [], "mes_lignes": _LIGNES_29,
        "ligne_stats": {}, "drill_prioritize_missed": False, "drill_prioritize_new": False,
    })
    page.wait_for_selector("#screen-exercices", state="visible", timeout=5000)
    page.evaluate("() => exSelectTab('mes-lignes')")
    page.wait_for_selector("#ex-drill-bar", state="visible", timeout=5000)
    # Coche quelques lignes pour un texte de compteur réaliste ("N / 29 ..."),
    # jamais "0 / 29" (plus court dans toutes les langues).
    page.locator(".ex-drill-check").nth(0).check()
    page.locator(".ex-drill-check").nth(1).check()
    page.locator(".ex-drill-check").nth(2).check()


def _retour_menu(page):
    page.evaluate("() => window.scrollTo(0, 0)")
    page.evaluate("() => exSelectTab('white')")
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


# Police volontairement large (largeur de caractère proche d'une police à
# chasse fixe, + espacement) : la barre ne doit dépendre de la police
# d'Alain ni de celle de la machine qui fait tourner ce test — voir issue.
_CSS_POLICE_LARGE = (
    "#ex-drill-bar, #ex-drill-bar * { "
    "font-family: 'Courier New', monospace !important; "
    "letter-spacing: 0.04em !important; "
    "}"
)


@pytest.fixture
def mesure_state(at_menu):
    page = at_menu
    page.evaluate("() => i18n.load('fr')")
    _montrer_mes_lignes_29(page)
    yield page
    _retour_menu(page)
    page.evaluate("() => i18n.load('fr')")
    page.set_viewport_size(_VIEWPORT_DEFAUT)


def _rect(page, selector):
    box = page.locator(selector).first.bounding_box()
    assert box is not None, f"{selector} introuvable ou invisible"
    return box


def _elements_barre(page):
    """Tous les enfants directs des 2 rangées de la barre (boutons, cases de
    priorité, aide "?", compteur) — ceux dont le débordement doit être
    vérifié individuellement."""
    return page.locator(
        "#ex-drill-bar .ex-drill-bar-row > *"
    ).all()


@pytest.mark.parametrize("largeur,hauteur", _RESOLUTIONS)
@pytest.mark.parametrize("langue", _LANGUES)
@pytest.mark.parametrize("police_large", [False, True], ids=["police-normale", "police-large"])
def test_aucun_element_ne_depasse_le_cadre(mesure_state, largeur, hauteur, langue, police_large):
    page = mesure_state
    page.set_viewport_size({"width": largeur, "height": hauteur})
    page.evaluate("(l) => i18n.load(l)", langue)
    # Un changement de langue ne retraduit pas tout seul le compteur
    # (texte dynamique, pas un data-i18n statique) : un aller-retour sur
    # une case force exDrillUpdateCount() avec le texte de la langue active.
    page.locator(".ex-drill-check").nth(0).uncheck()
    page.locator(".ex-drill-check").nth(0).check()
    if police_large:
        page.add_style_tag(content=_CSS_POLICE_LARGE)

    cadre = _rect(page, "#ex-drill-bar")
    elements = _elements_barre(page)
    assert len(elements) >= 7, "la barre doit contenir ses boutons/cases/compteur habituels"

    marges = []
    for el in elements:
        box = el.bounding_box()
        assert box is not None
        depassement_droite = (box["x"] + box["width"]) - (cadre["x"] + cadre["width"])
        depassement_gauche = cadre["x"] - box["x"]
        marges.append((depassement_droite, depassement_gauche))
        assert depassement_droite <= 1, (
            f"élément hors cadre à droite ({langue}, {largeur}x{hauteur}, "
            f"police_large={police_large}) : {depassement_droite:.1f}px"
        )
        assert depassement_gauche <= 1, (
            f"élément hors cadre à gauche ({langue}, {largeur}x{hauteur}, "
            f"police_large={police_large}) : {depassement_gauche:.1f}px"
        )

    # Aucun débordement de PAGE non plus (barre incluse).
    sans_debordement = page.evaluate(
        "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"
    )
    assert sans_debordement, "la barre ne doit jamais provoquer de débordement horizontal de la page"


_JS_NB_LIGNES_TEXTE = (
    "(el) => { "
    "const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT); "
    "let total = 0; let node; "
    "while ((node = walker.nextNode())) { "
    "  if (!node.textContent.trim()) continue; "
    "  const r = document.createRange(); "
    "  r.selectNodeContents(node); "
    "  total += r.getClientRects().length; "
    "} "
    "return total; "
    "}"
)


@pytest.mark.parametrize("langue", _LANGUES)
def test_drill_et_menu_restent_sur_une_seule_ligne(mesure_state, langue):
    """"🎲 Drill" et "← Menu" ne doivent jamais passer sur 2 lignes de texte,
    quelle que soit la langue — vérifié par le nombre réel de rectangles de
    rendu du texte (>1 ⇒ au moins un retour à la ligne), jamais par une
    propriété CSS qui ne garantirait pas le rendu réel."""
    page = mesure_state
    page.set_viewport_size({"width": 1366, "height": 768})
    page.evaluate("(l) => i18n.load(l)", langue)

    for selector in ("#ex-drill-btn", ".ex-drill-btn-menu"):
        nb_lignes = page.eval_on_selector(selector, _JS_NB_LIGNES_TEXTE)
        assert nb_lignes == 1, (
            f"{selector} semble être passé sur plusieurs lignes en {langue} "
            f"({nb_lignes} rectangles de texte au lieu d'1)"
        )
