"""
nicsoft/tests/test_issue304_security.py — NicLink

Issue #304 (suite de #302/#303) : les routes HTTP à effet de bord
(POST /toggle-autoupdate, POST /test/save-config) exigent un en-tête
Origin autorisé (même règle que Socket.IO, _is_allowed_origin) ; ces deux
routes et les routes de lecture sensibles (/logs, /debug/*) exigent un
en-tête Host égal à 127.0.0.1 ou localhost sur le port du serveur — sans
quoi 403.

Tests sans matériel, client de test Flask — aucun échiquier requis.

Les tests sur la clé API de l'assistant IA (jamais renvoyée au navigateur)
ont été retirés avec la suppression de l'assistant en #532 — le même
mécanisme (indicateur + indice, jamais la valeur) reste couvert pour le
jeton Lichess par test_issue306_lichess.py.
"""
import pytest
import nicsoft.web.server as server


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _server_port(monkeypatch):
    """Fixe un port connu pour _is_allowed_host(), restauré après chaque test."""
    server.set_server_port(5000)
    yield
    server.set_server_port(None)


@pytest.fixture
def client():
    return server.app.test_client()


# ── _is_allowed_host ──────────────────────────────────────────────────────────

def test_is_allowed_host_127():
    assert server._is_allowed_host("127.0.0.1:5000")


def test_is_allowed_host_localhost():
    assert server._is_allowed_host("localhost:5000")


def test_is_allowed_host_etranger_refuse():
    assert not server._is_allowed_host("evil.example.com")


def test_is_allowed_host_mauvais_port_refuse():
    assert not server._is_allowed_host("127.0.0.1:5001")


def test_is_allowed_host_absent_refuse():
    assert not server._is_allowed_host("")


def test_is_allowed_host_sans_port_serveur_refuse():
    server.set_server_port(None)
    assert not server._is_allowed_host("127.0.0.1:5000")


# ── Routes de lecture sensibles : /logs, /debug/* ────────────────────────────

def test_logs_host_etranger_refuse(client):
    r = client.get("/logs", headers={"Host": "evil.example.com"})
    assert r.status_code == 403


def test_logs_host_127_accepte(client):
    r = client.get("/logs", headers={"Host": "127.0.0.1:5000"})
    assert r.status_code != 403


def test_logs_host_localhost_accepte(client):
    r = client.get("/logs", headers={"Host": "localhost:5000"})
    assert r.status_code != 403


def test_debug_mode_host_etranger_refuse(client):
    r = client.get("/debug/mode", headers={"Host": "evil.example.com"})
    assert r.status_code == 403


def test_debug_mode_host_127_accepte(client):
    r = client.get("/debug/mode", headers={"Host": "127.0.0.1:5000"})
    assert r.status_code == 200


def test_debug_mark_host_etranger_refuse_avant_meme_le_mode_debug(client, monkeypatch):
    monkeypatch.setattr(server, "DEBUG_MODE", True)
    r = client.get("/debug/mark", headers={"Host": "evil.example.com"})
    assert r.status_code == 403


def test_debug_mark_host_ok_mode_debug_actif(client, monkeypatch):
    monkeypatch.setattr(server, "DEBUG_MODE", True)
    r = client.get("/debug/mark", headers={"Host": "127.0.0.1:5000"})
    assert r.status_code == 200


# ── Routes à effet de bord : POST /toggle-autoupdate, POST /test/save-config ─

def test_toggle_autoupdate_sans_origin_refuse(client, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "NO_UPDATE_FILE", tmp_path / "no-update.txt")
    r = client.post("/toggle-autoupdate", headers={"Host": "127.0.0.1:5000"})
    assert r.status_code == 403


def test_toggle_autoupdate_origin_etranger_refuse(client, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "NO_UPDATE_FILE", tmp_path / "no-update.txt")
    r = client.post("/toggle-autoupdate", headers={
        "Origin": "https://evil.example.com", "Host": "127.0.0.1:5000",
    })
    assert r.status_code == 403


def test_toggle_autoupdate_origin_ok_host_etranger_refuse(client, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "NO_UPDATE_FILE", tmp_path / "no-update.txt")
    r = client.post("/toggle-autoupdate", headers={
        "Origin": "http://127.0.0.1:5000", "Host": "evil.example.com",
    })
    assert r.status_code == 403


def test_toggle_autoupdate_origin_et_host_ok_succes(client, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "NO_UPDATE_FILE", tmp_path / "no-update.txt")
    r = client.post("/toggle-autoupdate", headers={
        "Origin": "http://127.0.0.1:5000", "Host": "127.0.0.1:5000",
    })
    assert r.status_code == 200


def test_test_save_config_sans_origin_refuse(client, monkeypatch):
    monkeypatch.setattr(server, "TEST_MODE", "random")
    r = client.post("/test/save-config", headers={"Host": "127.0.0.1:5000"}, json={})
    assert r.status_code == 403


def test_test_save_config_origin_et_host_ok_succes(client, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "TEST_MODE", "random")
    monkeypatch.setattr(server, "TEST_CONFIG_DIR", tmp_path / "Test config")
    r = client.post("/test/save-config", headers={
        "Origin": "http://127.0.0.1:5000", "Host": "127.0.0.1:5000",
    }, json={})
    assert r.status_code == 200


def test_test_save_config_mode_inactif_refuse_meme_avec_origin_et_host_ok(client, monkeypatch):
    monkeypatch.setattr(server, "TEST_MODE", "")
    r = client.post("/test/save-config", headers={
        "Origin": "http://127.0.0.1:5000", "Host": "127.0.0.1:5000",
    }, json={})
    assert r.status_code == 403
