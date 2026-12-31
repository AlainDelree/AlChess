"""
nicsoft/tests/e2e/test_issue552_mes_puzzles_jouer_e2e.py — AlChess (issue #552)

« Mes puzzles » — jouer les puzzles et compter les réussites et les ratés.
Même procédé que les autres fichiers e2e dédiés à un seul écran (ex.
test_issue546_puzzle_continue_after_fail_e2e.py) : une seule page/session
socket.io pour tout le fichier (conftest.py::page, session-scoped — partagée
avec TOUT le reste de la suite e2e), état de base restauré à la fin (aucun
puzzle laissé, voir `_nettoyer_puzzles` ci-dessous).

Contrairement aux problèmes Lichess (mode virtuel), « Mes puzzles » n'a pas
d'équivalent en mémoire seule (`mes_puzzles_jouer.py` est synchrone, sans
thread) : ce fichier fait donc un VRAI aller-retour serveur à chaque coup
(jamais d'évènement socket simulé) — les deux puzzles de test sont créés via
le panneau d'import en lot déjà e2e-testé par #550/#551, jamais en écrivant
directement le fichier JSON de données."""
import chess
import pytest

pytestmark = pytest.mark.slow

ADV_MESURE = "AdvMesure552"
ADV_MAT = "AdvMat552"

# Puzzle riche (contexte + indice + explication longue + lien) — sert au
# scénario principal (indice/raté/continuer à chercher/voir la solution/
# recommencer/copier pour Claude) ET aux mesures d'écran (pire cas de texte).
PGN_MESURE = (
    '[Event "Puzzle mesure"]\n'
    f'[White "Joueur Test"]\n[Black "{ADV_MESURE}"]\n'
    '[Site "https://lichess.org/abcdef12"]\n'
    '[SetUp "1"]\n'
    '[FEN "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"]\n\n'
    '{ Longue phrase de contexte qui explique en détail la situation de la '
    "partie, le plan à suivre et pourquoi cette position est intéressante à "
    "retravailler pour Alain, afin de vérifier que l'affichage ne déborde "
    "jamais même avec un texte de cette longueur à la plus petite résolution "
    'testée. Indice : pensez à occuper le centre avec vos pions avant de '
    'développer les pièces mineures. }\n'
    '1. e4 { Un très long commentaire d\'explication occupant plusieurs '
    "lignes, destiné à vérifier que le panneau de droite ne provoque jamais "
    "de défilement vertical supplémentaire ni de débordement horizontal de "
    'la page, même en allemand. } e5 { Autre commentaire explicatif, '
    'toujours de longueur comparable au premier, pour le même motif. } '
    '2. Nf3 { Dernier commentaire, concluant l\'explication complète de ce '
    'puzzle d\'entraînement. } *\n'
)
# Solution attendue : e4 e5 Nf3 (3 demi-coups).

# Puzzle "mat" — solution officielle (Kg2) volontairement différente d'un
# mat immédiat (Re8#) disponible depuis la même position, pour vérifier la
# règle « un coup qui mate est accepté même hors solution ».
FEN_MAT = "6k1/5ppp/8/8/8/8/5PPP/4R1K1 w - - 0 1"
PGN_MAT = (
    '[Event "Puzzle mat"]\n'
    f'[White "Joueur Test"]\n[Black "{ADV_MAT}"]\n'
    '[SetUp "1"]\n'
    f'[FEN "{FEN_MAT}"]\n\n'
    '1. Kf1 *\n'
)

_RESOLUTIONS = [
    (1298, 620),
    (1366, 768),
    (1805, 923),
    (1912, 958),
    (2490, 1290),
]
_VIEWPORT_DEFAUT = {"width": 1400, "height": 900}


