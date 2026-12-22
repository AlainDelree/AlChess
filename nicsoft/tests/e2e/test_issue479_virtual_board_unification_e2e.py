"""
nicsoft/tests/e2e/test_issue479_virtual_board_unification_e2e.py — AlChess

Issue #479 : nettoyage après le découpage d'app.js (3) — les trois
logiques de clic sur échiquier virtuel quasi identiques (_virtOnSquareClick
pour la partie #board, _virtOnExSquareClick pour les exercices #ex-board,
_virtOnLaboSquareClick pour le Laboratoire #labo-board), ainsi que
renderBoardWithErrors (app.js) et laboRenderBoardWithErrors (app_labo.js)
qui faisaient la même comparaison/le même marquage des cases en erreur sur
deux échiquiers différents, ont été unifiées (app.js::_VIRT_BOARDS /
_virtMakeSquareClickHandler / _virtMarkErrorSquares — voir
CHANGELOG-479.md).

Ces tests décrivent le comportement des trois échiquiers (sélection/
désélection, changement de sélection, clic invalide, affichage des cases
légales selon la préférence utilisateur, coup légal → un seul
"virtual_move", promotion, activation répétée) et du marquage des cases en
erreur pour la partie et le Laboratoire : ils passaient déjà sur le code
d'AVANT la réécriture et continuent de passer SANS modification après
elle — c'est le but même de ce fichier.

Jamais de vraie logique de clic pour les exercices et le Laboratoire via un
chemin différent de la partie : seule l'exception documentée par l'issue
(exercices : la couleur autorisée au premier clic est celle du joueur
humain, `_exHumanColor`, pas celle qui a le trait) a un test dédié.

Page/session socket.io PARTAGÉES avec les autres fichiers e2e (fixture
`at_menu`, voir conftest.py) — mode virtuel, préférence d'affichage des
coups légaux et écran sont restaurés à la fin de chaque test.
"""
import pytest

pytestmark = pytest.mark.slow

# Position avec un coup de capture disponible (cavalier blanc c2 → d4, coups
# vides a1/a3/b4/e3) — sert à distinguer cases vides/prises et à vérifier
# les coups légaux.
_FEN_CAPTURE_PLACEMENT = "4k3/8/8/8/3p4/8/2N5/4K3"
_FEN_CAPTURE = _FEN_CAPTURE_PLACEMENT + " w - - 0 1"

# Position à un coup de la promotion (pion blanc e7 → e8).
_FEN_PROMO_PLACEMENT = "7k/4P3/8/8/8/8/8/4K3"
_FEN_PROMO = _FEN_PROMO_PLACEMENT + " w - - 0 1"


def _fire(page, event, data):
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


def _retour_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _click(page, sq_id):
    page.evaluate("(id) => document.getElementById(id).click()", sq_id)


def _classes(page, sq_id):
    return page.evaluate(
        "(id) => { const el = document.getElementById(id); return el ? Array.from(el.classList) : null; }",
        sq_id,
    )


def _virt_selected(page):
    return page.evaluate("() => _virtSelected")


def _capture_virtual_moves(page, action):
    """Exécute `action(page)` en interceptant socket.emit("virtual_move", …)
    — retourne la liste des coups capturés, jamais un vrai coup envoyé."""
    page.evaluate(
        """() => {
            window.__479captured = [];
            window.__479origEmit = socket.emit;
            socket.emit = function(name, data) {
                if (name === "virtual_move") { window.__479captured.push(data); return; }
                return window.__479origEmit.apply(this, arguments);
            };
        }"""
    )
    try:
        action(page)
    finally:
        page.evaluate("() => { socket.emit = window.__479origEmit; }")
    return page.evaluate("() => window.__479captured")


# ── Mise en place de chaque échiquier ────────────────────────────────────────

def _init_party(page, fen=_FEN_CAPTURE, color="white"):
    page.evaluate("() => { _virtualMode = true; }")
    _fire(page, "app_state", {"state": "playing"})
    _fire(page, "init", {
        "fen": fen, "player": "Test479", "color": color, "level": 1,
        "pause": None, "analyse": True, "opponent": "TestEngine",
        "engine_type": "stockfish",
    })
    page.wait_for_selector("#panel-playing", state="visible", timeout=5000)


def _init_exercices(page, fen=_FEN_CAPTURE, human_color="white", human_turn=True):
    page.evaluate("() => { _virtualMode = true; }")
    _fire(page, "app_state", {"state": "exercice_running"})
    _fire(page, "exercice_init", {"human_color": human_color, "ouverture": {}, "variete": 1})
    _fire(page, "exercice_position", {
        "fen": fen, "from": None, "to": None, "human_turn": human_turn, "move_num": 1,
    })
    page.wait_for_selector("#screen-exercice-running", state="visible", timeout=5000)


