"""
nicsoft/tests/test_issue401_position_editor.py — AlChess

Issue #401, point 1 : validation de l'éditeur de position (échiquier
virtuel), commun au laboratoire et à la retranscription.
"""
import re
from pathlib import Path

from nicsoft.engine.position_editor import FINALE_PRESETS, validate_position

APP_JS = Path(__file__).resolve().parents[2] / "nicsoft" / "web" / "static" / "app.js"


def test_presets_are_all_valid():
    for key, fen in FINALE_PRESETS.items():
        ok, message_key, _vars = validate_position(fen)
        assert ok, f"preset {key} invalide : {message_key}"


def test_presets_duplicated_in_app_js_stay_in_sync():
    """PE_PRESETS (app.js) est une copie volontaire de FINALE_PRESETS,
    documentée comme telle des deux côtés — ce test détecte toute
    divergence si l'un des deux est modifié sans l'autre."""
    content = APP_JS.read_text(encoding="utf-8")
    m = re.search(r"const PE_PRESETS = \{(.*?)\};", content, re.S)
    assert m, "PE_PRESETS introuvable dans app.js"
    block = m.group(1)
    for key, fen in FINALE_PRESETS.items():
        assert fen in block, f"FEN du preset {key} absent/différent dans app.js::PE_PRESETS"


def test_validate_position_fen_malforme():
    ok, message_key, _vars = validate_position("pas un fen")
    assert not ok
    assert message_key == "position_editor.err_fen_invalide"


def test_validate_position_fen_vide():
    ok, message_key, _vars = validate_position("")
    assert not ok
    assert message_key == "position_editor.err_fen_invalide"


def test_validate_position_deux_rois_blancs():
    ok, message_key, _vars = validate_position("4k2K/8/8/8/8/8/8/4K3 w - - 0 1")
    assert not ok
    assert message_key == "position_editor.err_rois"


def test_validate_position_roi_manquant():
    ok, message_key, _vars = validate_position("8/8/8/8/8/8/8/4K3 w - - 0 1")
    assert not ok
    assert message_key == "position_editor.err_rois"


def test_validate_position_rois_adjacents():
    ok, message_key, _vars = validate_position("8/8/8/8/8/3kK3/8/8 w - - 0 1")
    assert not ok
    assert message_key == "position_editor.err_rois_adjacents"


def test_validate_position_pion_premiere_rangee():
    ok, message_key, _vars = validate_position("4k3/8/8/8/8/8/8/3PK3 w - - 0 1")
    assert not ok
    assert message_key == "position_editor.err_pion_bord"


def test_validate_position_pion_derniere_rangee():
    ok, message_key, _vars = validate_position("3pk3/8/8/8/8/8/8/4K3 w - - 0 1")
    assert not ok
    assert message_key == "position_editor.err_pion_bord"


def test_validate_position_camp_sans_trait_en_echec():
    # Noirs au trait, mais les Blancs sont en échec — position illégale.
    ok, message_key, _vars = validate_position("4k3/8/8/8/8/8/4q3/4K3 b - - 0 1")
    assert not ok
    assert message_key == "position_editor.err_echec_adversaire"


def test_validate_position_finale_valide():
    ok, message_key, _vars = validate_position("4k3/8/8/3q4/8/8/3Q4/4K3 w - - 0 1")
    assert ok
    assert message_key is None
