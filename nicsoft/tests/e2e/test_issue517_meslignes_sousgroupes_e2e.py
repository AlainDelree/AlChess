"""
nicsoft/tests/e2e/test_issue517_meslignes_sousgroupes_e2e.py — AlChess

Issue #517 : Exercices > Ouvertures > ★ Mes lignes — ranger les lignes
d'un groupe en sous-groupes (un seul niveau, facultatif), bouton 📁
Ranger, affichage indenté avec case à cocher/repli propre, nom de ligne
(champ "titre") affiché partout où "Ligne N" l'était.

Données injectées directement via exRenderMesLignes() côté page — jamais
le vrai data/mes_lignes.json de l'utilisateur (même copié/isolé par
conftest.py), comme test_issue439_meslignes_collapse_e2e.py : un groupe de
29 lignes ("Préparation Aurélio", même taille que l'exemple réel de
l'issue) et un second groupe sans aucun sous-groupe ("Groupe Deux").

Le socket réel n'est jamais sollicité pour la persistance : "action"
exercice_sousgroupe_set est intercepté (socket.emit stubé, même procédé
que test_issue443_drill_priorite_e2e.py/test_issue441_drill_titre_bravo_e2e.py)
pour vérifier le PAYLOAD envoyé, puis la réponse serveur est simulée par un
nouvel appel direct à exRenderMesLignes() avec les lignes mises à jour —
la correction de sousgroupes.py / server.py (écriture réelle, validation,
fichier séparé, fichier abîmé, réimport, changement de groupe) est testée
sans navigateur dans nicsoft/tests/test_issue517_sousgroupes.py.

Partage la page/session socket.io avec le reste de la suite e2e
(conftest.py) — état de base restauré en fin de chaque test (onglet
Blancs, localStorage de pli/dépli nettoyé, retour au menu).

Lancer : pytest nicsoft/tests/e2e/test_issue517_meslignes_sousgroupes_e2e.py -v
"""
import pytest

pytestmark = pytest.mark.slow

GROUPE_PREPA = "Préparation Aurélio"
GROUPE_SIMPLE = "Groupe Deux"

_LS_COLLAPSED = "niclink_ex_meslignes_collapsed"
_LS_SUB_COLLAPSED = "niclink_ex_meslignes_sub_collapsed"


def _lignes_test(rangement=None):
    """29 lignes dans GROUPE_PREPA (même taille que l'exemple réel de
    l'issue) + 2 lignes dans GROUPE_SIMPLE, jamais rangé (second groupe
    "sans sous-groupe" demandé par le résultat attendu). rangement : dict
    id -> nom de sous-groupe (ou None), appliqué après coup — jamais les
    vraies lignes d'Alain."""
    rangement = rangement or {}
    lignes = []
    for i in range(29):
        entry = {
            "id": f"t517-a{i}", "nom": GROUPE_PREPA, "source": f"t517_a{i}.pgn",
            "line": ["e2e4", "e7e5", "g1f3", "b8c6"], "init": [],
            "desc": f"Ligne perso {i}", "sousgroupe": None,
        }
        if i == 0:
            entry["titre"] = "Slave d'échange"  # Partie D : nom de ligne
        lignes.append(entry)
    for i in range(2):
        lignes.append({
            "id": f"t517-b{i}", "nom": GROUPE_SIMPLE, "source": f"t517_b{i}.pgn",
            "line": ["d2d4", "d7d5"], "init": [], "desc": f"Ligne B{i}", "sousgroupe": None,
        })
    for l in lignes:
        if l["id"] in rangement:
            l["sousgroupe"] = rangement[l["id"]]
    return lignes


def go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def go_exercices_mes_lignes(page):
    go_menu(page)
    page.locator("#wrap-ouvertures button").click()
    page.wait_for_selector("#screen-ouvertures", state="visible", timeout=5000)
    page.locator('.outil-card-clickable[data-mode="exercices"]').click()
    page.wait_for_selector("#screen-exercices", state="visible", timeout=5000)
    page.locator("#ex-tab-mes-lignes").click()
    page.wait_for_selector("#ex-drill-bar", state="visible", timeout=5000)


def _reset_collapse_state(page):
    page.evaluate(
        f"() => {{ localStorage.removeItem('{_LS_COLLAPSED}'); "
        f"localStorage.removeItem('{_LS_SUB_COLLAPSED}'); "
        f"_exMeslCollapsed = {{}}; _exMeslSubCollapsed = {{}}; }}"
    )


