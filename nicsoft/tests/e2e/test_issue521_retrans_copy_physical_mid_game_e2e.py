"""
nicsoft/tests/e2e/test_issue521_retrans_copy_physical_mid_game_e2e.py — AlChess

Issue #521, points 5 et 6 (retranscription), côté client :

5. Bouton "📋 Copier" à côté du titre "Coups" — grisé tant qu'aucun coup
   n'est joué, copie le PGN complet renvoyé par le serveur
   (retranscription_pgn_copie) dans le presse-papiers.

6. Bouton "📷 Position de l'échiquier physique" dans les Actions, PENDANT
   une retranscription — grisé + infobulle sans échiquier connecté (même
   mécanisme générique que les autres boutons [data-needs-board]) ; si des
   coups sont déjà saisis, une confirmation ("Annuler" par défaut) précède
   la demande du trait ; les messages d'erreur (position invalide,
   échiquier absent) reprennent ceux de l'écran de configuration.

La lecture physique elle-même (round-trip serveur réel avec faux échiquier)
est couverte côté serveur par test_issue521_retrans_copy_pgn_physical_read.py
(aucun matériel requis) — ici, seuls le round-trip RÉEL à vide
(ALCHESS_SKIP_BOARD=1, sans échiquier simulé) et les évènements simulés
"retranscription_physical_fen" (même procédé que test_issue404_retrans_
physical_board_e2e.py) sont utilisés, pour ne jamais dépendre d'un vrai
échiquier dans ce test.

Partage la page/session socket.io avec les autres fichiers e2e : état de
base restauré en fin de chaque test.
"""
import pytest

pytestmark = pytest.mark.slow


def _declencher_evenement_socket_client(page, event, data):
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


def _aller_au_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _ouvrir_retranscription(page):
    page.evaluate("() => sendAction({type: 'mode', value: 'retranscription'})")
    page.wait_for_selector("#screen-retranscription", state="visible", timeout=5000)


def _demarrer_partie(page):
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)


def _jouer_e4(page):
    page.click("#rt-sq-4-1")  # e2
    page.click("#rt-sq-4-3")  # e4
    page.wait_for_function("() => _retransMoves.length === 1", timeout=5000)


def _nettoyer(page):
    page.evaluate("""() => {
        const ov = document.getElementById('retrans-game-physical-overlay');
        if (ov) ov.remove();
        if (document.getElementById('screen-retrans-end').style.display !== 'none') {
            sendAction({type: 'back_menu'});
        } else if (document.getElementById('screen-retrans-game').style.display !== 'none') {
            sendAction({type: 'retrans_quit_no_save'});
        }
    }""")
    _aller_au_menu(page)


@pytest.fixture
def retrans_game_state(at_menu):
    page = at_menu
    _ouvrir_retranscription(page)
    _demarrer_partie(page)
    yield page
    _nettoyer(page)


# ── Point 5 : bouton "Copier" ────────────────────────────────────────────

def test_bouton_copier_grise_sans_coup_actif_apres_un_coup(retrans_game_state):
    page = retrans_game_state
    btn = page.locator("#retrans-copy-pgn-btn")
    assert btn.is_disabled()
    _jouer_e4(page)
    assert not btn.is_disabled()


def test_copier_place_le_pgn_dans_le_presse_papiers(retrans_game_state):
    page = retrans_game_state
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    _jouer_e4(page)
    page.click("#retrans-copy-pgn-btn")
    page.wait_for_function(
        "async () => { const t = await navigator.clipboard.readText(); return t.includes('1. e4') && t.includes('Result \"*\"'); }",
        timeout=5000,
    )


def test_copier_repli_sur_execcommand_si_presse_papiers_echoue(retrans_game_state):
    page = retrans_game_state
    _jouer_e4(page)
    page.evaluate("""() => {
        window._origClipboardWriteText521 = navigator.clipboard.writeText;
        navigator.clipboard.writeText = () => Promise.reject(new Error('refuse'));
        window.__copieOk521 = null;
        window._origExecCommand521 = document.execCommand;
        document.execCommand = (cmd) => { if (cmd === 'copy') window.__copieOk521 = true; return true; };
    }""")
    page.click("#retrans-copy-pgn-btn")
    page.wait_for_function("() => window.__copieOk521 === true", timeout=5000)
    page.evaluate("""() => {
        navigator.clipboard.writeText = window._origClipboardWriteText521;
        document.execCommand = window._origExecCommand521;
    }""")


