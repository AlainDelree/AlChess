"""
test_issue524_secrets_permissions.py — AlChess

SEC-012 (issue #524) : config.json et secret_key.txt (data/) contiennent
des secrets (jeton Lichess, clé LLM, clé secrète Flask) et doivent rester
lisibles/modifiables seulement par leur propriétaire (0600).

Valeurs utilisées dans ces tests : des jetons/clés manifestement fictifs
("fake-token-...", "fake-llm-key-...") — jamais une vraie valeur, jamais
le format d'un vrai jeton Lichess/API.

Les vérifications de droits POSIX sont ignorées sous Windows (ces droits
n'y ont pas le même sens) ; `save_config`/`_get_or_create_secret_key`
restent exercés sous Windows pour vérifier qu'ils ne cassent rien.
"""

import os
import stat
import sys

import pytest

from nicsoft.core import config_manager as cm
from nicsoft.web import server as web_server

POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="droits POSIX non pertinents sous Windows")


def _mode(path) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


@pytest.fixture
def isolated_config_file(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.json"
    monkeypatch.setattr(cm, "CONFIG_FILE", cfg_file)
    return cfg_file


@pytest.fixture
def isolated_secret_key_file(tmp_path, monkeypatch):
    key_file = tmp_path / "secret_key.txt"
    monkeypatch.setattr(web_server, "SECRET_KEY_FILE", key_file)
    monkeypatch.setattr(web_server, "DATA_DIR", tmp_path)
    return key_file


# ---------------------------------------------------------------------------
# 1. config.json — premier enregistrement, umask permissif
# ---------------------------------------------------------------------------

@POSIX_ONLY
def test_save_config_first_write_is_0600_even_with_permissive_umask(isolated_config_file):
    old_umask = os.umask(0o000)
    try:
        cm.save_config({"lichess_token": "fake-token-abc123"})
    finally:
        os.umask(old_umask)

    assert isolated_config_file.exists()
    assert _mode(isolated_config_file) == 0o600


# ---------------------------------------------------------------------------
# 2. config.json préexistant trop ouvert — corrigé au prochain enregistrement
# ---------------------------------------------------------------------------

@POSIX_ONLY
def test_save_config_fixes_preexisting_too_open_file_keeps_settings(isolated_config_file):
    import json

    isolated_config_file.write_text(
        json.dumps({"lichess_token": "fake-token-old", "stockfish_level": 7}),
        encoding="utf-8",
    )
    os.chmod(isolated_config_file, 0o644)
    assert _mode(isolated_config_file) == 0o644

    merged = cm.save_config({"llm_api_key": "fake-llm-key-xyz"})

    assert _mode(isolated_config_file) == 0o600
    # Réglages existants conservés, nouveau réglage fusionné.
    assert merged["lichess_token"] == "fake-token-old"
    assert merged["stockfish_level"] == 7
    assert merged["llm_api_key"] == "fake-llm-key-xyz"


# ---------------------------------------------------------------------------
# 3. Droits du temporaire vérifiés AVANT le remplacement
# ---------------------------------------------------------------------------

@POSIX_ONLY
def test_save_config_tmp_file_already_0600_before_replace(isolated_config_file, monkeypatch):
    observed = {}
    real_replace = os.replace

    def _spy_replace(src, dst):
        observed["mode"] = _mode(src)
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", _spy_replace)

    cm.save_config({"lichess_token": "fake-token-replace-check"})

    assert observed.get("mode") == 0o600


# ---------------------------------------------------------------------------
# 4. Ancien temporaire resté d'un plantage (nom fixe, trop ouvert)
# ---------------------------------------------------------------------------

@POSIX_ONLY
def test_save_config_old_crash_tmp_does_not_leak_rights_or_survive(isolated_config_file):
    legacy_tmp = isolated_config_file.with_suffix(".json.tmp")
    legacy_tmp.write_text('{"lichess_token": "fake-token-leftover"}', encoding="utf-8")
    os.chmod(legacy_tmp, 0o666)

    merged = cm.save_config({"lichess_token": "fake-token-new"})

    # Le nouveau config.json ne doit jamais hériter des droits trop larges
    # de l'ancien temporaire.
    assert _mode(isolated_config_file) == 0o600
    assert merged["lichess_token"] == "fake-token-new"
    # L'ancien temporaire (qui peut contenir des secrets) ne doit pas
    # survivre à un enregistrement réussi.
    assert not legacy_tmp.exists()


def test_save_config_old_crash_tmp_does_not_block_save(isolated_config_file):
    """Même sous Windows (pas de vérification de droits) : un ancien
    temporaire résiduel ne doit jamais empêcher l'enregistrement."""
    legacy_tmp = isolated_config_file.with_suffix(".json.tmp")
    legacy_tmp.write_text('{"lichess_token": "fake-token-leftover"}', encoding="utf-8")

    merged = cm.save_config({"lichess_token": "fake-token-new"})

    assert merged["lichess_token"] == "fake-token-new"
    assert isolated_config_file.exists()


# ---------------------------------------------------------------------------
# 5. Erreur pendant l'écriture : config.json intact, temporaire supprimé
# ---------------------------------------------------------------------------

def test_save_config_error_during_write_keeps_old_file_and_removes_tmp(isolated_config_file, monkeypatch):
    import json as json_module

    isolated_config_file.write_text(
        json_module.dumps({"lichess_token": "fake-token-safe"}), encoding="utf-8"
    )

    def _boom(*args, **kwargs):
        raise RuntimeError("panne simulée pendant l'écriture")

    monkeypatch.setattr(cm.json, "dump", _boom)

    with pytest.raises(RuntimeError):
        cm.save_config({"lichess_token": "fake-token-should-not-land"})

    # config.json inchangé.
    assert isolated_config_file.read_text(encoding="utf-8") == json_module.dumps(
        {"lichess_token": "fake-token-safe"}
    )
    # Aucun temporaire laissé derrière — ni au nouveau nom (aléatoire),
    # ni à l'ancien nom fixe (avant #524).
    leftovers = list(isolated_config_file.parent.glob(f".{isolated_config_file.name}.*.tmp"))
    leftovers += list(isolated_config_file.parent.glob(f"{isolated_config_file.name}.tmp"))
    assert leftovers == []


# ---------------------------------------------------------------------------
# 6/7/8. secret_key.txt
# ---------------------------------------------------------------------------

@POSIX_ONLY
def test_secret_key_created_is_0600_even_with_permissive_umask(isolated_secret_key_file):
    old_umask = os.umask(0o000)
    try:
        key = web_server._get_or_create_secret_key()
    finally:
        os.umask(old_umask)

    assert isolated_secret_key_file.exists()
    assert _mode(isolated_secret_key_file) == 0o600
    assert len(key) > 0


@POSIX_ONLY
def test_secret_key_existing_too_open_is_fixed_same_key(isolated_secret_key_file):
    isolated_secret_key_file.write_text("fake-secret-key-0123456789abcdef", encoding="utf-8")
    os.chmod(isolated_secret_key_file, 0o644)
    assert _mode(isolated_secret_key_file) == 0o644

    key = web_server._get_or_create_secret_key()

    assert key == "fake-secret-key-0123456789abcdef"
    assert _mode(isolated_secret_key_file) == 0o600


@POSIX_ONLY
def test_secret_key_permission_fix_failure_still_starts_with_same_key(isolated_secret_key_file, monkeypatch, caplog):
    isolated_secret_key_file.write_text("fake-secret-key-fedcba9876543210", encoding="utf-8")
    os.chmod(isolated_secret_key_file, 0o644)

    def _chmod_boom(*args, **kwargs):
        raise OSError("chmod refusé (simulé)")

    monkeypatch.setattr(os, "chmod", _chmod_boom)

    with caplog.at_level("WARNING"):
        key = web_server._get_or_create_secret_key()

    assert key == "fake-secret-key-fedcba9876543210"
    assert any("restreindre" in rec.message for rec in caplog.records)


def test_secret_key_created_without_crash_on_any_platform(isolated_secret_key_file):
    """Pas de vérification de droits ici (comportement attendu identique
    sous Windows) — juste s'assurer que la création ne casse rien."""
    key = web_server._get_or_create_secret_key()
    assert isolated_secret_key_file.exists()
    assert len(key) > 0
