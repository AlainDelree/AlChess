"""
nicsoft/tests/test_issue445_thread_excepthook.py — AlChess

Issue #445, point 2 (volet serveur, filet de dernier recours) :
threading.excepthook est désormais remplacé par _setup_logging() pour que
toute exception qui s'échappe malgré tout d'un fil daemon (boucle d'une
session de jeu, ex. game_manager_modes/labo_session.py::_run_labo_session()
dont la boucle d'actions n'a aucun try/except englobant) soit consignée
avec sa trace complète et signalée au navigateur par le message générique
("unexpected_error"), au lieu de mourir en silence (comportement par
défaut de threading.excepthook : affichage sur stderr puis plus rien côté
UI, écran figé sans explication).

SystemExit reste délibérément ignoré (signal de contrôle de flux du driver
USB, "board connection error" — voir docs/contexte/architecture.md), comme
le fait déjà le threading.excepthook par défaut de la bibliothèque standard.
"""
import logging
import threading

import nicsoft.web.alchess as alchess


class _FakeExcepthookArgs:
    def __init__(self, exc_type, exc_value, thread=None):
        self.exc_type = exc_type
        self.exc_value = exc_value
        self.exc_traceback = None
        self.thread = thread or threading.current_thread()


def _installer_hook(tmp_path, monkeypatch):
    # Restaure l'état précédent de threading.excepthook en fin de test,
    # quelle que soit la valeur que _setup_logging() lui affecte ensuite.
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    monkeypatch.setattr(alchess, "LOG_FILE", tmp_path / "niclink.log")
    alchess._setup_logging()


def test_exception_non_geree_dans_un_fil_est_consignee_et_notifiee(tmp_path, monkeypatch, caplog):
    _installer_hook(tmp_path, monkeypatch)
    envoyes = []
    monkeypatch.setattr(alchess.web_server, "send_event", lambda etype, data: envoyes.append((etype, data)))

    with caplog.at_level(logging.CRITICAL, logger="niclink.crash"):
        threading.excepthook(_FakeExcepthookArgs(RuntimeError, RuntimeError("boom-fil-445")))

    assert envoyes == [("unexpected_error", {"message_key": "toast.erreur_inattendue"})]
    traces = [r for r in caplog.records if r.levelno >= logging.CRITICAL]
    assert traces, "aucune trace consignée"
    assert traces[0].exc_info is not None


def test_system_exit_ignore_silencieusement(tmp_path, monkeypatch, caplog):
    """SystemExit("board connection error") est un signal délibéré, déjà
    intercepté et traité à l'intérieur de chaque mode (voir
    docs/contexte/architecture.md) — s'il s'échappe quand même jusqu'ici,
    ce n'est pas un crash à signaler une seconde fois."""
    _installer_hook(tmp_path, monkeypatch)
    envoyes = []
    monkeypatch.setattr(alchess.web_server, "send_event", lambda etype, data: envoyes.append((etype, data)))

    with caplog.at_level(logging.CRITICAL, logger="niclink.crash"):
        threading.excepthook(_FakeExcepthookArgs(SystemExit, SystemExit("board connection error")))

    assert envoyes == []
    assert not any(r.levelno >= logging.CRITICAL for r in caplog.records)
