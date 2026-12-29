"""
nicsoft/tests/e2e/test_issue536_menu_exercices_hover_desc_e2e.py — AlChess

Issue #536 : depuis la #535, les infobulles (.menu-btn-desc) de la colonne
du milieu (Laboratoire, Finales, Ouvertures) étaient affichées en
PERMANENCE, en flux sous chaque bouton — colonne bien plus chargée/haute
que les deux autres. Corrigé en reprenant le comportement au survol des
deux autres colonnes (`opacity`/`pointer-events` de la règle de base,
`.menu-btn-wrap:hover .menu-btn-desc`), mais positionnée SOUS le bouton
(jamais à gauche/droite, chevaucherait la colonne voisine) : elle recouvre
alors la carte suivante sans jamais déplacer quoi que ce soit.

Mesuré par Alain dans un vrai navigateur à 1912×958, 2490×1290, 1805×923 et
1366×768, en français ET en allemand (voir rapport de clôture) : aucun
déplacement, infobulle visible seulement au survol, clic non gêné sur le
bouton survolé ni sur la case de la carte recouverte. Le comportement en
fenêtre étroite (`res-small`, une seule colonne) reste inchangé — l'infobulle
y était déjà forcée TOUJOURS visible avant cette issue (opacity/pointer-events
non repris de la règle de base) : volontairement préservé par une règle
dédiée `.res-small .menu-col-exercices .menu-btn-desc` dans main.css.
"""
import pytest

pytestmark = pytest.mark.slow

_VIEWPORT_DEFAUT = {"width": 1400, "height": 900}
_RESOLUTIONS = [
    (1912, 958),
    (2490, 1290),
    (1805, 923),
    (1366, 768),
]
_LANGUES = ["fr", "de"]

_WRAPS = ["wrap-labo", "wrap-finales", "wrap-ouvertures"]
_DESCS = ["desc-labo", "desc-finales", "desc-ouvertures"]


@pytest.fixture
def menu_state(at_menu):
    page = at_menu
    page.evaluate("async () => { window.i18nReady = i18n.load('fr'); await window.i18nReady; }")
    yield page
    page.mouse.move(5, 5)
    page.evaluate("async () => { window.i18nReady = i18n.load('fr'); await window.i18nReady; }")
    page.set_viewport_size(_VIEWPORT_DEFAUT)


def _opacity(page, desc_id):
    return float(page.evaluate(
        "(id) => getComputedStyle(document.getElementById(id)).opacity", desc_id
    ))


def _wrap_rects(page):
    return page.evaluate(
        """(ids) => ids.map(id => {
             const r = document.getElementById(id).getBoundingClientRect();
             return {x: r.x, y: r.y, width: r.width, height: r.height};
           })""",
        _WRAPS,
    )


@pytest.mark.parametrize("largeur,hauteur", _RESOLUTIONS)
@pytest.mark.parametrize("langue", _LANGUES)
def test_infobulle_seulement_au_survol_sans_deplacement(menu_state, largeur, hauteur, langue):
    page = menu_state
    page.set_viewport_size({"width": largeur, "height": hauteur})
    page.evaluate("async (l) => { window.i18nReady = i18n.load(l); await window.i18nReady; }", langue)
    page.mouse.move(5, 5)
    page.wait_for_timeout(250)

    res_small = page.evaluate("document.documentElement.classList.contains('res-small')")
    assert not res_small, f"résolution {largeur}x{hauteur} inattendue en res-small"

    for desc_id in _DESCS:
        assert _opacity(page, desc_id) == 0, (
            f"{desc_id} visible sans survol ({langue}, {largeur}x{hauteur})"
        )

    rects_avant = _wrap_rects(page)

    for wrap_id, desc_id in zip(_WRAPS, _DESCS):
        page.hover(f"#{wrap_id} .menu-card-head")
        page.wait_for_timeout(250)
        assert _opacity(page, desc_id) == 1, (
            f"{desc_id} non visible au survol ({langue}, {largeur}x{hauteur})"
        )
        rects_apres = _wrap_rects(page)
        for before, after in zip(rects_avant, rects_apres):
            for cle in ("x", "y", "width", "height"):
                assert abs(before[cle] - after[cle]) <= 0.5, (
                    f"une carte de la colonne Exercices a bougé au survol de "
                    f"#{wrap_id} ({langue}, {largeur}x{hauteur}, {cle})"
                )
        desc_rect = page.evaluate(
            "(id) => { const r = document.getElementById(id).getBoundingClientRect(); "
            "return {top: r.top, left: r.left, width: r.width}; }",
            desc_id,
        )
        wrap_rect = page.evaluate(
            "(id) => { const r = document.getElementById(id).getBoundingClientRect(); "
            "return {bottom: r.bottom, left: r.left, width: r.width}; }",
            wrap_id,
        )
        assert desc_rect["top"] >= wrap_rect["bottom"] - 1, (
            f"{desc_id} ne commence pas sous sa carte ({langue}, {largeur}x{hauteur})"
        )
        page.mouse.move(5, 5)
        page.wait_for_timeout(250)
        assert _opacity(page, desc_id) == 0, (
            f"{desc_id} reste visible après avoir quitté le survol ({langue}, {largeur}x{hauteur})"
        )