def _init_labo(page, fen=_FEN_CAPTURE, human_color="white", engine_turn=False):
    page.evaluate("() => { _virtualMode = true; }")
    _fire(page, "app_state", {"state": "labo"})
    _fire(page, "labo_init", {"human_color": human_color, "engine_label": "Test479"})
    _fire(page, "labo_position", {
        "fen": fen.split(" ")[0], "full_fen": fen, "from": None, "to": None,
        "turn": "white", "engine_turn": engine_turn, "auto": False,
        "in_check": False, "can_undo": False, "can_export": False,
    })
    page.wait_for_selector("#screen-labo", state="visible", timeout=5000)


@pytest.fixture
def virt_state(at_menu):
    page = at_menu
    legal_pref_avant = page.evaluate("() => _virtShowLegal")
    yield page
    page.evaluate(
        """() => {
            const overlay = document.getElementById('virt-promo-overlay');
            if (overlay) overlay.remove();
            _virtSelected = null;
            _virtLegalDests = [];
            _virtualMode = false;
        }"""
    )
    page.evaluate("(v) => { _virtShowLegal = v; }", legal_pref_avant)
    _retour_menu(page)


# ── Les 3 échiquiers : sélection / désélection / changement / clic invalide ──

_BOARDS = [
    ("party", _init_party, "sq-"),
    ("exercices", _init_exercices, "ex-sq-"),
    ("labo", _init_labo, "labo-sq-"),
]


@pytest.mark.parametrize("nom, init, prefix", _BOARDS, ids=[b[0] for b in _BOARDS])
def test_selection_puis_deselection_meme_case(virt_state, nom, init, prefix):
    page = virt_state
    init(page)
    sq_cavalier = f"{prefix}2-1"  # c2 : cavalier blanc

    _click(page, sq_cavalier)
    assert "virt-selected" in _classes(page, sq_cavalier)
    assert _virt_selected(page) == "2-1"

    _click(page, sq_cavalier)  # 2e clic sur la même case : désélectionne
    assert "virt-selected" not in _classes(page, sq_cavalier)
    assert _virt_selected(page) is None


@pytest.mark.parametrize("nom, init, prefix", _BOARDS, ids=[b[0] for b in _BOARDS])
def test_clic_piece_adverse_ou_case_vide_ne_selectionne_rien(virt_state, nom, init, prefix):
    page = virt_state
    init(page)

    _click(page, f"{prefix}4-7")  # e8 : roi noir — pièce adverse
    assert _virt_selected(page) is None
    assert "virt-selected" not in (_classes(page, f"{prefix}4-7") or [])

    _click(page, f"{prefix}0-3")  # a4 : case vide
    assert _virt_selected(page) is None


@pytest.mark.parametrize("nom, init, prefix", _BOARDS, ids=[b[0] for b in _BOARDS])
def test_changement_de_selection_vers_une_autre_piece_du_meme_camp(virt_state, nom, init, prefix):
    page = virt_state
    init(page)
    sq_cavalier = f"{prefix}2-1"  # c2
    sq_roi      = f"{prefix}4-0"  # e1 : roi blanc

    _click(page, sq_cavalier)
    assert _virt_selected(page) == "2-1"

    _click(page, sq_roi)  # autre pièce blanche : change la sélection
    assert _virt_selected(page) == "4-0"
    assert "virt-selected" in _classes(page, sq_roi)
    assert "virt-selected" not in _classes(page, sq_cavalier)


@pytest.mark.parametrize("nom, init, prefix", _BOARDS, ids=[b[0] for b in _BOARDS])
def test_cases_legales_affichees_selon_preference_prises_et_vides_distinguees(virt_state, nom, init, prefix):
    page = virt_state
    page.evaluate("() => { _virtShowLegal = true; }")
    init(page)

    _click(page, f"{prefix}2-1")  # c2 : cavalier

    # d4 (capture) et a1 (case vide) sont deux destinations légales du cavalier.
    assert "virt-legal-capture" in _classes(page, f"{prefix}3-3")
    assert "virt-legal" in _classes(page, f"{prefix}0-0")
    assert "virt-legal" not in _classes(page, f"{prefix}3-3")
    assert "virt-legal-capture" not in _classes(page, f"{prefix}0-0")


@pytest.mark.parametrize("nom, init, prefix", _BOARDS, ids=[b[0] for b in _BOARDS])
def test_cases_legales_non_affichees_si_preference_desactivee(virt_state, nom, init, prefix):
    page = virt_state
    page.evaluate("() => { _virtShowLegal = false; }")
    init(page)

    _click(page, f"{prefix}2-1")  # c2 : cavalier

    assert "virt-legal-capture" not in _classes(page, f"{prefix}3-3")
    assert "virt-legal" not in _classes(page, f"{prefix}0-0")
    assert "virt-selected" in _classes(page, f"{prefix}2-1")


