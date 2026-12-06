"""
nicsoft/tests/e2e/test_issue397_responsive_scaling_e2e.py — AlChess

Issue #397 : l'interface doit s'adapter automatiquement à la taille et à
la résolution de l'écran (petit portable ~1366x768 jusqu'à la 4K, fenêtre
agrandie ou réduite), au lieu des trois paliers fixes par résolution
(res-large/medium/small, bornes en px) d'avant ce correctif — voir
main.css (`html { font-size: clamp(...) }`, `--bd-size`) et index.html
(`_updateResClass`, désormais un seul palier de DISPOSITION, pas de
taille).

Ce test couvre les 4 résolutions demandées par l'issue (1366x768,
1920x1080, 2560x1440, ~3840x2160) sur les écrans menu, "position
initiale" (échiquier, commun à tous les modes de jeu — pédagogique,
humain, Lichess, exercices) et laboratoire, et vérifie :
  - aucun débordement horizontal de la page,
  - l'échiquier reste carré à chaque résolution,
  - sa taille croît avec la fenêtre (dans les bornes --bd-min/--bd-max),
  - les 64 cases pavent l'échiquier sans trou ni chevauchement (condition
    géométrique dont dépend la précision des clics — voir docstring de
    test_pavage_cases_sans_chevauchement_ni_trou ci-dessous).

La page/session socket.io est partagée par toute la suite e2e (voir
`page`, conftest.py) : chaque test remet la taille de fenêtre à la valeur
par défaut (1400x900) et revient au menu avant de rendre la main, pour ne
jamais affecter les tests suivants.
"""
import pytest

pytestmark = pytest.mark.slow

_VIEWPORT_DEFAUT = {"width": 1400, "height": 900}

# Résolutions demandées par l'issue #397, point 6 — du petit portable à la 4K.
_RESOLUTIONS = [
    (1366, 768),
    (1920, 1080),
    (2560, 1440),
    (3840, 2160),
]


def _geler_app_state_reseau(page):
    """Gèle la réception des VRAIS évènements "app_state" réseau (idempotent).

    Issue #405 : la page/session socket.io est partagée par toute la suite
    e2e (conftest.py) — un test de jeu RÉEL antérieur (Lichess, exercices,
    labo...) peut laisser un nettoyage asynchrone en cours (ex. "back_menu"
    mis en file dans action_queue, traité seulement quand le thread du mode
    actif ressort d'un calcul moteur ou d'une attente bloquante). Ce
    nettoyage finit par émettre un second "app_state" réel, parfois bien
    après la fin de ce test antérieur — plus probable sous charge CPU, qui
    retarde le thread. Puisque le handler app.js ("app_state") masque TOUS
    les écrans sauf celui demandé, un tel évènement tardif peut cacher
    l'écran affiché ici par simulation juste avant/pendant la vérification.
    Une fois gelé, seul un déclenchement explicite de
    _declencher_evenement_socket_client (marqué __test_synthetic) atteint
    encore les handlers réels de app.js ; un évènement réseau réel reçu
    pendant ce gel est ignoré plutôt que de changer d'écran. Voir
    _degeler_app_state_reseau (symétrique) — même correctif que
    test_issue398_board_uniform_size_e2e.py, structurellement identique."""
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
    """Annule _geler_app_state_reseau (idempotent) : restaure la réception
    normale des "app_state" réels avant tout retour au (vrai) menu, pour
    recevoir sa confirmation réseau, et avant de rendre la main au test
    suivant (page/session partagée) — voir _viewport_restaure ci-dessous
    pour le filet de sécurité en cas d'échec avant ce point."""
    page.evaluate(
        "() => {"
        "  if (!window.__appStateGele) return;"
        "  socket.off('app_state');"
        "  (window.__appStateHandlersReels || []).forEach((cb) => socket.on('app_state', cb));"
        "  window.__appStateGele = false;"
        "}"
    )


def _declencher_evenement_socket_client(page, event, data):
    """Simule un évènement socket serveur→navigateur côté client, sans
    serveur de jeu réel (même procédé que test_issue361_puzzle_board_e2e.py
    et test_issue310_lichess_e2e.py).

    "app_state" : seul canal qui bascule l'écran affiché (app.js) — gelé
    avant déclenchement et marqué synthétique pour passer malgré le gel,
    voir _geler_app_state_reseau (issue #405)."""
    payload = data
    if event == "app_state":
        _geler_app_state_reseau(page)
        payload = {**data, "__test_synthetic": True}
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, payload],
    )


