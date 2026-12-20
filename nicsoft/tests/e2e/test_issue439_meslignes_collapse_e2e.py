"""
Tests e2e — Issue #439 : Exercices Ouvertures, onglet « ★ Mes lignes »,
pli/dépli des groupes d'ouverture.

Couvre :
  - pli/dépli au clic sur l'en-tête (ou la flèche) d'un groupe ;
  - la case à cocher du groupe ne replie/déplie jamais (actions séparées) ;
  - sur un groupe replié, la case à cocher du groupe fonctionne toujours
    (sélection pour le Drill), compteur et bouton Drill corrects ;
  - état plié/déplié retenu en changeant d'onglet et en revenant au menu
    (même page/session, voir ci-dessous) ;
  - état retenu après un "redémarrage" simulé : on relit localStorage dans
    une variable fraîche comme le ferait un tout nouveau chargement du
    script app.js, SANS recharger la page — un vrai page.reload()
    ouvrirait une nouvelle session socket.io, ce que l'issue interdit
    (« UNE page Playwright + UNE session socket.io ») ; cette relecture
    directe de localStorage exerce exactement le même mécanisme que
    l'initialisation réelle de _exMeslCollapsed au chargement du script ;
  - nouvelle ouverture jamais vue : dépliée par défaut ;
  - nom de groupe "piégé" (issu d'un PGN utilisateur) : toujours échappé à
    l'affichage, et la clé localStorage qui retient l'état plié/déplié
    reste un identifiant restreint à [a-zA-Z0-9_-] (issue #303).

Données injectées directement via exRenderMesLignes() côté page — jamais le
vrai data/mes_lignes.json de l'utilisateur (même copié/isolé par
conftest.py) : l'issue #439 demande explicitement des données propres aux
tests pour ce fichier.

Lancer : pytest nicsoft/tests/e2e/test_issue439_meslignes_collapse_e2e.py -v
"""
import re

import pytest

pytestmark = pytest.mark.slow

LS_KEY = "niclink_ex_meslignes_collapsed"

GROUP_A_ID = "drill-group-Groupe_Un"
GROUP_B_ID = "drill-group-Groupe_Deux"


def _lignes_test():
    """Deux groupes (2 lignes + 1 ligne) — jamais les vraies lignes d'Alain."""
    return [
        {"id": "t439-a1", "nom": "Groupe Un", "line": ["e2e4", "e7e5"], "init": [], "desc": "Ligne A1"},
        {"id": "t439-a2", "nom": "Groupe Un", "line": ["e2e4", "c7c5"], "init": [], "desc": "Ligne A2"},
        {"id": "t439-b1", "nom": "Groupe Deux", "line": ["d2d4", "d7d5"], "init": [], "desc": "Ligne B1"},
    ]


def go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def go_exercices_mes_lignes(page):
    """Menu → Ouvertures → carte Exercices → onglet ★ Mes lignes (même
    chemin que go_exercices() dans test_smoke_e2e.py, dupliqué ici pour ne
    pas coupler les deux fichiers de test)."""
    go_menu(page)
    page.locator("#wrap-ouvertures button").click()
    page.wait_for_selector("#screen-ouvertures", state="visible", timeout=5000)
    page.locator(".outil-card-clickable[data-mode=\"exercices\"]").click()
    page.wait_for_selector("#screen-exercices", state="visible", timeout=5000)
    page.locator("#ex-tab-mes-lignes").click()
    page.wait_for_selector("#ex-drill-bar", state="visible", timeout=5000)


def _reset_collapse_state(page):
    """Vide localStorage ET la variable JS en mémoire — jamais de fuite d'un
    test (ou d'une vraie session d'Alain, via un éventuel groupe de même
    nom) vers le suivant."""
    page.evaluate(f"() => {{ localStorage.removeItem('{LS_KEY}'); _exMeslCollapsed = {{}}; }}")


