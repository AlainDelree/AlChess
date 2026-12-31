"""
nicsoft/tests/test_issue494_shutdown_sigterm_e2e.py — AlChess

Issue #494, preuve avec un VRAI sous-processus (jamais monkeypatché,
contrairement à test_issue494_shutdown_sigabrt.py) : un vrai signal envoyé
à un vrai `python -m nicsoft.web` doit toujours, comme avant #494,
supprimer le marqueur d'instance unique et écrire pleinement sa sortie
standard, mais désormais SANS repasser par la fermeture normale de
l'interpréteur (os._exit() en tout dernier, voir
alchess.py::_finalize_and_exit) — avec le même code de sortie 0 qu'avant.

Pourquoi vérifier la sortie standard via SIGINT (Ctrl+C) plutôt que SIGTERM :
`alchess.py::main()`, chemin KeyboardInterrupt, fait `print("\\nAu revoir !")`
SANS `flush=True` — avant #494, la fermeture normale de l'interpréteur
(après sys.exit(0)) flushait quand même ce tampon automatiquement ; avec
os._exit() (qui ne vide JAMAIS lui-même les tampons C stdio), cette ligne
serait perdue si _finalize_and_exit() n'appelait pas explicitement
sys.stdout.flush() avant de sortir — exactement le risque de régression
que ce test vérifie. Le chemin SIGTERM, lui, n'imprime rien de nouveau à
la fermeture (seul un logger.info, déjà filtré par le niveau WARNING du
root logger — préexistant, hors périmètre de #494) : son test se limite
donc au marqueur d'instance et au code de sortie.

Sans matériel (ALCHESS_SKIP_BOARD=1), sans navigateur (ALCHESS_NO_BROWSER=1,
BROWSER=/bin/true), ALCHESS_DIR isolé (tmp_path, jamais le dossier réel de
l'utilisateur) — même modèle que test_issue320_single_instance.py. Single
instance NON sautée exprès (contrairement à server_url, conftest.py) :
c'est justement le marqueur réel qu'on vérifie ici.
"""
import os
import queue
import signal
import subprocess
import sys
import time

import pytest

from nicsoft.tests.e2e.conftest import TEST_PORT_BASE, _kill_process, _start_line_reader, wait_for_server_url
from nicsoft.web import single_instance

REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _launch_server(tmp_path, env_extra=None):
    env = os.environ.copy()
    env["BROWSER"] = "/bin/true"
    env["ALCHESS_SKIP_BOARD"] = "1"
    env["ALCHESS_NO_BROWSER"] = "1"
    env["ALCHESS_DIR"] = str(tmp_path)
    env["ALCHESS_TEST_PORT_BASE"] = TEST_PORT_BASE  # issue #553 — jamais la plage 5000+
    env.update(env_extra or {})
    return subprocess.Popen(
        [sys.executable, "-m", "nicsoft.web"],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        cwd=REPO_DIR, env=env,
    )


def _drain_until_eof_or_timeout(line_queue, timeout_s=5.0):
    """Comme _drain_available_lines (e2e/conftest.py) mais attend, borné
    dans le temps, que le fil de lecture ait fini de pousser tout ce que
    le process a encore écrit juste avant/pendant sa sortie — plutôt que
    de risquer de lire la queue avant que ce fil l'ait rattrapée."""
    lignes = []
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            line = line_queue.get(timeout=0.2)
        except queue.Empty:
            continue
        if line is None:
            break
        lignes.append(line)
    return lignes


@pytest.mark.slow
@pytest.mark.skipif(sys.platform == "win32", reason="signal réel — Linux uniquement")
def test_vrai_sigterm_supprime_le_marqueur_et_garde_le_code_de_sortie(tmp_path):
    proc = _launch_server(tmp_path)
    line_queue = _start_line_reader(proc.stdout)
    try:
        wait_for_server_url(proc, line_queue, timeout_s=20)
        time.sleep(1.0)  # laisser le marqueur d'instance s'écrire, atteindre "menu"

        marker_path = tmp_path / "data" / single_instance.MARKER_FILENAME
        assert marker_path.exists(), (
            "le marqueur d'instance unique aurait dû être écrit au démarrage"
        )

        proc.send_signal(signal.SIGTERM)
        exit_code = proc.wait(timeout=10)

        assert exit_code == 0, f"code de sortie inattendu après SIGTERM : {exit_code}"
        assert not marker_path.exists(), (
            "le marqueur d'instance aurait dû être supprimé à la sortie (nettoyage atexit)"
        )

        log_path = tmp_path / "logs" / "niclink.log"
        contenu = log_path.read_text(encoding="utf-8")
        assert contenu.endswith("\n") and "=== DÉMARRAGE" in contenu, (
            "le journal déjà écrit avant l'arrêt ne doit jamais être tronqué par la sortie"
        )
    finally:
        _kill_process(proc, line_queue)


@pytest.mark.slow
@pytest.mark.skipif(sys.platform == "win32", reason="signal réel — Linux uniquement")
def test_deux_sigterm_rapproches_ne_nettoient_quune_seule_fois(tmp_path):
    """Second signal reçu pendant le nettoyage (point 2 de l'issue #494) :
    envoyé juste après le premier, il ne doit ni l'interrompre ni faire
    tourner un second nettoyage concurrent — le process doit sortir
    normalement, une seule fois, avec le marqueur bien supprimé."""
    proc = _launch_server(tmp_path)
    line_queue = _start_line_reader(proc.stdout)
    try:
        wait_for_server_url(proc, line_queue, timeout_s=20)
        time.sleep(1.0)

        marker_path = tmp_path / "data" / single_instance.MARKER_FILENAME
        assert marker_path.exists()

        proc.send_signal(signal.SIGTERM)
        proc.send_signal(signal.SIGTERM)  # "second signal" pendant le nettoyage
        exit_code = proc.wait(timeout=10)

        assert exit_code == 0
        assert not marker_path.exists()
    finally:
        _kill_process(proc, line_queue)


@pytest.mark.slow
@pytest.mark.skipif(sys.platform == "win32", reason="SIGINT réel — Linux uniquement")
def test_vrai_ctrl_c_ecrit_pleinement_la_sortie_standard(tmp_path):
    """SIGINT (= Ctrl+C) déclenche KeyboardInterrupt dans main() : "Au
    revoir !" est imprimé SANS flush=True juste avant _finalize_and_exit()
    — si son sys.stdout.flush() explicite manquait, cette ligne pourrait
    ne jamais atteindre le pipe avant l'os._exit() qui suit (voir
    docstring du module)."""
    proc = _launch_server(tmp_path)
    line_queue = _start_line_reader(proc.stdout)
    try:
        wait_for_server_url(proc, line_queue, timeout_s=20)
        time.sleep(3.0)  # laisser main() atteindre sa boucle stable ("menu")

        proc.send_signal(signal.SIGINT)
        exit_code = proc.wait(timeout=10)
        assert exit_code == 0, f"code de sortie inattendu après SIGINT : {exit_code}"

        sortie = "".join(_drain_until_eof_or_timeout(line_queue))
        assert "Au revoir" in sortie, (
            f"\"Au revoir !\" (imprimé sans flush=True) n'est jamais arrivé sur la "
            f"sortie standard — flush incomplet avant os._exit() ? Sortie capturée :\n{sortie}"
        )
    finally:
        _kill_process(proc, line_queue)
