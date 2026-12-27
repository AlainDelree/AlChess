"""
nicsoft/tests/e2e/test_issue530_finale_enregistrer_dossier_e2e.py — AlChess

Issue #530, points 5/6 — vérification en navigateur réel de l'écran de
choix des Finales (panneau « Enregistrer mes parties ») : le chemin par
défaut doit désormais être AFFICHÉ (jamais un champ vide) quand le réglage
en config.json est vide, un chemin long reste lisible sans faire déborder
la page, et chacun des 4 messages de refus (`creation_impossible`/
`non_accessible_ecriture`/`dossier_demos`/`chemin_relatif`, ce dernier
nouveau dans cette issue) s'affiche correctement traduit à côté du champ
« Dossier ».

Technique reprise de test_issue498_finale_layout_e2e.py : gel du listener
réseau "app_state" + évènements socket.io synthétiques injectés côté
client (`socket.listeners(event)`) — aucun appel réseau réel, aucune vraie
partie lancée, le serveur de test n'a besoin de rien d'autre que d'être en
ligne pour servir la page/les fichiers statiques.
"""
import pytest

pytestmark = pytest.mark.slow

_RESOLUTIONS = [(1912, 958), (1366, 768)]
_LOCALES = ["fr", "de"]
_CHEMIN_LONG = "/home/alain/un/chemin/assez/long/pour/verifier/que/le/champ/ne/fait/jamais/deborder/la/page/Finales"


def _geler_app_state_reseau(page):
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
    page.evaluate(
        "() => {"
        "  if (!window.__appStateGele) return;"
        "  socket.off('app_state');"
        "  (window.__appStateHandlersReels || []).forEach((cb) => socket.on('app_state', cb));"
        "  window.__appStateGele = false;"
        "}"
    )


def _declencher_evenement_socket_client(page, event, data):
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


def _sans_debordement(page):
    return page.evaluate(
        "() => document.documentElement.scrollWidth <= "
        "document.documentElement.clientWidth + 1 && "
        "document.documentElement.scrollHeight <= "
        "document.documentElement.clientHeight + 1"
    )


def _ouvrir_ecran_finales(page, enregistrer_dossier, enregistrer_parties=True, enregistrer_echec_ecriture=False):
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "finales", "finales": [], "mats": [],
        "enregistrer_parties": enregistrer_parties,
        "enregistrer_dossier": enregistrer_dossier,
        "enregistrer_echec_ecriture": enregistrer_echec_ecriture,
    })
    page.wait_for_selector("#screen-finales", state="visible", timeout=5000)


@pytest.fixture
def _viewport_restaure(at_menu):
    yield at_menu
    _degeler_app_state_reseau(at_menu)
    at_menu.set_viewport_size({"width": 1400, "height": 900})
    at_menu.evaluate("(l) => i18n.load(l)", "fr")


@pytest.mark.parametrize("width,height", _RESOLUTIONS)
@pytest.mark.parametrize("locale", _LOCALES)
def test_dossier_par_defaut_affiche_jamais_vide(_viewport_restaure, width, height, locale):
    # Issue #530, point 6 : case cochée, champ "enregistrer_dossier" vide
    # côté serveur (= dossier par défaut) -> le NAVIGATEUR doit quand même
    # montrer un chemin complet, jamais un champ vide.
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("(l) => i18n.load(l)", locale)
    # Le serveur ne renvoie JAMAIS une chaîne vide depuis le correctif
    # (voir _enregistrement_etat_event) — ce test vérifie le NAVIGATEUR
    # avec la valeur qu'il reçoit réellement dans ce cas.
    chemin_defaut_simule = "/home/alain/NicLink/data/games/Finales"
    _ouvrir_ecran_finales(page, chemin_defaut_simule)
    case = page.locator("#finale-enregistrer-case")
    bloc = page.locator("#finale-enregistrer-dossier-bloc")
    champ = page.locator("#finale-enregistrer-dossier")
    assert case.is_checked()
    assert bloc.is_visible()
    assert champ.input_value() == chemin_defaut_simule
    assert champ.input_value() != ""
    assert _sans_debordement(page), f"débordement de page ({width}x{height}, {locale})"
    page.screenshot(path=f"/tmp/issue530_defaut_{width}x{height}_{locale}.png")


@pytest.mark.parametrize("width,height", _RESOLUTIONS)
@pytest.mark.parametrize("locale", _LOCALES)
def test_chemin_long_reste_lisible_sans_deborder(_viewport_restaure, width, height, locale):
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("(l) => i18n.load(l)", locale)
    _ouvrir_ecran_finales(page, _CHEMIN_LONG)
    champ = page.locator("#finale-enregistrer-dossier")
    assert champ.input_value() == _CHEMIN_LONG
    assert _sans_debordement(page), f"débordement de page ({width}x{height}, {locale})"
    page.screenshot(path=f"/tmp/issue530_chemin_long_{width}x{height}_{locale}.png")


@pytest.mark.parametrize("width,height", _RESOLUTIONS)
@pytest.mark.parametrize("locale", _LOCALES)
@pytest.mark.parametrize("code", ["creation_impossible", "non_accessible_ecriture", "dossier_demos", "chemin_relatif"])
def test_chaque_message_de_refus_saffiche_traduit(_viewport_restaure, width, height, locale, code):
    # Issue #530, point 5 : nouveau code "chemin_relatif" — vérifie qu'il
    # s'affiche exactement comme les 3 codes déjà existants (#528).
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    page.evaluate("(l) => i18n.load(l)", locale)
    _ouvrir_ecran_finales(page, "/home/alain/NicLink/data/games/Finales")
    _declencher_evenement_socket_client(page, "finale_enregistrer_etat", {
        "enregistrer_parties": True,
        "enregistrer_dossier": "/home/alain/NicLink/data/games/Finales",
        "erreur_code": code,
    })
    erreur = page.locator("#finale-enregistrer-erreur")
    assert erreur.is_visible()
    texte_attendu = page.evaluate("(cle) => t('finales.enregistrer.erreur.' + cle)", code)
    assert texte_attendu and not texte_attendu.startswith("finales.enregistrer.erreur.")
    assert erreur.inner_text() == texte_attendu
    assert _sans_debordement(page), f"débordement de page ({width}x{height}, {locale}, {code})"
    page.screenshot(path=f"/tmp/issue530_refus_{code}_{width}x{height}_{locale}.png")
