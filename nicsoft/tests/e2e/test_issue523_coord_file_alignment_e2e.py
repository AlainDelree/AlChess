"""
nicsoft/tests/e2e/test_issue523_coord_file_alignment_e2e.py — AlChess

Issue #523, Partie B : la bande des lettres a-h (.coord-file) était décalée
vers la gauche par rapport à l'échiquier sur plusieurs écrans — deux
mécanismes distincts, déjà décrits dans docs/contexte/interface.md (#501) :

1. `.pos-init-board-col` (align-items:center, partagée) centre `.coord-file`
   dans sa rangée la plus large (coord-rank + échiquier), pas dans
   l'échiquier seul — décalage d'une DEMI-largeur de coord-rank (~9px à
   1912×958). Concerne #screen-pos-init, #screen-lichess-puzzle et le
   panneau position de "Nouvelle position" des Finales.
2. `.exr-board-wrapper`/`.labo-board-wrapper`/`.expl-play-board-wrapper`
   (flex-direction:column, étirement par défaut) avaient un `width:100%`
   explicite sur leur `.coord-file`, qui reproduit la largeur de la rangée
   coord-rank+échiquier au lieu de l'échiquier seul — décalage d'une
   largeur COMPLÈTE de coord-rank (~18px à 1912×958). Concerne Exercice/
   Drill, Laboratoire, explorateur d'ouvertures.

Correction commune aux deux mécanismes : `align-self: flex-end` sur
`.coord-file` (déjà le motif validé pour #screen-finale-playing depuis
#501) — jamais sur les écrans déjà bons (jeu, Finales-jeu, retranscription),
couverts ici aussi en garde de non-régression.

Mesure par getBoundingClientRect() (centre de la 1re/dernière lettre comparé
au centre attendu de la 1re/8e colonne de l'échiquier), pas par relecture de
la formule CSS — même esprit que test_issue398_board_uniform_size_e2e.py.
Tolérance de 3px : la bande a un padding horizontal propre (`.coord-file`,
`0 0.125rem`, ~2px à 1912×958) qui décale symétriquement les deux bords de
quelques px, sans rapport avec le bug corrigé ici (vérifié : identique sur
les écrans toujours restés bons).
"""
import pytest

pytestmark = pytest.mark.slow

_FEN_INIT = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
_TOLERANCE_PX = 3


def _declencher_evenement_socket_client(page, event, data):
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


def _go_menu(page):
    page.evaluate("sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _montrer_jeu(page):
    _declencher_evenement_socket_client(page, "app_state", {"state": "playing"})
    page.wait_for_selector("#screen-game", state="visible", timeout=5000)


def _montrer_position_initiale_puzzle(page, flip=False):
    """Coordonnées visibles uniquement pour un problème Lichess (data.puzzle,
    issue #363 point 1) — c'est ce cas qui porte réellement une bande de
    lettres sur cet écran, voir docs/contexte/interface.md."""
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "position_initiale", "fen": _FEN_INIT,
        "expected_fen": _FEN_INIT, "color": "black" if flip else "white", "puzzle": True,
    })
    page.wait_for_selector("#screen-pos-init", state="visible", timeout=5000)


def _montrer_puzzle_lichess(page, flip=False):
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "lichess_puzzle_playing", "fen": _FEN_INIT,
        "color": "black" if flip else "white",
        "puzzle_id": "pzl1", "rating": 1500,
    })
    page.wait_for_selector("#screen-lichess-puzzle", state="visible", timeout=5000)


def _montrer_exercice_running(page, flip=False):
    page.evaluate("() => { _virtualMode = false; }")
    _declencher_evenement_socket_client(page, "app_state", {"state": "exercice_running"})
    page.wait_for_selector("#screen-exercice-running", state="visible", timeout=5000)
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {"id": "ligne1", "nom": "Ligne test", "camp_suggere": "white",
                      "drill_lignes": None, "drill_groupe": None},
        "human_color": "black" if flip else "white", "variete": 1,
    })


def _montrer_labo(page, flip=False):
    _declencher_evenement_socket_client(page, "app_state", {"state": "labo"})
    _declencher_evenement_socket_client(page, "labo_init", {
        "human_color": "white", "engine_label": "Test",
    })
    page.wait_for_selector("#screen-labo", state="visible", timeout=5000)
    if flip:
        page.evaluate("() => laboFlipBoard()")


def _montrer_finale_np_position(page, flip=False):
    # "app_state" (state=finale_np) transmet directement les champs lus par
    # finaleNpRender(data) (voir app.js: "if (data.state === 'finale_np')
    # finaleNpRender(data);") — jamais un évènement séparé.
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "finale_np", "fen": _FEN_INIT,
        "camp_alain": "noirs" if flip else "blancs",
        "trait": "blancs", "trait_modifiable": True,
        "parties": [], "partie_index": None,
    })
    page.wait_for_selector("#screen-finale-np", state="visible", timeout=5000)
    page.wait_for_selector("#finale-np-position-panel", state="visible", timeout=5000)


