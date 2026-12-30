"""
nicsoft/tests/e2e/test_issue544_lichess_network_reactivation_e2e.py — AlChess

Issue #544 : reproduit la coupure puis le retour d'internet TELS QU'ILS SE
PASSENT RÉELLEMENT sur les écrans « Puzzles » et « Parties en ligne » —
minuterie périodique réelle (navigateur ET serveur), réseau Lichess
SIMULÉ (jamais un vrai appel, voir client.py::_fake_test_token_from_file
et conftest.py::lichess_fake_network_file_path), et jamais le moindre
déclenchement à la main de l'évènement "lichess_network_status" qui
débloquerait l'écran (contrairement à test_issue368_lichess_network_e2e.py,
qui simule la RÉACTIVATION en invoquant directement ce callback — exactement
ce que l'issue #544 reproche aux tests de la #543 : ils ne voyaient donc
jamais le défaut réel).

Avant le correctif #544 (`_test_token_bounded`, game_manager_modes/
lichess.py), une vérification réseau qui reste bloquée (résolution DNS non
bornée par `timeout_s`, cas réel d'une coupure internet — voir
test_issue544_lichess_network_reactivation.py pour la preuve au niveau
unitaire) retient le verrou serveur jusqu'à son retour, aussi tardif
soit-il : les tests ci-dessous, qui simulent précisément ce blocage,
échouent alors largement au-delà de la trentaine de secondes exigée par
l'issue.

Jeton Lichess FICTIF, jamais le vrai d'Alain (config.json isolé de la
session e2e, voir conftest.py::_build_isolated_alchess_dir) — restauré à
vide en fin de module. Fichier réseau simulé remis à "" (disponible) en
fin de module également.
"""
import time

import pytest

pytestmark = pytest.mark.slow

FAKE_TOKEN = "lip_e2e_fake_token_issue544_jamais_reel"

# Doit rester strictement supérieur à la trentaine de secondes exigée par
# l'issue #544 pour la réactivation — voir client.py::_FAKE_HANG_DURATION_S
# (même valeur, valeur unique partagée, jamais dupliquée ici).
HANG_DURATION_S = 40
REACTIVATION_DEADLINE_S = 30


def go_menu(page):
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


@pytest.fixture(scope="module", autouse=True)
def _jeton_fictif_et_journal_evenements(page, lichess_fake_network_file_path):
    """Jeton fictif posé côté serveur (jamais le vrai) pour toute la durée
    de ce module — seule façon de déclencher le VRAI
    check_lichess_network_status() (sans jeton, il répond "disponible"
    sans le moindre appel, voir game_manager_modes/lichess.py). Fichier
    réseau simulé remis à "" (disponible) avant/après — jamais d'appel
    réseau réel, voir client.py::_fake_test_token_from_file.

    Journalise aussi, SANS LES REMPLACER, tous les évènements socket.io
    reçus (`socket.onAny`, Socket.IO v4) dans `window.__evt544Log` — pour
    pouvoir compter les rafraîchissements réels (lichess_network_status,
    lichess_puzzle_dashboard) sans jamais intercepter/simuler quoi que ce
    soit à la place du vrai câblage de l'application."""
    lichess_fake_network_file_path.write_text("", encoding="utf-8")
    page.evaluate(
        "() => { window.__evt544Log = []; "
        "socket.onAny((event, data) => window.__evt544Log.push({event, data})); }"
    )
    page.evaluate("(token) => { socket.emit('config_save', {lichess_token: token}); }", FAKE_TOKEN)
    page.wait_for_timeout(300)  # laisser le serveur écrire/accuser réception (config_saved)
    yield
    lichess_fake_network_file_path.write_text("", encoding="utf-8")
    page.evaluate("() => { socket.emit('config_save', {lichess_token_delete: true}); }")
    page.wait_for_timeout(300)
    go_menu(page)


def _event_count(page, name):
    return page.evaluate(
        "(name) => (window.__evt544Log || []).filter(e => e.event === name).length", name,
    )


def _wait_reactivated(page, banner_id, button_id, deadline_s):
    """Attend, en ne lisant QUE l'état affiché (jamais en provoquant quoi
    que ce soit), que le bandeau disparaisse et que le bouton redevienne
    cliquable — échoue si ce n'est pas arrivé avant `deadline_s`."""
    start = time.monotonic()
    while time.monotonic() - start < deadline_s:
        if not page.locator(f"#{banner_id}").is_visible() and not page.locator(f"#{button_id}").is_disabled():
            return time.monotonic() - start
        time.sleep(0.5)
    return None


