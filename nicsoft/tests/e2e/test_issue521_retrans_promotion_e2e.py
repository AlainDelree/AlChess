"""
nicsoft/tests/e2e/test_issue521_retrans_promotion_e2e.py — AlChess

Issue #521, point 4 : en retranscription, un pion qui arrive sur la
dernière rangée ne demandait JAMAIS la pièce de promotion — le serveur
recevait le coup nu (ex. "a2a1") et le refusait ("Coup illégal : a2a1"),
alors que python-chess exige la lettre de promotion pour un pion qui
atteint la dernière rangée.

Deux causes dans le clic du plateau (`_rtOnClick`, `app_retranscription.js`) :
1. `_rtSelected` (case de départ) était remis à `null` juste AVANT d'être
   relu pour savoir si le coup est une promotion (`_rtSelected || coord`
   valait alors toujours `coord`, comparant la case d'arrivée à elle-même).
2. La vérification appelait `_virtIsPromotion` (app.js), qui interroge
   `_chessInstance` — l'échiquier VIRTUEL GÉNÉRAL d'un autre mode, jamais
   `_retransChess` (la position réelle de CETTE retranscription).

Ce fichier clique RÉELLEMENT sur l'échiquier (`#rt-sq-<file>-<rank>`,
coordonnées internes absolues — indépendantes de l'orientation visuelle,
voir `_coordToAlg`/`_algToCoord`), round-trip serveur réel (comme les
autres fichiers e2e de retranscription), jamais un `socket.emit` direct
qui contournerait le bug (celui-ci est dans le calcul CLIENT qui précède
l'émission). Partage la page/session socket.io avec les autres fichiers
e2e : état de base restauré en fin de test.

Vérifié manuellement : `test_promotion_dame_position_alain_a2a1` échoue
avec le code d'avant ce correctif — le serveur répond `virtual_move_illegal`
(toast "Coup illégal : a2a1"), jamais la boîte de choix de pièce ni un coup
dans l'historique.
"""
import pytest

pytestmark = pytest.mark.slow


def _aller_au_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _ouvrir_retranscription(page):
    page.evaluate("() => sendAction({type: 'mode', value: 'retranscription'})")
    page.wait_for_selector("#screen-retranscription", state="visible", timeout=5000)


def _nettoyer(page):
    page.evaluate("""() => {
        if (document.getElementById('virt-promo-overlay')) document.getElementById('virt-promo-overlay').remove();
        if (document.getElementById('pe-overlay').classList.contains('open')) peClose();
        if (document.getElementById('screen-retrans-end').style.display !== 'none') {
            sendAction({type: 'back_menu'});
        } else if (document.getElementById('screen-retrans-game').style.display !== 'none') {
            sendAction({type: 'retrans_quit_no_save'});
        }
        retransSetPosSource('initial');
        retransSelectTab('partie');
    }""")
    _aller_au_menu(page)


@pytest.fixture
def retrans_promo_state(at_menu):
    page = at_menu
    _ouvrir_retranscription(page)
    yield page
    _nettoyer(page)


def _demarrer_partie_depuis_fen(page, fen):
    page.click("[data-action='retrans_set_pos_source'][data-source='fen']")
    page.fill("#retrans-pos-fen-input", fen)
    page.click("[data-action='retrans_apply_fen']")
    page.wait_for_function("(fen) => _retransStartFen === fen", arg=fen, timeout=5000)
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)


def _cliquer_case(page, coord):
    """coord = "file-rank" interne (0-7), ex. "0-1" pour a2 — indépendant de
    l'orientation visuelle (le flip ne change que l'ORDRE d'affichage des
    cases, jamais leur id, voir retransBuildBoard)."""
    page.click(f"#rt-sq-{coord}")


def _choisir_piece_promotion(page, piece_uci):
    page.wait_for_selector("#virt-promo-overlay", state="visible", timeout=5000)
    labels = {"q": "pieces.dame", "r": "pieces.tour", "b": "pieces.fou", "n": "pieces.cavalier"}
    texte = page.evaluate("(k) => t(k)", labels[piece_uci])
    page.click(f"#virt-promo-overlay button:has-text('{texte}')")
    page.wait_for_selector("#virt-promo-overlay", state="hidden", timeout=5000)


