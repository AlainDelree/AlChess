"""
nicsoft/tests/e2e/test_issue434_retrans_bonus_arbiter_ui_e2e.py — AlChess

Issue #434 : écran de retranscription.

1. Temps ajouté après un coup donné (typiquement 40, modifiable) : case à
   cocher "#retrans-bonus-enabled" facultative, masquée par défaut (sans
   alourdir l'écran pour qui n'en a pas besoin) — une fois cochée, révèle
   les deux champs "Coup n°"/"Minutes ajoutées", combinés à la cadence en
   étiquette PGN TimeControl à étapes au démarrage de la partie.
2. Minutes ajoutées par un arbitre, par coup : icône "⚖" (même motif que
   l'icône "⏱" du temps restant, issue #428) ouvrant un petit formulaire
   couleur + minutes, écrites dans le commentaire du coup au format
   "Arbitre +N min Camp" (sans parenthèses).

Round-trip serveur réel (pas de simulation), même page/session socket.io
que les autres fichiers e2e de retranscription (état de base restauré en
fin de test : case bonus décochée, champ masqué, écran revenu au menu).
"""
import pytest

pytestmark = pytest.mark.slow


def _aller_au_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _ouvrir_retranscription(page):
    page.evaluate("() => sendAction({type: 'mode', value: 'retranscription'})")
    page.wait_for_selector("#screen-retranscription", state="visible", timeout=5000)


def _jouer_coup(page, uci, n_attendu):
    page.evaluate("(uci) => socket.emit('virtual_move', {uci})", uci)
    page.wait_for_function("(n) => _retransMoves.length === n", arg=n_attendu, timeout=5000)


@pytest.fixture
def retrans_bonus_state(at_menu):
    page = at_menu
    _ouvrir_retranscription(page)
    yield page
    page.evaluate("""() => {
        if (document.getElementById('modal-overlay').classList.contains('open')) fermerModal();
        if (document.getElementById('screen-retrans-end').style.display !== 'none') {
            sendAction({type: 'back_menu'});
        } else if (document.getElementById('screen-retrans-game').style.display !== 'none') {
            sendAction({type: 'retrans_quit_no_save'});
        }
        retransSetPosSource('initial');
        // Remet la case/les champs facultatifs à leur état par défaut —
        // sinon un test suivant (ex. issue #428, cadence seule) hériterait
        // à tort d'un bloc bonus encore coché.
        const chk = document.getElementById('retrans-bonus-enabled');
        if (chk) { chk.checked = false; chk.dispatchEvent(new Event('change')); }
        const mv = document.getElementById('retrans-bonus-move');
        if (mv) mv.value = '40';
        const mn = document.getElementById('retrans-bonus-minutes');
        if (mn) mn.value = '';
    }""")
    _aller_au_menu(page)


# ── 1. Case "Temps ajouté après un coup" : masquée par défaut ──────────────

def test_bloc_bonus_masque_par_defaut(retrans_bonus_state):
    page = retrans_bonus_state
    assert not page.is_checked("#retrans-bonus-enabled")
    assert not page.is_visible("#retrans-bonus-move")
    page.check("#retrans-bonus-enabled")
    assert page.is_visible("#retrans-bonus-move")
    assert page.is_visible("#retrans-bonus-minutes")
    page.uncheck("#retrans-bonus-enabled")
    assert not page.is_visible("#retrans-bonus-move")


def test_bonus_coche_et_rempli_combine_a_la_cadence_dans_timecontrol(retrans_bonus_state):
    page = retrans_bonus_state
    page.fill("#retrans-cadence", "90+30")
    page.check("#retrans-bonus-enabled")
    page.fill("#retrans-bonus-move", "40")
    page.fill("#retrans-bonus-minutes", "30")
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)

    page.click("[data-action='retrans_end'][data-result='*']")
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    page.click("#modal-confirm")
    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)

    pgn = page.evaluate("() => _retransEndData.pgn")
    assert '[TimeControl "40/5400:1800+30"]' in pgn


def test_bonus_decoche_timecontrol_cadence_simple(retrans_bonus_state):
    page = retrans_bonus_state
    page.fill("#retrans-cadence", "90+30")
    # Case non cochée : les champs (même pré-remplis dans le DOM) ne sont
    # jamais envoyés — comportement inchangé, cadence simple.
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)

    page.click("[data-action='retrans_end'][data-result='*']")
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    page.click("#modal-confirm")
    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)

    pgn = page.evaluate("() => _retransEndData.pgn")
    assert '[TimeControl "5400+30"]' in pgn


