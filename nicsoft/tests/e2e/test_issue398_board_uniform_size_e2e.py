"""
nicsoft/tests/e2e/test_issue398_board_uniform_size_e2e.py — AlChess

Issue #398 (retouche de #397) : à fenêtre égale, l'échiquier avait une
taille très différente d'un écran à l'autre (~820px en partie libre/
analyse/Lichess, ~620px au laboratoire, ~575px en retranscription/
ouvertures — tous plafonnés bien en-dessous de la place réellement
disponible), restait mal centré (panneau collé au bord de la page avec un
grand vide avant l'échiquier sur l'écran des problèmes Lichess — bascule
`.screen-board-layout` en `display:flex` côté JS alors que le CSS ne
définissait qu'un `grid-template-columns`, donc une colonne gauche vide
sans largeur réelle au lieu d'un repère de centrage), et le laboratoire
centrait l'échiquier verticalement (vide au-dessus) au lieu d'aligner son
haut sur celui des panneaux.

Ce correctif unifie --bd-min/--bd-max (communs à tous les écrans avec
échiquier, voir main.css) et donne le MÊME --bd-vw-offset/--bd-vh-offset
aux écrans "jeu" (#screen-game, partie ET analyse), "ouvertures"
(#screen-opening-explorer-play à l'époque, après déplacement de sa rangée
Précédent/Suivant hors du flux vertical — écran supprimé par l'issue #531),
"retranscription" (#screen-retrans-game, après déplacement de son texte
d'aide) et "problème"/mise en place (.screen-board-layout) — leur --bd-size
est donc calculé par EXACTEMENT la même formule CSS, pas seulement une
valeur approchante.

Ce test couvre : taille identique entre ces familles d'écrans (3 depuis le
retrait de la famille "ouvertures", #531) à chacune des 4 résolutions de
#397, centrage de l'échiquier dans sa zone (entre les panneaux pour les
écrans à 3 colonnes — dont #screen-lichess-puzzle depuis l'issue #548,
colonne de gauche ajoutée pour le bloc Solution + "Résultats de la
séance" — dans la page pour l'écran à 2 blocs restant, #screen-pos-init),
alignement vertical du laboratoire, et absence de débordement (horizontal
ET vertical, contrairement à #397 qui ne vérifiait que l'horizontal).
"""
import pytest

pytestmark = pytest.mark.slow

_VIEWPORT_DEFAUT = {"width": 1400, "height": 900}
_RESOLUTIONS = [
    (1366, 768),
    (1920, 1080),
    (2560, 1440),
    (3840, 2160),
]

_FEN_INIT = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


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
    l'écran affiché ici par simulation juste avant/pendant la vérification
    (observé : #screen-pos-init, #screen-retrans-game). Une fois
    gelé, seul un déclenchement explicite de _declencher_evenement_socket_
    client (marqué __test_synthetic) atteint encore les handlers réels de
    app.js ; un évènement réseau réel reçu pendant ce gel est ignoré plutôt
    que de changer d'écran. Voir _degeler_app_state_reseau (symétrique)."""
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
    # "app_state" : seul canal qui bascule l'écran affiché (app.js) — gelé
    # avant déclenchement et marqué synthétique pour passer malgré le gel,
    # voir _geler_app_state_reseau (issue #405).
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


def _sans_debordement(page):
    """Ni horizontal ni vertical — #397 ne vérifiait que scrollWidth ;
    l'échiquier remplissant désormais agressivement la hauteur
    disponible, un débordement vertical (texte/rangée poussée hors
    page) est tout aussi possible qu'un débordement horizontal."""
    return page.evaluate(
        "() => document.documentElement.scrollWidth <= "
        "document.documentElement.clientWidth + 1 && "
        "document.documentElement.scrollHeight <= "
        "document.documentElement.clientHeight + 1"
    )


def _box(page, selector):
    box = page.locator(selector).bounding_box()
    assert box is not None, f"{selector} introuvable ou invisible"
    return box


@pytest.fixture
def _viewport_restaure(at_menu):
    yield at_menu
    # Filet de sécurité (issue #405) : si le corps du test lève avant son
    # _retour_menu() final, le gel resterait actif pour le test suivant
    # (page/session partagée) et avalerait son VRAI "app_state" de
    # confirmation — toujours dégeler ici, même en cas d'échec.
    _degeler_app_state_reseau(at_menu)
    at_menu.set_viewport_size(_VIEWPORT_DEFAUT)


def _montrer_jeu(page):
    _declencher_evenement_socket_client(page, "app_state", {"state": "playing"})
    page.wait_for_selector("#screen-game", state="visible", timeout=5000)


def _montrer_retranscription(page):
    # "retranscription_init" (seul) ne masque QUE l'écran de sélection
    # (#screen-retranscription) — jamais #screen-menu, qui n'est masqué que
    # par le handler "app_state" général : dans l'appli réelle, on y passe
    # toujours par un "app_state" (state=retranscription) avant cet
    # évènement ; sans lui ici, #screen-menu restait affiché EN PLUS de
    # #screen-retrans-game, empilés par le body en display:flex (faux
    # débordement vertical, constaté en déboguant ce test).
    _declencher_evenement_socket_client(page, "app_state", {"state": "retranscription"})
    _declencher_evenement_socket_client(page, "retranscription_init", {
        "white": "A", "black": "B", "mode": "libre", "fen": _FEN_INIT,
    })
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)


