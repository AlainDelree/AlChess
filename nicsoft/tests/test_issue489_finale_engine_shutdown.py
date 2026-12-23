"""
nicsoft/tests/test_issue489_finale_engine_shutdown.py — AlChess (issue #489,
point C)

Le rapport de clôture de l'issue #487 signalait, sans le corriger ni le
tester, un croisement entre l'arrêt du moteur (EngineManager.quit(), mode
Finales : retour au menu/autre finale) et un calcul encore en vol sur un
AUTRE fil (ex. le fil démon de _IndiceCoordinator, jamais joint). Avant
cette issue, `quit()` fermait directement `_engine_play`/`_engine_eval`
SANS prendre `_lock_play`/`_lock_eval` — alors qu'un appel `play()`/
`analyse()` en vol tient déjà ce même verrou pendant toute sa durée
(EngineAnalysisMixin). `chess.engine.SimpleEngine` n'est pas documenté
thread-safe pour un tel croisement : fermer l'instance sous un appel en
vol peut bloquer indéfiniment l'appel, le faire échouer bruyamment, ou
laisser le process UCI dans un état indéterminé.

Correctif (nicsoft/engine/uci_engine.py::EngineManager.quit()) : prendre
les deux verrous avant de fermer chaque instance — un appel encore en vol
fait maintenant simplement ATTENDRE quit() (borné dans le temps par
chess.engine.Limit, jamais une attente indéfinie), jamais de fermeture
sous lui.

Aucun vrai moteur ici : `EngineManager.__new__` (sans __init__, qui
lancerait un vrai process UCI) avec de faux `_engine_play`/`_engine_eval`
contrôlés par un `threading.Event`."""

import threading
import time

import chess

from nicsoft.engine.uci_engine import EngineManager


def _attendre(predicat, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if predicat():
            return True
        time.sleep(0.02)
    return False


class _FauxSimpleEngine:
    """Remplace chess.engine.SimpleEngine — `play()` bloque jusqu'à
    `release` (même principe que test_issue482_finales_reflexion.py::
    _bloque_jusqua), `quit()` compte ses appels sans jamais lever."""

    def __init__(self, release: threading.Event | None = None):
        self._release = release
        self.appels_play = 0
        self.quit_calls = 0

    def play(self, board, limit):
        self.appels_play += 1
        if self._release is not None:
            self._release.wait(timeout=5.0)

        class _Resultat:
            move = None

        return _Resultat()

    def quit(self):
        self.quit_calls += 1


def _engine_manager_nu(engine_eval, engine_play=None) -> EngineManager:
    """EngineManager sans __init__ (jamais de vrai process UCI lancé) —
    seuls les attributs lus/écrits par quit()/get_move_full_strength sont
    posés à la main."""
    mgr = EngineManager.__new__(EngineManager)
    mgr._lock_play = threading.Lock()
    mgr._lock_eval = threading.Lock()
    mgr._engine_play = engine_play
    mgr._engine_eval = engine_eval
    mgr._engine_name = "Faux moteur (test)"
    return mgr


def test_quit_attend_un_appel_en_vol_jamais_de_fermeture_sous_lui():
    release = threading.Event()
    faux_eval = _FauxSimpleEngine(release=release)
    mgr = _engine_manager_nu(faux_eval)

    def _appel_en_arriere_plan():
        mgr.get_move_full_strength(chess.Board(), think_time=1.0)

    fil_appel = threading.Thread(target=_appel_en_arriere_plan, daemon=True)
    fil_appel.start()
    assert _attendre(lambda: faux_eval.appels_play == 1)  # l'appel a démarré, reste bloqué dans play()

    quit_termine = threading.Event()

    def _quit():
        mgr.quit()
        quit_termine.set()

    fil_quit = threading.Thread(target=_quit, daemon=True)
    fil_quit.start()
    # quit() doit être bloqué par le MÊME verrou que l'appel en vol — pas
    # une fermeture concurrente du moteur sous lui (la course corrigée).
    time.sleep(0.2)
    assert not quit_termine.is_set()
    assert faux_eval.quit_calls == 0  # pas encore fermé : l'appel en vol tient toujours le verrou

    release.set()  # libère l'appel en vol
    assert _attendre(lambda: quit_termine.is_set())
    fil_appel.join(timeout=2.0)
    fil_quit.join(timeout=2.0)

    assert faux_eval.quit_calls == 1
    assert mgr._engine_eval is None  # bien remis à None après fermeture


def test_quit_sans_appel_en_vol_reste_immediat():
    faux_eval = _FauxSimpleEngine()
    faux_play = _FauxSimpleEngine()
    mgr = _engine_manager_nu(faux_eval, faux_play)

    t0 = time.time()
    mgr.quit()
    duree = time.time() - t0

    assert duree < 0.5  # aucun verrou contesté : fermeture immédiate
    assert faux_eval.quit_calls == 1
    assert faux_play.quit_calls == 1
    assert mgr._engine_play is None
    assert mgr._engine_eval is None


def test_quit_echec_sur_un_moteur_deja_mort_n_empeche_pas_l_autre():
    class _EngineQuiLeveAlaFermeture(_FauxSimpleEngine):
        def quit(self):
            super().quit()
            raise RuntimeError("EngineTerminatedError simulée")

    faux_play = _EngineQuiLeveAlaFermeture()
    faux_eval = _FauxSimpleEngine()
    mgr = _engine_manager_nu(faux_eval, faux_play)

    mgr.quit()  # ne doit jamais lever (nettoyage best-effort, voir quit())

    assert faux_play.quit_calls == 1
    assert faux_eval.quit_calls == 1  # l'échec sur _engine_play n'empêche pas de fermer _engine_eval
    assert mgr._engine_play is None
    assert mgr._engine_eval is None
