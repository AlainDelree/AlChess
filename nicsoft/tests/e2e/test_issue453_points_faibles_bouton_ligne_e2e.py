"""
nicsoft/tests/e2e/test_issue453_points_faibles_bouton_ligne_e2e.py — AlChess

Issue #453 : dans « Mes points faibles » (bilan condensé #448, bouton de
remise à zéro par ligne #449), chaque entrée de ligne héritait de `.btn`
(main.css, `display:block; width:100%`) sans override de largeur — même
défaut que #447, mais sur le bouton de remise à zéro PAR LIGNE cette fois
(`_exRenderLigneBilan()`, app.js) : il s'étirait sur presque toute la
largeur de la rangée flex, écrasant le texte de la ligne (coups + réussite)
dans une colonne étroite à gauche, un mot par ligne.

Le bouton « ← Retour » de l'écran (index.html, en-tête `#screen-ex-
weakpoints`) avait le même défaut, repéré en vérifiant « le reste de
l'écran » (point 2 de l'issue) : lui aussi un `.btn` direct dans une rangée
flex à largeur définie, sans override — corrigé de la même façon
(`flex:0 0 auto; width:auto` en style inline, même motif que le bouton 📋
de #447).

Correctif : le bouton de ligne devient une petite icône 🗑 compacte
(`flex:0 0 auto; width:auto`, même motif que le bouton 📋 d'en-tête de
groupe déjà correct avant ce correctif — ligne ~9089/9417 app.js), avec
infobulle i18n (`title`/`data-i18n-title`) portant le texte complet
« Remettre cette ligne à zéro ». Le texte de la ligne (span `headTxt`)
reçoit `flex:1 1 auto; min-width:0` pour occuper l'espace restant et
passer à la ligne normalement, comme un paragraphe.

Rendu testé directement via `exRenderBilan(data)` avec des données
FACTICES, comme test_issue448_points_faibles_condense_e2e.py — jamais via
un aller-retour socket réel vers `exercice_bilan_get` (toucherait la copie
e2e de mes_lignes.json). Écran purement client (`screen-ex-weakpoints`,
jamais piloté par app_state) : atteint directement depuis le menu. État de
base (écran fermé, locale par défaut) restauré en fin de test.

Lancer : pytest nicsoft/tests/e2e/test_issue453_points_faibles_bouton_ligne_e2e.py -v
"""
import pytest

pytestmark = pytest.mark.slow

_VIEWPORT_DEFAUT = {"width": 1400, "height": 900}
_VIEWPORT_RES_SMALL = {"width": 800, "height": 900}

# Coups de la ligne volontairement longs (évoque le cas rapporté par Alain :
# « 3.cxd5 cxd5 4.Nc3 … — réussie 0 fois sur 1 essai(s) », capture à ~1800px)
# — jamais les vraies lignes/statistiques de l'utilisateur.
_LABEL_LONG = (
    "1.d4 d5 2.c4 c6 3.cxd5 cxd5 4.Nc3 Nf6 5.Nf3 a6 6.e3 b5 7.Bd3 Bf5 "
    "8.Bxf5 exf5 9.Qb3 Qb6 10.Qxb6 axb6 11.Bd2 e6 12.Rc1 Nbd7"
)

_DATA = {
    "reset_at": None,
    "groups": [
        {
            "nom": "Slave 3.cxd5",
            "line_keys": ["ratee.pgn"],
            "played": 1, "flawless": 0, "avg_duration_sec": 42.0, "last_played": None,
            "lines": [
                {
                    "source": "ratee.pgn",
                    "label": _LABEL_LONG,
                    "played": 1, "flawless": 0,
                    "top_errors": [
                        {"move_no": "3.", "expected_san": "cxd5", "wrong_san": "Nf3", "count": 1,
                         "fen": "rnbqkbnr/pp2pppp/2p5/3p4/2PP4/8/PP2PPPP/RNBQKBNR w KQkq - 0 3",
                         "path_uci": ["d2d4", "d7d5", "c2c4"]},
                    ],
                },
            ],
        },
    ],
    "clipboard_text": "x",
}


def _montrer_points_faibles(page, data):
    page.evaluate(
        """(data) => {
            document.getElementById('screen-ex-weakpoints').style.display = 'flex';
            exRenderBilan(data);
        }""",
        data,
    )


def _fermer_points_faibles(page):
    page.evaluate("() => document.getElementById('screen-ex-weakpoints').style.display = 'none'")


@pytest.fixture
def wp_state(at_menu):
    # Locale forcée en français — même motif que test_issue448 (assertions
    # comparées au texte littéral fr.json).
    page = at_menu
    page.set_viewport_size(_VIEWPORT_DEFAUT)
    page.evaluate("() => i18n.load('fr')")
    yield page
    _fermer_points_faibles(page)
    page.set_viewport_size(_VIEWPORT_DEFAUT)
    page.evaluate("() => i18n.load('fr')")


def _line_text_span(page):
    """Le <span> portant le texte de la ligne (coups + réussite) — premier
    enfant de l'en-tête de ligne, voir _exRenderLigneBilan/app.js."""
    return page.locator("span").filter(has_text="réussie 0 fois sur 1 essai").first