@pytest.mark.parametrize("nom, init, prefix", _BOARDS, ids=[b[0] for b in _BOARDS])
def test_coup_legal_envoie_un_seul_virtual_move_avec_le_bon_coup(virt_state, nom, init, prefix):
    page = virt_state
    init(page)

    def _jouer(page):
        _click(page, f"{prefix}2-1")  # c2 : sélectionne le cavalier
        _click(page, f"{prefix}3-3")  # d4 : coup légal (capture)

    captured = _capture_virtual_moves(page, _jouer)
    assert captured == [{"uci": "c2d4"}]
    assert _virt_selected(page) is None


@pytest.mark.parametrize("nom, init, prefix", _BOARDS, ids=[b[0] for b in _BOARDS])
def test_echiquier_active_plusieurs_fois_un_clic_traite_une_seule_fois(virt_state, nom, init, prefix):
    """Issue #479 : l'activation répétée (ex. plusieurs "init" reçus de
    suite) ne doit jamais faire traiter un même clic deux fois. Si le
    handler était attaché deux fois, le clic de sélection déclencherait
    coup sur coup sélection PUIS désélection (même case), et la case
    resterait sans highlight — symptôme vérifié ici."""
    page = virt_state
    init(page)
    activate = {
        "party": "_virtActivateBoard",
        "exercices": "_virtActivateExBoard",
        "labo": "_virtActivateLaboBoard",
    }[nom]
    page.evaluate(f"() => {{ {activate}(); {activate}(); {activate}(); }}")

    _click(page, f"{prefix}2-1")  # c2 : un seul clic réel

    assert _virt_selected(page) == "2-1"
    assert "virt-selected" in _classes(page, f"{prefix}2-1")


# ── Promotion ─────────────────────────────────────────────────────────────

@pytest.mark.parametrize("nom, init, prefix", _BOARDS, ids=[b[0] for b in _BOARDS])
def test_promotion_affiche_le_choix_et_envoie_la_piece_choisie(virt_state, nom, init, prefix):
    page = virt_state
    init(page, fen=_FEN_PROMO)

    _click(page, f"{prefix}4-6")  # e7 : pion blanc

    def _choisir_destination_puis_piece(page):
        _click(page, f"{prefix}4-7")  # e8 : coup de promotion
        overlay = page.locator("#virt-promo-overlay")
        assert overlay.is_visible()
        boutons = page.locator("#virt-promo-overlay button")
        assert boutons.count() == 4
        boutons.nth(0).click()  # "Dame" — 1er bouton de _virtAskPromotion

    captured = _capture_virtual_moves(page, _choisir_destination_puis_piece)
    assert captured == [{"uci": "e7e8q"}]
    assert page.locator("#virt-promo-overlay").count() == 0


# ── Exception documentée : exercices — couleur du joueur, pas le trait ──────

def test_exercices_premier_clic_filtre_par_couleur_du_joueur_pas_par_le_trait(virt_state):
    """Issue #479 : _VIRT_BOARDS.exercices.firstClickColor() vaut
    _exHumanColor, jamais _chessInstance.turn() — exception explicitement
    demandée par l'issue (« au premier clic, la couleur autorisée est celle
    du joueur, pas celle qui a le trait »), conservée telle quelle dans
    l'unification.

    Constat fait en écrivant ce test, à signaler dans le rapport de clôture :
    cette distinction n'a AUCUN effet observable via un clic réel, dans
    aucun état atteignable. _virtGetLegalDests() (donc
    _chessInstance.moves({square})) ne renvoie de destinations que pour une
    case dont la pièce est de la couleur AU TRAIT — vérifié directement
    avec chess.js : .moves({square}) renvoie [] pour une pièce hors-trait,
    quelle que soit sa couleur. Si _exHumanColor diffère du trait, une
    pièce de cette couleur passe le 1er contrôle mais se fait de toute
    façon rejeter juste après par `dests.length === 0` — même résultat
    final qu'un contrôle par le trait. Les deux clics ci-dessous, dans une
    position où le trait (Noirs) diffère du joueur humain (Blancs), ne
    sélectionnent donc rien ni l'un ni l'autre : ce test ne peut donc
    vérifier que l'absence de régression sur ce résultat final (volontaire-
    ment sans dépendre d'un nom interne propre à l'unification, pour rester
    valide aussi bien avant qu'après elle, voir le module docstring)."""
    page = virt_state
    fen_trait_noir = "4k3/8/8/8/3p4/8/2N5/4K3 b - - 0 1"
    _init_exercices(page, fen=fen_trait_noir, human_color="white", human_turn=True)

    _click(page, "ex-sq-4-7")  # e8 : roi noir — rejeté par le contrôle de couleur
    assert _virt_selected(page) is None

    _click(page, "ex-sq-2-1")  # c2 : cavalier blanc — rejeté par dests vide (voir constat ci-dessus)
    assert _virt_selected(page) is None