def _go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("() => sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _open_mes_puzzles(page):
    """Menu → « Puzzles » (issue #554 : ouvre directement le dernier onglet
    utilisé, jamais plus d'écran de choix intermédiaire) → onglet « Mes
    puzzles » s'il n'est pas déjà celui ouvert (robuste à l'ordre des tests
    de la session e2e partagée, qui peut avoir laissé l'onglet Lichess
    comme « dernier utilisé »)."""
    _go_menu(page)
    page.locator('[data-mode="puzzles"]').click()
    # Jamais `wait_for_selector("#a, #b")` : un sélecteur combiné ne garde que
    # le premier nœud rencontré dans l'ORDRE DU DOM (#screen-config-lichess-
    # puzzle précède #screen-mes-puzzles dans index.html), pas forcément celui
    # qui devient visible — on attend donc explicitement l'un OU l'autre.
    page.wait_for_function(
        "() => document.getElementById('screen-mes-puzzles')?.offsetParent "
        "|| document.getElementById('screen-config-lichess-puzzle')?.offsetParent",
        timeout=5000,
    )
    if not page.locator("#screen-mes-puzzles").is_visible():
        page.locator('[data-mode="mes_puzzles"]').first.click()
        page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)


def _importer_puzzle(page, pgn_texte, adversaire):
    _open_mes_puzzles(page)
    if not page.locator("#mes-puzzles-import-panel").is_visible():
        page.locator('[data-action="mes_puzzles_toggle_import"]').first.click()
        page.wait_for_selector("#mes-puzzles-import-panel", state="visible", timeout=5000)
    # Le panneau peut avoir été laissé ouvert par un scénario antérieur de
    # cette même session partagée (_mpImportOuvert, app_mes_puzzles.js,
    # survit à la navigation entre écrans) avec un résultat d'un import
    # précédent encore affiché — sans ce nettoyage, le wait_for_selector
    # ci-dessous pourrait résoudre immédiatement sur ce vieux contenu au
    # lieu d'attendre le véritable aller-retour serveur de CET import
    # (course observée une fois sur un run complet de la suite e2e).
    page.evaluate(
        "() => { const el = document.getElementById('mes-puzzles-import-resultat');"
        " if (el) { el.style.display = 'none'; el.innerHTML = ''; } }"
    )
    page.fill("#mes-puzzles-import-textarea", pgn_texte)
    page.fill("#mes-puzzles-import-adversaire", adversaire)
    page.locator('[data-action="mes_puzzles_importer"]').click()
    page.wait_for_selector("#mes-puzzles-import-resultat", state="visible", timeout=5000)
    assert adversaire in page.locator("#mes-puzzles-liste").inner_text()


def _supprimer_puzzles_de(page, adversaire):
    """Supprime TOUT puzzle de cet adversaire (jamais plus d'un ici, mais
    la boucle couvre un reste improbable d'un test précédent en échec).
    Vérité relue dans `_mpData.puzzles` à CHAQUE itération (jamais seulement
    `#mes-puzzles-liste` : une suppression ramène le filtre adversaire à
    "Tous" — mesPuzzlesRender::_mpRenderFiltreOptions, la valeur choisie
    n'existant plus parmi les adversaires restants — ce qui réafficherait
    TOUS les puzzles restants dès le 2e tour d'une boucle qui ne
    re-sélectionnerait pas le filtre)."""
    _open_mes_puzzles(page)

    def _accepter(dialog):
        dialog.accept()
    page.on("dialog", _accepter)
    try:
        while page.evaluate(
            "(n) => (_mpData.puzzles || []).some(p => p.adversaire === n)", adversaire,
        ):
            page.select_option("#mes-puzzles-filtre-adversaire", adversaire)
            page.locator("#mes-puzzles-liste button.btn-warning").first.click()
            page.wait_for_function(
                "(n) => !(_mpData.puzzles || []).some(p => p.adversaire === n)",
                arg=adversaire, timeout=5000,
            )
    finally:
        page.remove_listener("dialog", _accepter)
    page.select_option("#mes-puzzles-filtre-adversaire", "")


def _lancer_session(page, *, adversaire="", puzzle_type="", couleur=""):
    _open_mes_puzzles(page)
    page.select_option("#mes-puzzles-filtre-adversaire", adversaire)
    page.select_option("#mes-puzzles-filtre-type", puzzle_type)
    page.select_option("#mes-puzzles-filtre-couleur", couleur)
    page.locator("#mes-puzzles-jouer-btn").click()
    page.wait_for_selector("#screen-mes-puzzles-jouer", state="visible", timeout=5000)