# ── Point 6 : bouton "Position de l'échiquier physique" ────────────────────

def test_bouton_physique_grise_sans_echiquier_avec_infobulle(retrans_game_state):
    page = retrans_game_state
    btn = page.locator("#retrans-game-btn-physical")
    _declencher_evenement_socket_client(page, "board_error", {})
    assert btn.is_disabled()
    assert btn.get_attribute("title")


def test_bouton_physique_actif_quand_echiquier_connecte(retrans_game_state):
    page = retrans_game_state
    btn = page.locator("#retrans-game-btn-physical")
    _declencher_evenement_socket_client(page, "board_ok", {})
    assert not btn.is_disabled()
    assert btn.get_attribute("title") == ""
    _declencher_evenement_socket_client(page, "board_error", {})


def test_sans_coup_saisi_demande_directement_le_trait(retrans_game_state):
    """Aucun coup joué : pas de confirmation d'effacement, directement le
    choix du trait (rien à perdre). "Annuler" (issue #523, point 3) y est
    présent malgré tout — fermer cette fenêtre sans rien faire doit
    toujours être possible, coups déjà saisis ou non."""
    page = retrans_game_state
    page.evaluate("() => retransReadPhysicalMidGame()")
    page.wait_for_selector("#retrans-game-physical-overlay", state="visible", timeout=5000)
    blancs = page.evaluate("() => t('config.color.blancs')")
    assert page.locator(f"#retrans-game-physical-overlay button:has-text('{blancs}')").count() == 1
    annuler = page.evaluate("() => t('common.annuler')")
    assert page.locator(f"#retrans-game-physical-overlay button:has-text('{annuler}')").count() == 1


def test_sans_coup_saisi_annuler_ferme_sans_rien_faire(retrans_game_state):
    """Issue #523, point 3 : "Annuler" ferme la fenêtre, ne lance aucune
    lecture et ne change rien à la partie — y compris sans coup déjà saisi."""
    page = retrans_game_state
    page.evaluate("""() => {
        window.__actionsEnvoyees523 = [];
        window.__sendActionAvant523 = window.sendAction;
        window.sendAction = (a) => { window.__actionsEnvoyees523.push(a); window.__sendActionAvant523(a); };
    }""")
    page.evaluate("() => retransReadPhysicalMidGame()")
    page.wait_for_selector("#retrans-game-physical-overlay", state="visible", timeout=5000)
    annuler = page.evaluate("() => t('common.annuler')")
    page.locator(f"#retrans-game-physical-overlay button:has-text('{annuler}')").click()
    page.wait_for_selector("#retrans-game-physical-overlay", state="hidden", timeout=5000)
    assert page.evaluate("() => _retransMoves.length") == 0
    actions = page.evaluate("() => window.__actionsEnvoyees523")
    assert actions == []
    page.evaluate("() => { window.sendAction = window.__sendActionAvant523; }")


def test_avec_coups_deja_saisis_confirme_avant_puis_demande_le_trait(retrans_game_state):
    page = retrans_game_state
    _jouer_e4(page)
    page.evaluate("() => retransReadPhysicalMidGame()")
    page.wait_for_selector("#retrans-game-physical-overlay", state="visible", timeout=5000)
    annuler = page.evaluate("() => t('common.annuler')")
    continuer = page.evaluate("() => t('retrans.physical.confirmer_btn')")
    boutons = page.locator("#retrans-game-physical-overlay button")
    assert boutons.count() == 2
    # "Annuler" en premier (comportement par défaut) — jamais "Continuer".
    assert boutons.nth(0).inner_text() == annuler

    page.locator(f"#retrans-game-physical-overlay button:has-text('{continuer}')").click()
    page.wait_for_selector("#retrans-game-physical-overlay", state="visible", timeout=5000)
    noirs = page.evaluate("() => t('config.color.noirs')")
    assert page.locator(f"#retrans-game-physical-overlay button:has-text('{noirs}')").count() == 1