def _injecter(page, lignes=None):
    page.evaluate("(l) => exRenderMesLignes(l)", lignes if lignes is not None else _lignes_test())


def _simuler_redemarrage_et_rerender(page):
    """Simule un nouveau chargement du script (donc de la variable
    _exMeslCollapsed) sans recharger la page — voir docstring du module."""
    page.evaluate(
        f"() => {{ "
        f"_exMeslCollapsed = JSON.parse(localStorage.getItem('{LS_KEY}') || '{{}}') || {{}}; "
        f"exRenderMesLignes(_exMesLignes); "
        f"}}"
    )


@pytest.fixture
def at_meslignes(page):
    go_exercices_mes_lignes(page)
    _reset_collapse_state(page)
    _injecter(page)
    yield page
    _reset_collapse_state(page)
    # _exTab est une variable globale de app.js, jamais réinitialisée entre
    # tests : la laisser sur "mes-lignes" ferait réapparaître l'écran
    # Exercices (ex. depuis test_smoke_e2e.py, exécuté après ce fichier dans
    # la même session e2e) avec la barre Blancs/Noirs masquée et la barre
    # Drill affichée — un bouton "← Menu" resterait alors introuvable/caché
    # pour un test qui ne s'attend pas à l'onglet Mes lignes. Revenir sur
    # l'onglet "white" (état par défaut au tout premier chargement) avant de
    # regagner le menu restaure l'état de base, comme demandé par l'issue.
    page.locator("#ex-tab-white").click()
    go_menu(page)


# ── Pli/dépli de base ────────────────────────────────────────────────────────

def test_groupes_deplies_par_defaut(at_meslignes):
    """Première fois (aucun état mémorisé) : les deux groupes sont dépliés."""
    page = at_meslignes
    assert page.locator(f"#{GROUP_A_ID}-cards").is_visible()
    assert page.locator(f"#{GROUP_B_ID}-cards").is_visible()
    assert page.locator(f"#{GROUP_A_ID}-arrow").inner_text() == "▾"


def test_clic_fleche_replie_puis_deplie(at_meslignes):
    """Un clic sur la flèche replie le groupe ; un second clic le déplie."""
    page = at_meslignes
    page.locator(f"#{GROUP_A_ID}-arrow").click()
    assert not page.locator(f"#{GROUP_A_ID}-cards").is_visible()
    assert page.locator(f"#{GROUP_A_ID}-arrow").inner_text() == "▸"
    # L'autre groupe n'est pas affecté.
    assert page.locator(f"#{GROUP_B_ID}-cards").is_visible()

    page.locator(f"#{GROUP_A_ID}-arrow").click()
    assert page.locator(f"#{GROUP_A_ID}-cards").is_visible()
    assert page.locator(f"#{GROUP_A_ID}-arrow").inner_text() == "▾"


def test_clic_en_tete_replie_le_groupe(at_meslignes):
    """Un clic sur le nom du groupe (en-tête, hors case à cocher) replie
    aussi le groupe — pas seulement la flèche."""
    page = at_meslignes
    page.locator(f"#{GROUP_B_ID}-cards").wait_for(state="visible")
    # Le nom du groupe est le <span> en gras à côté de la flèche (voir
    # exRenderMesLignes) ; on cible l'en-tête lui-même par son enfant texte.
    page.locator(f"#{GROUP_B_ID}").locator("xpath=..").get_by_text("Groupe Deux", exact=False).first.click()
    assert not page.locator(f"#{GROUP_B_ID}-cards").is_visible()


# ── Séparation case à cocher / pli-dépli ────────────────────────────────────