def _injecter(page, lignes=None):
    page.evaluate("(l) => exRenderMesLignes(l)", lignes if lignes is not None else _lignes_test())


def _group_id(page, nom):
    return page.evaluate("(n) => _exGroupSlug(n)", nom)


def _check(page, lid):
    page.locator(f'.ex-drill-check[data-id="{lid}"]').check()


def _is_checked(page, lid):
    return page.locator(f'.ex-drill-check[data-id="{lid}"]').is_checked()


def _stub_emit_sousgroupe(page):
    page.evaluate(
        "() => { window.__origEmit517 = socket.emit; window.__captured517 = null; "
        "socket.emit = function(name, data) { "
        "if (name === 'exercice_sousgroupe_set') { window.__captured517 = data; return; } "
        "return window.__origEmit517.apply(socket, arguments); }; }"
    )


def _unstub_emit(page):
    page.evaluate("() => { socket.emit = window.__origEmit517; }")


def _captured(page):
    return page.evaluate("() => window.__captured517")


@pytest.fixture
def at_meslignes(page):
    go_exercices_mes_lignes(page)
    _reset_collapse_state(page)
    _injecter(page)
    yield page
    _reset_collapse_state(page)
    page.locator("#ex-tab-white").click()
    go_menu(page)


# ── Point 3 : groupe sans sous-groupe affiché exactement comme avant ────────

def test_groupe_sans_sousgroupe_affiche_a_plat(at_meslignes):
    page = at_meslignes
    group_id = _group_id(page, GROUPE_PREPA)
    assert page.locator(f"#{group_id}-cards .ex-drill-check").count() == 29
    assert page.locator(f"#{group_id}-cards .ex-drill-sub-check").count() == 0
    non_rangees = page.evaluate("() => t('exercices.sousgroupe.non_rangees')")
    assert non_rangees
    assert non_rangees not in page.locator(f"#{group_id}-cards").inner_text()


def test_groupe_deux_jamais_touche(at_meslignes):
    page = at_meslignes
    group_id = _group_id(page, GROUPE_SIMPLE)
    assert page.locator(f"#{group_id}-cards .ex-drill-check").count() == 2
    assert page.locator(f"#{group_id}-cards .ex-drill-sub-check").count() == 0


# ── Point 1 : bouton "Ranger" actif seulement si même groupe, au moins 1 ───

def test_ranger_desactive_sans_selection(at_meslignes):
    page = at_meslignes
    btn = page.locator("#ex-drill-ranger-btn")
    assert btn.is_disabled()
    assert btn.get_attribute("title") == page.evaluate("() => t('exercices.ranger.raison_aucune')")


def test_ranger_desactive_groupes_differents(at_meslignes):
    page = at_meslignes
    _check(page, "t517-a0")
    _check(page, "t517-b0")
    btn = page.locator("#ex-drill-ranger-btn")
    assert btn.is_disabled()
    assert btn.get_attribute("title") == page.evaluate("() => t('exercices.ranger.raison_groupes_differents')")


def test_ranger_actif_meme_groupe(at_meslignes):
    page = at_meslignes
    _check(page, "t517-a0")
    _check(page, "t517-a1")
    assert not page.locator("#ex-drill-ranger-btn").is_disabled()


# ── Point 2 : panneau — nom libre, Entrée valide, décoche après coup ───────

def test_ranger_panel_curseur_dans_le_champ(at_meslignes):
    page = at_meslignes
    _check(page, "t517-a0")
    page.locator("#ex-drill-ranger-btn").click()
    page.wait_for_selector("#ex-ranger-overlay.open", state="visible", timeout=5000)
    page.wait_for_function("() => document.activeElement && document.activeElement.id === 'ex-ranger-input'")
    page.locator("#ex-ranger-cancel-btn").click()
    page.wait_for_selector("#ex-ranger-overlay", state="hidden", timeout=5000)


def test_ranger_annuler_ne_decoche_pas(at_meslignes):
    page = at_meslignes
    _check(page, "t517-a0")
    page.locator("#ex-drill-ranger-btn").click()
    page.wait_for_selector("#ex-ranger-overlay.open", state="visible", timeout=5000)
    page.locator("#ex-ranger-cancel-btn").click()
    page.wait_for_selector("#ex-ranger-overlay", state="hidden", timeout=5000)
    assert _is_checked(page, "t517-a0")