def test_avec_coups_deja_saisis_annuler_ne_change_rien(retrans_game_state):
    page = retrans_game_state
    _jouer_e4(page)
    page.evaluate("() => retransReadPhysicalMidGame()")
    page.wait_for_selector("#retrans-game-physical-overlay", state="visible", timeout=5000)
    annuler = page.evaluate("() => t('common.annuler')")
    page.locator(f"#retrans-game-physical-overlay button:has-text('{annuler}')").click()
    page.wait_for_selector("#retrans-game-physical-overlay", state="hidden", timeout=5000)
    assert page.evaluate("() => _retransMoves.length") == 1
    assert page.evaluate("() => _retransMoves[0]") == "e4"


def test_choix_du_trait_envoie_bien_noir_a_la_lecture(retrans_game_state):
    """Vérifie que le choix "Noirs" est bien transmis au serveur (action
    retranscription_read_physical, turn: "b") — sans dépendre d'un vrai
    échiquier, en interceptant l'action juste avant son envoi réel."""
    page = retrans_game_state
    page.evaluate("""() => {
        window.__actionsEnvoyees521 = [];
        window.__sendActionAvant521 = window.sendAction;
        window.sendAction = (a) => { window.__actionsEnvoyees521.push(a); window.__sendActionAvant521(a); };
    }""")
    page.evaluate("() => retransReadPhysicalMidGame()")
    page.wait_for_selector("#retrans-game-physical-overlay", state="visible", timeout=5000)
    noirs = page.evaluate("() => t('config.color.noirs')")
    page.locator(f"#retrans-game-physical-overlay button:has-text('{noirs}')").click()
    page.wait_for_function(
        "() => window.__actionsEnvoyees521.some(a => a.type === 'retranscription_read_physical')",
        timeout=5000,
    )
    action = page.evaluate(
        "() => window.__actionsEnvoyees521.find(a => a.type === 'retranscription_read_physical')"
    )
    assert action["turn"] == "b"
    page.evaluate("() => { window.sendAction = window.__sendActionAvant521; }")


def test_position_invalide_affiche_message_clair(retrans_game_state):
    page = retrans_game_state
    page.evaluate("() => retransReadPhysicalMidGame()")
    page.wait_for_selector("#retrans-game-physical-overlay", state="visible", timeout=5000)
    blancs = page.evaluate("() => t('config.color.blancs')")
    page.locator(f"#retrans-game-physical-overlay button:has-text('{blancs}')").click()

    _declencher_evenement_socket_client(page, "retranscription_physical_fen", {
        "ok": False, "invalid": True, "message_key": "position_editor.err_rois", "vars": {},
    })
    attendu = page.evaluate("() => t('position_editor.err_rois')")
    page.wait_for_function(
        "(txt) => document.getElementById('retrans-game-physical-status').textContent.includes(txt)",
        arg=attendu, timeout=5000,
    )
    assert page.locator("#retrans-game-physical-status").evaluate(
        "el => el.classList.contains('retrans-game-physical-status-error')"
    )


def test_echiquier_absent_affiche_message_generique(retrans_game_state):
    page = retrans_game_state
    page.evaluate("() => retransReadPhysicalMidGame()")
    page.wait_for_selector("#retrans-game-physical-overlay", state="visible", timeout=5000)
    blancs = page.evaluate("() => t('config.color.blancs')")
    page.locator(f"#retrans-game-physical-overlay button:has-text('{blancs}')").click()

    _declencher_evenement_socket_client(page, "retranscription_physical_fen", {"ok": False})
    attendu = page.evaluate("() => t('retrans.pos.echiquier_absent')")
    page.wait_for_function(
        "(txt) => document.getElementById('retrans-game-physical-status').textContent.includes(txt)",
        arg=attendu, timeout=5000,
    )


