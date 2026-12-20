"""
nicsoft/tests/e2e/test_issue447_meslignes_header_bilan_e2e.py — AlChess

Issue #447 : dans Exercices > Ouvertures > ★ Mes lignes, le bouton 📋
« Copier le bilan » d'un en-tête de groupe (introduit par #442,
exRenderMesLignes()/app.js) héritait de la classe `.btn` (main.css,
`display:block; width:100%`) sans override de largeur — dans l'en-tête en
`display:flex`, il s'étirait donc sur toute la largeur restante au lieu de
rester une petite icône, repoussant le nom du groupe dans une colonne
étroite où il se coupait mot par mot.

Couvre :
  - le bouton de copie reste une petite icône (largeur bornée, pas étirée
    sur toute la largeur du conteneur) ;
  - le nom du groupe (+ nombre de lignes) tient sur une seule ligne à
    largeur normale (1400x900, viewport par défaut e2e) — jamais coupé mot
    par mot sur plusieurs lignes ;
  - même vérification au palier res-small (< 1024px de largeur,
    docs/contexte/interface.md) ;
  - le clic sur le bouton déclenche toujours exCopyGroupBilan (comportement
    inchangé), sans replier le groupe (stopPropagation toujours en place).

La page/session socket.io est partagée par toute la suite e2e (conftest.py)
: on restaure le viewport par défaut et on revient au menu (onglet Blancs)
avant de rendre la main, pour ne jamais affecter les tests suivants.

Lancer : pytest nicsoft/tests/e2e/test_issue447_meslignes_header_bilan_e2e.py -v
"""
import pytest

pytestmark = pytest.mark.slow

_VIEWPORT_DEFAUT = {"width": 1400, "height": 900}
_VIEWPORT_RES_SMALL = {"width": 800, "height": 900}

GROUP_ID = "drill-group-Slave_Defense_Prepa_3_Cxd5_Variante_Tres_Longue"


def _lignes_test():
    """Un groupe au nom volontairement long (évoque le cas rapporté par
    Alain : « SLAVE / PRÉPA / 3.CXD5 / (9 / LIGNES) ») — jamais les vraies
    lignes de l'utilisateur. Nom restreint à l'ASCII pour que GROUP_ID
    (slug de _exGroupSlug) reste prévisible ici — l'échappement/les
    caractères piégés sont déjà couverts par test_issue439."""
    nom = "Slave Defense Prepa 3.Cxd5 Variante Tres Longue"
    return [
        {"id": "t447-a1", "nom": nom, "line": ["d2d4", "d7d5"], "init": [], "desc": "A1"},
        {"id": "t447-a2", "nom": nom, "line": ["d2d4", "g8f6"], "init": [], "desc": "A2"},
    ]


def go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def go_exercices_mes_lignes(page):
    go_menu(page)
    page.locator("#wrap-ouvertures button").click()
    page.wait_for_selector("#screen-ouvertures", state="visible", timeout=5000)
    page.locator(".outil-card-clickable[data-mode=\"exercices\"]").click()
    page.wait_for_selector("#screen-exercices", state="visible", timeout=5000)
    page.locator("#ex-tab-mes-lignes").click()
    page.wait_for_selector("#ex-drill-bar", state="visible", timeout=5000)


def _reset_collapse_state(page):
    page.evaluate(
        "() => { localStorage.removeItem('niclink_ex_meslignes_collapsed'); "
        "_exMeslCollapsed = {}; }"
    )


def _injecter(page):
    page.evaluate("(l) => exRenderMesLignes(l)", _lignes_test())


@pytest.fixture
def at_meslignes(page):
    page.set_viewport_size(_VIEWPORT_DEFAUT)
    go_exercices_mes_lignes(page)
    _reset_collapse_state(page)
    _injecter(page)
    yield page
    _reset_collapse_state(page)
    page.set_viewport_size(_VIEWPORT_DEFAUT)
    # _exTab reste "mes-lignes" sinon (variable globale app.js jamais
    # réinitialisée entre tests) — même garde que test_issue439.
    page.locator("#ex-tab-white").click()
    go_menu(page)