# ── 2. Minutes ajoutées par un arbitre, par coup ───────────────────────────

def test_note_arbitre_saisie_sur_un_coup_ecrite_dans_le_pgn(retrans_bonus_state):
    page = retrans_bonus_state
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    _jouer_coup(page, "e2e4", 1)
    _jouer_coup(page, "e7e5", 2)

    # Icône "⚖" du 2e demi-coup (Noirs, idx=1) : ouvre le formulaire,
    # bascule sur "Blancs", saisit 5 minutes, valide par Entrée.
    page.click("[data-action='retrans_arb_toggle'][data-idx='1']")
    page.wait_for_selector(".retrans-arb-input[data-idx='1']", timeout=5000)
    page.click("[data-action='retrans_arb_color'][data-idx='1'][data-color='white']")
    page.fill(".retrans-arb-input[data-idx='1']", "5")
    page.press(".retrans-arb-input[data-idx='1']", "Enter")
    page.wait_for_function(
        "() => _retransArbValues['1'] && _retransArbValues['1'].minutes === 5 "
        "&& _retransArbValues['1'].color === 'white'",
        timeout=5000,
    )
    # La pastille affiche désormais la note, aucun formulaire en édition.
    page.wait_for_selector(".retrans-arb-badge[data-idx='1']", timeout=5000)
    assert page.evaluate("() => _retransArbOpenIdx") is None

    page.click("[data-action='retrans_end'][data-result='*']")
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    page.click("#modal-confirm")
    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)

    pgn = page.evaluate("() => _retransEndData.pgn")
    assert "Arbitre +5 min Blancs" in pgn
    assert "(" not in pgn.split("Arbitre")[1].split("}")[0]


def test_note_arbitre_minutes_illisibles_message_et_champ_reste_ouvert(retrans_bonus_state):
    page = retrans_bonus_state
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    _jouer_coup(page, "e2e4", 1)

    page.click("[data-action='retrans_arb_toggle'][data-idx='0']")
    page.wait_for_selector(".retrans-arb-input[data-idx='0']", timeout=5000)
    page.fill(".retrans-arb-input[data-idx='0']", "pas un nombre")
    page.press(".retrans-arb-input[data-idx='0']", "Enter")
    page.wait_for_selector(".retrans-arb-error", timeout=5000)
    assert page.evaluate("() => _retransArbOpenIdx") == 0
    assert page.evaluate("() => _retransArbValues['0']") is None

    page.press(".retrans-arb-input[data-idx='0']", "Escape")
    page.wait_for_function("() => _retransArbOpenIdx === null", timeout=5000)


def test_undo_efface_la_note_arbitre_a_l_ecran_issue435(retrans_bonus_state):
    """Issue #435, défaut 2 : l'annulation d'un coup efface déjà côté
    serveur la note d'arbitre de ce coup (voir
    test_undo_efface_la_note_arbitre_du_coup_annule,
    test_issue434_retrans_bonus_arbiter.py) — mais l'écran n'effaçait que
    la pendule, pas la note : rejouer un autre coup à la même place
    faisait réapparaître l'ancien badge, alors que le PGN ne la contient
    plus. Preuve ici que l'écran l'efface aussi."""
    page = retrans_bonus_state
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    _jouer_coup(page, "e2e4", 1)
    _jouer_coup(page, "e7e5", 2)

    # Note d'arbitre sur le dernier coup joué (idx=1, Noirs).
    page.click("[data-action='retrans_arb_toggle'][data-idx='1']")
    page.wait_for_selector(".retrans-arb-input[data-idx='1']", timeout=5000)
    page.fill(".retrans-arb-input[data-idx='1']", "5")
    page.press(".retrans-arb-input[data-idx='1']", "Enter")
    page.wait_for_selector(".retrans-arb-badge[data-idx='1']", timeout=5000)

    # Annulation du coup noté : la pendule ET la note doivent disparaître.
    page.click("[data-action='retrans_undo']")
    page.wait_for_function("() => _retransMoves.length === 1", timeout=5000)
    assert page.evaluate("() => _retransArbValues['1']") is None
    assert page.locator(".retrans-arb-badge[data-idx='1']").count() == 0

    # Un autre coup joué à la même place (idx=1) : aucun badge résiduel —
    # c'est bien le bouton "ajouter" qui s'affiche, pas l'ancienne pastille.
    _jouer_coup(page, "e7e6", 2)
    assert page.locator(".retrans-arb-badge[data-idx='1']").count() == 0
    assert page.locator("[data-action='retrans_arb_toggle'][data-idx='1']").count() == 1