def _montrer_probleme(page):
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "lichess_puzzle_playing", "fen": _FEN_INIT, "color": "white",
        "puzzle_id": "pzl1", "rating": 1500,
    })
    page.wait_for_selector("#screen-lichess-puzzle", state="visible", timeout=5000)


def _montrer_position_initiale(page):
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "position_initiale", "fen": _FEN_INIT,
        "expected_fen": _FEN_INIT, "color": "white", "puzzle": False,
    })
    page.wait_for_selector("#screen-pos-init", state="visible", timeout=5000)


def _montrer_labo(page):
    _declencher_evenement_socket_client(page, "app_state", {"state": "labo"})
    _declencher_evenement_socket_client(page, "labo_init", {
        "human_color": "white", "engine_label": "Test",
    })
    page.wait_for_selector("#screen-labo", state="visible", timeout=5000)


# ── Taille identique entre jeu (= analyse, même écran #screen-game),
# retranscription et problème — issue #398, point 6 (famille "ouvertures"
# retirée avec #screen-opening-explorer-play, issue #531) ───────────────

_ECRANS_GROUPE_IDENTIQUE = [
    ("jeu", _montrer_jeu, "#board"),
    ("retranscription", _montrer_retranscription, "#retrans-board"),
    ("probleme", _montrer_probleme, "#board-lichess-puzzle"),
]


def test_taille_identique_entre_les_ecrans_du_groupe(_viewport_restaure):
    """À fenêtre égale, les écrans du groupe partagent désormais EXACTEMENT
    les mêmes --bd-min/--bd-max/--bd-vw-offset/--bd-vh-offset (main.css) :
    leur --bd-size est donc la même formule, pas seulement une valeur
    proche — tolérance de quelques px pour l'arrondi sous-pixel du moteur
    de rendu, jamais pour une différence de réglage."""
    page = _viewport_restaure
    for width, height in _RESOLUTIONS:
        page.set_viewport_size({"width": width, "height": height})
        tailles = {}
        for nom, montrer, selector in _ECRANS_GROUPE_IDENTIQUE:
            # Repasse par le menu avant chaque écran : les évènements socket
            # simulés ici ne masquent que LEUR propre écran (jamais les
            # autres, à la différence du vrai app_state serveur), donc sans
            # ce détour l'écran précédent resterait affiché en dessous —
            # faux débordement vertical, body en display:flex empilant les
            # deux (constaté en déboguant ce test, pas un bug de l'appli).
            _retour_menu(page)
            montrer(page)
            box = _box(page, selector)
            assert abs(box["width"] - box["height"]) <= 2, (
                f"Échiquier non carré sur l'écran {nom} à {width}x{height}"
            )
            tailles[nom] = box["width"]
            assert _sans_debordement(page), (
                f"Débordement (écran {nom}) à {width}x{height}"
            )

        ref_nom, ref_taille = "jeu", tailles["jeu"]
        for nom, taille in tailles.items():
            assert abs(taille - ref_taille) <= 3, (
                f"Échiquier différent entre {ref_nom} ({ref_taille}px) et "
                f"{nom} ({taille}px) à {width}x{height} : {tailles}"
            )

        # Reproduction directe du résultat attendu par l'issue : sur un
        # grand écran, l'échiquier doit largement dépasser l'ancien
        # plafond (~820-900px) — au moins 1000px dès 2560x1440.
        if (width, height) == (2560, 1440):
            assert ref_taille >= 1000, (
                f"Échiquier encore trop petit à {width}x{height} : {ref_taille}px"
            )

    _retour_menu(page)