# ═══════════════════════════════════════════════════════════════════════
# 1. Écran Puzzles — coupure (résolution DNS bloquée) puis retour réel :
#    réactivation en moins de 30s, choix conservé, tableau de bord
#    rechargé, jamais d'évènement émis à la main.
# ═══════════════════════════════════════════════════════════════════════

def test_puzzles_coupure_puis_retour_reactive_sans_intervention(page, lichess_fake_network_file_path, at_menu):
    # Déjà hors ligne AVANT même d'ouvrir l'écran — comme Alain, qui coupe
    # internet puis observe l'écran déjà ouvert : le tableau de bord
    # initial échoue donc lui aussi (statistiques non chargées), condition
    # nécessaire pour vérifier ensuite qu'il est bien RECHARGÉ au retour.
    lichess_fake_network_file_path.write_text("network_error", encoding="utf-8")
    page.evaluate("sendAction({type: 'mode', value: 'lichess_puzzle'})")
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)
    page.wait_for_timeout(500)  # laisser passer la toute première vérification

    assert page.locator("#lichess-puzzle-network-banner").is_visible()
    assert page.locator("#btn-start-lichess-puzzle").is_disabled()

    # Grisage visible (issue #544, point 2) — pas seulement l'attribut
    # disabled : un style CSS doit réellement changer l'apparence (boutons
    # de mode .color-btn ET liste des thèmes, tous deux grisés par
    # _lichessPuzzleApplyNetworkState()).
    opacity_mode_btn = page.eval_on_selector(
        "#cfg-lichess-puzzle-mode-virtual", "(el) => getComputedStyle(el).opacity")
    assert float(opacity_mode_btn) < 1.0
    opacity_theme_btn = page.eval_on_selector(
        "#cfg-lichess-puzzle-theme-list button", "(el) => getComputedStyle(el).opacity")
    assert float(opacity_theme_btn) < 1.0

    dashboard_calls_avant = _event_count(page, "lichess_puzzle_dashboard")

    # Tenu suffisamment longtemps (> l'intervalle rapide de la minuterie,
    # 10s) pour garantir qu'au moins une vérification périodique RÉELLE
    # tombe bien sur ce blocage en résolution DNS (cause RÉELLE et
    # PROUVÉE de l'issue #544 — voir test_issue544_lichess_network_
    # reactivation.py) avant que le réseau ne redevienne réellement
    # disponible (écrit juste après) — jamais signalé à la main : seul le
    # prochain VRAI appel périodique de test_token, une fois cet appel
    # bloqué abandonné par le correctif, doit le détecter.
    lichess_fake_network_file_path.write_text("hang:ok", encoding="utf-8")
    time.sleep(15)
    lichess_fake_network_file_path.write_text("ok", encoding="utf-8")

    elapsed = _wait_reactivated(page, "lichess-puzzle-network-banner", "btn-start-lichess-puzzle",
                                 REACTIVATION_DEADLINE_S)
    assert elapsed is not None, (
        f"l'écran Puzzles ne s'est pas réactivé tout seul en moins de "
        f"{REACTIVATION_DEADLINE_S}s après le retour réel d'internet (issue #544)"
    )

    # Tableau de bord rechargé (statistiques par thème) — jamais en
    # quittant l'écran, voir sendAction("lichess_puzzle_dashboard_refresh").
    assert _event_count(page, "lichess_puzzle_dashboard") > dashboard_calls_avant

    # Grisage disparu lui aussi (_wait_reactivated ci-dessus ne vérifie que
    # le bandeau et btn-start-lichess-puzzle — les boutons de mode/thèmes
    # grisés au point précédent doivent eux aussi avoir retrouvé leur
    # aspect normal). Petite attente : la transition CSS (`.color-btn`,
    # `transition: all 0.2s`) peut laisser l'opacité mesurée juste en
    # dessous de 1.0 l'instant suivant le retrait de `disabled`.
    page.wait_for_timeout(300)
    assert float(page.eval_on_selector(
        "#cfg-lichess-puzzle-mode-virtual", "(el) => getComputedStyle(el).opacity")) == 1.0
    assert float(page.eval_on_selector(
        "#cfg-lichess-puzzle-theme-list button", "(el) => getComputedStyle(el).opacity")) == 1.0

    go_menu(page)


# ═══════════════════════════════════════════════════════════════════════
# 2. Écran Parties en ligne — même mécanisme PARTAGÉ : même réactivation.
# ═══════════════════════════════════════════════════════════════════════