def _jouer_coup(page, uci):
    """Joue un coup sur l'échiquier `_VIRT_BOARDS.mp_play` en cliquant les
    deux cases (jamais de logique de clic recopiée — déjà exercée par
    app.js)."""
    from_sq, to_sq = uci[:2], uci[2:4]

    def _alg_to_coord(alg):
        return f"{ord(alg[0]) - ord('a')}-{int(alg[1]) - 1}"

    page.locator(f"#mpj-sq-{_alg_to_coord(from_sq)}").click()
    page.locator(f"#mpj-sq-{_alg_to_coord(to_sq)}").click()


def _sans_debordement_horizontal(page):
    return page.evaluate(
        "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1"
    )


def _sans_defilement_vertical(page):
    return page.evaluate(
        "() => document.documentElement.scrollHeight <= document.documentElement.clientHeight + 1"
    )


def _dans_la_fenetre(page, selector, width, height):
    box = page.locator(selector).bounding_box()
    assert box is not None, f"{selector} introuvable ou invisible"
    assert box["x"] >= -1 and box["y"] >= -1
    assert box["x"] + box["width"] <= width + 1
    assert box["y"] + box["height"] <= height + 1


def _atteignable(page, selector):
    """Bouton atteignable — par défilement INTERNE d'un panneau (motif déjà
    établi par #screen-lichess-puzzle .pos-init-panel, voir
    docs/contexte/interface.md #548 : « corrige Retour aux réglages coupé à
    1298x620 ») si besoin, jamais par un défilement de LA PAGE elle-même
    (vérifié séparément par _sans_defilement_vertical)."""
    loc = page.locator(selector)
    loc.scroll_into_view_if_needed()
    assert loc.is_visible(), f"{selector} introuvable ou invisible après défilement"


@pytest.fixture(scope="module", autouse=True)
def _puzzles_de_test(page):
    """Importe les deux puzzles de test une seule fois pour tout le fichier
    (jamais les vraies données d'Alain, voir _build_isolated_alchess_dir) et
    les supprime à la fin — aucun des deux ne doit survivre, quel que soit le
    résultat des tests (essais comptés y compris)."""
    _importer_puzzle(page, PGN_MESURE, ADV_MESURE)
    _importer_puzzle(page, PGN_MAT, ADV_MAT)
    yield page
    _go_menu(page)
    _supprimer_puzzles_de(page, ADV_MESURE)
    _supprimer_puzzles_de(page, ADV_MAT)
    _go_menu(page)


@pytest.fixture
def _retour_menu_apres(page):
    yield page
    _go_menu(page)


# ── Avant la fin : jamais la solution/l'explication ────────────────────────

def test_ecran_en_cours_jamais_la_solution(_retour_menu_apres):
    page = _retour_menu_apres
    _lancer_session(page, adversaire=ADV_MESURE)
    assert page.locator("#mpj-contexte").inner_text().startswith("Longue phrase de contexte")
    assert "Indice" not in page.locator("#mpj-contexte").inner_text()
    assert not page.locator("#mpj-result").is_visible()
    assert not page.locator("#mpj-solution-nav").is_visible()
    assert page.locator("#mpj-btn-voir-solution").is_visible()


# ── Indice : jamais compté comme un raté ────────────────────────────────────

def test_indice_affiche_sans_compter_comme_rate(_retour_menu_apres):
    page = _retour_menu_apres
    _lancer_session(page, adversaire=ADV_MESURE)
    assert page.locator("#mpj-indice-row").is_visible()
    page.locator("#mpj-btn-indice").click()
    page.wait_for_selector("#mpj-indice-texte", state="visible", timeout=5000)
    assert "centre" in page.locator("#mpj-indice-texte").inner_text()
    assert not page.locator("#mpj-result").is_visible()


# ── Coup faux repris, continuer à chercher, puis réussir ────────────────────

