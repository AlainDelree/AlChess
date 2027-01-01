"""
nicsoft/tests/test_issue564_lichess_no_redirect.py — AlChess

Issue #564 : urllib suit seul une redirection HTTP (301/302/303/307/308,
GET comme POST) et renvoie l'en-tête Authorization (jeton Lichess) au
nouveau serveur, même un autre site ou en http — `ensure_https` ne
contrôle que la première adresse. Règle commune ajoutée :
`net_safety.urlopen_no_redirect` (seul point d'appel réel de tout appel
Lichess authentifié — transport.py/client.py/puzzle_client.py) ne suit
jamais de redirection : elle devient une erreur HTTP du code d'origine,
jamais un second appel réseau.

Réseau réel : AUCUN — deux serveurs HTTP locaux (127.0.0.1 uniquement),
l'un redirigeant systématiquement vers l'autre ; faux jeton, jamais valide
sur le vrai Lichess.
"""
import ast
import http.server
import json
import pathlib
import threading
import time
import urllib.error
import urllib.request

import pytest

from nicsoft.modes.lichess import client as lichess_client
from nicsoft.modes.lichess import puzzle_client
from nicsoft.modes.lichess.transport import TransportHTTPError, UrllibTransport
from nicsoft.utils.net_safety import urlopen_no_redirect

FAKE_TOKEN = "lip_FAKE_TOKEN_jamais_valide_0000"
REDIRECT_CODES = [301, 302, 303, 307, 308]


# ── Serveurs HTTP locaux (127.0.0.1 uniquement) ─────────────────────────────

def _make_recording_server():
    """« Second serveur » : enregistre chaque requête reçue (jamais censée
    en recevoir une) et répond 200 vide."""
    received = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def _handle(self):
            length = int(self.headers.get("Content-Length", 0) or 0)
            body = self.rfile.read(length) if length else b""
            received.append({"method": self.command, "headers": dict(self.headers), "body": body})
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b"{}")

        do_GET = _handle
        do_POST = _handle

        def log_message(self, *a):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, received


def _make_redirect_server(code_holder, location_holder):
    """« Premier serveur » : redirige systématiquement vers
    `location_holder[0]` avec le code `code_holder[0]` (listes d'un
    élément, modifiables d'un appel à l'autre sans relancer de serveur)."""

    class Handler(http.server.BaseHTTPRequestHandler):
        def _redirect(self):
            length = int(self.headers.get("Content-Length", 0) or 0)
            if length:
                self.rfile.read(length)
            self.send_response(code_holder[0])
            self.send_header("Location", location_holder[0])
            self.end_headers()

        do_GET = _redirect
        do_POST = _redirect

        def log_message(self, *a):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


@pytest.fixture
def two_servers():
    server_b, received_b = _make_recording_server()
    port_b = server_b.server_address[1]
    code_holder = [302]
    location_holder = [f"http://127.0.0.1:{port_b}/ailleurs"]
    server_a = _make_redirect_server(code_holder, location_holder)
    port_a = server_a.server_address[1]
    yield {
        "port_a": port_a,
        "port_b": port_b,
        "received_b": received_b,
        "code_holder": code_holder,
        "url_a": f"http://127.0.0.1:{port_a}/api/x",
    }
    server_a.shutdown()
    server_a.server_close()
    server_b.shutdown()
    server_b.server_close()


# ═══════════════════════════════════════════════════════════════════════
# 1. Règle commune (net_safety.urlopen_no_redirect) — chaque code de
#    redirection, en GET et en POST : jamais de second appel.
# ═══════════════════════════════════════════════════════════════════════

@pytest.mark.parametrize("code", REDIRECT_CODES)
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_urlopen_no_redirect_jamais_de_second_appel(two_servers, code, method):
    two_servers["code_holder"][0] = code
    data = b"time=15" if method == "POST" else None
    req = urllib.request.Request(
        two_servers["url_a"], data=data, method=method,
        headers={"Authorization": f"Bearer {FAKE_TOKEN}"},
    )
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        urlopen_no_redirect(req, timeout=5)
    assert exc_info.value.code == code
    assert two_servers["received_b"] == [], (
        f"le second serveur a reçu une requête (code {code}, {method}) : {two_servers['received_b']}"
    )


# ═══════════════════════════════════════════════════════════════════════
# 2. Intégration — chaque appel Lichess concerné (transport.py,
#    client.py, puzzle_client.py) : jamais de plantage, jamais le jeton
#    envoyé au second serveur, traité comme une erreur Lichess ordinaire.
# ═══════════════════════════════════════════════════════════════════════

