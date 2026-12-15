"""
nicsoft/tests/test_issue420_isolation_guard_live_instance.py — AlChess

Issue #420, point 2 : la garde d'isolation finale (#419,
nicsoft/tests/conftest.py::pytest_sessionstart/pytest_sessionfinish) ne doit
plus échouer à tort quand une VRAIE instance AlChess tourne pendant la suite
(Alain peut jouer pendant une issue/un push — voir CLAUDE.md) :

- `logs/niclink.log` n'est plus surveillé du tout (écrit en continu en jeu).
- `data/config.json`/`data/lichess_puzzle_history.jsonl` restent surveillés,
  mais un changement n'est une violation que si aucune vraie instance
  AlChess ne tourne (détectée en LECTURE SEULE via
  `single_instance.is_real_instance_running()`, jamais d'arrêt ni de
  perturbation) ; sinon, simple avertissement.

Toujours de faux processus lancés par ce test (mêmes outils que
test_issue320_single_instance.py : `time.sleep`, jamais un vrai serveur
AlChess) et des fichiers/dossiers temporaires (`tmp_path`) — jamais le vrai
marqueur d'instance d'Alain (~/NicLink/data/server_instance.json) ni ses
vrais config.json/historique.
"""
import json
import os
import signal
import subprocess
import sys

from nicsoft.tests import conftest as _conftest
from nicsoft.tests.test_issue320_single_instance import _spawn_fake_process, _wait_until
from nicsoft.web import single_instance


def _cleanup_pid(pid: int) -> None:
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    _wait_until(lambda: not single_instance._pid_alive(pid), timeout_s=2.0)
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _write_marker(tmp_path, pid: int, port: int = 5000) -> None:
    (tmp_path / single_instance.MARKER_FILENAME).write_text(
        json.dumps({"pid": pid, "port": port, "started_at": "2026-01-01T00:00:00"}),
        encoding="utf-8",
    )


# ── single_instance.is_real_instance_running() ─────────────────────────────

def test_aucun_marqueur_renvoie_faux(tmp_path):
    assert single_instance.is_real_instance_running(data_dir=tmp_path) is False


def test_marqueur_illisible_renvoie_faux(tmp_path):
    (tmp_path / single_instance.MARKER_FILENAME).write_text("{ pas du json valide", encoding="utf-8")
    assert single_instance.is_real_instance_running(data_dir=tmp_path) is False


def test_marqueur_processus_mort_renvoie_faux(tmp_path):
    # Exécutable et script fixes, écrits par ce test, sans entrée externe.
    proc = subprocess.Popen([sys.executable, "-c", "pass"])  # noqa: S603  # nosec B603
    proc.wait(timeout=5)
    _write_marker(tmp_path, proc.pid)
    assert single_instance.is_real_instance_running(data_dir=tmp_path) is False


def test_marqueur_pid_reutilise_par_programme_etranger_renvoie_faux(tmp_path):
    proc = _spawn_fake_process(with_alchess_marker=False)
    try:
        _write_marker(tmp_path, proc.pid)
        assert single_instance.is_real_instance_running(data_dir=tmp_path) is False
        # Jamais touché : la détection est purement en lecture.
        assert proc.poll() is None
    finally:
        _cleanup_pid(proc.pid)


def test_marqueur_vraie_instance_alchess_vivante_renvoie_vrai(tmp_path):
    proc = _spawn_fake_process(with_alchess_marker=True)
    try:
        _write_marker(tmp_path, proc.pid)
        assert single_instance.is_real_instance_running(data_dir=tmp_path) is True
        # Jamais arrêté ni perturbé par la seule détection.
        assert proc.poll() is None
    finally:
        _cleanup_pid(proc.pid)


def test_detection_ne_modifie_jamais_le_marqueur(tmp_path):
    proc = _spawn_fake_process(with_alchess_marker=True)
    try:
        _write_marker(tmp_path, proc.pid)
        marker_path = tmp_path / single_instance.MARKER_FILENAME
        avant = marker_path.read_bytes()
        single_instance.is_real_instance_running(data_dir=tmp_path)
        single_instance.is_real_instance_running(data_dir=tmp_path)
        assert marker_path.read_bytes() == avant
    finally:
        _cleanup_pid(proc.pid)


# ── _REAL_FILES_TO_GUARD : niclink.log retiré (#420) ────────────────────────

def test_niclink_log_n_est_plus_surveille():
    assert "logs/niclink.log" not in _conftest._REAL_FILES_TO_GUARD
    assert set(_conftest._REAL_FILES_TO_GUARD) == {
        "data/config.json", "data/lichess_puzzle_history.jsonl",
    }


# ── _isolation_guard_message : logique pure (jamais une vraie 2e session) ──

def test_message_est_un_echec_sans_instance_reelle():
    message = _conftest._isolation_guard_message(["data/config.json"], real_instance_running=False)
    assert "EN ECHEC" in message
    assert "AVERTISSEMENT" not in message


def test_message_est_un_avertissement_avec_instance_reelle():
    message = _conftest._isolation_guard_message(["data/config.json"], real_instance_running=True)
    assert "AVERTISSEMENT" in message
    assert "EN ECHEC" not in message


# ── pytest_sessionfinish : décide exitstatus selon is_real_instance_running ─

class _FakeSession:
    def __init__(self):
        self.exitstatus = 0


def test_sessionfinish_echoue_si_changement_et_aucune_instance_reelle(monkeypatch):
    monkeypatch.setitem(_conftest._real_files_snapshot_for_guard, "data/config.json", (10, 100))
    monkeypatch.setitem(
        _conftest._real_files_snapshot_for_guard, "data/lichess_puzzle_history.jsonl", (20, 200)
    )
    monkeypatch.setattr(_conftest, "_real_file_fingerprint_for_guard", lambda path: (20, 200))
    monkeypatch.setattr(_conftest._single_instance, "is_real_instance_running", lambda: False)

    session = _FakeSession()
    _conftest.pytest_sessionfinish(session, 0)

    assert session.exitstatus == 1


def test_sessionfinish_avertit_seulement_si_une_instance_reelle_tourne(monkeypatch, capsys):
    monkeypatch.setitem(_conftest._real_files_snapshot_for_guard, "data/config.json", (10, 100))
    monkeypatch.setitem(
        _conftest._real_files_snapshot_for_guard, "data/lichess_puzzle_history.jsonl", (20, 200)
    )
    monkeypatch.setattr(_conftest, "_real_file_fingerprint_for_guard", lambda path: (20, 200))
    monkeypatch.setattr(_conftest._single_instance, "is_real_instance_running", lambda: True)

    session = _FakeSession()
    _conftest.pytest_sessionfinish(session, 0)

    assert session.exitstatus == 0
    assert "AVERTISSEMENT" in capsys.readouterr().out


def test_sessionfinish_ne_fait_rien_sans_aucun_changement(monkeypatch, capsys):
    monkeypatch.setattr(
        _conftest, "_real_file_fingerprint_for_guard",
        lambda path: _conftest._real_files_snapshot_for_guard.get(
            next(n for n, p in _conftest._REAL_FILES_TO_GUARD.items() if p == path)
        ),
    )
    called = []
    monkeypatch.setattr(
        _conftest._single_instance, "is_real_instance_running", lambda: called.append(True) or True
    )

    session = _FakeSession()
    _conftest.pytest_sessionfinish(session, 0)

    assert session.exitstatus == 0
    assert capsys.readouterr().out == ""
    # Pas besoin d'interroger le marqueur d'instance si rien n'a changé.
    assert called == []