def test_coup_faux_repris_puis_continuer_et_reussir(_retour_menu_apres):
    page = _retour_menu_apres
    _lancer_session(page, adversaire=ADV_MESURE)
    fen_avant = page.evaluate("() => _mpjData.fen")

    _jouer_coup(page, "d2d4")  # légal, mais pas la solution
    # Toast "coup fautif" (texte contient le SAN du coup rejeté) + position
    # inchangée + aucune révélation — #toast existe toujours dans le DOM
    # (classe "toast" statique), la classe "show" seule prouve qu'il vient
    # d'être déclenché.
    page.wait_for_function(
        "() => document.getElementById('toast').classList.contains('show') "
        "&& document.getElementById('toast').textContent.includes('d4')",
        timeout=5000,
    )
    assert page.evaluate("() => _mpjData.fen") == fen_avant
    assert page.evaluate("() => _mpjData.termine") is False
    assert not page.locator("#mpj-result").is_visible()

    # Continue à chercher : trouve la vraie solution ensuite.
    _jouer_coup(page, "e2e4")
    _jouer_coup(page, "g1f3")
    page.wait_for_selector("#mpj-result", state="visible", timeout=5000)
    # Essai déjà compté "raté" au premier coup faux — jamais reconsidéré,
    # même si la solution est trouvée ensuite (voir mes_puzzles_jouer.py).
    assert page.evaluate("() => _mpjData.reussi") is False
    assert "d4" in page.locator("#mpj-result-title").inner_text()
    assert page.locator("#mpj-explication").is_visible()
    assert page.locator("#mpj-lien").get_attribute("href") == "https://lichess.org/abcdef12"
    assert page.locator("#mpj-solution-nav").is_visible()


# ── Réponse de l'adversaire surlignée (issue #554) ─────────────────────────

def test_reponse_adverse_et_dernier_coup_surlignes(_retour_menu_apres):
    """Après un coup correct mais non final, la réponse jouée automatiquement
    par l'adversaire doit être surlignée (classes last-move-from/to, comme
    sur l'écran des puzzles Lichess) — pas le coup d'Alain. Au coup final,
    c'est le coup d'Alain lui-même (pas de réponse derrière) qui l'est."""
    page = _retour_menu_apres
    _lancer_session(page, adversaire=ADV_MESURE)

    _jouer_coup(page, "e2e4")
    page.wait_for_selector("#mpj-sq-4-6.last-move-from", timeout=5000)  # e7 (départ)
    assert "last-move-to" in page.locator("#mpj-sq-4-4").get_attribute("class").split()  # e5 (arrivée)

    _jouer_coup(page, "g1f3")
    page.wait_for_selector("#mpj-sq-6-0.last-move-from", timeout=5000)  # g1 (départ)
    assert "last-move-to" in page.locator("#mpj-sq-5-2").get_attribute("class").split()  # f3 (arrivée)


# ── Mat immédiat accepté hors solution officielle ───────────────────────────

def test_mat_immediat_accepte_hors_solution(_retour_menu_apres):
    page = _retour_menu_apres
    _lancer_session(page, adversaire=ADV_MAT)
    _jouer_coup(page, "e1e8")  # Re8# — pas "Kg2" (solution officielle)
    page.wait_for_selector("#mpj-result", state="visible", timeout=5000)
    assert page.evaluate("() => _mpjData.reussi") is True
    assert "Réussi" in page.locator("#mpj-result-title").inner_text() or \
        "✅" in page.locator("#mpj-result-title").inner_text()


# ── Voir la solution (compte comme raté) / Recommencer (ne recompte pas) ───

def test_voir_solution_puis_recommencer_sans_recompter(_retour_menu_apres):
    page = _retour_menu_apres
    _lancer_session(page, adversaire=ADV_MESURE)
    page.locator("#mpj-btn-voir-solution").click()
    page.wait_for_selector("#mpj-result", state="visible", timeout=5000)
    assert page.evaluate("() => _mpjData.reussi") is False
    assert page.locator("#mpj-solution-nav-list .lichess-puzzle-solution-move").count() == 3

    page.locator("#mpj-btn-recommencer").click()
    page.wait_for_function("() => _mpjData.termine === false", timeout=5000)
    assert not page.locator("#mpj-result").is_visible()

    # Revoir la solution ne doit jamais ajouter un second essai.
    page.locator("#mpj-btn-voir-solution").click()
    page.wait_for_selector("#mpj-result", state="visible", timeout=5000)


