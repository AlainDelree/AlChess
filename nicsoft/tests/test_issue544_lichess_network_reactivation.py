"""
nicsoft/tests/test_issue544_lichess_network_reactivation.py — AlChess

Issue #544 : sur l'écran Puzzles (et Parties en ligne), le bandeau « Pas de
connexion internet » ne disparaissait jamais tout seul au retour
d'internet — plus d'une minute observée par Alain, sans la moindre action
de l'écran — et les commandes grisées (`.color-btn`, liste des thèmes)
n'avaient visuellement pas l'air désactivées.

Cause RÉELLE et PROUVÉE (voir rapport de clôture pour la démonstration
empirique complète) : `socket.create_connection()` (Lib/socket.py de la
bibliothèque standard) appelle `getaddrinfo()` AVANT de créer le socket,
sans AUCUNE borne — le paramètre `timeout_s` passé à `test_token()`/
`urllib.request.urlopen()` ne couvre donc JAMAIS une résolution DNS qui
reste bloquée (coupure internet réelle), contrairement à ce que supposait
le commentaire de `_INDICATOR_CHECK_TIMEOUT_S` (game_manager_modes/
lichess.py) depuis l'issue #416. Une seule vérification bloquée de la
sorte retient `_lichess_network_check_lock` indéfiniment : toutes les
vérifications périodiques suivantes de la minuterie (navigateur, 10-20s)
ne reçoivent que l'état mis en cache (`_send_cached_network_status`) tant
que ce premier appel n'est pas revenu — l'écran ne se réactive donc jamais
avant la fin de ce blocage, quelle que soit sa durée.

Ce fichier couvre : le correctif serveur (`_test_token_bounded`, borne
RÉELLEMENT la durée y compris DNS) et le grisage CSS ajouté pour
`.color-btn`/la liste des thèmes des problèmes. Le scénario complet
(navigateur réel, minuterie réelle, réseau simulé, jamais d'appel réel ni
d'évènement émis à la main) est couvert par
nicsoft/tests/e2e/test_issue544_lichess_network_reactivation_e2e.py.

Entièrement sans réseau (test_token monkeypatché) et sans matériel.
"""
import re
import time
from pathlib import Path

import pytest

import nicsoft.core.game_manager_modes.lichess as lichess_launcher
import nicsoft.modes.lichess.client as lichess_client

REPO_ROOT = Path(__file__).resolve().parents[2]
CSS_PATH = REPO_ROOT / "nicsoft" / "web" / "static" / "css" / "main.css"


@pytest.fixture(autouse=True)
def _reset_indicator_history():
    """Même garde-fou que test_issue368_lichess_network.py — fenêtre
    glissante partagée par toutes les vérifications réseau Lichess,
    jamais de pollution d'un test à l'autre dans ce fichier."""
    lichess_launcher._indicator_history.clear()
    yield
    lichess_launcher._indicator_history.clear()


# ═══════════════════════════════════════════════════════════════════════
# 1. check_lichess_network_status — jamais bloqué au-delà du délai prévu,
#    même si test_token() lui-même reste bloqué (DNS non borné)
# ═══════════════════════════════════════════════════════════════════════

