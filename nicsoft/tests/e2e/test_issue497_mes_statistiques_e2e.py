"""
nicsoft/tests/e2e/test_issue497_mes_statistiques_e2e.py — AlChess

Issue #497, 3 points côté client (JS pur, voir aussi
test_issue497_exercices_liste_refresh.py pour les 2 causes serveur — le
retour à la liste et la remise à zéro ne la rafraîchissaient jamais) :

  (1) renommage de l'écran et de son bouton, « Mes points faibles » →
      « Mes statistiques » (fr/en/de) — seuls les textes visibles et
      l'icône (📉 → 📊) changent, clés i18n et id DOM inchangés ;
  (2) contraste des 3 boutons de remise à zéro (« Tout remettre à zéro »,
      « Remettre ce groupe à zéro », corbeille 🗑 par ligne) — texte noir
      sur fond brun foncé #5a2a2a avant correctif, désormais blanc ;
  (3) `exRenderMesLignes` reconstruit tout le DOM de la liste à chaque
      appel (retour d'un Drill, remise à zéro) : les cases cochées, l'état
      "partiellement coché" des groupes, le compteur "N / M" et le
      défilement (de la PAGE : #screen-exercices porte bien
      `overflow-y:auto`, mais `body` n'ayant qu'un `min-height:100vh`
      jamais borné, aucune barre de défilement interne ne se crée en
      pratique) doivent survivre à cette reconstruction.

Page/session socket.io PARTAGÉES avec les autres fichiers e2e (fixture
`at_menu`, voir conftest.py) : écran Exercices atteint en simulant
directement l'évènement socket "app_state" avec des lignes personnelles
FACTICES (jamais le vrai mes_lignes.json de l'utilisateur). État de base
restauré en fin de test (onglet Blancs, groupes dépliés, écran menu).
"""
import re

import pytest

pytestmark = pytest.mark.slow

# Assez de lignes pour que la page dépasse la hauteur du viewport de test
# (900px) et puisse réellement défiler (test de conservation du scroll).
_LIGNES_GROUPE_A = [
    {
        "id": f"a{i}", "nom": "Groupe A", "eco": "", "desc": "",
        "init": [], "line": ["d2d4", "d7d5"], "camp_suggere": "white", "source": f"a{i}.pgn",
    }
    for i in range(1, 15)
]
_LIGNES_GROUPE_B = [
    {
        "id": f"b{i}", "nom": "Groupe B", "eco": "", "desc": "",
        "init": [], "line": ["e2e4", "e7e5"], "camp_suggere": "white", "source": f"b{i}.pgn",
    }
    for i in range(1, 15)
]
_LIGNES = _LIGNES_GROUPE_A + _LIGNES_GROUPE_B


def _declencher_evenement_socket_client(page, event, data):
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


def _montrer_mes_lignes(page, ligne_stats=None):
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "exercices", "ouvertures": [], "mes_lignes": _LIGNES,
        "ligne_stats": ligne_stats or {},
        "drill_prioritize_missed": False, "drill_prioritize_new": False,
    })
    page.wait_for_selector("#screen-exercices", state="visible", timeout=5000)
    page.evaluate("() => exSelectTab('mes-lignes')")
    page.wait_for_selector(".ex-drill-check", state="visible", timeout=5000)


def _retour_menu(page):
    page.evaluate("() => exSelectTab('white')")
    page.evaluate("() => { _exMeslCollapsed = {}; localStorage.removeItem('niclink_ex_meslignes_collapsed'); }")
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


@pytest.fixture
def mes_lignes_state(at_menu):
    page = at_menu
    page.evaluate("() => i18n.load('fr')")
    _montrer_mes_lignes(page)
    yield page
    _retour_menu(page)
    page.evaluate("() => i18n.load('fr')")


# ── Renommage « Mes points faibles » → « Mes statistiques » (point 4) ──────