def _line_reset_button(page):
    return page.locator("#ex-wp-groups button", has_text="🗑").last


def _retour_button(page):
    return page.locator("#screen-ex-weakpoints button", has_text="Retour")


def test_bouton_ligne_largeur_bornee_et_infobulle(wp_state):
    """Le bouton de remise à zéro par ligne reste une petite icône — il ne
    s'étire plus sur toute la largeur de la rangée (régression #453 : même
    défaut que #447, mais sur le bouton PAR LIGNE)."""
    page = wp_state
    _montrer_points_faibles(page, _DATA)

    btn = _line_reset_button(page)
    box = btn.bounding_box()
    assert box is not None
    assert box["width"] < 40
    assert box["height"] < 40
    attendu_titre = page.evaluate("() => t('exercices.points_faibles.reset_ligne')")
    assert attendu_titre == "Remettre cette ligne à zéro"
    assert btn.get_attribute("title") == attendu_titre


def test_texte_ligne_paragraphe_largeur_normale(wp_state):
    """À largeur normale, le texte de la ligne (coups + réussite) occupe
    l'essentiel de la largeur disponible et passe à la ligne normalement —
    jamais écrasé dans une colonne étroite, un mot par ligne (20-30 lignes
    de haut dans le rapport d'Alain avant correctif)."""
    page = wp_state
    _montrer_points_faibles(page, _DATA)

    span_box = _line_text_span(page).bounding_box()
    group_box = page.locator("#ex-wp-groups").bounding_box()
    assert span_box is not None and group_box is not None
    # Le texte reste sur quelques lignes (paragraphe), jamais des dizaines :
    # une ligne de texte à l'échelle de base (~14-18px) tient sous 24px, le
    # label long ci-dessus (~170 caractères) tient donc largement sous 5
    # lignes (120px) à 1400px de large.
    assert span_box["height"] < 120
    # Le texte occupe l'essentiel de la largeur disponible du panneau (pas
    # réduit à une colonne étroite par un bouton pleine largeur).
    assert span_box["width"] > group_box["width"] * 0.5


def test_texte_ligne_paragraphe_res_small(wp_state):
    """Palier res-small (< 1024px de largeur, docs/contexte/interface.md) :
    même garantie — texte toujours en paragraphe de quelques lignes, bouton
    toujours petit."""
    page = wp_state
    _montrer_points_faibles(page, _DATA)
    page.set_viewport_size(_VIEWPORT_RES_SMALL)
    page.wait_for_timeout(150)

    span_box = _line_text_span(page).bounding_box()
    btn_box = _line_reset_button(page).bounding_box()
    assert span_box is not None and btn_box is not None
    assert span_box["height"] < 150
    assert btn_box["width"] < 40
    # Aucun débordement horizontal du panneau.
    assert page.locator("#ex-wp-groups").bounding_box()["width"] <= _VIEWPORT_RES_SMALL["width"]


def test_erreur_depliable_reste_en_dessous_inchangee(wp_state):
    """Les erreurs dépliables (▸/▾) restent en dessous du texte de ligne,
    inchangées par ce correctif de mise en page (comportement #448)."""
    page = wp_state
    _montrer_points_faibles(page, _DATA)

    err_row = page.locator(".ex-wp-err-row").first
    assert page.locator(".ex-wp-err-board").count() == 0
    err_row.click()
    board = page.locator(".ex-wp-err-board").first
    assert board.locator("svg").count() == 1
    assert board.is_visible()
    # La miniature apparaît bien SOUS le texte de la ligne, jamais au-dessus.
    text_box = _line_text_span(page).bounding_box()
    board_box = board.bounding_box()
    assert board_box["y"] > text_box["y"]
    err_row.click()
    assert board.is_hidden()


def test_clic_bouton_ligne_declenche_reset_sans_effet_de_bord(wp_state):
    """Le clic sur le bouton 🗑 déclenche toujours exResetLineConfirm avec la
    bonne source/label (comportement inchangé par le correctif de style)."""
    page = wp_state
    _montrer_points_faibles(page, _DATA)
    page.evaluate(
        """() => {
            window.__t453_calls = [];
            window.__t453_orig = exResetLineConfirm;
            exResetLineConfirm = (source, label) => window.__t453_calls.push([source, label]);
        }"""
    )
    _line_reset_button(page).click()
    recorded = page.evaluate("() => window.__t453_calls")
    page.evaluate(
        "() => { exResetLineConfirm = window.__t453_orig; "
        "delete window.__t453_orig; delete window.__t453_calls; }"
    )
    assert recorded == [["ratee.pgn", _LABEL_LONG]]


def test_bouton_retour_ecran_largeur_bornee(wp_state):
    """Point 2 de l'issue — vérifier le reste de l'écran : le bouton
    « ← Retour » de l'en-tête (même rangée flex à largeur définie) avait le
    même défaut que le bouton de ligne ; il doit lui aussi rester borné,
    jamais pleine largeur."""
    page = wp_state
    _montrer_points_faibles(page, _DATA)
    header_box = page.locator("#screen-ex-weakpoints > div").first.bounding_box()
    btn_box = _retour_button(page).bounding_box()
    assert header_box is not None and btn_box is not None
    assert btn_box["width"] < header_box["width"] * 0.3