def _retour_menu(page):
    _degeler_app_state_reseau(page)
    page.evaluate("sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _sans_debordement_horizontal(page):
    """document.documentElement.scrollWidth ne doit jamais dépasser la
    largeur visible — un débordement signifierait un panneau, un bouton ou
    l'échiquier poussé hors de l'écran (interdit par l'issue, point 3)."""
    return page.evaluate(
        "() => document.documentElement.scrollWidth <= "
        "document.documentElement.clientWidth + 1"
    )


def _board_box(page, selector):
    box = page.locator(selector).bounding_box()
    assert box is not None, f"{selector} introuvable ou invisible"
    return box


@pytest.fixture
def _viewport_restaure(at_menu):
    """Garantit la restauration de la taille de fenêtre partagée, même si
    le test échoue en cours de route (contrainte e2e : une seule page/session
    pour toute la suite, voir docs/contexte/architecture.md)."""
    yield at_menu
    # Filet de sécurité (issue #405) : si le corps du test lève avant son
    # _retour_menu() final, le gel resterait actif pour le test suivant
    # (page/session partagée) et avalerait son VRAI "app_state" de
    # confirmation — toujours dégeler ici, même en cas d'échec.
    _degeler_app_state_reseau(at_menu)
    at_menu.set_viewport_size(_VIEWPORT_DEFAUT)


def test_menu_sans_debordement_toutes_resolutions(_viewport_restaure):
    """Écran menu : aucun débordement horizontal à aucune des 4
    résolutions, du petit portable à la 4K (issue #397, constat initial :
    page 2480px avec échiquier et boutons minuscules et grandes zones
    vides — ce test couvre la dimension "jamais de débordement")."""
    page = _viewport_restaure
    for width, height in _RESOLUTIONS:
        page.set_viewport_size({"width": width, "height": height})
        assert _sans_debordement_horizontal(page), (
            f"Débordement horizontal du menu à {width}x{height}"
        )
        # Le titre et au moins une carte du menu doivent rester dans la
        # fenêtre (pas seulement "non détectés en débordement" page entière).
        titre_box = _board_box(page, ".menu-title")
        assert titre_box["x"] >= 0
        assert titre_box["x"] + titre_box["width"] <= width + 1


@pytest.mark.parametrize("board_selector,screen_selector,setup", [
    (
        "#board-pos-init",
        "#screen-pos-init",
        lambda page: _declencher_evenement_socket_client(page, "app_state", {
            "state": "position_initiale",
            "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
            "expected_fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR",
            "color": "white", "puzzle": False,
        }),
    ),
    (
        "#labo-board",
        "#screen-labo",
        lambda page: (
            _declencher_evenement_socket_client(page, "app_state", {"state": "labo"}),
            _declencher_evenement_socket_client(page, "labo_init", {
                "human_color": "white", "engine_label": "Test",
            }),
        ),
    ),
])
def test_echiquier_carre_et_croissant_avec_la_fenetre(
    _viewport_restaure, board_selector, screen_selector, setup
):
    """L'échiquier (position initiale — commune à tous les modes de jeu —
    et laboratoire, deux des écrans cités par l'issue) reste carré à
    chaque résolution, grossit avec la fenêtre (jamais bloqué sur un
    palier fixe comme avant ce correctif : plafond unique 660px quelle
    que soit la résolution), et reste dans les bornes --bd-min/--bd-max
    (valeurs calculées, voir main.css) sans jamais faire déborder la
    page."""
    page = _viewport_restaure
    setup(page)
    page.wait_for_selector(screen_selector, state="visible", timeout=5000)

    tailles = []
    for width, height in _RESOLUTIONS:
        page.set_viewport_size({"width": width, "height": height})
        box = _board_box(page, board_selector)
        assert abs(box["width"] - box["height"]) <= 2, (
            f"Échiquier non carré à {width}x{height} : {box['width']}x{box['height']}"
        )
        # Bornes larges mais significatives : le plancher jouable (--bd-min,
        # commun à tous les écrans depuis #398) descend à 17.5rem (~245px à
        # 14px de racine) ; le plafond (--bd-max, commun, relevé par #398)
        # atteint 50rem, ~1350px à 27px de racine (4K) — jamais 660px fixe
        # comme avant #397, ni plafonné vers 820-900px comme avant #398.
        assert 200 <= box["width"] <= 1400, (
            f"Taille d'échiquier hors bornes raisonnables à {width}x{height} : "
            f"{box['width']}px"
        )
        assert _sans_debordement_horizontal(page), (
            f"Débordement horizontal ({screen_selector}) à {width}x{height}"
        )
        tailles.append(box["width"])

    # Croissance avec la résolution — jamais strictement décroissant (une
    # tolérance de 1px absorbe l'arrondi sous-pixel du moteur de rendu).
    for i in range(1, len(tailles)):
        assert tailles[i] >= tailles[i - 1] - 1, (
            f"L'échiquier a RÉTRÉCI entre {_RESOLUTIONS[i-1]} ({tailles[i-1]}px) "
            f"et {_RESOLUTIONS[i]} ({tailles[i]}px)"
        )
    # Croissance significative entre le plus petit et le plus grand écran —
    # reproduction directe du bug #397 ("échiquier ~540px à toute résolution").
    assert tailles[-1] - tailles[0] > 50, (
        f"Pas de croissance notable entre {_RESOLUTIONS[0]} ({tailles[0]}px) "
        f"et {_RESOLUTIONS[-1]} ({tailles[-1]}px) — échiquier probablement "
        f"bloqué sur une taille fixe"
    )

    _retour_menu(page)


@pytest.mark.parametrize("width,height", _RESOLUTIONS)
def test_pavage_cases_sans_chevauchement_ni_trou(_viewport_restaure, width, height):
    """Les 64 cases de l'échiquier "position initiale" pavent exactement
    le carré de l'échiquier, sans trou ni chevauchement, à chaque
    résolution. Les clics/glisser-déposer, surbrillances et superpositions
    (flèches d'analyse, cases rouges de position illégale) ciblent une
    case par son identifiant DOM (`closest(".square")`, jamais une
    coordonnée en pixels figée — voir app.js::_virtOnSquareClick et
    drawReviewArrows, qui relit `getBoundingClientRect()` en direct) : un
    pavage exact est donc la condition géométrique suffisante pour que
    Playwright (qui clique toujours au centre visuel d'un élément) vise la
    bonne case à N'IMPORTE QUELLE taille d'échiquier, y compris les tailles
    non entières produites par la mise à l'échelle continue (vw/vh/rem)
    introduite par ce correctif."""
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "position_initiale",
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "expected_fen": "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR",
        "color": "white", "puzzle": False,
    })
    page.wait_for_selector("#screen-pos-init", state="visible", timeout=5000)

    board_box = _board_box(page, "#board-pos-init")
    boxes = page.evaluate(
        "() => Array.from(document.querySelectorAll('#board-pos-init .square'))"
        ".map(el => el.getBoundingClientRect())"
        ".map(r => ({x: r.x, y: r.y, width: r.width, height: r.height}))"
    )
    assert len(boxes) == 64, f"64 cases attendues, {len(boxes)} trouvées"

    xs = sorted({round(b["x"], 1) for b in boxes})
    ys = sorted({round(b["y"], 1) for b in boxes})
    assert len(xs) == 8, f"8 colonnes attendues, {len(xs)} positions x distinctes : {xs}"
    assert len(ys) == 8, f"8 lignes attendues, {len(ys)} positions y distinctes : {ys}"

    sq_w = board_box["width"] / 8
    sq_h = board_box["height"] / 8
    for prev, cur in zip(xs, xs[1:]):
        assert abs((cur - prev) - sq_w) <= 1.5, (
            f"Trou/chevauchement horizontal entre colonnes à {width}x{height} : "
            f"{prev} -> {cur} (pas attendu ~{sq_w:.2f})"
        )
    for prev, cur in zip(ys, ys[1:]):
        assert abs((cur - prev) - sq_h) <= 1.5, (
            f"Trou/chevauchement vertical entre lignes à {width}x{height} : "
            f"{prev} -> {cur} (pas attendu ~{sq_h:.2f})"
        )

    _retour_menu(page)