def _montrer_finale_playing(page, flip=False):
    # "app_state" (state=finale_playing) appelle finaleInitPlaying(data),
    # qui ne construit pas l'échiquier lui-même — "finale_etat" (évènement
    # séparé) le fait (voir app_finales.js).
    _declencher_evenement_socket_client(page, "app_state", {"state": "finale_playing", "nom": "Test"})
    page.wait_for_selector("#screen-finale-playing", state="visible", timeout=5000)
    _declencher_evenement_socket_client(page, "finale_etat", {
        "fen": _FEN_INIT, "camp_alain": "noirs" if flip else "blancs", "etape": "partie_libre",
    })


def _montrer_retranscription(page, flip=False):
    _declencher_evenement_socket_client(page, "app_state", {"state": "retranscription"})
    _declencher_evenement_socket_client(page, "retranscription_init", {
        "white": "A", "black": "B", "mode": "partie", "fen": _FEN_INIT,
        "moves": [], "move_clocks": {}, "arbiter_additions": {},
    })
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    if flip:
        page.evaluate("() => retransFlip()")


def _montrer_ouvertures(page, flip=False):
    _declencher_evenement_socket_client(page, "app_state", {"state": "opening_explorer"})
    _declencher_evenement_socket_client(page, "explorer_state", {
        "fen": _FEN_INIT, "opening_name": "Test", "move_index": 0,
        "at_start": True, "end_of_line": False, "camp": "black" if flip else "white",
    })
    page.wait_for_selector("#screen-opening-explorer-play", state="visible", timeout=5000)


_ECRANS = [
    ("jeu", _montrer_jeu, "#board", "#coord-file"),
    ("mise_en_place_puzzle", _montrer_position_initiale_puzzle, "#board-pos-init", "#pi-coord-file"),
    ("puzzle_lichess", _montrer_puzzle_lichess, "#board-lichess-puzzle", "#lp-coord-file"),
    ("exercice_drill", _montrer_exercice_running, "#ex-board", "#ex-coord-file"),
    ("laboratoire", _montrer_labo, "#labo-board", "#labo-coord-file"),
    ("finale_nouvelle_position", _montrer_finale_np_position, "#finale-np-board", "#finale-np-coord-file"),
    ("finale_jeu", _montrer_finale_playing, "#finale-board", "#finale-coord-file"),
    ("retranscription", _montrer_retranscription, "#retrans-board", "#retrans-coord-file"),
    ("explorateur_ouvertures", _montrer_ouvertures, "#expl-board", "#expl-coord-file"),
]

# Écrans où l'échiquier retourné est mesuré en plus (issue #523, Partie B,
# dernier point) — "jeu" exclu : aucun mécanisme de retournement simple
# exposé par "app_state" seul pour ce scénario synthétique, sans rapport
# avec le bug corrigé ici (align-self:flex-end est indépendant du sens
# d'affichage, déjà vérifié manuellement sur cet écran).
_ECRANS_RETOURNES = [e for e in _ECRANS if e[0] != "jeu"]


def _mesurer_alignement(page, board_sel, file_sel):
    return page.evaluate(
        """([boardSel, fileSel]) => {
          const board = document.querySelector(boardSel);
          const file = document.querySelector(fileSel);
          const spans = file.querySelectorAll('span');
          const br = board.getBoundingClientRect();
          const first = spans[0].getBoundingClientRect();
          const last = spans[spans.length - 1].getBoundingClientRect();
          const sq = (br.right - br.left) / 8;
          return {
            offset_left: (first.left + first.right) / 2 - (br.left + sq / 2),
            offset_right: (last.left + last.right) / 2 - (br.right - sq / 2),
          };
        }""",
        [board_sel, file_sel],
    )


@pytest.fixture
def _ecran_restaure(at_menu):
    yield at_menu
    _go_menu(at_menu)


@pytest.mark.parametrize("nom, montrer, board_sel, file_sel", _ECRANS, ids=[n for n, *_ in _ECRANS])
def test_bande_des_lettres_alignee_sous_lechiquier(_ecran_restaure, nom, montrer, board_sel, file_sel):
    page = _ecran_restaure
    montrer(page)
    page.wait_for_function(
        "([s]) => document.querySelector(s) && document.querySelector(s).children.length > 0",
        arg=[file_sel],
        timeout=5000,
    )
    res = _mesurer_alignement(page, board_sel, file_sel)
    assert abs(res["offset_left"]) <= _TOLERANCE_PX, (nom, res)
    assert abs(res["offset_right"]) <= _TOLERANCE_PX, (nom, res)


@pytest.mark.parametrize("nom, montrer, board_sel, file_sel", _ECRANS_RETOURNES, ids=[n for n, *_ in _ECRANS_RETOURNES])
def test_bande_des_lettres_alignee_echiquier_retourne(_ecran_restaure, nom, montrer, board_sel, file_sel):
    page = _ecran_restaure
    montrer(page, flip=True)
    page.wait_for_function(
        "([s]) => document.querySelector(s) && document.querySelector(s).children.length > 0",
        arg=[file_sel],
        timeout=5000,
    )
    res = _mesurer_alignement(page, board_sel, file_sel)
    assert abs(res["offset_left"]) <= _TOLERANCE_PX, (nom, res)
    assert abs(res["offset_right"]) <= _TOLERANCE_PX, (nom, res)