# ── Centrage — "dans la zone entre les panneaux" pour les écrans à 3
# colonnes (le texte de l'issue, point 3, est explicite sur ce point : ce
# n'est pas un centrage dans la page entière, les panneaux gauche/droite
# ayant des largeurs différentes par conception) ─────────────────────────

@pytest.mark.parametrize("montrer,screen_selector,board_selector,left_selector,right_selector", [
    # board_selector : enveloppe échiquier + coordonnées de rang (comme le
    # centrage lui-même, qui porte sur toute la colonne centre, pas sur
    # juste la grille 8x8 — sinon la colonne des rangs, visible d'un seul
    # côté, décale artificiellement la mesure.
    (_montrer_jeu, "#screen-game", "#board-wrapper", "#left-panel", "#panel"),
    (_montrer_retranscription, "#screen-retrans-game", "#retrans-board-wrapper", "#retrans-left", "#retrans-right"),
    # #screen-lichess-puzzle (issue #548) : passé de 2 blocs à 3 colonnes
    # (.lichess-puzzle-col-left ajoutée à gauche de l'échiquier pour le
    # bloc Solution + "Résultats de la séance") — retiré de
    # test_groupe_echiquier_panneau_centre_dans_la_page ci-dessous, qui ne
    # couvre plus que #screen-pos-init (resté à 2 blocs).
    (_montrer_probleme, "#screen-lichess-puzzle", "#screen-lichess-puzzle .pos-init-board-col",
     "#screen-lichess-puzzle .lichess-puzzle-col-left", "#screen-lichess-puzzle .pos-init-panel"),
])
def test_echiquier_centre_dans_sa_zone_entre_panneaux(
    _viewport_restaure, montrer, screen_selector, board_selector, left_selector, right_selector
):
    page = _viewport_restaure
    # Repasse par le menu : évite l'empilement avec l'écran du cas de
    # paramétrage précédent (session Playwright partagée).
    _retour_menu(page)
    page.set_viewport_size({"width": 2560, "height": 1440})
    montrer(page)
    page.wait_for_selector(screen_selector, state="visible", timeout=5000)

    board = _box(page, board_selector)
    left = _box(page, left_selector)
    right = _box(page, right_selector)

    marge_gauche = board["x"] - (left["x"] + left["width"])
    marge_droite = right["x"] - (board["x"] + board["width"])
    assert marge_gauche >= -1 and marge_droite >= -1, (
        f"Échiquier chevauchant un panneau ({screen_selector}) : "
        f"marge gauche={marge_gauche}, marge droite={marge_droite}"
    )
    assert abs(marge_gauche - marge_droite) <= 5, (
        f"Échiquier mal centré dans sa zone ({screen_selector}) : "
        f"marge gauche={marge_gauche}px, marge droite={marge_droite}px"
    )
    _retour_menu(page)