def test_parties_en_ligne_coupure_puis_retour_reactive_sans_intervention(page, lichess_fake_network_file_path,
                                                                           at_menu):
    # Issue #544 : btn-start-lichess exige TOUJOURS l'échiquier physique,
    # absent ici (ALCHESS_SKIP_BOARD=1) — il resterait désactivé pour
    # cette seule raison même une fois le réseau revenu, sans rapport avec
    # cette issue (voir docs/contexte/lichess.md, "Pas de mode virtuel
    # pour les PARTIES Lichess"). #cfg-lichess-opponent-ai (data-needs-
    # network, jamais le besoin d'échiquier) est le bon témoin ici.
    lichess_fake_network_file_path.write_text("network_error", encoding="utf-8")
    page.evaluate("sendAction({type: 'mode', value: 'lichess'})")
    page.wait_for_selector("#screen-config-lichess", state="visible", timeout=5000)
    page.wait_for_timeout(500)

    assert page.locator("#lichess-network-banner").is_visible()
    assert page.locator("#cfg-lichess-opponent-ai").is_disabled()
    opacity = page.eval_on_selector("#cfg-lichess-opponent-ai", "(el) => getComputedStyle(el).opacity")
    assert float(opacity) < 1.0

    # Tenu suffisamment longtemps (> l'intervalle rapide de la minuterie,
    # 10s) pour garantir qu'au moins une vérification périodique RÉELLE
    # tombe bien sur ce blocage avant le retour réel du réseau (écrit
    # juste après) — jamais signalé à la main.
    lichess_fake_network_file_path.write_text("hang:ok", encoding="utf-8")
    time.sleep(15)
    lichess_fake_network_file_path.write_text("ok", encoding="utf-8")

    elapsed = _wait_reactivated(page, "lichess-network-banner", "cfg-lichess-opponent-ai", REACTIVATION_DEADLINE_S)
    assert elapsed is not None, (
        f"l'écran Parties en ligne ne s'est pas réactivé tout seul en moins de "
        f"{REACTIVATION_DEADLINE_S}s après le retour réel d'internet (issue #544)"
    )
    page.wait_for_timeout(300)  # laisser la transition CSS (0.2s) se terminer
    assert float(page.eval_on_selector(
        "#cfg-lichess-opponent-ai", "(el) => getComputedStyle(el).opacity")) == 1.0

    go_menu(page)


# ═══════════════════════════════════════════════════════════════════════
# 3. Coupures successives + changement d'écran PENDANT une coupure — le
#    même mécanisme commun doit tenir dans les deux cas (jamais de
#    résolution DNS bloquée ici : coupures franches, rapides, pour rester
#    sur le mécanisme périodique normal plutôt que le cas extrême du 1).
# ═══════════════════════════════════════════════════════════════════════

def test_coupures_successives_et_changement_decran_pendant_une_coupure(page, lichess_fake_network_file_path,
                                                                         at_menu):
    page.evaluate("sendAction({type: 'mode', value: 'lichess_puzzle'})")
    page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)
    page.wait_for_timeout(500)

    # Choix d'un thème AVANT la première coupure — doit survivre aux deux
    # coupures qui suivent (choix conservé, issue #544 point 1).
    page.evaluate(
        "() => { const row = document.querySelector('#cfg-lichess-puzzle-theme-list .lichess-puzzle-theme-row'); "
        "if (row) row.querySelector('.lichess-puzzle-theme-select-btn').click(); }"
    )
    chosen_key = page.evaluate("() => _lichessPuzzleSelectedThemeKey || null")

    for tour in range(2):
        lichess_fake_network_file_path.write_text("network_error", encoding="utf-8")
        page.evaluate("window.dispatchEvent(new Event('offline'))")
        assert page.locator("#lichess-puzzle-network-banner").is_visible(), f"tour {tour}"

        # Changement d'écran PENDANT la coupure — le bandeau dédié de
        # l'autre écran doit lui aussi refléter l'indisponibilité
        # (mécanisme réseau partagé, issue #543/#544), sans jamais
        # redémarrer la minuterie (voir app.js, _onLichessConfigScreen).
        page.evaluate("sendAction({type: 'mode', value: 'lichess'})")
        page.wait_for_selector("#screen-config-lichess", state="visible", timeout=5000)
        assert page.locator("#lichess-network-banner").is_visible(), f"tour {tour}"

        page.evaluate("sendAction({type: 'mode', value: 'lichess_puzzle'})")
        page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=5000)

        lichess_fake_network_file_path.write_text("ok", encoding="utf-8")
        elapsed = _wait_reactivated(page, "lichess-puzzle-network-banner", "btn-start-lichess-puzzle",
                                     REACTIVATION_DEADLINE_S)
        assert elapsed is not None, f"tour {tour} : pas réactivé en moins de {REACTIVATION_DEADLINE_S}s"

    if chosen_key:
        selected_now = page.evaluate("() => _lichessPuzzleSelectedThemeKey || null")
        assert selected_now == chosen_key, "le thème choisi n'a pas survécu aux coupures successives"

    go_menu(page)
