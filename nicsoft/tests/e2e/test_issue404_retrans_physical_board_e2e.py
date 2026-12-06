"""
nicsoft/tests/e2e/test_issue404_retrans_physical_board_e2e.py — AlChess

Issue #404 : l'option "Échiquier physique" de l'écran de choix de la
position de départ en retranscription (#401, point 2) restait bloquée sur
"Lecture de l'échiquier…" sans fin — bouton masqué/affiché d'un bloc
(aucun état désactivé), aucun délai maximum, aucune validation de la
position lue.

Côté client, ce test couvre :
  - bouton grisé + infobulle courte sans échiquier connecté, actif avec
    échiquier connecté (remplace l'ancien masquage complet) ;
  - délai maximum (RETRANS_PHYSICAL_READ_TIMEOUT_MS) : message d'erreur
    avec "Réessayer" au lieu d'un chargement sans fin, sans bloquer les
    autres choix de position ni le démarrage de la partie ;
  - lecture réussie et position invalide (simulées par évènement socket,
    même procédé que test_issue402_labo_connecting_timeout_e2e.py) ;
  - aucun échiquier réel détecté côté serveur (ALCHESS_SKIP_BOARD=1, round
    trip réel) : réponse propre, jamais de blocage.

Depuis la correction de la cause principale (retransSetPosSource('physical')
passe maintenant par sendAction, pas un socket.emit direct sans handler —
voir nicsoft/web/alchess.py::_read_physical_fen_once), cliquer le bouton
déclenche un VRAI aller-retour avec le serveur de test (ALCHESS_SKIP_BOARD=1
-> réponse ok=False quasi immédiate). Les tests qui simulent un échiquier
(réussite, position invalide, délai dépassé) bloquent donc cet aller-retour
réel via _bloquer_lecture_physique_reelle avant de déclencher leur propre
évènement simulé, pour ne jamais laisser la vraie réponse du serveur de
test arriver en course et écraser l'état simulé.

La correction de la cause secondaire côté serveur (SystemExit non rattrapé
dans _read_physical_fen_once) est couverte séparément par
nicsoft/tests/test_issue404_retrans_physical_read.py (pas de matériel ni
de serveur réel nécessaire pour ce cas-là).

Partage la page/session socket.io avec les autres fichiers e2e : l'état de
base (écran menu, pas d'échiquier, source "initiale") est restauré en fin
de chaque test.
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


def _bloquer_lecture_physique_reelle(page):
    """Empêche l'action "retrans_read_physical_fen" d'atteindre le vrai
    serveur de test — sans ça, celui-ci (ALCHESS_SKIP_BOARD=1) répondrait
    ok=False presque instantanément et pourrait écraser, en pleine course,
    l'évènement simulé que le test envoie juste après."""
    page.evaluate(
        "() => { window.__emitAvant404 = socket.emit.bind(socket); "
        "socket.emit = (ev, ...args) => { "
        "if (ev === 'action' && args[0] && args[0].type === 'retrans_read_physical_fen') return; "
        "window.__emitAvant404(ev, ...args); }; }"
    )


def _aller_au_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _ouvrir_retranscription(page):
    page.evaluate("() => sendAction({type: 'mode', value: 'retranscription'})")
    page.wait_for_selector("#screen-retranscription", state="visible", timeout=5000)


@pytest.fixture
def retrans_physical_state(at_menu):
    page = at_menu
    _ouvrir_retranscription(page)
    yield page
    # Débloque un éventuel socket.emit intercepté (voir
    # _bloquer_lecture_physique_reelle) avant de restaurer l'état de base.
    page.evaluate(
        "() => { if (window.__emitAvant404) { socket.emit = window.__emitAvant404; "
        "window.__emitAvant404 = null; } }"
    )
    page.evaluate("() => retransSetPosSource('initial')")
    _declencher_evenement_socket_client(page, "board_error", {})
    _aller_au_menu(page)


# ── Bouton grisé/actif selon la connexion de l'échiquier ────────────────────

def test_bouton_physique_desactive_sans_echiquier_avec_infobulle(retrans_physical_state):
    page = retrans_physical_state
    btn = page.locator("#retrans-pos-physique")
    _declencher_evenement_socket_client(page, "board_error", {})
    assert btn.is_disabled()
    assert btn.get_attribute("title")


def test_bouton_physique_actif_quand_echiquier_connecte(retrans_physical_state):
    page = retrans_physical_state
    btn = page.locator("#retrans-pos-physique")
    _declencher_evenement_socket_client(page, "board_ok", {})
    assert not btn.is_disabled()
    assert btn.get_attribute("title") == ""

    _declencher_evenement_socket_client(page, "board_error", {})
    assert btn.is_disabled()


def test_bouton_physique_desactive_si_source_selectionnee_puis_deconnexion(retrans_physical_state):
    """Si l'échiquier se déconnecte alors que "physique" est la source
    choisie, l'écran retombe sur la position initiale plutôt que de
    laisser un statut orphelin."""
    page = retrans_physical_state
    _bloquer_lecture_physique_reelle(page)  # réponse réelle sans intérêt ici
    _declencher_evenement_socket_client(page, "board_ok", {})
    page.click("#retrans-pos-physique")
    assert page.evaluate("() => _retransPositionSource") == "physical"

    _declencher_evenement_socket_client(page, "board_error", {})
    assert page.evaluate("() => _retransPositionSource") == "initial"
    assert page.locator("#retrans-pos-physique").is_disabled()


# ── Lecture réussie (échiquier simulé) ───────────────────────────────────────