def test_case_a_cocher_du_groupe_ne_replie_pas(at_meslignes):
    """Cocher la case du groupe sélectionne ses lignes mais ne replie/ne
    déplie jamais le groupe (actions séparées, demande explicite #439)."""
    page = at_meslignes
    assert page.locator(f"#{GROUP_A_ID}-cards").is_visible()
    page.locator(f"#{GROUP_A_ID}").check()
    assert page.locator(f"#{GROUP_A_ID}-cards").is_visible()
    assert page.locator(f"#{GROUP_A_ID}-arrow").inner_text() == "▾"
    checked = page.locator(f'.ex-drill-check[data-group="{GROUP_A_ID}"]:checked').count()
    assert checked == 2


def test_case_a_cocher_du_groupe_replie_fonctionne_sans_deplier(at_meslignes):
    """Sur un groupe REPLIÉ, cocher la case du groupe sélectionne quand même
    toutes ses lignes pour le Drill, sans le déplier — et le compteur +
    bouton Drill restent justes."""
    page = at_meslignes
    page.locator(f"#{GROUP_A_ID}-arrow").click()
    assert not page.locator(f"#{GROUP_A_ID}-cards").is_visible()

    page.locator(f"#{GROUP_A_ID}").check()
    # Toujours replié après la coche.
    assert not page.locator(f"#{GROUP_A_ID}-cards").is_visible()

    checked_a = page.locator(f'.ex-drill-check[data-group="{GROUP_A_ID}"]:checked').count()
    assert checked_a == 2  # les 2 lignes du groupe, même masquées

    sel = page.evaluate("document.querySelectorAll('.ex-drill-check:checked').length")
    total = page.evaluate("document.querySelectorAll('.ex-drill-check').length")
    assert (sel, total) == (2, 3)
    assert not page.locator("#ex-drill-btn").is_disabled()


# ── Persistance ──────────────────────────────────────────────────────────────

def test_etat_retenu_en_changeant_d_onglet(at_meslignes):
    """Replier un groupe, basculer vers l'onglet Blancs puis revenir sur
    Mes lignes : le groupe reste replié."""
    page = at_meslignes
    page.locator(f"#{GROUP_A_ID}-arrow").click()
    assert not page.locator(f"#{GROUP_A_ID}-cards").is_visible()

    page.locator("#ex-tab-white").click()
    page.locator("#ex-tab-mes-lignes").click()
    # state="attached" (pas "visible", défaut de wait_for_selector) : le
    # groupe DOIT rester masqué après le re-rendu, on attend juste que le
    # DOM soit reconstruit avant de vérifier.
    page.wait_for_selector(f"#{GROUP_A_ID}-cards", state="attached", timeout=5000)

    assert not page.locator(f"#{GROUP_A_ID}-cards").is_visible()
    assert page.locator(f"#{GROUP_A_ID}-arrow").inner_text() == "▸"
    assert page.locator(f"#{GROUP_B_ID}-cards").is_visible()


def test_etat_retenu_en_revenant_au_menu(at_meslignes):
    """Replier un groupe, revenir au menu, rouvrir Mes lignes (les données
    réelles du serveur réinjectées au passage sont immédiatement
    remplacées par le même jeu de test) : le groupe reste replié."""
    page = at_meslignes
    page.locator(f"#{GROUP_A_ID}-arrow").click()
    assert not page.locator(f"#{GROUP_A_ID}-cards").is_visible()

    go_menu(page)
    go_exercices_mes_lignes(page)
    _injecter(page)  # ré-injecte le même jeu de données (jamais celui du vrai serveur)

    assert not page.locator(f"#{GROUP_A_ID}-cards").is_visible()
    assert page.locator(f"#{GROUP_A_ID}-arrow").inner_text() == "▸"


def test_cle_localstorage_correcte_apres_repli(at_meslignes):
    """La clé localStorage ne retient que les groupes explicitement repliés,
    jamais les groupes dépliés par défaut."""
    page = at_meslignes
    page.locator(f"#{GROUP_B_ID}-arrow").click()
    stored = page.evaluate(f"() => JSON.parse(localStorage.getItem('{LS_KEY}') || '{{}}')")
    assert stored.get(GROUP_B_ID) is True
    assert not stored.get(GROUP_A_ID)