def _group_header(page):
    """L'en-tête de groupe = parent direct de la case à cocher du groupe."""
    return page.locator(f"#{GROUP_ID}").locator("xpath=..")


def _copy_button(page):
    return _group_header(page).locator("button")


def _group_name_span(page):
    """Le <span> portant le nom du groupe + le nombre de lignes (premier
    enfant du bloc flex qui suit la flèche de repli — voir
    exRenderMesLignes/app.js)."""
    return _group_header(page).locator(f"#{GROUP_ID}-arrow + span > span").first


def test_bouton_copie_largeur_bornee(at_meslignes):
    """Le bouton 📋 reste une petite icône : sa largeur ne s'étire jamais
    sur le reste de l'en-tête (régression #442 : `.btn` imposait
    `width:100%` dans le conteneur flex)."""
    page = at_meslignes
    header_box = _group_header(page).bounding_box()
    btn_box = _copy_button(page).bounding_box()
    assert header_box and btn_box
    # Une icône de la taille du texte de l'en-tête tient largement sous
    # 2.5rem (40px à 16px/rem) — très loin de la largeur de l'en-tête.
    assert btn_box["width"] < 40
    assert btn_box["width"] < header_box["width"] * 0.15


def test_nom_groupe_une_seule_ligne_largeur_normale(at_meslignes):
    """À largeur normale (viewport par défaut), le nom du groupe + son
    nombre de lignes tiennent sur une seule ligne — jamais coupés mot par
    mot sur plusieurs lignes, même avec un nom de groupe long."""
    page = at_meslignes
    name_box = _group_name_span(page).bounding_box()
    assert name_box is not None
    # Une ligne de texte à l'échelle de base de l'app (~14-16px) tient
    # largement sous 30px de haut ; plusieurs lignes dépasseraient nettement.
    assert name_box["height"] < 30
    # Le nom complet reste lisible dans le texte de l'en-tête (jamais tronqué
    # au point de disparaître du DOM).
    assert "Slave" in _group_header(page).text_content()


def test_res_small_bouton_et_nom_toujours_corrects(at_meslignes):
    """Palier res-small (< 1024px de largeur, docs/contexte/interface.md) :
    même garantie — bouton toujours petit, nom toujours sur une seule
    ligne (le résumé de stats, lui, peut passer dessous)."""
    page = at_meslignes
    page.set_viewport_size(_VIEWPORT_RES_SMALL)
    page.wait_for_timeout(150)  # laisse le resize/_updateResClass s'appliquer

    header_box = _group_header(page).bounding_box()
    btn_box = _copy_button(page).bounding_box()
    name_box = _group_name_span(page).bounding_box()
    assert header_box and btn_box and name_box
    assert btn_box["width"] < 40
    assert name_box["height"] < 30
    # Le bouton reste visible, aucun débordement horizontal du panneau.
    assert page.locator("#ex-ouvertures-list").bounding_box()["width"] <= _VIEWPORT_RES_SMALL["width"]


def test_clic_bouton_copie_sans_replier_le_groupe(at_meslignes):
    """Le clic sur le bouton de copie déclenche toujours
    exCopyGroupBilan(groupId) et ne replie jamais le groupe (stopPropagation
    toujours en place, comportement inchangé par le correctif de style)."""
    page = at_meslignes
    calls = page.evaluate(
        f"""() => {{
            window.__t447_calls = [];
            window.__t447_orig = exCopyGroupBilan;
            exCopyGroupBilan = (id) => window.__t447_calls.push(id);
            return true;
        }}"""
    )
    assert calls is True
    _copy_button(page).click()
    recorded = page.evaluate("() => window.__t447_calls")
    page.evaluate("() => { exCopyGroupBilan = window.__t447_orig; delete window.__t447_orig; delete window.__t447_calls; }")
    assert recorded == [GROUP_ID]
    # Le groupe reste déplié : le clic n'a pas atteint le handler de repli
    # de l'en-tête (event.stopPropagation() dans l'attribut onclick inline).
    assert page.locator(f"#{GROUP_ID}-cards").is_visible()
