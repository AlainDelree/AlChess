"""
nicsoft/tests/test_issue553_test_port_range.py — AlChess

Issue #553 : un serveur AlChess lancé par les tests (e2e et autres)
cherchait son port à partir de 5000 — le premier port libre, donc PARFOIS
5000 lui-même si rien n'écoutait encore dessus. Un onglet navigateur resté
ouvert sur un ancien AlChess réel (fermé entre-temps par Alain) s'est alors
reconnecté tout seul à ce serveur de test et a affiché, sans que personne ne
l'actionne, les écrans parcourus par les tests.

Correctif : `nicsoft/web/alchess.py::main()` lit `ALCHESS_TEST_PORT_BASE`
(absente par défaut → 5000, lancement normal d'AlChess strictement
inchangé) pour déplacer la recherche du premier port libre
(`_find_free_port`) loin de la plage réelle. Posée explicitement par
chaque test qui lance un vrai `python -m nicsoft.web`
(`nicsoft/tests/e2e/conftest.py::server_url`,
test_issue312/320/369/494_shutdown_sigterm) et, en filet de sécurité pour
un futur test qui l'oublierait, par
`nicsoft/tests/conftest.py::_popen_with_skip_board` (même mécanisme déjà
en place pour ALCHESS_SKIP_BOARD/ALCHESS_DIR, issue #419).

Sans matériel, sans réseau, sans navigateur, sans sous-processus réel (le
Popen est remplacé par un faux enregistreur, comme
test_issue419_real_data_isolation_guard.py) — ce fichier ne lance jamais
lui-même un vrai `python -m nicsoft.web` : lancer un serveur réel SANS
ALCHESS_TEST_PORT_BASE, ne serait-ce que pour le test, reproduirait
exactement le risque que #553 corrige.
"""
import inspect
import os
import re
import socket
import sys
from pathlib import Path

from nicsoft.tests.conftest import _popen_with_skip_board
from nicsoft.web import alchess

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parents[1]

RESERVED_RANGE = range(5000, 5100)


# ── _find_free_port : lancement normal inchangé, borne haute relative ─────

def test_find_free_port_defaut_reste_5000():
    """Lancement normal d'AlChess (sans ALCHESS_TEST_PORT_BASE) : la valeur
    par défaut de _find_free_port doit rester strictement 5000."""
    sig = inspect.signature(alchess._find_free_port)
    assert sig.parameters["start"].default == 5000


def test_find_free_port_cherche_bien_un_port_libre_dans_une_plage_haute():
    """Avant #553, la borne haute de la boucle était fixée à 5100 : avec un
    `start` élevé (comme la plage réservée aux tests), la condition
    `port < 5100` était fausse dès le premier tour et _find_free_port
    renvoyait `start` tel quel (son fallback) SANS jamais vérifier qu'il
    est libre — même s'il est déjà occupé, comme simulé ici."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as occupied:
        occupied.bind(("127.0.0.1", 0))  # port libre choisi par l'OS (élevé)
        base = occupied.getsockname()[1]
        occupied.listen(1)
        found = alchess._find_free_port(base)
    assert found != base, "le port occupé n'aurait jamais dû être renvoyé tel quel"
    assert base < found < base + 100


# ── Filet centralisé (nicsoft/tests/conftest.py::_popen_with_skip_board) ──

class _FakePopenRecorder:
    """Remplace subprocess.Popen : enregistre l'environnement reçu, ne lance
    jamais de vrai process (même modèle que
    test_issue419_real_data_isolation_guard.py)."""

    def __init__(self):
        self.calls = []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs.get("env")))
        return "fake-proc"


def test_filet_injecte_un_port_base_reserve_si_le_test_l_oublie(monkeypatch):
    fake = _FakePopenRecorder()
    monkeypatch.setattr("nicsoft.tests.conftest._ORIGINAL_POPEN", fake)

    _popen_with_skip_board([sys.executable, "-m", "nicsoft.web"])

    (_args, env), = fake.calls
    assert "ALCHESS_TEST_PORT_BASE" in env
    assert int(env["ALCHESS_TEST_PORT_BASE"]) not in RESERVED_RANGE


def test_filet_respecte_un_port_base_deja_pose_par_le_test(monkeypatch):
    fake = _FakePopenRecorder()
    monkeypatch.setattr("nicsoft.tests.conftest._ORIGINAL_POPEN", fake)

    env_du_test = dict(os.environ)
    env_du_test["ALCHESS_TEST_PORT_BASE"] = "30000"
    _popen_with_skip_board([sys.executable, "-m", "nicsoft.web"], env=env_du_test)

    (_args, env), = fake.calls
    assert env["ALCHESS_TEST_PORT_BASE"] == "30000"


def test_filet_ignore_un_sous_processus_non_serveur(monkeypatch):
    fake = _FakePopenRecorder()
    monkeypatch.setattr("nicsoft.tests.conftest._ORIGINAL_POPEN", fake)

    _popen_with_skip_board([sys.executable, "-c", "pass"])

    (_args, env), = fake.calls
    assert "ALCHESS_TEST_PORT_BASE" not in env


# ── Garde statique : aucun chemin de test oublié ───────────────────────────

_POPEN_NICSOFT_WEB_RE = re.compile(r'subprocess\.Popen\(\s*\[[^]]*?"nicsoft\.web"', re.DOTALL)


def test_aucun_fichier_de_test_ne_lance_nicsoft_web_sans_citer_le_port_reserve():
    """Scan statique : tout fichier sous nicsoft/tests/ qui lance un vrai
    `python -m nicsoft.web` par subprocess.Popen doit citer
    ALCHESS_TEST_PORT_BASE quelque part dans ce même fichier — le filet
    centralisé (_popen_with_skip_board, voir tests ci-dessus) protège quand
    même un oubli par défaut, mais ce garde empêche qu'il devienne un jour
    la SEULE protection en place, sans que personne ne le voie."""
    fautifs = []
    for py in TESTS_DIR.rglob("*.py"):
        if "__pycache__" in py.parts:
            continue
        src = py.read_text(encoding="utf-8")
        if not _POPEN_NICSOFT_WEB_RE.search(src):
            continue
        if "ALCHESS_TEST_PORT_BASE" not in src:
            fautifs.append(str(py.relative_to(REPO_ROOT)))
    assert not fautifs, (
        f"Fichier(s) lançant un vrai serveur AlChess sans jamais citer "
        f"ALCHESS_TEST_PORT_BASE : {fautifs}"
    )
