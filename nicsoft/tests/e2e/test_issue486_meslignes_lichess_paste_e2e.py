"""
nicsoft/tests/e2e/test_issue486_meslignes_lichess_paste_e2e.py — AlChess

Issue #486 : dans Exercices > Ouvertures > ★ Mes lignes, Ctrl+clic sur la
carte d'une ligne ouvre un nouvel onglet sur lichess.org/paste avec le PGN
de cette ligne prérempli (`exOuvrirLigneSurLichess`/`_exBuildLignePgn`,
app_exercices.js) — même procédé que le bouton existant « Analyser sur
Lichess » des problèmes (adresse fixe en https, contenu encodé,
noopener+noreferrer). Rien n'est envoyé à Lichess : `window.open` est
systématiquement intercepté ici (même technique que
test_issue393_point4_lichess_analyse_orientee_e2e.py) — aucun appel
réseau réel, aucun jeton.

Couvre :
  - construction du PGN (coups UCI exacts, "line" prime sur "init" sans
    jamais les concaténer, repli sur "init" seul pour les lignes legacy
    sans "line") ;
  - échappement de l'en-tête Event (guillemets, accents, backslash) ;
  - roque et promotion (séquence légale vérifiée par python-chess avant
    d'être injectée côté navigateur) ;
  - numéro de ligne affiché sur la carte repris dans Event quand le groupe
    a plusieurs lignes ;
  - ligne invalide (vide / coup illégal) -> toast d'erreur, aucun onglet ;
  - Ctrl+clic sur la case à cocher ou son libellé : case cochée
    normalement, jamais d'ouverture Lichess ; Ctrl+clic ailleurs sur la
    carte : ouverture Lichess, case jamais cochée ; clic simple :
    comportement inchangé (case cochée via le libellé, jamais d'onglet) ;
  - gardes statiques (infobulle, adresse fixe, boutons Jouer toujours
    protégés par leur propre stopPropagation).

UNE seule page Playwright et UNE seule session socket.io (fixture `page`,
conftest.py, partagée par toute la suite e2e) — état de base restauré
(onglet Blancs, écran menu) en fin de test pour chaque fixture qui
navigue.

Lancer : pytest nicsoft/tests/e2e/test_issue486_meslignes_lichess_paste_e2e.py -v
"""
import io
import re
import urllib.parse

import chess
import chess.pgn
import pytest

from nicsoft.tests.js_source import app_scripts_text

pytestmark = pytest.mark.slow


def _app_js():
    return app_scripts_text()


# ── Reproduction Python de l'échappement JS (_exPgnEscapeHeaderValue) ───────
# pour vérifier le contenu exact attendu, sans dépendre d'un éventuel
# dé-échappement de python-chess à la lecture (il n'en fait aucun — une
# valeur d'en-tête PGN est relue TELLE QUELLE, backslashs compris).
def _pgn_escape_header_value(s):
    s = s.replace("\\", "\\\\").replace('"', '\\"')
    return re.sub(r"[\r\n]+", " ", s)


def _pgn_from_url(url):
    assert url is not None, "window.open n'a jamais été appelé"
    assert url.startswith("https://lichess.org/paste?pgn="), url
    qs = urllib.parse.urlparse(url).query
    params = urllib.parse.parse_qs(qs)
    assert "pgn" in params, url
    return params["pgn"][0]


def _open_and_capture(page, o, event_name):
    """Appelle exOuvrirLigneSurLichess(o, event_name) avec window.open
    intercepté (même technique que test_issue393_point4) — retourne l'URL
    capturée, ou None si window.open n'a jamais été appelé."""
    return page.evaluate(
        """([o, name]) => {
            window.__capturedUrl486 = undefined;
            const realOpen = window.open;
            window.open = (u) => { window.__capturedUrl486 = u; return null; };
            exOuvrirLigneSurLichess(o, name);
            window.open = realOpen;
            return window.__capturedUrl486 === undefined ? null : window.__capturedUrl486;
        }""",
        [o, event_name],
    )


def _hide_toast(page):
    page.evaluate("() => { document.getElementById('toast').classList.remove('show'); }")


# ── Construction du PGN (fonctions pures, sans rendu de carte) ──────────────