def test_bouton_et_titre_renommes_mes_statistiques(mes_lignes_state):
    page = mes_lignes_state
    attendu_btn = page.evaluate("() => t('exercices.points_faibles.btn')")
    assert attendu_btn == "📊 Mes statistiques"
    bouton = page.locator('[onclick="exOpenWeakpoints()"]')
    assert bouton.inner_text().strip() == attendu_btn

    page.evaluate("() => exOpenWeakpoints()")
    page.wait_for_selector("#screen-ex-weakpoints", state="visible", timeout=5000)
    try:
        attendu_titre = page.evaluate("() => t('exercices.points_faibles.titre')")
        assert attendu_titre == "Mes statistiques"
        titre_affiche = page.locator("#screen-ex-weakpoints .ex-titre").inner_text()
        assert titre_affiche == attendu_titre
        # Ancien nom/icône entièrement disparus de l'écran.
        assert "points faibles" not in page.locator("#screen-ex-weakpoints").inner_text().lower()
        assert "📉" not in page.locator("#screen-exercices").inner_text()
    finally:
        page.evaluate("() => exCloseWeakpoints()")


# ── Contraste des 3 boutons de remise à zéro (point 5) ──────────────────────

def _luminance(channel):
    c = channel / 255
    c = c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return c


def _contraste(rgb_fg, rgb_bg):
    l1 = 0.2126 * _luminance(rgb_fg[0]) + 0.7152 * _luminance(rgb_fg[1]) + 0.0722 * _luminance(rgb_fg[2])
    l2 = 0.2126 * _luminance(rgb_bg[0]) + 0.7152 * _luminance(rgb_bg[1]) + 0.0722 * _luminance(rgb_bg[2])
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def _rgb(css_rgb):
    m = re.match(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", css_rgb)
    assert m, f"couleur CSS inattendue : {css_rgb}"
    return tuple(int(x) for x in m.groups())


_BILAN_UNE_LIGNE_CONTRASTE = {
    "reset_at": None,
    "groups": [
        {
            "nom": "Groupe contraste",
            "line_keys": ["contraste.pgn"],
            "played": 2, "flawless": 1, "avg_duration_sec": 10.0, "last_played": None,
            "lines": [
                {"source": "contraste.pgn", "label": "1.d4 d5", "played": 2, "flawless": 1, "top_errors": []},
            ],
        },
    ],
    "clipboard_text": "...",
}


def test_contraste_des_3_boutons_de_remise_a_zero(mes_lignes_state):
    page = mes_lignes_state
    page.evaluate("() => exOpenWeakpoints()")
    page.wait_for_selector("#screen-ex-weakpoints", state="visible", timeout=5000)
    try:
        page.evaluate(
            "(data) => exRenderBilan(data)",
            _BILAN_UNE_LIGNE_CONTRASTE,
        )
        attendu_tout = page.evaluate("() => t('exercices.points_faibles.reset_tout')")
        attendu_groupe = page.evaluate("() => t('exercices.points_faibles.reset_groupe')")
        selecteurs = [
            f'button:has-text("{attendu_tout}")',
            f'#ex-wp-groups button:has-text("{attendu_groupe}")',
            '#ex-wp-groups button[title]:has-text("🗑")',
        ]
        for sel in selecteurs:
            bouton = page.locator(sel).first
            assert bouton.count() >= 1, f"bouton introuvable : {sel}"
            style = bouton.evaluate(
                "(el) => { const s = getComputedStyle(el); return [s.color, s.backgroundColor]; }"
            )
            couleur_texte, couleur_fond = _rgb(style[0]), _rgb(style[1])
            ratio = _contraste(couleur_texte, couleur_fond)
            assert ratio >= 4.5, f"{sel} : contraste {ratio:.2f} < 4.5 ({style})"
    finally:
        page.evaluate("() => exCloseWeakpoints()")


# ── Sélection/défilement conservés à travers un rafraîchissement de liste
#    (point 3 — retour d'un Drill ou remise à zéro) ─────────────────────────

def test_cases_cochees_et_groupe_partiel_conserves_apres_rafraichissement(mes_lignes_state):
    page = mes_lignes_state
    # Coche 2 lignes sur 6 du groupe A (partiellement coché) et 1 ligne du B.
    page.evaluate(
        """() => {
            const checks = document.querySelectorAll('.ex-drill-check[data-group^="drill-group-Groupe_A"]');
            checks[0].checked = true; checks[1].checked = true;
            checks[0].dispatchEvent(new Event('change'));
            checks[1].dispatchEvent(new Event('change'));
            const bChecks = document.querySelectorAll('.ex-drill-check[data-group^="drill-group-Groupe_B"]');
            bChecks[0].checked = true;
            bChecks[0].dispatchEvent(new Event('change'));
        }"""
    )
    compte_avant = page.evaluate("() => document.querySelectorAll('.ex-drill-check:checked').length")
    assert compte_avant == 3
    groupe_a_partiel = page.evaluate(
        "() => document.getElementById('drill-group-Groupe_A').indeterminate"
    )
    assert groupe_a_partiel is True

    # Simule le retour d'un Drill (issue #497) : l'app_state renvoyé porte
    # désormais des chiffres à jour (ligne_stats) — exRenderMesLignes est
    # appelée de nouveau avec un DOM entièrement neuf.
    _montrer_mes_lignes(page, ligne_stats={"a1.pgn": {
        "played": 3, "flawless": 1, "avg_duration_sec": 20.0, "last_played": None,
    }})

    compte_apres = page.evaluate("() => document.querySelectorAll('.ex-drill-check:checked').length")
    assert compte_apres == 3, "cases cochées perdues après reconstruction de la liste"
    assert page.locator('.ex-drill-check[data-id="a1"]').is_checked()
    assert page.locator('.ex-drill-check[data-id="a2"]').is_checked()
    assert page.locator('.ex-drill-check[data-id="b1"]').is_checked()
    assert not page.locator('.ex-drill-check[data-id="a3"]').is_checked()

    groupe_a_partiel_apres = page.evaluate(
        "() => document.getElementById('drill-group-Groupe_A').indeterminate"
    )
    assert groupe_a_partiel_apres is True

    compteur = page.locator("#ex-drill-count").inner_text()
    attendu = page.evaluate(f"() => t('exercices.drill_selection', {{sel: 3, total: {len(_LIGNES)}}})")
    assert compteur == attendu

    # Les chiffres à jour sont bien repris (preuve que ce n'est pas l'ancien
    # DOM conservé tel quel, mais une vraie reconstruction avec les
    # nouvelles stats).
    texte_carte_a1 = page.evaluate(
        "() => document.querySelector('.ex-drill-check[data-id=\"a1\"]').closest('div').parentElement.textContent"
    )
    attendu_stats = page.evaluate(
        "() => t('exercices.carte.stats', {played: 3, flawless: 1, duree: _exFormatDuree(20.0)})"
    )
    assert attendu_stats in texte_carte_a1


def test_defilement_de_la_page_conserve_apres_un_aller_retour_drill(mes_lignes_state):
    """La page (window), pas un conteneur interne, défile réellement ici :
    #screen-exercices porte bien overflow-y:auto (main.css) mais `body` n'a
    qu'un min-height:100vh (jamais borné) — sans ancêtre à hauteur fixe,
    aucune barre de défilement interne ne se crée en pratique.

    Capturer le défilement DANS exRenderMesLignes (au moment de la
    reconstruction) serait trop tard : le vrai aller-retour par un Drill
    cache #screen-exercices (display:none) pendant toute la session, ce qui
    fait déjà redescendre window.scrollY bien avant le retour — simulé ici
    en passant par le vrai état intermédiaire "exercice_running"."""
    page = mes_lignes_state
    page.evaluate("() => window.scrollTo(0, 150)")
    scroll_avant = page.evaluate("() => window.scrollY")
    assert scroll_avant > 0, "le test suppose une liste assez longue pour défiler"

    # _exSavedScrollY n'est mis à jour qu'au signal "scroll" du navigateur,
    # un court instant après scrollTo (jamais synchrone) : attendre cette
    # mémorisation avant de masquer l'écran, sinon ce masquage arrive avant
    # le signal et rien n'est mémorisé (défaut du test, pas de l'appli).
    page.wait_for_function("(y) => _exSavedScrollY === y", arg=scroll_avant, timeout=5000)

    _declencher_evenement_socket_client(page, "app_state", {"state": "exercice_running"})
    page.wait_for_selector("#screen-exercices", state="hidden", timeout=5000)
    scroll_pendant_drill = page.evaluate("() => window.scrollY")
    assert scroll_pendant_drill < scroll_avant, (
        "le test suppose que masquer la longue liste fait redescendre le défilement "
        "(sinon il ne distingue pas l'ancien comportement du nouveau)"
    )

    _montrer_mes_lignes(page, ligne_stats={})

    scroll_apres = page.evaluate("() => window.scrollY")
    assert scroll_apres == scroll_avant