def test_ranger_valide_nouveau_sousgroupe_envoie_payload_et_decoche(at_meslignes):
    page = at_meslignes
    for lid in ("t517-a0", "t517-a1", "t517-a2"):
        _check(page, lid)
    _stub_emit_sousgroupe(page)
    page.locator("#ex-drill-ranger-btn").click()
    page.wait_for_selector("#ex-ranger-overlay.open", state="visible", timeout=5000)
    page.locator("#ex-ranger-input").fill("Lot 1")
    page.locator("#ex-ranger-input").press("Enter")
    page.wait_for_selector("#ex-ranger-overlay", state="hidden", timeout=5000)
    payload = _captured(page)
    _unstub_emit(page)
    assert payload == {
        "ligne_ids": ["t517-a0", "t517-a1", "t517-a2"], "sousgroupe": "Lot 1",
    }
    # Point 2 : décochées pour enchaîner avec le lot suivant.
    for lid in ("t517-a0", "t517-a1", "t517-a2"):
        assert not _is_checked(page, lid)


def test_ranger_rien_envoye_si_nom_vide(at_meslignes):
    page = at_meslignes
    _check(page, "t517-a0")
    _stub_emit_sousgroupe(page)
    page.locator("#ex-drill-ranger-btn").click()
    page.wait_for_selector("#ex-ranger-overlay.open", state="visible", timeout=5000)
    page.locator("#ex-ranger-input").fill("   ")
    page.locator("#ex-ranger-input").press("Enter")
    assert page.locator("#ex-ranger-overlay").get_attribute("class") == "pe-overlay open"
    assert _captured(page) is None
    _unstub_emit(page)
    page.locator("#ex-ranger-cancel-btn").click()


# ── Rendu après rangement (réponse serveur simulée) ─────────────────────────

def _render_avec_lot1(page, ids):
    rangement = {i: "Lot 1" for i in ids}
    page.evaluate("(l) => exRenderMesLignes(l)", _lignes_test(rangement))


def test_affichage_sousgroupe_et_non_rangees(at_meslignes):
    page = at_meslignes
    ids = [f"t517-a{i}" for i in range(3)]
    _render_avec_lot1(page, ids)
    group_id = _group_id(page, GROUPE_PREPA)
    sub_checks = page.locator(f"#{group_id}-cards .ex-drill-sub-check")
    assert sub_checks.count() == 2  # "Lot 1" + "Non rangées"
    texte = page.locator(f"#{group_id}-cards").inner_text()
    pos_lot1 = texte.index("Lot 1")
    pos_non_rangees = texte.index(page.evaluate("() => t('exercices.sousgroupe.non_rangees')"))
    assert pos_lot1 < pos_non_rangees  # alphabétique puis "Non rangées" en dernier
    # Le groupe reste bien à 29 lignes cochables au total (3 rangées + 26).
    assert page.locator(f"#{group_id}-cards .ex-drill-check").count() == 29


def test_sousgroupe_existant_propose_dans_le_panneau(at_meslignes):
    page = at_meslignes
    ids = [f"t517-a{i}" for i in range(3)]
    _render_avec_lot1(page, ids)
    _check(page, "t517-a3")  # ligne NON rangée, même groupe
    page.locator("#ex-drill-ranger-btn").click()
    page.wait_for_selector("#ex-ranger-overlay.open", state="visible", timeout=5000)
    pill = page.locator("#ex-ranger-existants button", has_text="Lot 1")
    assert pill.count() == 1
    # "Retirer" absent : la seule ligne cochée (a3) n'est pas rangée.
    assert not page.locator("#ex-ranger-retirer-btn").is_visible()
    _stub_emit_sousgroupe(page)
    pill.click()
    payload = _captured(page)
    _unstub_emit(page)
    assert payload == {"ligne_ids": ["t517-a3"], "sousgroupe": "Lot 1"}


def test_retirer_du_sousgroupe(at_meslignes):
    page = at_meslignes
    ids = [f"t517-a{i}" for i in range(3)]
    _render_avec_lot1(page, ids)
    _check(page, "t517-a0")
    page.locator("#ex-drill-ranger-btn").click()
    page.wait_for_selector("#ex-ranger-overlay.open", state="visible", timeout=5000)
    retirer = page.locator("#ex-ranger-retirer-btn")
    assert retirer.is_visible()
    _stub_emit_sousgroupe(page)
    retirer.click()
    payload = _captured(page)
    _unstub_emit(page)
    assert payload == {"ligne_ids": ["t517-a0"], "sousgroupe": None}