def test_ligne_simple_pgn_correct_et_relisible(page):
    o = {"id": "t486-1", "nom": "Ligne Simple 486", "line": ["e2e4", "e7e5", "g1f3"], "init": [], "eco": "C20"}
    url = _open_and_capture(page, o, "Ligne Simple 486")
    pgn_text = _pgn_from_url(url)

    game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert game is not None, pgn_text
    assert [m.uci() for m in game.mainline_moves()] == o["line"]
    assert game.headers.get("Event") == "Ligne Simple 486"
    assert game.headers.get("ECO") == "C20"
    assert game.headers.get("Result") == "*"
    _hide_toast(page)


def test_nom_avec_guillemets_backslash_et_accents_echappe_sans_erreur(page):
    nom = 'Attaque "Éclair" \\ spéciale'
    o = {"id": "t486-2", "nom": nom, "line": ["d2d4", "d7d5"], "init": []}
    url = _open_and_capture(page, o, nom)
    pgn_text = _pgn_from_url(url)

    attendu = _pgn_escape_header_value(nom)
    assert f'[Event "{attendu}"]' in pgn_text, pgn_text

    game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert game is not None, pgn_text
    assert [m.uci() for m in game.mainline_moves()] == o["line"]
    assert game.headers.get("Event") == attendu
    _hide_toast(page)


def test_ligne_avec_coups_de_depart_line_prime_sur_init_sans_doublon(page):
    """"line" (tous les coups, départ inclus) ne doit jamais être
    concaténé avec "init" : "init" n'est qu'un sous-ensemble déjà compté
    dans "line" (voir import_lignes.py/_get_book_moves, exercices.py)."""
    o = {
        "id": "t486-3", "nom": "Depart Group 486",
        "line": ["d2d4", "d7d5", "c2c4", "e7e6", "b1c3", "f8b4"],
        "init": ["d2d4", "d7d5", "c2c4"],
        "eco": "D30",
    }
    url = _open_and_capture(page, o, "Depart Group 486")
    pgn_text = _pgn_from_url(url)

    game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert game is not None, pgn_text
    moves = [m.uci() for m in game.mainline_moves()]
    assert moves == o["line"]
    assert len(moves) == 6  # ni 3 (init seul) ni 9 (init + line concaténés)
    _hide_toast(page)


def test_ligne_legacy_sans_line_retombe_sur_init(page):
    """Lignes legacy sans "line" (voir stats.py::ligne.get("line",
    ligne.get("init", []))) : repli sur "init" seul."""
    o = {"id": "t486-4", "nom": "Legacy Init Seul 486", "init": ["e2e4", "c7c5"]}
    url = _open_and_capture(page, o, "Legacy Init Seul 486")
    pgn_text = _pgn_from_url(url)

    game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert game is not None, pgn_text
    assert [m.uci() for m in game.mainline_moves()] == ["e2e4", "c7c5"]
    _hide_toast(page)


def test_roque_et_promotion_sequence_legale_relisible(page):
    """Séquence légale (vérifiée par python-chess AVANT d'être injectée
    côté navigateur, voir le rapport de clôture) : petit roque blanc
    (e1g1) puis promotion en dame par prise (a7b8q, capture le cavalier
    noir resté sur b8 — seule façon de promouvoir par poussée simple sans
    d'abord faire bouger une pièce noire du dernier rang)."""
    line = [
        "e2e4", "h7h6",
        "g1f3", "h6h5",
        "f1c4", "h5h4",
        "e1g1", "h4h3",
        "b2b4", "a7a5",
        "b4a5", "g7g6",
        "a5a6", "g6g5",
        "a6a7", "g5g4",
        "a7b8q",
    ]
    o = {"id": "t486-5", "nom": "Roque Promotion 486", "line": line, "init": []}
    url = _open_and_capture(page, o, "Roque Promotion 486")
    pgn_text = _pgn_from_url(url)

    game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert game is not None, pgn_text
    moves = list(game.mainline_moves())
    assert [m.uci() for m in moves] == line

    board = chess.Board()
    a_roque = False
    for mv in moves:
        if board.is_kingside_castling(mv):
            a_roque = True
        board.push(mv)
    assert a_roque
    assert board.piece_at(chess.B8) == chess.Piece(chess.QUEEN, chess.WHITE)
    _hide_toast(page)


# ── Ligne invalide : message clair, jamais d'onglet ─────────────────────────