def test_transport_request_get_et_post_aucune_redirection_suivie(two_servers, monkeypatch, caplog):
    import logging
    monkeypatch.setattr("nicsoft.modes.lichess.transport.ensure_https", lambda url: None)
    transport = UrllibTransport()
    for code in REDIRECT_CODES:
        for method, fields in (("GET", None), ("POST", {"time": 15.0})):
            two_servers["received_b"].clear()
            two_servers["code_holder"][0] = code
            with caplog.at_level(logging.WARNING, logger="niclink.lichess"):
                with pytest.raises(TransportHTTPError) as exc_info:
                    transport.request(method, two_servers["url_a"], FAKE_TOKEN, fields=fields)
            assert exc_info.value.status_code == code
            assert two_servers["received_b"] == []
            assert FAKE_TOKEN not in str(exc_info.value)
            log_text = "\n".join(r.getMessage() for r in caplog.records)
            assert FAKE_TOKEN not in log_text
            assert "ailleurs" not in log_text  # jamais l'adresse de redirection
            caplog.clear()


def test_transport_stream_lines_aucune_redirection_suivie(two_servers, monkeypatch):
    monkeypatch.setattr("nicsoft.modes.lichess.transport.ensure_https", lambda url: None)
    transport = UrllibTransport()
    for code in REDIRECT_CODES:
        two_servers["received_b"].clear()
        two_servers["code_holder"][0] = code
        with pytest.raises(TransportHTTPError) as exc_info:
            list(transport.stream_lines(two_servers["url_a"], FAKE_TOKEN))
        assert exc_info.value.status_code == code
        assert two_servers["received_b"] == []


def test_transport_open_stream_get_et_post_aucune_redirection_suivie(two_servers, monkeypatch):
    monkeypatch.setattr("nicsoft.modes.lichess.transport.ensure_https", lambda url: None)
    transport = UrllibTransport()
    for code in REDIRECT_CODES:
        for method, fields in (("GET", None), ("POST", {"time": 15.0})):
            two_servers["received_b"].clear()
            two_servers["code_holder"][0] = code
            with pytest.raises(TransportHTTPError) as exc_info:
                transport.open_stream(method, two_servers["url_a"], FAKE_TOKEN, fields=fields)
            assert exc_info.value.status_code == code
            assert two_servers["received_b"] == []


def test_client_test_token_aucune_redirection_suivie(two_servers, monkeypatch):
    monkeypatch.setattr(lichess_client, "ensure_https", lambda url: None)
    monkeypatch.setattr(lichess_client, "TOKEN_TEST_URL", two_servers["url_a"])
    for code in REDIRECT_CODES:
        two_servers["received_b"].clear()
        two_servers["code_holder"][0] = code
        result = lichess_client.test_token(FAKE_TOKEN)
        # 429 serait "rate_limited" — aucun code de redirection n'est 429,
        # donc toujours le repli générique "lichess_error" (erreur HTTP
        # inattendue mais bien une vraie réponse, jamais "network_error").
        assert result == {"status": "lichess_error"}
        assert two_servers["received_b"] == []


def test_client_get_ongoing_games_aucune_redirection_suivie(two_servers, monkeypatch):
    monkeypatch.setattr(lichess_client, "ensure_https", lambda url: None)
    monkeypatch.setattr(lichess_client, "PLAYING_GAMES_URL", two_servers["url_a"])
    for code in REDIRECT_CODES:
        two_servers["received_b"].clear()
        two_servers["code_holder"][0] = code
        result = lichess_client.get_ongoing_games(FAKE_TOKEN)
        assert result == {"status": "network_error"}
        assert two_servers["received_b"] == []


def test_puzzle_client_get_next_puzzle_aucune_redirection_suivie(two_servers, monkeypatch):
    monkeypatch.setattr(puzzle_client, "ensure_https", lambda url: None)
    monkeypatch.setattr(puzzle_client, "PUZZLE_NEXT_URL", two_servers["url_a"])
    for code in REDIRECT_CODES:
        two_servers["received_b"].clear()
        two_servers["code_holder"][0] = code
        result = puzzle_client.get_next_puzzle(FAKE_TOKEN)
        assert result == {"status": "network_error"}
        assert two_servers["received_b"] == []