def test_renommer_sousgroupe_reassigne_ses_lignes(at_meslignes):
    """Renommer = cocher le sous-groupe (toutes ses lignes), Ranger,
    nouveau nom — même mécanisme que ranger, pas de bouton dédié."""
    page = at_meslignes
    ids = [f"t517-a{i}" for i in range(3)]
    _render_avec_lot1(page, ids)
    group_id = _group_id(page, GROUPE_PREPA)
    sub_checkbox = page.locator(f"#{group_id}-cards .ex-drill-sub-check").first
    sub_checkbox.check()
    for lid in ids:
        assert _is_checked(page, lid)
    _stub_emit_sousgroupe(page)
    page.locator("#ex-drill-ranger-btn").click()
    page.wait_for_selector("#ex-ranger-overlay.open", state="visible", timeout=5000)
    page.locator("#ex-ranger-input").fill("Lot Un Renomme")
    page.locator("#ex-ranger-input").press("Enter")
    payload = _captured(page)
    _unstub_emit(page)
    assert set(payload["ligne_ids"]) == set(ids)
    assert payload["sousgroupe"] == "Lot Un Renomme"


# ── Point 4 : cases à cocher, deux niveaux, partiellement coché ────────────

def test_case_sousgroupe_coche_toutes_ses_lignes(at_meslignes):
    page = at_meslignes
    ids = [f"t517-a{i}" for i in range(3)]
    _render_avec_lot1(page, ids)
    group_id = _group_id(page, GROUPE_PREPA)
    sub_checkbox = page.locator(f"#{group_id}-cards .ex-drill-sub-check").first
    sub_checkbox.check()
    for lid in ids:
        assert _is_checked(page, lid)
    sub_checkbox.uncheck()
    for lid in ids:
        assert not _is_checked(page, lid)


def test_case_sousgroupe_partiellement_cochee(at_meslignes):
    page = at_meslignes
    ids = [f"t517-a{i}" for i in range(3)]
    _render_avec_lot1(page, ids)
    _check(page, ids[0])
    group_id = _group_id(page, GROUPE_PREPA)
    sub_checkbox = page.locator(f"#{group_id}-cards .ex-drill-sub-check").first
    assert page.evaluate("(el) => el.indeterminate", sub_checkbox.element_handle())


def test_case_groupe_coche_tout_y_compris_sousgroupes(at_meslignes):
    page = at_meslignes
    ids = [f"t517-a{i}" for i in range(3)]
    _render_avec_lot1(page, ids)
    group_id = _group_id(page, GROUPE_PREPA)
    page.locator(f"#{group_id}").check()
    assert page.locator(f"#{group_id}-cards .ex-drill-check:checked").count() == 29
    sub_checks = page.locator(f"#{group_id}-cards .ex-drill-sub-check")
    for i in range(sub_checks.count()):
        assert page.evaluate("(el) => el.checked", sub_checks.nth(i).element_handle())


def test_ligne_cochee_dans_sousgroupe_replie_reste_selectionnee(at_meslignes):
    page = at_meslignes
    ids = [f"t517-a{i}" for i in range(3)]
    _render_avec_lot1(page, ids)
    _check(page, ids[0])
    group_id = _group_id(page, GROUPE_PREPA)
    arrow = page.locator(f"#{group_id}-cards .ex-drill-sub-check").first.locator(
        "xpath=following-sibling::span[contains(@id,'-arrow')]"
    )
    arrow.click()
    assert _is_checked(page, ids[0])  # repliée mais toujours cochée


# ── Point 5 : repli/dépli mémorisé, distinct par groupe ─────────────────────