@pytest.mark.parametrize("o", [
    {"id": "t486-vide-1", "nom": "Vide 486", "line": [], "init": []},
    {"id": "t486-vide-2", "nom": "Vide 486 bis"},
    {"id": "t486-illegal", "nom": "Illegal 486", "line": ["e2e5"], "init": []},
])
def test_ligne_invalide_affiche_un_toast_et_naouvre_aucun_onglet(page, o):
    message_attendu = page.evaluate("() => t('exercices.carte.lichess_import_echec')")
    _hide_toast(page)

    url = _open_and_capture(page, o, o["nom"])
    assert url is None

    page.wait_for_selector("#toast.show", state="visible", timeout=5000)
    assert page.inner_text("#toast") == message_attendu
    assert "toast-error" in page.get_attribute("#toast", "class")
    _hide_toast(page)


# ── Interaction DOM : Ctrl+clic sur la carte réelle ──────────────────────────

def go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def go_exercices_mes_lignes(page):
    go_menu(page)
    page.locator("#wrap-ouvertures button").click()
    page.wait_for_selector("#screen-ouvertures", state="visible", timeout=5000)
    page.locator(".outil-card-clickable[data-mode=\"exercices\"]").click()
    page.wait_for_selector("#screen-exercices", state="visible", timeout=5000)
    page.locator("#ex-tab-mes-lignes").click()
    page.wait_for_selector("#ex-drill-bar", state="visible", timeout=5000)


def _reset_collapse_state(page):
    page.evaluate(
        "() => { localStorage.removeItem('niclink_ex_meslignes_collapsed'); "
        "_exMeslCollapsed = {}; }"
    )


def _injecter(page, lignes):
    page.evaluate("(l) => exRenderMesLignes(l)", lignes)


def _install_open_spy(page):
    page.evaluate(
        """() => {
            window.__capturedUrl486 = undefined;
            window.__realOpen486 = window.open;
            window.open = (u) => { window.__capturedUrl486 = u; return null; };
        }"""
    )


def _read_open_spy(page):
    url = page.evaluate("() => window.__capturedUrl486")
    return url if url else None


def _restore_open_spy(page):
    page.evaluate("() => { window.open = window.__realOpen486; delete window.__realOpen486; delete window.__capturedUrl486; }")


def _checked(page, line_id):
    return page.eval_on_selector(f'.ex-drill-check[data-id="{line_id}"]', "el => el.checked")


@pytest.fixture
def at_meslignes(page):
    page.set_viewport_size({"width": 1400, "height": 900})
    go_exercices_mes_lignes(page)
    _reset_collapse_state(page)
    yield page
    _reset_collapse_state(page)
    _hide_toast(page)
    # _exTab reste "mes-lignes" sinon (variable globale app_exercices.js
    # jamais réinitialisée entre tests) — même garde que test_issue447.
    page.locator("#ex-tab-white").click()
    go_menu(page)


def test_ctrl_clic_sur_la_case_la_coche_normalement_sans_ouvrir_lichess(at_meslignes):
    page = at_meslignes
    o = {"id": "t486-dom1", "nom": "DOM Group 486", "line": ["e2e4", "e7e5"], "init": []}
    _injecter(page, [o])

    _install_open_spy(page)
    assert _checked(page, "t486-dom1") is False
    page.locator('.ex-drill-check[data-id="t486-dom1"]').click(modifiers=["Control"])
    assert _checked(page, "t486-dom1") is True
    assert _read_open_spy(page) is None
    _restore_open_spy(page)

    # remise à zéro propre pour les tests suivants
    page.locator('.ex-drill-check[data-id="t486-dom1"]').click()
    assert _checked(page, "t486-dom1") is False


def test_ctrl_clic_sur_le_libelle_ouvre_lichess_sans_cocher_la_case(at_meslignes):
    page = at_meslignes
    o = {"id": "t486-dom2", "nom": "DOM Group 486", "line": ["e2e4", "e7e5"], "init": []}
    _injecter(page, [o])

    _install_open_spy(page)
    assert _checked(page, "t486-dom2") is False
    page.get_by_text("DOM Group 486", exact=True).click(modifiers=["Control"])
    assert _checked(page, "t486-dom2") is False  # jamais cochée, même sur le libellé
    url = _read_open_spy(page)
    _restore_open_spy(page)

    pgn_text = _pgn_from_url(url)
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert game is not None, pgn_text
    assert [m.uci() for m in game.mainline_moves()] == ["e2e4", "e7e5"]
    assert game.headers.get("Event") == "DOM Group 486"