def test_puzzle_client_submit_puzzle_result_aucune_redirection_suivie(two_servers, monkeypatch):
    monkeypatch.setattr(puzzle_client, "ensure_https", lambda url: None)
    monkeypatch.setattr(puzzle_client, "PUZZLE_BATCH_SOLVE_URL", two_servers["url_a"])
    for code in REDIRECT_CODES:
        two_servers["received_b"].clear()
        two_servers["code_holder"][0] = code
        result = puzzle_client.submit_puzzle_result(FAKE_TOKEN, "abcd1", win=True)
        assert result == {"status": "network_error"}
        assert two_servers["received_b"] == []


def test_puzzle_client_get_puzzle_dashboard_aucune_redirection_suivie(two_servers, monkeypatch):
    monkeypatch.setattr(puzzle_client, "ensure_https", lambda url: None)
    # Pas de "{days}" dans le gabarit : .format(days=...) laisse l'adresse
    # inchangée (argument nommé simplement ignoré).
    monkeypatch.setattr(puzzle_client, "PUZZLE_DASHBOARD_URL_TEMPLATE", two_servers["url_a"])
    for code in REDIRECT_CODES:
        two_servers["received_b"].clear()
        two_servers["code_holder"][0] = code
        result = puzzle_client.get_puzzle_dashboard(FAKE_TOKEN)
        assert result == {"status": "network_error"}
        assert two_servers["received_b"] == []


# ═══════════════════════════════════════════════════════════════════════
# 3. Le flux de partie et son annulation continuent de fonctionner (chemin
#    normal, sans redirection) — open_stream() appelle désormais
#    urlopen_no_redirect au lieu d'urllib.request.urlopen direct.
# ═══════════════════════════════════════════════════════════════════════

def test_open_stream_flux_reel_et_annulation_depuis_un_autre_fil(monkeypatch):
    first_line_sent = threading.Event()
    hold_s = 20.0

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            try:
                self.wfile.write(json.dumps({"type": "gameFull"}).encode("utf-8") + b"\n")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                return
            first_line_sent.set()
            time.sleep(hold_s)

        def log_message(self, *a):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        monkeypatch.setattr("nicsoft.modes.lichess.transport.ensure_https", lambda url: None)
        transport = UrllibTransport()
        handle = transport.open_stream("GET", f"http://127.0.0.1:{port}/stream", FAKE_TOKEN)

        collected = []

        def _reader():
            collected.extend(handle.lines())

        reader = threading.Thread(target=_reader, daemon=True)
        reader.start()
        assert first_line_sent.wait(timeout=5), "première ligne jamais reçue"
        time.sleep(0.3)  # laisse le fil de lecture se rebloquer sur la ligne suivante

        t0 = time.monotonic()
        handle.close()
        reader.join(timeout=5.0)
        elapsed = time.monotonic() - t0

        assert not reader.is_alive(), "le fil de lecture ne s'est jamais terminé après close()"
        assert elapsed < 5.0, f"libération trop lente ({elapsed:.2f}s)"
        assert collected == [json.dumps({"type": "gameFull"})]
    finally:
        server.shutdown()
        server.server_close()


# ═══════════════════════════════════════════════════════════════════════
# 4. Garde statique — règle commune reprise naturellement : aucun appel
#    Lichess authentifié (transport.py/client.py/puzzle_client.py)
#    n'ouvre plus jamais une adresse distante via `urllib.request.urlopen`
#    direct, seulement via `urlopen_no_redirect` (issue #564, point 2).
# ═══════════════════════════════════════════════════════════════════════

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
_LICHESS_NETWORK_FILES = [
    REPO_ROOT / "nicsoft" / "modes" / "lichess" / "transport.py",
    REPO_ROOT / "nicsoft" / "modes" / "lichess" / "client.py",
    REPO_ROOT / "nicsoft" / "modes" / "lichess" / "puzzle_client.py",
]


def _appelle_urlopen_directement(arbre: ast.AST) -> bool:
    for node in ast.walk(arbre):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "urlopen":
            return True
    return False


@pytest.mark.parametrize("chemin", _LICHESS_NETWORK_FILES, ids=lambda p: p.name)
def test_aucun_urlopen_direct_dans_les_modules_lichess(chemin):
    arbre = ast.parse(chemin.read_text(encoding="utf-8"), filename=str(chemin))
    assert not _appelle_urlopen_directement(arbre), (
        f"{chemin.name} appelle urlopen directement — doit passer par "
        f"nicsoft.utils.net_safety.urlopen_no_redirect (issue #564)"
    )