@pytest.mark.parametrize("largeur,hauteur", _RESOLUTIONS)
def test_infobulle_ne_gene_pas_le_clic(menu_state, largeur, hauteur):
    """Le survol de "Laboratoire" affiche son infobulle par-dessus la carte
    "Finales" qui suit — ni le clic sur "Finales" (bouton survolé suivant),
    ni le clic sur la case "Mode virtuel" d'"Ouvertures" (recouverte par
    l'infobulle de "Finales" une fois celle-ci survolée) ne doivent être
    interceptés (`pointer-events: none` sur l'infobulle)."""
    page = menu_state
    page.set_viewport_size({"width": largeur, "height": hauteur})
    page.mouse.move(5, 5)
    page.wait_for_timeout(250)

    # Vérifié par elementFromPoint (jamais par un vrai clic qui lancerait le
    # mode Finales, donc potentiellement un vrai moteur Stockfish — interdit
    # dans les tests).
    page.hover("#wrap-labo .menu-card-head")
    page.wait_for_timeout(250)
    tete_atteignable = page.evaluate(
        """() => {
          const head = document.querySelector('#wrap-finales .menu-card-head');
          const r = head.getBoundingClientRect();
          const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
          return el === head || head.contains(el);
        }"""
    )
    assert tete_atteignable, (
        f"le bouton 'Finales' est recouvert par l'infobulle de Laboratoire "
        f"({largeur}x{hauteur})"
    )

    page.mouse.move(5, 5)
    page.wait_for_timeout(250)
    page.hover("#wrap-finales .menu-card-head")
    page.wait_for_timeout(250)
    label_atteignable = page.evaluate(
        """() => {
          const label = document.querySelector('#wrap-ouvertures .menu-card-chk-label');
          const r = label.getBoundingClientRect();
          const el = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
          return el === label || label.contains(el);
        }"""
    )
    assert label_atteignable, (
        f"la case 'Mode virtuel' d'Ouvertures est recouverte par l'infobulle "
        f"de Finales ({largeur}x{hauteur})"
    )


def test_fenetre_etroite_comportement_inchange(menu_state):
    """res-small (< 1024px) : l'infobulle de la colonne Exercices reste
    TOUJOURS visible (comportement d'avant la #536, volontairement
    inchangé ici — seule la disposition large était en cause)."""
    page = menu_state
    page.set_viewport_size({"width": 900, "height": 700})
    page.wait_for_timeout(250)
    res_small = page.evaluate("document.documentElement.classList.contains('res-small')")
    assert res_small, "900px de large doit basculer en res-small"

    for desc_id in _DESCS:
        assert _opacity(page, desc_id) == 1, (
            f"{desc_id} devrait rester toujours visible en res-small (sans survol)"
        )
        position = page.evaluate(
            "(id) => getComputedStyle(document.getElementById(id)).position", desc_id
        )
        assert position == "static", f"{desc_id} devrait rester en flux (static) en res-small"