def test_clic_simple_sur_le_libelle_coche_la_case_sans_ouvrir_lichess(at_meslignes):
    page = at_meslignes
    o = {"id": "t486-dom3", "nom": "DOM Group 486", "line": ["e2e4", "e7e5"], "init": []}
    _injecter(page, [o])

    _install_open_spy(page)
    assert _checked(page, "t486-dom3") is False
    page.get_by_text("DOM Group 486", exact=True).click()  # pas de Ctrl : comportement inchangé
    assert _checked(page, "t486-dom3") is True
    assert _read_open_spy(page) is None
    _restore_open_spy(page)

    page.locator('.ex-drill-check[data-id="t486-dom3"]').click()
    assert _checked(page, "t486-dom3") is False


def test_ctrl_clic_ailleurs_sur_la_carte_ouvre_lichess_sans_cocher_la_case(at_meslignes):
    page = at_meslignes
    o = {
        "id": "t486-dom4", "nom": "DOM Group 486", "desc": "Corps de la carte 486 ici",
        "line": ["e2e4", "e7e5"], "init": [],
    }
    _injecter(page, [o])

    _install_open_spy(page)
    assert _checked(page, "t486-dom4") is False
    page.get_by_text("Corps de la carte 486 ici", exact=True).click(modifiers=["Control"])
    assert _checked(page, "t486-dom4") is False
    url = _read_open_spy(page)
    _restore_open_spy(page)

    pgn_text = _pgn_from_url(url)
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert game is not None, pgn_text
    assert [m.uci() for m in game.mainline_moves()] == ["e2e4", "e7e5"]


def test_numero_de_ligne_affiche_repris_dans_event_quand_plusieurs_lignes(at_meslignes):
    page = at_meslignes
    nom = "Numero Group 486"
    lignes = [
        {"id": "t486-num1", "nom": nom, "line": ["d2d4", "d7d5"], "init": []},
        {"id": "t486-num2", "nom": nom, "line": ["d2d4", "g8f6"], "init": []},
    ]
    _injecter(page, lignes)

    ligne2_txt = page.evaluate("() => t('exercices.ligne_n', {n: 2})")
    label2 = f"{nom} — {ligne2_txt}"

    _install_open_spy(page)
    page.get_by_text(label2, exact=True).click(modifiers=["Control"])
    url = _read_open_spy(page)
    _restore_open_spy(page)

    pgn_text = _pgn_from_url(url)
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    assert game is not None, pgn_text
    assert game.headers.get("Event") == label2
    assert [m.uci() for m in game.mainline_moves()] == ["d2d4", "g8f6"]


# ── Gardes statiques (infobulle, adresse fixe, boutons Jouer protégés) ──────

def test_infobulle_ctrl_clic_presente_sur_la_carte():
    # Construction de la carte extraite dans _exBuildLigneCard (issue #517,
    # sous-groupes "Mes lignes") — le comportement est inchangé, seul son
    # emplacement textuel a bougé.
    js = _app_js()
    func = js[js.index("function _exBuildLigneCard"):]
    func = func[:func.index("\nfunction _exBuildSousGroupeBlock")]
    assert 'card.title = t("exercices.carte.lichess_ctrl_clic")' in func


def test_adresse_fixe_https_et_noopener_noreferrer():
    js = _app_js()
    func = js[js.index("function exOuvrirLigneSurLichess"):]
    func = func[:func.index("\n}\n") + 3]
    assert '"https://lichess.org/paste?pgn="' in func
    assert '"_blank", "noopener,noreferrer"' in func


def test_boutons_jouer_toujours_proteges_par_leur_propre_stoppropagation():
    """Ctrl+clic sur les boutons "Jouer" doit garder le comportement
    normal (lancer la ligne) — jamais intercepté par le nouveau
    gestionnaire de carte, qui reste un ancêtre en phase bulles : garanti
    par ce stopPropagation (inchangé par #486), jamais exécuté ici pour ne
    pas lancer une vraie session dans la page e2e partagée."""
    # Construction de la carte extraite dans _exBuildLigneCard (issue #517,
    # sous-groupes "Mes lignes") — le comportement est inchangé, seul son
    # emplacement textuel a bougé.
    js = _app_js()
    func = js[js.index("function _exBuildLigneCard"):]
    func = func[:func.index("\nfunction _exBuildSousGroupeBlock")]
    assert "onclick=\"event.stopPropagation(); _exColor='white'; exLancer(" in func
    assert "onclick=\"event.stopPropagation(); _exColor='black'; exLancer(" in func