def test_position_appliquee_efface_le_statut_et_reinitialise_la_partie(retrans_game_state):
    page = retrans_game_state
    page.evaluate("() => retransReadPhysicalMidGame()")
    page.wait_for_selector("#retrans-game-physical-overlay", state="visible", timeout=5000)
    blancs = page.evaluate("() => t('config.color.blancs')")
    page.locator(f"#retrans-game-physical-overlay button:has-text('{blancs}')").click()

    nouveau_fen = "4k3/8/8/8/8/8/8/3RK3 w - - 0 1"
    _declencher_evenement_socket_client(page, "retranscription_physical_fen", {"ok": True})
    _declencher_evenement_socket_client(page, "retranscription_init", {
        "mode": "partie", "white": "Blancs", "black": "Noirs",
        "moves": [], "fen": nouveau_fen,
        "move_clocks": {}, "arbiter_additions": {},
    })
    page.wait_for_function("(fen) => _retransChess && _retransChess.fen().startsWith(fen.split(' ')[0])",
                           arg=nouveau_fen, timeout=5000)
    assert page.evaluate("() => _retransMoves.length") == 0
    assert page.locator("#retrans-game-physical-status").inner_text() == ""


# ── Orientation (issue #523, point 2) ───────────────────────────────────────

def test_orientation_gardee_apres_lecture_physique_reussie(retrans_game_state):
    """Si Alain a retourné l'échiquier de la retranscription, une lecture
    physique réussie EN COURS DE PARTIE ne doit jamais le remettre à
    l'endroit — l'orientation choisie est gardée."""
    page = retrans_game_state
    page.evaluate("() => retransFlip()")
    assert page.evaluate("() => _rtFlipped") is True

    page.evaluate("() => retransReadPhysicalMidGame()")
    page.wait_for_selector("#retrans-game-physical-overlay", state="visible", timeout=5000)
    blancs = page.evaluate("() => t('config.color.blancs')")
    page.locator(f"#retrans-game-physical-overlay button:has-text('{blancs}')").click()

    nouveau_fen = "4k3/8/8/8/8/8/8/3RK3 w - - 0 1"
    _declencher_evenement_socket_client(page, "retranscription_physical_fen", {"ok": True})
    _declencher_evenement_socket_client(page, "retranscription_init", {
        "mode": "partie", "white": "Blancs", "black": "Noirs",
        "moves": [], "fen": nouveau_fen,
        "move_clocks": {}, "arbiter_additions": {},
    })
    page.wait_for_function("(fen) => _retransChess && _retransChess.fen().startsWith(fen.split(' ')[0])",
                           arg=nouveau_fen, timeout=5000)
    assert page.evaluate("() => _rtFlipped") is True


def test_orientation_normale_a_une_vraie_nouvelle_retranscription(at_menu):
    """Une VRAIE nouvelle retranscription (pas une lecture physique en
    cours de partie) garde son orientation habituelle, même si la session
    précédente avait été retournée."""
    page = at_menu
    _ouvrir_retranscription(page)
    _demarrer_partie(page)
    page.evaluate("() => retransFlip()")
    assert page.evaluate("() => _rtFlipped") is True
    _nettoyer(page)

    _ouvrir_retranscription(page)
    _demarrer_partie(page)
    assert page.evaluate("() => _rtFlipped") is False
    _nettoyer(page)


def test_lecture_reelle_sans_echiquier_serveur_repond_sans_bloquer(retrans_game_state):
    """Round trip réel (ALCHESS_SKIP_BOARD=1, pas de simulation d'évènement) :
    jamais de blocage même sans aucun échiquier simulé côté serveur."""
    page = retrans_game_state
    page.evaluate("() => retransReadPhysicalMidGame()")
    page.wait_for_selector("#retrans-game-physical-overlay", state="visible", timeout=5000)
    blancs = page.evaluate("() => t('config.color.blancs')")
    page.locator(f"#retrans-game-physical-overlay button:has-text('{blancs}')").click()
    page.wait_for_function(
        "() => document.getElementById('retrans-game-physical-status').classList.contains('retrans-game-physical-status-error')",
        timeout=5000,
    )
    assert page.evaluate("() => _retransMoves.length") == 0
