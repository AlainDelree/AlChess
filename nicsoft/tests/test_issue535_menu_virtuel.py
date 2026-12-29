"""
nicsoft/tests/test_issue535_menu_virtuel.py — AlChess

Issue #535, point 2 : la carte « Finales »/« Nouvelle position » n'a plus
de case « Mode virtuel » à cocher — le dispatcher (nicsoft/web/alchess.py::
_handle_menu_action) force désormais `gm.set_virtual_mode(True)`
INCONDITIONNELLEMENT pour ces deux modes (jamais dépendant de
`action["virtual"]` ni de `web_server._board_status`, contrairement à
pedagogique/labo/exercices, qui le recalculent toujours eux-mêmes à chaque
lancement). Et le retour au menu principal ("back_menu") réaligne
`get_virtual_mode()` sur l'état RÉEL de l'échiquier — sans ce
réalignement, le `True` laissé par Finales serait repris à tort par Humain
vs Humain, seul autre mode qui lit `get_virtual_mode()` sans le recalculer
lui-même à son lancement (voir core/game_manager_modes/humain.py::
launch_humain), même échiquier réellement connecté.

`gm.launch_finales_menu`/`gm.launch_finale_np` sont remplacés par des
bouchons (jamais exécutés pour de vrai ici) : seul le dispatcher
`_handle_menu_action` est sous test, pas le reste du mode Finales (déjà
couvert par test_issue481_finales_wiring.py et consorts)."""

import pytest

import nicsoft.core.game_manager as gm
import nicsoft.web.alchess as alchess
from nicsoft.web import server as web_server


@pytest.fixture
def _virtual_mode_isolee(monkeypatch):
    monkeypatch.setattr(gm, "launch_finales_menu", lambda: None)
    monkeypatch.setattr(gm, "launch_finale_np", lambda: None)
    monkeypatch.setattr(alchess, "set_app_state", lambda *a, **k: None)
    old_status = web_server._board_status
    yield
    gm.set_virtual_mode(False)
    web_server._board_status = old_status


def test_mode_finales_force_virtuel_meme_echiquier_connecte(_virtual_mode_isolee, monkeypatch):
    monkeypatch.setattr(web_server, "_board_status", "ok")
    gm.set_virtual_mode(False)
    alchess._handle_menu_action({"type": "mode", "value": "finales"})
    assert gm.get_virtual_mode() is True


def test_mode_finales_force_virtuel_sans_action_virtual(_virtual_mode_isolee, monkeypatch):
    """Un client qui enverrait "virtual": False explicitement (contournement
    direct, page restée ouverte) ne doit pas non plus pouvoir désactiver le
    mode virtuel pour Finales — contrairement à pedagogique/labo/exercices,
    qui respectent action["virtual"] tant qu'un échiquier est connecté."""
    monkeypatch.setattr(web_server, "_board_status", "ok")
    gm.set_virtual_mode(False)
    alchess._handle_menu_action({"type": "mode", "value": "finales", "virtual": False})
    assert gm.get_virtual_mode() is True


def test_mode_finale_np_force_virtuel_meme_echiquier_connecte(_virtual_mode_isolee, monkeypatch):
    monkeypatch.setattr(web_server, "_board_status", "ok")
    gm.set_virtual_mode(False)
    alchess._handle_menu_action({"type": "mode", "value": "finale_np"})
    assert gm.get_virtual_mode() is True


def test_back_menu_realigne_virtuel_sur_echiquier_connecte(_virtual_mode_isolee, monkeypatch):
    """Après une session Finales (toujours virtuelle), revenir au menu
    principal doit décocher le mode virtuel si l'échiquier est RÉELLEMENT
    connecté — sinon Humain vs Humain démarrerait à tort en virtuel."""
    monkeypatch.setattr(web_server, "_board_status", "ok")
    gm.set_virtual_mode(True)  # laissé par la session Finales précédente
    alchess._handle_menu_action({"type": "back_menu"})
    assert gm.get_virtual_mode() is False


def test_back_menu_realigne_virtuel_sans_echiquier(_virtual_mode_isolee, monkeypatch):
    monkeypatch.setattr(web_server, "_board_status", None)
    gm.set_virtual_mode(False)
    alchess._handle_menu_action({"type": "back_menu"})
    assert gm.get_virtual_mode() is True
