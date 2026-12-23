"""
nicsoft/tests/test_issue494_crash_signal_guard.py — AlChess

Issue #494, point 4 : rendre visible dans les tests un éventuel retour du
plantage SIGABRT (#337/#494, jamais reproduit sous test à ce jour) —
quand un test arrête un serveur AlChess qu'il a lancé, un code de sortie
correspondant à SIGABRT ou SIGSEGV doit faire échouer le test, avec les
dernières lignes de sortie du serveur dans le message. L'arrêt forcé
volontaire des tests (terminate() puis kill()) reste accepté.

Point commun unique (jamais recopié par test) :
nicsoft/tests/e2e/conftest.py::_kill_process() -> _assert_no_crash_signal().
Ces tests simulent le code de sortie sur un FAUX process — jamais un vrai
processus réellement terminé par SIGABRT/SIGSEGV (interdit : cela
déclencherait un vrai rapport de plantage Ubuntu, voir la contrainte de
l'issue).
"""
import queue
import signal

import pytest

from nicsoft.tests.e2e.conftest import (
    _assert_no_crash_signal,
    _drain_available_lines,
    _kill_process,
)


class _FakeDeadProcess:
    """Faux process déjà terminé (poll() non None) — ni terminate() ni
    kill() ne doivent être appelés dessus par _kill_process()."""

    def __init__(self, returncode):
        self.returncode = returncode
        self.terminate_called = False
        self.kill_called = False

    def poll(self):
        return self.returncode

    def terminate(self):
        self.terminate_called = True

    def kill(self):
        self.kill_called = True


def _queue_with_lines(*lignes):
    q = queue.Queue()
    for ligne in lignes:
        q.put(ligne)
    q.put(None)  # sentinelle de fin de flux, comme _start_line_reader
    return q


@pytest.mark.parametrize("sig", [signal.SIGABRT, signal.SIGSEGV])
def test_kill_process_echoue_sur_un_faux_plantage(sig):
    proc = _FakeDeadProcess(returncode=-sig)
    line_queue = _queue_with_lines(
        "=== DÉMARRAGE ===\n", "Fatal Python error: ...\n", "Current thread 0x...\n",
    )

    with pytest.raises(AssertionError, match="plantage"):
        _kill_process(proc, line_queue)

    # Déjà "mort" selon poll() — _kill_process ne doit pas tenter de
    # l'arrêter une seconde fois.
    assert proc.terminate_called is False
    assert proc.kill_called is False


def test_message_contient_les_dernieres_lignes_de_sortie():
    proc = _FakeDeadProcess(returncode=-signal.SIGABRT)
    line_queue = _queue_with_lines("ligne 1\n", "ligne 2\n", "Fatal Python error: Aborted\n")

    with pytest.raises(AssertionError) as exc_info:
        _kill_process(proc, line_queue)

    message = str(exc_info.value)
    assert "SIGABRT" in message
    assert "Fatal Python error: Aborted" in message


@pytest.mark.parametrize("returncode", [0, -signal.SIGTERM, -signal.SIGKILL])
def test_arret_normal_ou_force_volontaire_du_test_nest_jamais_un_echec(returncode):
    """code 0 (arrêt normal, intercepté par AlChess) et -SIGKILL (kill()
    forcé par le test après un terminate() resté sans effet) restent
    acceptés — seuls SIGABRT/SIGSEGV doivent faire échouer le test."""
    proc = _FakeDeadProcess(returncode=returncode)
    _assert_no_crash_signal(proc, line_queue=None)  # ne doit jamais lever


def test_returncode_absent_ne_leve_jamais(monkeypatch):
    """_kill_process()/wait_for_server_url() l'appellent aussi sur de faux
    process de test sans attribut `returncode` (ex. test_issue312) — ne
    doit jamais lever d'AttributeError."""

    class _SansReturncode:
        def poll(self):
            return 0

    _assert_no_crash_signal(_SansReturncode(), line_queue=None)


def test_sans_sortie_capturee_message_reste_lisible():
    proc = _FakeDeadProcess(returncode=-signal.SIGSEGV)
    with pytest.raises(AssertionError, match="aucune sortie"):
        _kill_process(proc, line_queue=None)


def test_drain_available_lines_ne_bloque_jamais_et_respecte_la_limite():
    lignes = [f"ligne {i}\n" for i in range(30)]
    line_queue = _queue_with_lines(*lignes)

    resultat = _drain_available_lines(line_queue, max_lines=5)

    assert resultat == lignes[-5:]


def test_drain_available_lines_file_vide_retourne_liste_vide():
    assert _drain_available_lines(queue.Queue()) == []
    assert _drain_available_lines(None) == []