# ── Cases en erreur — partie et Laboratoire ─────────────────────────────────

_EXPECTED_ERR = "4k3/8/8/8/3p4/8/2N5/4K3"
_PHYSICAL_ERR = "4k3/8/8/8/3p4/8/N7/4K3"  # cavalier vu en a2 au lieu de c2


def test_render_board_with_errors_marque_les_cases_differentes(virt_state):
    page = virt_state
    _init_party(page)

    page.evaluate(
        "([exp, phy]) => renderBoardWithErrors(exp, phy)",
        [_EXPECTED_ERR, _PHYSICAL_ERR],
    )

    assert "sq-error" in _classes(page, "sq-2-1")  # c2 attendu, absent physiquement
    assert "sq-error" in _classes(page, "sq-0-1")  # a2 pas attendu, vu physiquement
    assert "sq-error" not in _classes(page, "sq-4-0")  # roi blanc inchangé


def test_laboratoire_render_board_with_errors_marque_les_cases_differentes(virt_state):
    page = virt_state
    _init_labo(page)

    page.evaluate(
        "([exp, phy]) => laboRenderBoardWithErrors(exp, phy)",
        [_EXPECTED_ERR, _PHYSICAL_ERR],
    )

    assert "sq-error" in _classes(page, "labo-sq-2-1")
    assert "sq-error" in _classes(page, "labo-sq-0-1")
    assert "sq-error" not in _classes(page, "labo-sq-4-0")


@pytest.mark.parametrize("init_fn, prefix, fn_name", [
    (_init_party, "sq-", "renderBoardWithErrors"),
    (_init_labo, "labo-sq-", "laboRenderBoardWithErrors"),
], ids=["party", "labo"])
def test_pas_de_marque_si_positions_identiques_ou_physique_absente(virt_state, init_fn, prefix, fn_name):
    page = virt_state
    init_fn(page)

    page.evaluate(f"([exp, phy]) => {fn_name}(exp, phy)", [_EXPECTED_ERR, _EXPECTED_ERR])
    assert not any("sq-error" in (_classes(page, f"{prefix}{f}-{r}") or [])
                   for f in range(8) for r in range(8))

    page.evaluate(f"([exp, phy]) => {fn_name}(exp, phy)", [_EXPECTED_ERR, None])
    assert not any("sq-error" in (_classes(page, f"{prefix}{f}-{r}") or [])
                   for f in range(8) for r in range(8))


@pytest.mark.parametrize("init_fn, prefix, fn_name, render_fn_name", [
    (_init_party, "sq-", "renderBoardWithErrors", "renderBoard"),
    (_init_labo, "labo-sq-", "laboRenderBoardWithErrors", "laboRenderBoard"),
], ids=["party", "labo"])
def test_case_qui_devrait_etre_vide_est_videe(virt_state, init_fn, prefix, fn_name, render_fn_name):
    """Neutralise temporairement le rendu de position (renderBoard /
    laboRenderBoard, appelé en premier par renderBoardWithErrors /
    laboRenderBoardWithErrors) pour isoler le comportement du marquage des
    cases en erreur lui-même : SANS cette neutralisation, la case visée
    serait de toute façon déjà vidée par le rendu de la position attendue
    avant même le marquage, ce qui ne prouverait rien. Ne dépend d'aucun
    nom interne propre à l'unification (seuls renderBoardWithErrors/
    laboRenderBoardWithErrors et renderBoard/laboRenderBoard, qui existaient
    déjà avant elle, sont utilisés) — valide avant et après la réécriture."""
    page = virt_state
    init_fn(page)
    page.evaluate(f"(id) => {{ document.getElementById(id).innerHTML = '♞'; }}", f"{prefix}0-1")

    page.evaluate(
        f"""([exp, phy]) => {{
            window.__479origRender = {render_fn_name};
            {render_fn_name} = () => {{}};
            try {{ {fn_name}(exp, phy); }} finally {{ {render_fn_name} = window.__479origRender; }}
        }}""",
        [_EXPECTED_ERR, _PHYSICAL_ERR],
    )

    assert "sq-error" in _classes(page, f"{prefix}0-1")
    assert page.evaluate("(id) => document.getElementById(id).innerHTML", f"{prefix}0-1") == ""