def test_repli_sousgroupe_memorise_et_distinct_par_groupe(at_meslignes):
    page = at_meslignes
    ids = [f"t517-a{i}" for i in range(3)]
    # Le même nom de sous-groupe "Lot 1" existe aussi dans GROUPE_SIMPLE —
    # ne doit jamais interférer (point 5 : "deux groupes différents peuvent
    # avoir un sous-groupe du même nom sans se gêner").
    rangement = {i: "Lot 1" for i in ids}
    rangement["t517-b0"] = "Lot 1"
    page.evaluate("(l) => exRenderMesLignes(l)", _lignes_test(rangement))

    group_id_prepa = _group_id(page, GROUPE_PREPA)
    group_id_simple = _group_id(page, GROUPE_SIMPLE)
    sub_prepa = page.locator(f"#{group_id_prepa}-cards .ex-drill-sub-check").first
    sub_prepa_id = sub_prepa.get_attribute("id")
    page.locator(f"#{sub_prepa_id}-arrow").click()
    assert not page.locator(f"#{sub_prepa_id}-cards").is_visible()
    # Le sous-groupe "Lot 1" de GROUPE_SIMPLE reste déplié.
    sub_simple = page.locator(f"#{group_id_simple}-cards .ex-drill-sub-check").first
    sub_simple_id = sub_simple.get_attribute("id")
    assert page.locator(f"#{sub_simple_id}-cards").is_visible()

    # "Redémarrage" simulé (relecture de localStorage dans une variable
    # fraîche, sans recharger la page — même procédé que
    # test_issue439_meslignes_collapse_e2e.py) : l'état replié survit.
    page.evaluate(
        f"() => {{ _exMeslSubCollapsed = JSON.parse(localStorage.getItem('{_LS_SUB_COLLAPSED}') || '{{}}') || {{}}; "
        f"exRenderMesLignes(_exMesLignes); }}"
    )
    sub_prepa_2 = page.locator(f"#{group_id_prepa}-cards .ex-drill-sub-check").first.get_attribute("id")
    assert not page.locator(f"#{sub_prepa_2}-cards").is_visible()


# ── Point 6 : titre du Drill avec sous-groupe unique ────────────────────────

def _declencher_evenement_socket_client(page, event, data):
    page.evaluate(
        "([event, data]) => { const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); }",
        [event, data],
    )


@pytest.fixture
def ex_state(page):
    """Simule exercice_running SANS passer par l'écran ★ Mes lignes (donc
    sans dépendre de at_meslignes, dont la propre remise en état — onglet
    Blancs puis retour menu — entrerait en conflit avec le retour au menu
    déjà fait ici) : seul `_exMesLignes` doit être peuplé pour que
    `_exLigneLabel`/`_exTitre` trouvent les lignes de test, ce que
    _injecter() fait déjà sans exiger que #screen-exercices soit affiché
    (exRenderMesLignes écrit dans #ex-ouvertures-list, présent mais caché)."""
    go_menu(page)
    _injecter(page)
    page.evaluate("() => { _virtualMode = false; }")
    _declencher_evenement_socket_client(page, "app_state", {"state": "exercice_running"})
    page.wait_for_selector("#screen-exercice-running", state="visible", timeout=5000)
    yield page
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
    page.evaluate("() => { _virtualMode = false; }")


def test_titre_drill_avec_sousgroupe_unique(ex_state):
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {
            "id": "drill_multi", "nom": "Drill (3 lignes)", "camp_suggere": "black",
            "drill_lignes": 3, "drill_groupe": GROUPE_PREPA, "drill_sousgroupe": "Lot 1",
        },
        "human_color": "black", "variete": 3,
    })
    attendu = page.evaluate(
        "() => t('exercices.drill_titre_groupe_sousgroupe', "
        "{groupe: 'Préparation Aurélio', sousgroupe: 'Lot 1', n: 3})"
    )
    assert page.locator("#ex-run-nom").text_content() == attendu


def test_titre_drill_sans_sousgroupe_unique_inchange(ex_state):
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {
            "id": "drill_multi", "nom": "Drill (5 lignes)", "camp_suggere": "black",
            "drill_lignes": 5, "drill_groupe": GROUPE_PREPA, "drill_sousgroupe": None,
        },
        "human_color": "black", "variete": 5,
    })
    attendu = page.evaluate(
        "() => t('exercices.drill_titre_groupe', {groupe: 'Préparation Aurélio', n: 5})"
    )
    assert page.locator("#ex-run-nom").text_content() == attendu


# ── Partie D : nom de ligne ("titre") ───────────────────────────────────────

def test_carte_mes_lignes_affiche_le_titre(at_meslignes):
    page = at_meslignes
    carte_label = page.locator('.ex-drill-check[data-id="t517-a0"]').locator(
        "xpath=following-sibling::span"
    )
    assert carte_label.text_content() == f"{GROUPE_PREPA} — Slave d'échange"