# ── Centrage "dans la page" — écrans à 2 blocs (échiquier + unique
# panneau, sans panneau gauche réel) : reproduction directe du bug où
# .screen-board-layout basculait en display:flex côté JS alors que son
# CSS ne définissait qu'un grid-template-columns (donc jamais appliqué) et
# sa fausse colonne gauche vide n'avait aucune largeur réelle sous flex —
# le groupe restait collé à gauche avec tout le vide à droite (issue #398,
# point 2) ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("montrer,screen_selector,board_selector,panel_selector", [
    # board_selector : toute la colonne échiquier (labels + coordonnées de
    # rang, visibles en permanence côté problème Lichess), pas juste la
    # grille 8x8 — même raison que le test de centrage "entre panneaux".
    # #screen-lichess-puzzle n'est plus un écran à 2 blocs depuis l'issue
    # #548 (colonne de gauche ajoutée) — voir désormais
    # test_echiquier_centre_dans_sa_zone_entre_panneaux ci-dessus.
    (_montrer_position_initiale, "#screen-pos-init", ".pos-init-board-col", ".pos-init-panel"),
])
def test_groupe_echiquier_panneau_centre_dans_la_page(
    _viewport_restaure, montrer, screen_selector, board_selector, panel_selector
):
    page = _viewport_restaure
    # Repasse par le menu : évite l'empilement avec l'écran précédent.
    _retour_menu(page)
    page.set_viewport_size({"width": 2560, "height": 1440})
    montrer(page)
    page.wait_for_selector(screen_selector, state="visible", timeout=5000)

    board = _box(page, f"{screen_selector} {board_selector}")
    panel = _box(page, f"{screen_selector} {panel_selector}")

    groupe_gauche = board["x"]
    groupe_droite = 2560 - (panel["x"] + panel["width"])
    assert panel["x"] >= board["x"] + board["width"] - 1, (
        f"Panneau chevauchant l'échiquier ({screen_selector})"
    )
    # Ancien bug : le panneau touchait quasiment le bord droit de la page
    # (marge droite proche de 0) pendant que l'échiquier restait collé à
    # gauche (marge gauche proche de 0 aussi, mais surtout très inférieure
    # à la marge droite) — désormais un groupe centré, marges comparables.
    assert panel["x"] + panel["width"] <= 2560 - 20, (
        f"Panneau collé au bord droit de la page ({screen_selector}) : "
        f"se termine à {panel['x'] + panel['width']}px sur 2560"
    )
    assert abs(groupe_gauche - groupe_droite) <= 40, (
        f"Groupe échiquier+panneau mal centré dans la page ({screen_selector}) : "
        f"marge gauche={groupe_gauche}px, marge droite={groupe_droite}px"
    )
    _retour_menu(page)


# ── Laboratoire : plus de centrage vertical (vide au-dessus) — l'échiquier
# doit désormais aligner son haut sur celui des panneaux latéraux (issue
# #398, point 3) ──────────────────────────────────────────────────────────

def test_labo_echiquier_aligne_en_haut_pas_de_vide_au_dessus(_viewport_restaure):
    page = _viewport_restaure
    page.set_viewport_size({"width": 2560, "height": 1440})
    _montrer_labo(page)

    board = _box(page, "#labo-board-wrapper")
    left_panel = _box(page, ".labo-col-left")

    # Avant ce correctif, `.labo-col-center` avait `justify-content:center`
    # avec une hauteur figée à `100vh - 3.75rem` : l'échiquier flottait au
    # milieu de cette colonne, loin du haut des panneaux (vide mesuré de
    # plusieurs centaines de px sur un grand écran).
    assert abs(board["y"] - left_panel["y"]) <= 80, (
        f"Vide au-dessus de l'échiquier du laboratoire : échiquier à "
        f"y={board['y']}, panneau gauche à y={left_panel['y']}"
    )
    _retour_menu(page)


# ── Aucune des 4 résolutions de #397 ne doit faire déborder un des écrans
# touchés par ce correctif (vertical désormais vérifié aussi) ────────────

@pytest.mark.parametrize("montrer,screen_selector", [
    (_montrer_jeu, "#screen-game"),
    (_montrer_retranscription, "#screen-retrans-game"),
    (_montrer_probleme, "#screen-lichess-puzzle"),
    (_montrer_position_initiale, "#screen-pos-init"),
    (_montrer_labo, "#screen-labo"),
])
def test_aucun_debordement_horizontal_ni_vertical(_viewport_restaure, montrer, screen_selector):
    page = _viewport_restaure
    # Repasse par le menu avant de commencer : évite qu'un écran laissé
    # affiché par le cas de paramétrage précédent reste empilé en dessous
    # (voir commentaire équivalent plus haut).
    _retour_menu(page)
    for width, height in _RESOLUTIONS:
        page.set_viewport_size({"width": width, "height": height})
        montrer(page)
        page.wait_for_selector(screen_selector, state="visible", timeout=5000)
        assert _sans_debordement(page), (
            f"Débordement ({screen_selector}) à {width}x{height}"
        )
    _retour_menu(page)