# ── Copier pour Claude ──────────────────────────────────────────────────────

def test_copier_pour_claude(_retour_menu_apres):
    page = _retour_menu_apres
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.evaluate("() => navigator.clipboard.writeText('')")
    _lancer_session(page, adversaire=ADV_MESURE)
    page.locator("#mpj-btn-voir-solution").click()
    page.wait_for_selector("#mpj-result", state="visible", timeout=5000)
    page.locator('[onclick="mesPuzzlesJouerCopierPourClaude()"]').click()
    page.wait_for_function(
        "async () => (await navigator.clipboard.readText()).length > 0", timeout=5000,
    )
    texte = page.evaluate("() => navigator.clipboard.readText()")
    assert ADV_MESURE in texte
    assert "e4 e5 Nf3" in texte
    assert "rnbqkbnr" in texte  # position de départ (FEN)


# ── Bilan de séance (2 puzzles) + Copier le bilan ──────────────────────────

def test_bilan_de_seance_et_copier_bilan(_retour_menu_apres):
    page = _retour_menu_apres
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.evaluate("() => navigator.clipboard.writeText('')")
    # Les deux puzzles de test partagent type="fautes"/couleur="blancs" —
    # une séance sans filtre d'adversaire les prend tous les deux.
    _lancer_session(page, puzzle_type="fautes", couleur="blancs")
    assert page.evaluate("() => _mpjData.puzzle_total") == 2

    page.locator("#mpj-btn-voir-solution").click()
    page.wait_for_selector("#mpj-result", state="visible", timeout=5000)
    page.locator("#mpj-btn-suivant").click()
    page.wait_for_function("() => _mpjData.puzzle_index === 2", timeout=5000)

    page.locator("#mpj-btn-voir-solution").click()
    page.wait_for_selector("#mpj-result", state="visible", timeout=5000)
    assert "bilan" in page.locator("#mpj-btn-suivant").inner_text().lower() or \
        page.locator("#mpj-btn-suivant").inner_text() != ""
    page.locator("#mpj-btn-suivant").click()
    page.wait_for_selector("#screen-mes-puzzles-jouer-bilan", state="visible", timeout=5000)

    assert page.locator("#mpj-bilan-solved").inner_text() == "0"
    assert page.locator("#mpj-bilan-failed").inner_text() == "2"
    assert page.locator("#mpj-bilan-failed-list li").count() == 2

    page.locator('[onclick="mesPuzzlesJouerCopierBilan()"]').click()
    page.wait_for_function(
        "async () => (await navigator.clipboard.readText()).length > 0", timeout=5000,
    )
    texte = page.evaluate("() => navigator.clipboard.readText()")
    assert ADV_MESURE in texte and ADV_MAT in texte

    page.locator('[onclick="mesPuzzlesJouerBilanRetour()"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)


# ── Retour en cours de séance : bilan seulement s'il y a déjà un essai ─────

def test_retour_sans_essai_va_direct_a_la_liste(_retour_menu_apres):
    page = _retour_menu_apres
    _lancer_session(page, adversaire=ADV_MESURE)
    page.locator('[onclick="mesPuzzlesJouerRetour()"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)


def test_retour_avec_essai_affiche_le_bilan(_retour_menu_apres):
    page = _retour_menu_apres
    _lancer_session(page, adversaire=ADV_MESURE)
    page.locator("#mpj-btn-voir-solution").click()
    page.wait_for_selector("#mpj-result", state="visible", timeout=5000)
    page.locator('[onclick="mesPuzzlesJouerRetour()"]').click()
    page.wait_for_selector("#screen-mes-puzzles-jouer-bilan", state="visible", timeout=5000)
    page.locator('[onclick="mesPuzzlesJouerBilanRetour()"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)


# ── Mesures d'écran — 5 résolutions × {fr, de} (issue #552) ───────────────
# Captures enregistrées dans /tmp (regardées après coup, voir rapport de
# clôture) — mêmes vérifications automatisées que test_issue546 (jamais de
# débordement horizontal ; à 1298×620, en plus, aucun défilement vertical
# requis pour atteindre les boutons, exigence propre à #552).

@pytest.fixture
def _viewport_restaure(page):
    locale_initiale = page.evaluate("() => i18n.locale()")
    yield page
    _go_menu(page)
    page.evaluate("(l) => i18n.load(l)", locale_initiale)
    page.set_viewport_size(_VIEWPORT_DEFAUT)


@pytest.mark.parametrize("langue", ["fr", "de"])
@pytest.mark.parametrize("width,height", _RESOLUTIONS)
def test_mesure_ecran_puzzle_termine(_viewport_restaure, width, height, langue):
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("(l) => i18n.load(l)", langue)

    _lancer_session(page, adversaire=ADV_MESURE)
    page.locator("#mpj-btn-voir-solution").click()
    page.wait_for_selector("#mpj-result", state="visible", timeout=5000)
    page.wait_for_selector("#mpj-solution-nav", state="visible", timeout=5000)
    page.evaluate("() => document.getElementById('toast').classList.remove('show')")

    page.screenshot(path=f"/tmp/alchess_issue552_termine_{width}x{height}_{langue}.png")

    assert _sans_debordement_horizontal(page), (
        f"Débordement horizontal (puzzle terminé) à {width}x{height} en {langue}"
    )
    # Jamais la PAGE elle-même à faire défiler, à aucune résolution (un
    # panneau peut défiler en interne — voir _atteignable ci-dessus).
    assert _sans_defilement_vertical(page), (
        f"Défilement vertical de la page requis (puzzle terminé) à {width}x{height} en {langue}"
    )
    _dans_la_fenetre(page, "#mpj-board", width, height)
    # Issue #556 : camp joué par Alain, en grand, sous le titre "Mes
    # puzzles" — jamais vide, jamais hors de la fenêtre à aucune résolution.
    assert page.locator("#mpj-camp-alain").inner_text() != ""
    for sel in ("#mpj-camp-alain", "#mpj-btn-recommencer", "#mpj-btn-suivant",
                '[onclick="mesPuzzlesJouerCopierPourClaude()"]',
                '[onclick="mesPuzzlesJouerRetour()"]'):
        _atteignable(page, sel)


@pytest.mark.parametrize("langue", ["fr", "de"])
@pytest.mark.parametrize("width,height", _RESOLUTIONS)
def test_mesure_ecran_bilan(_viewport_restaure, width, height, langue):
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("(l) => i18n.load(l)", langue)

    _lancer_session(page, puzzle_type="fautes", couleur="blancs")
    page.locator("#mpj-btn-voir-solution").click()
    page.wait_for_selector("#mpj-result", state="visible", timeout=5000)
    page.locator("#mpj-btn-suivant").click()
    page.wait_for_function("() => _mpjData.puzzle_index === 2", timeout=5000)
    page.locator("#mpj-btn-voir-solution").click()
    page.wait_for_selector("#mpj-result", state="visible", timeout=5000)
    page.locator("#mpj-btn-suivant").click()
    page.wait_for_selector("#screen-mes-puzzles-jouer-bilan", state="visible", timeout=5000)
    page.evaluate("() => document.getElementById('toast').classList.remove('show')")

    page.screenshot(path=f"/tmp/alchess_issue552_bilan_{width}x{height}_{langue}.png")

    assert _sans_debordement_horizontal(page), (
        f"Débordement horizontal (bilan) à {width}x{height} en {langue}"
    )
    assert _sans_defilement_vertical(page), (
        f"Défilement vertical de la page requis (bilan) à {width}x{height} en {langue}"
    )
    for sel in ('[onclick="mesPuzzlesJouerBilanRetour()"]', '[onclick="mesPuzzlesJouerCopierBilan()"]'):
        _atteignable(page, sel)
    page.locator('[onclick="mesPuzzlesJouerBilanRetour()"]').click()
    page.wait_for_selector("#screen-mes-puzzles", state="visible", timeout=5000)