def test_etat_retenu_apres_redemarrage_simule(at_meslignes):
    """Après un "redémarrage" simulé (relecture de localStorage dans une
    variable fraîche, comme au tout premier chargement du script — voir
    docstring du module) : le groupe replié le reste, l'autre reste
    déplié."""
    page = at_meslignes
    page.locator(f"#{GROUP_B_ID}-arrow").click()
    assert not page.locator(f"#{GROUP_B_ID}-cards").is_visible()

    _simuler_redemarrage_et_rerender(page)

    assert not page.locator(f"#{GROUP_B_ID}-cards").is_visible()
    assert page.locator(f"#{GROUP_B_ID}-arrow").inner_text() == "▸"
    assert page.locator(f"#{GROUP_A_ID}-cards").is_visible()
    assert page.locator(f"#{GROUP_A_ID}-arrow").inner_text() == "▾"


def test_nouveau_groupe_importe_deplie_par_defaut(at_meslignes):
    """Un groupe jamais vu auparavant (nouvelle ouverture importée) reste
    déplié par défaut, même si un AUTRE groupe est replié et mémorisé."""
    page = at_meslignes
    page.locator(f"#{GROUP_A_ID}-arrow").click()
    assert not page.locator(f"#{GROUP_A_ID}-cards").is_visible()

    nouvelles_lignes = _lignes_test() + [
        {"id": "t439-c1", "nom": "Groupe Trois", "line": ["g1f3"], "init": [], "desc": "Ligne C1"},
    ]
    _injecter(page, nouvelles_lignes)

    assert not page.locator(f"#{GROUP_A_ID}-cards").is_visible()  # toujours mémorisé
    assert page.locator("#drill-group-Groupe_Trois-cards").is_visible()  # nouveau : déplié
    assert page.locator("#drill-group-Groupe_Trois-arrow").inner_text() == "▾"


# ── Échappement du nom de groupe (continuité issue #303) ────────────────────

def test_nom_groupe_piege_echappe_et_cle_saine(at_meslignes):
    """Un nom de groupe venu d'un PGN utilisateur, contenant des caractères
    d'injection HTML/JS, reste échappé à l'affichage et ne produit qu'une
    clé localStorage restreinte à [a-zA-Z0-9_-] — jamais de texte brut."""
    page = at_meslignes
    nom_piege = "<img src=x onerror=alert(1)>\"';alert(1);//"
    lignes = [
        {"id": "t439-x1", "nom": nom_piege, "line": ["e2e4"], "init": [], "desc": "Ligne piège"},
    ]
    _injecter(page, lignes)

    # Aucun élément <img> réellement créé : le nom est resté du texte, jamais du HTML.
    assert page.locator("#ex-ouvertures-list img").count() == 0

    group_check_id = page.evaluate(
        "() => document.querySelector('#ex-ouvertures-list .ex-drill-group-check').id"
    )
    assert re.fullmatch(r"drill-group-[A-Za-z0-9_-]+", group_check_id)

    # Le texte échappé reste lisible dans l'en-tête (textContent décode les
    # entités HTML, donc on retrouve bien le nom tel quel — sans qu'il ait
    # jamais été interprété comme balise).
    header_text = page.locator("#ex-ouvertures-list").first.text_content()
    assert nom_piege in header_text

    # Plier ce groupe : la clé mémorisée dans localStorage est le même
    # identifiant assaini, jamais le nom brut.
    page.locator(f"#{group_check_id}-arrow").click()
    stored_keys = page.evaluate(f"() => Object.keys(JSON.parse(localStorage.getItem('{LS_KEY}') || '{{}}'))")
    assert stored_keys == [group_check_id]
    for key in stored_keys:
        assert re.fullmatch(r"[A-Za-z0-9_-]+", key)
