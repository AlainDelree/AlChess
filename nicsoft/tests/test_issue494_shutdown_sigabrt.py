"""
nicsoft/tests/test_issue494_shutdown_sigabrt.py — AlChess

Issue #494 : le plantage SIGABRT sporadique signalé par Ubuntu à la
fermeture d'AlChess (python -m nicsoft.web, lancé par les tests pre-push)
n'a toujours aucune preuve directe, mais l'hypothèse non prouvée reste la
phase de fermeture de l'interpréteur Python (#337) : un fil daemon qui
disparaît à ce moment-là peut détenir le verrou d'un flux (sortie
standard, fichier journal) et déclencher l'auto-arrêt SIGABRT de Python
3.12.

Correctif : tout arrêt NORMAL (SIGTERM/SIGHUP, Ctrl+C, action menu "quit",
fermeture 30s après la dernière page) converge désormais sur
alchess.py::_finalize_and_exit(), qui fait tout le nettoyage actuel une
seule fois PUIS quitte par os._exit() — sans jamais repasser par la
fermeture normale de l'interpréteur.

Ces tests appellent directement _finalize_and_exit() EN PROCESS (jamais un
vrai sous-processus, jamais un vrai os._exit() — toujours monkeypatché,
pour ne jamais faire sortir le process du runner de tests, même le fil
d'arrière-plan _arm_force_exit_watchdog qui est neutralisé explicitement).
Pour la preuve avec un vrai sous-processus SIGTERM (marqueur supprimé,
journal écrit, code de sortie inchangé), voir
test_issue494_shutdown_sigterm_e2e.py.
"""
import atexit
import logging
import os

import pytest

from nicsoft.web import alchess


@pytest.fixture(autouse=True)
def _reset_exit_state(monkeypatch):
    """_exit_in_progress est un drapeau GLOBAL au module (protège contre un
    second signal pendant le nettoyage, voir l'issue) : le remettre à zéro
    avant ET après chaque test pour ne jamais contaminer les suivants."""
    monkeypatch.setattr(alchess, "_exit_in_progress", False)
    yield
    monkeypatch.setattr(alchess, "_exit_in_progress", False)


@pytest.fixture(autouse=True)
def _never_spawn_real_watchdog(monkeypatch):
    """Neutralise le filet d'arrière-plan : sans ça, un vrai fil daemon
    serait lancé à chaque appel direct de _finalize_and_exit() et
    appellerait le VRAI os._exit() après _FORCE_EXIT_TIMEOUT_S, une fois le
    monkeypatch d'os._exit() ci-dessous déjà annulé par la fin du test —
    ce qui tuerait le runner de tests entier quelques secondes plus tard."""
    monkeypatch.setattr(alchess, "_arm_force_exit_watchdog", lambda exit_code: None)


def _patch_cleanup_steps(monkeypatch):
    """Neutralise tout ce qui sortirait réellement du process de test ou
    toucherait un état global partagé (atexit réel, logging.shutdown réel,
    flush de stdout/stderr) et retourne la liste des appels observés, dans
    leur ordre d'exécution réel."""
    calls = []
    monkeypatch.setattr(os, "_exit", lambda code: calls.append(("exit", code)))
    monkeypatch.setattr(atexit, "_run_exitfuncs", lambda: calls.append(("atexit",)))
    monkeypatch.setattr(logging, "shutdown", lambda: calls.append(("log_shutdown",)))
    monkeypatch.setattr(alchess.sys.stdout, "flush", lambda: calls.append(("flush_stdout",)))
    monkeypatch.setattr(alchess.sys.stderr, "flush", lambda: calls.append(("flush_stderr",)))
    return calls


def test_nettoyage_puis_os_exit_dans_cet_ordre(monkeypatch):
    calls = _patch_cleanup_steps(monkeypatch)

    alchess._finalize_and_exit(0)

    # atexit (ModemManager, marqueur d'instance...) avant toute sortie,
    # le journal/la sortie standard vidés avant os._exit(), lui-même en
    # tout dernier.
    assert calls[0] == ("atexit",)
    assert ("log_shutdown",) in calls
    assert ("flush_stdout",) in calls
    assert ("flush_stderr",) in calls
    assert calls[-1] == ("exit", 0)


def test_code_de_sortie_transmis_sans_modification(monkeypatch):
    calls = _patch_cleanup_steps(monkeypatch)
    alchess._finalize_and_exit(1)
    assert calls[-1] == ("exit", 1)


def test_second_appel_ne_relance_pas_un_second_nettoyage(monkeypatch):
    """Un second signal reçu pendant/après le nettoyage ne doit ni
    l'interrompre ni en relancer un second (point 2 de l'issue #494)."""
    calls = _patch_cleanup_steps(monkeypatch)

    alchess._finalize_and_exit(0)
    nb_appels_apres_premier = len(calls)

    alchess._finalize_and_exit(0)  # "second signal" — doit être un no-op

    assert len(calls) == nb_appels_apres_premier, (
        "un second appel à _finalize_and_exit() ne doit déclencher AUCUN "
        "nettoyage ni sortie supplémentaire"
    )


def test_erreur_dans_un_callback_atexit_n_empeche_pas_la_sortie(monkeypatch):
    """Un blocage/erreur dans une étape de nettoyage ne doit jamais
    empêcher le programme de se fermer (point 2 de l'issue #494)."""
    calls = _patch_cleanup_steps(monkeypatch)
    monkeypatch.setattr(
        atexit, "_run_exitfuncs",
        lambda: (_ for _ in ()).throw(RuntimeError("callback atexit en échec")),
    )

    alchess._finalize_and_exit(0)  # ne doit jamais lever

    assert calls[-1] == ("exit", 0)


def test_turn_off_leds_seulement_si_demande(monkeypatch):
    calls = _patch_cleanup_steps(monkeypatch)
    eteint = []

    class _FakeNl:
        def turn_off_all_leds(self):
            eteint.append(True)

    monkeypatch.setattr(alchess.gm, "get_nl_inst_ref", lambda: _FakeNl())

    alchess._finalize_and_exit(0, turn_off_leds=False)
    assert eteint == []
    assert calls[-1] == ("exit", 0)


def test_turn_off_leds_appele_avant_la_sortie_quand_demande(monkeypatch):
    calls = _patch_cleanup_steps(monkeypatch)
    ordre = []

    class _FakeNl:
        def turn_off_all_leds(self):
            ordre.append("leds")

    monkeypatch.setattr(alchess.gm, "get_nl_inst_ref", lambda: _FakeNl())

    alchess._finalize_and_exit(0, turn_off_leds=True)

    assert ordre == ["leds"]
    assert calls[-1] == ("exit", 0)


def test_pas_de_fil_daemon_de_secours_laisse_actif_apres_lappel(monkeypatch):
    """Preuve que la fixture _never_spawn_real_watchdog neutralise bien le
    filet — sans quoi ce test (et tous les autres de ce fichier) risquerait
    de tuer le runner de tests quelques secondes après coup."""
    calls = []
    monkeypatch.setattr(alchess, "_arm_force_exit_watchdog", lambda exit_code: calls.append(exit_code))
    _patch_cleanup_steps(monkeypatch)

    alchess._finalize_and_exit(0)

    assert calls == [0]