def test_lecture_reussie_affiche_le_fen_sans_erreur(retrans_physical_state):
    page = retrans_physical_state
    _declencher_evenement_socket_client(page, "board_ok", {})
    _bloquer_lecture_physique_reelle(page)
    page.click("#retrans-pos-physique")
    page.wait_for_function(
        "() => document.getElementById('retrans-pos-status').textContent.length > 0",
        timeout=5000,
    )

    fen = "4k3/8/8/8/8/8/8/3RK3 w - - 0 1"
    _declencher_evenement_socket_client(page, "retrans_physical_fen", {"ok": True, "fen": fen})
    page.wait_for_function("(fen) => _retransStartFen === fen", arg=fen, timeout=5000)
    assert not page.locator("#retrans-pos-status").evaluate(
        "el => el.classList.contains('retrans-pos-status-error')"
    )
    # Les autres choix et le démarrage restent accessibles pendant/après.
    assert page.locator("#retrans-form-partie [data-action='start_retranscription']").is_enabled()


# ── Position physique invalide ──────────────────────────────────────────────

def test_position_physique_invalide_affiche_message_clair_avec_reessayer(retrans_physical_state):
    page = retrans_physical_state
    _declencher_evenement_socket_client(page, "board_ok", {})
    _bloquer_lecture_physique_reelle(page)
    page.click("#retrans-pos-physique")

    _declencher_evenement_socket_client(page, "retrans_physical_fen", {
        "ok": False, "invalid": True, "message_key": "position_editor.err_rois", "vars": {},
    })
    attendu = page.evaluate("() => t('position_editor.err_rois')")
    page.wait_for_function(
        "(txt) => document.getElementById('retrans-pos-status').textContent.includes(txt)",
        arg=attendu, timeout=5000,
    )
    assert page.evaluate("() => _retransStartFen") is None
    retry_label = page.evaluate("() => t('labo.loading.retry')")
    assert page.locator("#retrans-pos-status .retrans-pos-retry-btn", has_text=retry_label).count() == 1


# ── Délai maximum dépassé ────────────────────────────────────────────────────

def test_delai_depasse_affiche_erreur_avec_reessayer_sans_bloquer_le_reste(retrans_physical_state):
    page = retrans_physical_state
    _declencher_evenement_socket_client(page, "board_ok", {})
    _bloquer_lecture_physique_reelle(page)

    page.click("#retrans-pos-physique")
    assert page.evaluate("() => _retransPositionSource") == "physical"

    page.evaluate("() => _retransPhysicalReadTimeout()")

    assert page.locator("#retrans-pos-status").evaluate(
        "el => el.classList.contains('retrans-pos-status-error')"
    )
    timeout_label = page.evaluate("() => t('retrans.pos.timeout_lecture')")
    assert timeout_label in page.locator("#retrans-pos-status").inner_text()

    # Les autres choix de position et le démarrage de la partie restent
    # cliquables — le délai dépassé ne bloque jamais le reste de l'écran.
    assert page.locator("[data-action='retrans_set_pos_source'][data-source='initial']").is_enabled()
    assert page.locator("#retrans-form-partie [data-action='start_retranscription']").is_enabled()

    # "Réessayer" relance une lecture (nouveau statut "Lecture en cours…").
    retry_label = page.evaluate("() => t('labo.loading.retry')")
    page.locator("#retrans-pos-status .retrans-pos-retry-btn", has_text=retry_label).click()
    lecture_label = page.evaluate("() => t('retrans.pos.lecture_en_cours')")
    assert page.locator("#retrans-pos-status").inner_text() == lecture_label


def test_delai_non_declenche_si_reponse_arrivee_avant(retrans_physical_state):
    """Une réponse arrivée avant le délai maximum annule le minuteur —
    déclencher le délai manuellement ensuite ne doit plus rien afficher."""
    page = retrans_physical_state
    _declencher_evenement_socket_client(page, "board_ok", {})
    _bloquer_lecture_physique_reelle(page)
    page.click("#retrans-pos-physique")

    fen = "4k3/8/8/8/8/8/8/3RK3 w - - 0 1"
    _declencher_evenement_socket_client(page, "retrans_physical_fen", {"ok": True, "fen": fen})
    page.wait_for_function("(fen) => _retransStartFen === fen", arg=fen, timeout=5000)

    page.evaluate("() => _retransPhysicalReadTimeout()")
    assert not page.locator("#retrans-pos-status").evaluate(
        "el => el.classList.contains('retrans-pos-status-error')"
    )


# ── Sans échiquier réel côté serveur (round trip réel, ALCHESS_SKIP_BOARD=1) ─

def test_lecture_reelle_sans_echiquier_serveur_repond_sans_bloquer(retrans_physical_state):
    """Round trip réel (pas de simulation d'évènement, pas d'interception) :
    le serveur de test tourne avec ALCHESS_SKIP_BOARD=1, donc
    _read_physical_fen_once répond tout de suite ok=False — jamais de
    blocage, même sans aucun échiquier simulé côté serveur. Démontre aussi
    la correction de la cause principale (#404) : avant elle, ce clic
    n'envoyait rien que le serveur puisse jamais recevoir."""
    page = retrans_physical_state
    _declencher_evenement_socket_client(page, "board_ok", {})
    page.click("#retrans-pos-physique")
    page.wait_for_function(
        "() => document.getElementById('retrans-pos-status').classList.contains('retrans-pos-status-error')",
        timeout=5000,
    )
    assert page.evaluate("() => _retransStartFen") is None