def _surveiller_coup_illegal(page):
    """Détecte un "virtual_move_illegal" reçu APRÈS cet appel (jamais avant :
    un ajout de listener n'a aucun effet rétroactif) — plus fiable qu'une
    lecture du toast (qui disparaît tout seul après quelques secondes)."""
    page.evaluate(
        "() => { window.__illegalRecu = false; "
        "socket.on('virtual_move_illegal', () => { window.__illegalRecu = true; }); }"
    )


def _aucun_coup_illegal_recu(page):
    return not page.evaluate("() => window.__illegalRecu === true")


# ── Point 4 : promotion demandée et acceptée (position d'Alain) ────────────

def test_promotion_dame_position_alain_a2a1(retrans_promo_state):
    page = retrans_promo_state
    _demarrer_partie_depuis_fen(page, "8/8/8/8/8/8/pkNK4/8 b - - 0 3")
    _surveiller_coup_illegal(page)

    _cliquer_case(page, "0-1")  # a2 (pion noir)
    _cliquer_case(page, "0-0")  # a1 (promotion)
    _choisir_piece_promotion(page, "q")

    page.wait_for_function("() => _retransMoves.length === 1", timeout=5000)
    assert page.evaluate("() => _retransMoves[0]") == "a1=Q"
    history_html = page.locator("#retrans-history").inner_html()
    assert "a1=Q" in history_html
    assert _aucun_coup_illegal_recu(page)


# ── Promotion par prise, Blancs (4 pièces vérifiées sur la dame seule
# automatiquement ; les 3 autres sont le même chemin de code, seule la
# lettre uci change — voir _virtAskPromotion, partagé avec les autres
# modes déjà couverts pour ces 4 choix) ─────────────────────────────────

def test_promotion_par_prise_blancs(retrans_promo_state):
    page = retrans_promo_state
    _demarrer_partie_depuis_fen(page, "1n2k3/P7/8/8/8/8/8/4K3 w - - 0 1")

    _cliquer_case(page, "0-6")  # a7 (pion blanc)
    _cliquer_case(page, "1-7")  # b8 (cavalier noir, prise)
    _choisir_piece_promotion(page, "q")

    page.wait_for_function("() => _retransMoves.length === 1", timeout=5000)
    assert page.evaluate("() => _retransMoves[0]").startswith("axb8=Q")


# ── Échiquier retourné (mode exercice, camp suggéré Noirs) ──────────────────

def test_promotion_sur_echiquier_retourne(retrans_promo_state):
    page = retrans_promo_state
    page.click("[data-action='retrans_select_tab'][data-tab='exercice']")
    page.click("[data-action='retrans_set_camp'][data-camp='black']")
    page.click("[data-action='retrans_set_pos_source'][data-source='fen']")
    fen = "8/8/8/8/8/8/pkNK4/8 b - - 0 3"
    page.fill("#retrans-pos-fen-input", fen)
    page.click("[data-action='retrans_apply_fen']")
    page.wait_for_function("(fen) => _retransStartFen === fen", arg=fen, timeout=5000)
    page.click("#retrans-form-exercice [data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    assert page.evaluate("() => _rtFlipped") is True

    _cliquer_case(page, "0-1")  # a2
    _cliquer_case(page, "0-0")  # a1
    _choisir_piece_promotion(page, "q")

    page.wait_for_function("() => _retransMoves.length === 1", timeout=5000)
    assert page.evaluate("() => _retransMoves[0]") == "a1=Q"


# ── Un coup ordinaire ne demande jamais de pièce ────────────────────────────

def test_coup_ordinaire_ne_demande_jamais_de_piece(retrans_promo_state):
    page = retrans_promo_state
    page.click("[data-action='start_retranscription']")  # position initiale
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)

    _cliquer_case(page, "4-1")  # e2
    _cliquer_case(page, "4-3")  # e4
    page.wait_for_function("() => _retransMoves.length === 1", timeout=5000)
    assert page.evaluate("() => _retransMoves[0]") == "e4"
    assert page.locator("#virt-promo-overlay").count() == 0
