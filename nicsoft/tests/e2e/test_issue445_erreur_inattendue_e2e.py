"""
nicsoft/tests/e2e/test_issue445_erreur_inattendue_e2e.py — AlChess

Issue #445, point 2 (volet page) : toute erreur JavaScript non attrapée ou
promesse rejetée doit afficher un message générique (traduit, toast
#toast.toast-error) sans jamais changer d'écran ni d'état — là où, avant ce
correctif, l'erreur restait totalement muette (aucun window.onerror /
"unhandledrejection" n'était enregistré dans app.js).

Un seul test Playwright, UNE seule page et UNE seule session socket.io
(partagées avec tout le reste de la suite e2e, cf. architecture.md point 15
et la fixture `at_menu`) — la page part du menu et y reste tout du long,
rien à restaurer en fin de test.
"""
import pytest

pytestmark = pytest.mark.slow


def _declencher_evenement_socket_client(page, event, data):
    """Invoque directement, côté navigateur, les callbacks déjà enregistrés
    par `socket.on(event, ...)` dans app.js — sans passer par le réseau ni
    par le serveur (même technique que test_issue310_lichess_e2e.py)."""
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


def _reset_rate_limit(page):
    """Les trois tests de ce fichier partagent LA MÊME page/session (voir
    architecture.md point 15) : sans cette remise à zéro, l'espacement
    minimal entre deux toasts (_UNEXPECTED_TOAST_MIN_GAP_MS, 8s — voulu en
    usage normal pour ne pas noyer l'utilisateur) avalerait silencieusement
    le toast d'un test qui s'exécute juste après un autre."""
    page.evaluate("() => { _lastUnexpectedToastAt = 0; document.getElementById('toast').classList.remove('show'); }")


def test_erreur_js_non_attrapee_affiche_le_message_generique_sans_changer_ecran(at_menu):
    page = at_menu
    assert page.locator("#screen-menu").is_visible()

    message_attendu = page.evaluate("() => t('toast.erreur_inattendue')")
    _reset_rate_limit(page)

    # Erreur JS réellement non attrapée (ReferenceError, fonction inexistante),
    # déclenchée de façon asynchrone pour échapper à la pile d'appel de
    # page.evaluate() lui-même — c'est exactement le filet window.onerror
    # ajouté par #445 qui doit l'intercepter, pas un try/catch de ce test.
    page.evaluate("() => { setTimeout(() => { window.__fonctionInexistante445(); }, 0); }")

    page.wait_for_selector("#toast.show", state="visible", timeout=5000)
    assert page.inner_text("#toast") == message_attendu
    assert "toast-error" in page.get_attribute("#toast", "class")

    # Ni changement d'écran...
    assert page.locator("#screen-menu").is_visible()
    # ...ni ouverture intempestive d'une modale.
    assert "open" not in (page.get_attribute("#modal-overlay", "class") or "")


def test_promesse_rejetee_non_geree_affiche_le_meme_message_generique(at_menu):
    page = at_menu
    assert page.locator("#screen-menu").is_visible()

    message_attendu = page.evaluate("() => t('toast.erreur_inattendue')")
    _reset_rate_limit(page)

    page.evaluate("() => { Promise.reject(new Error('rejet445-test')); }")

    page.wait_for_selector("#toast.show", state="visible", timeout=5000)
    assert page.inner_text("#toast") == message_attendu
    assert page.locator("#screen-menu").is_visible()


def test_evenement_serveur_unexpected_error_affiche_le_meme_message(at_menu):
    """Pendant du test ci-dessus côté serveur (server.py::on_error_default,
    alchess.py::_thread_excepthook / boucle menu) : même évènement socket
    "unexpected_error", même message générique, même absence de changement
    d'écran — simulé ici directement (sans provoquer une vraie exception
    serveur, déjà couvert par test_issue445_erreur_inattendue.py)."""
    page = at_menu
    assert page.locator("#screen-menu").is_visible()
    message_attendu = page.evaluate("() => t('toast.erreur_inattendue')")
    _reset_rate_limit(page)

    _declencher_evenement_socket_client(page, "unexpected_error", {"message_key": "toast.erreur_inattendue"})

    page.wait_for_selector("#toast.show", state="visible", timeout=5000)
    assert page.inner_text("#toast") == message_attendu
    assert page.locator("#screen-menu").is_visible()