def test_ligne_sans_titre_garde_ligne_n(at_meslignes):
    page = at_meslignes
    carte_label = page.locator('.ex-drill-check[data-id="t517-a1"]').locator(
        "xpath=following-sibling::span"
    )
    attendu_n = page.evaluate("() => t('exercices.ligne_n', {n: 2})")
    assert carte_label.text_content() == f"{GROUPE_PREPA} — {attendu_n}"


def test_fin_de_drill_revele_le_nom_de_la_ligne(ex_state):
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {
            "id": "drill_multi", "nom": "Drill (2 lignes)", "camp_suggere": "black",
            "drill_lignes": 2, "drill_groupe": GROUPE_PREPA,
        },
        "human_color": "black", "variete": 2,
    })
    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR", "moves": 4,
        "can_continue": False, "drill_line_source": "t517_a0.pgn",
    })
    texte = page.locator("#ex-run-info").inner_text()
    assert "Slave d'échange" in texte
    assert GROUPE_PREPA in texte


# ── Mesures d'écran (fr/de, 3 résolutions) ──────────────────────────────────

_RESOLUTIONS = [(1912, 958), (2490, 1290), (1366, 768)]


@pytest.mark.parametrize("largeur,hauteur", _RESOLUTIONS)
@pytest.mark.parametrize("locale", ["fr", "de"])
def test_bouton_ranger_largeur_bornee_et_sans_debordement(at_meslignes, locale, largeur, hauteur):
    page = at_meslignes
    page.set_viewport_size({"width": largeur, "height": hauteur})
    page.evaluate("async (l) => { await i18n.load(l); }", locale)
    _check(page, "t517-a0")
    _check(page, "t517-a1")
    box = page.locator("#ex-drill-ranger-btn").bounding_box()
    assert box is not None
    # Bouton compact (icône + court texte) — jamais étiré sur toute la
    # largeur restante de la barre Drill (voir docs/contexte/interface.md,
    # issue #447/#453 : .btn sans override s'étire en display:flex).
    assert box["width"] < 220
    scroll_width = page.evaluate("() => document.documentElement.scrollWidth")
    assert scroll_width <= largeur + 1  # pas de débordement horizontal
    page.evaluate("async () => { await i18n.load('fr'); }")
    page.set_viewport_size({"width": 1400, "height": 900})


# ── Absence d'erreur dans la console ────────────────────────────────────────
# Même mécanisme de capture que test_issue459_exercices_js_console_e2e.py
# (console.error + pageerror), mais SANS y toucher — ce fichier n'est pas à
# modifier pendant cette issue (une autre issue le fait en même temps). Ce
# test dédié couvre un parcours représentatif de la fonctionnalité : ranger,
# case à cocher sous-groupe, repli/dépli, retrait.
def test_parcours_complet_sans_erreur_console(at_meslignes):
    page = at_meslignes
    erreurs = []

    def _on_console(msg):
        if msg.type == "error":
            erreurs.append(f"console.error: {msg.text}")

    def _on_pageerror(exc):
        erreurs.append(f"pageerror: {exc}")

    page.on("console", _on_console)
    page.on("pageerror", _on_pageerror)
    try:
        _check(page, "t517-a0")
        _check(page, "t517-a1")
        page.locator("#ex-drill-ranger-btn").click()
        page.wait_for_selector("#ex-ranger-overlay.open", timeout=5000)
        page.locator("#ex-ranger-input").fill("Lot console")
        _stub_emit_sousgroupe(page)
        page.locator("#ex-ranger-input").press("Enter")
        assert _captured(page) == {
            "ligne_ids": ["t517-a0", "t517-a1"], "sousgroupe": "Lot console",
        }
        rangement = {"t517-a0": "Lot console", "t517-a1": "Lot console"}
        page.evaluate("(l) => exRenderMesLignes(l)", _lignes_test(rangement))
        group_id = _group_id(page, GROUPE_PREPA)
        sub_cb = page.locator(f"#{group_id}-cards .ex-drill-sub-check").first
        sub_cb.click()
        sub_cb.click()
        arrow = page.locator(f"#{group_id}-arrow")
        arrow.click()
        arrow.click()
        page.locator(f"#{group_id}").click()
        page.locator(f"#{group_id}").click()
    finally:
        _unstub_emit(page)
        page.remove_listener("console", _on_console)
        page.remove_listener("pageerror", _on_pageerror)

    assert erreurs == [], f"erreur(s) JavaScript détectée(s) : {erreurs}"