def test_verification_reseau_jamais_bloquee_au_dela_du_delai_meme_si_test_token_reste_bloque(monkeypatch):
    """Sans le correctif (appel direct à test_token(), sans
    _test_token_bounded) : un test_token() qui ignore `timeout_s` et reste
    bloqué (résolution DNS non bornée, cas réel d'une coupure internet)
    bloque `check_lichess_network_status()` tout aussi longtemps, verrou
    tenu — ce test échoue alors (durée mesurée très supérieure au délai
    prévu). Avec le correctif, la durée reste bornée quelle que soit la
    durée réelle du blocage sous-jacent."""
    monkeypatch.setattr(lichess_launcher, "_INDICATOR_CHECK_TIMEOUT_S", 0.2)
    events = []
    monkeypatch.setattr(lichess_launcher, "send_event", lambda etype, data=None: events.append((etype, data)))
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {"lichess_token": "lip_test_token_12345"})

    def hanging_test_token(token, timeout_s=None):
        # Ignore totalement timeout_s — simule une résolution DNS bloquée,
        # jamais couverte par ce paramètre (voir socket.create_connection).
        time.sleep(2.0)
        return {"status": "ok", "account": "x", "scopes": [], "has_board_play": False,
                "has_puzzle_read": False, "has_puzzle_write": False}

    monkeypatch.setattr(lichess_client, "test_token", hanging_test_token)

    start = time.monotonic()
    lichess_launcher.check_lichess_network_status()
    elapsed = time.monotonic() - start

    assert elapsed < 1.0, (
        f"check_lichess_network_status() est resté bloqué {elapsed:.2f}s pour un "
        f"_INDICATOR_CHECK_TIMEOUT_S de 0.2s — doit borner RÉELLEMENT cette durée "
        f"(DNS compris), jamais seulement via le paramètre timeout_s de test_token()."
    )
    assert len(events) == 1
    etype, data = events[0]
    assert etype == "lichess_network_status"
    assert data["available"] is False  # abandonné avant la fin -> "network_error"

    # Le verrou doit être relâché immédiatement (jamais retenu jusqu'au
    # retour, même tardif, du fil abandonné) — une nouvelle vérification
    # doit pouvoir démarrer tout de suite, condition nécessaire pour que la
    # minuterie périodique du navigateur reprenne la main sans attendre.
    assert lichess_launcher._lichess_network_check_lock.acquire(blocking=False), (
        "le verrou reste tenu après le retour de check_lichess_network_status() — "
        "la minuterie périodique resterait bloquée en silence"
    )
    lichess_launcher._lichess_network_check_lock.release()


def test_verification_reseau_rapide_inchangee(monkeypatch):
    """Non-régression : une vérification normale (rapide) garde le même
    comportement qu'avant le correctif #544."""
    events = []
    monkeypatch.setattr(lichess_launcher, "send_event", lambda etype, data=None: events.append((etype, data)))
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {"lichess_token": "lip_test_token_12345"})
    monkeypatch.setattr(lichess_client, "test_token", lambda t, timeout_s=None: {"status": "ok", "account": "x",
                         "scopes": [], "has_board_play": False, "has_puzzle_read": False, "has_puzzle_write": False})

    start = time.monotonic()
    lichess_launcher.check_lichess_network_status()
    elapsed = time.monotonic() - start

    assert elapsed < 1.0
    assert len(events) == 1
    assert events[0][1]["available"] is True


def test_verification_reseau_tardive_abandonnee_ignoree_jamais_une_seconde_reponse(monkeypatch):
    """Le fil abandonné (test_token revenu après le délai) ne doit jamais
    produire de second évènement tardif ni rouvrir le verrou une seconde
    fois — son résultat est purement et simplement ignoré."""
    monkeypatch.setattr(lichess_launcher, "_INDICATOR_CHECK_TIMEOUT_S", 0.2)
    events = []
    monkeypatch.setattr(lichess_launcher, "send_event", lambda etype, data=None: events.append((etype, data)))
    monkeypatch.setattr(lichess_launcher, "load_config", lambda: {"lichess_token": "lip_test_token_12345"})
    monkeypatch.setattr(lichess_client, "test_token",
                         lambda t, timeout_s=None: (time.sleep(0.6), {"status": "ok"})[1])

    lichess_launcher.check_lichess_network_status()
    assert len(events) == 1  # abandonné -> network_error, pas "ok"
    assert events[0][1]["available"] is False

    # Laisser le fil abandonné (0.6s) finir réellement, puis vérifier
    # qu'aucun second évènement n'a été envoyé entre-temps.
    time.sleep(0.8)
    assert len(events) == 1


# ═══════════════════════════════════════════════════════════════════════
# 2. CSS — .color-btn et la liste des thèmes des problèmes ont désormais
#    un style ":disabled" (grisage visible, pas seulement l'attribut)
# ═══════════════════════════════════════════════════════════════════════

def _css_text():
    return CSS_PATH.read_text(encoding="utf-8")


def test_css_color_btn_a_un_style_disabled():
    css = _css_text()
    assert re.search(r"\.color-btn:disabled\s*\{[^}]*opacity\s*:", css), (
        ".color-btn n'a toujours aucun style :disabled visible — un bouton "
        "grisé (réseau, échiquier absent...) reste visuellement actif"
    )


def test_css_theme_star_et_select_btn_ont_un_style_disabled():
    css = _css_text()
    assert re.search(r"\.lichess-puzzle-theme-star-btn:disabled[^{]*\{[^}]*opacity\s*:", css)
    assert re.search(r"\.lichess-puzzle-theme-select-btn:disabled[^{]*\{[^}]*opacity\s*:", css)
