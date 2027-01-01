"""
nicsoft/tests/conftest.py — AlChess

Fixture commune à toute la suite de tests en process (hors nicsoft/tests/e2e,
qui lance un sous-processus séparé) : redirige le dossier des parties
(GAMES_DIR) vers un répertoire temporaire, pour tous les tests, sans qu'ils
aient besoin de le demander explicitement — issue #310, point 8 (deux
fichiers PGN factices avaient fui dans le vrai dossier de parties de
l'utilisateur lors des tests de l'issue #309). Même principe pour
CONFIG_FILE/PUZZLE_HISTORY_FILE (issue #419, point 2, voir
`_isolate_config_and_puzzle_history` plus bas) et, pour tout sous-processus
serveur oublié par un test, pour ALCHESS_DIR/ALCHESS_SKIP_SINGLE_INSTANCE
(issue #419, point 1, voir `_popen_with_skip_board` plus bas).

Ne touche pas DATA_DIR/APP_DIR eux-mêmes : plusieurs tests (exercices,
ouvertures) lisent de vraies données utilisateur (ECO, livres d'ouvertures)
via ALCHESS_DIR — seuls les FICHIERS individuels GAMES_DIR/CONFIG_FILE/
PUZZLE_HISTORY_FILE sont redirigés par ce fichier ; aucun contenu réel n'y
préexiste côté test (seulement des écritures faites par le code sous test).
"""
import os as _os
import socket as _socket
import subprocess as _subprocess
import tempfile as _tempfile
import threading as _threading
import time as _time

import hid as _hid
import pytest

import nicsoft.config as _config
import nicsoft.core.config_manager as _config_manager
import nicsoft.core.ihm_port as _ihm_port
import nicsoft.core.game_manager_modes.humain as _humain_launcher
import nicsoft.core.game_manager_modes.lichess as _lichess_launcher
import nicsoft.core.game_manager_modes.state as _gm_state
import nicsoft.engine.pgn_manager as _pgn_manager
import nicsoft.web.server as _server
import nicsoft.modes.humain.human as _human
import nicsoft.modes.pedagogique.pedagogique as _pedagogique
import nicsoft.modes.lichess.puzzle_history as _puzzle_history
import nicsoft.modes.retranscription.retranscription as _retranscription
import nicsoft.web.single_instance as _single_instance
import chess.syzygy as _chess_syzygy

# Garde-fou réseau Lichess (issue #327, point 8) : toute la suite Lichess
# passe par un transport injectable (FakeTransport, jamais UrllibTransport
# en test — voir transport.py) ; cette fixture détecte le jour où un test
# oublierait d'injecter son faux transport et laisserait échapper une vraie
# requête vers lichess.org. `socket.create_connection` est le bon point
# d'interception : `http.client.HTTPConnection.__init__` capture
# `socket.create_connection` comme attribut D'INSTANCE au moment de la
# construction (`self._create_connection = socket.create_connection`),
# donc patcher l'attribut du MODULE `socket` avant toute connexion (ce que
# fait monkeypatch, exécuté avant le corps du test) suffit à intercepter
# l'appel réel — vérifié ici avec une vraie tentative de connexion TCP vers
# lichess.org:443 (ce bac à sable a un accès réseau sortant). Ne couvre que
# la suite EN PROCESS (nicsoft/tests, hors nicsoft/tests/e2e qui lance un
# sous-processus séparé) — ce dernier reste protégé par construction
# (jeton Lichess toujours vide dans son ALCHESS_DIR isolé, voir #326 :
# aucun appel réseau n'est même tenté).
_REAL_CREATE_CONNECTION = _socket.create_connection


def _guarded_create_connection(address, *args, **kwargs):
    host = address[0] if isinstance(address, tuple) else str(address)
    if "lichess" in str(host).lower():
        raise AssertionError(
            f"Garde réseau (issue #327) : tentative de connexion RÉELLE vers un nom "
            f"d'hôte Lichess pendant les tests ({host!r}) — un faux transport "
            f"(FakeTransport) aurait dû être injecté. Aucune connexion réelle à "
            f"Lichess n'est autorisée pendant les tests."
        )
    return _REAL_CREATE_CONNECTION(address, *args, **kwargs)


@pytest.fixture(autouse=True)
def _guard_no_real_lichess_network(monkeypatch):
    monkeypatch.setattr(_socket, "create_connection", _guarded_create_connection)
    yield


# Garde matériel (issue #372) : le Chessnut Air réel bippait pendant la
# suite de tests (hook pre-push, issues CCL) alors qu'AlChess était fermé —
# preuve qu'au moins un test (ou un sous-processus lancé par un test)
# atteignait le vrai périphérique USB. La seule couche qui ouvre le
# périphérique et envoie des commandes (ouverture, bip, LED, lecture) est
# `nicsoft/niclink/hid_backend.py`, qui fait systématiquement `hid.device()`
# (ouverture) et `hid.enumerate()` (énumération) — jamais touché ici, on
# neutralise le point d'entrée du binding hidapi lui-même, un cran plus bas,
# pour couvrir aussi un futur code de production qui ouvrirait l'échiquier à
# un endroit inattendu.
class RealBoardAccessError(BaseException):
    """Accès RÉEL à l'échiquier USB tenté par un test non marqué "hardware".

    Hérite directement de BaseException (jamais Exception) pour traverser
    sans être absorbée les `except Exception` déjà présents côté production
    (ex. hid_backend.check_physically_present) : l'intention du garde est de
    faire échouer bruyamment le test fautif, jamais de se laisser avaler par
    un `except` qui n'a pas été écrit pour elle.
    """


# Capturées avant tout monkeypatch (import du module, donc toujours les
# vrais objets hidapi) — permet à un test marqué "hardware" de vérifier son
# exemption par une simple comparaison d'identité, sans jamais appeler
# réellement hid.device()/hid.enumerate() pour "vérifier" le garde.
ORIGINAL_HID_DEVICE = _hid.device
ORIGINAL_HID_ENUMERATE = _hid.enumerate


def _board_guard_message(test_id: str, call_name: str) -> str:
    return (
        f"Garde matériel (issue #372) : le test {test_id!r} a tenté un accès "
        f"RÉEL à l'échiquier USB via {call_name} — interdit hors test marqué "
        f"@pytest.mark.hardware. Utilisez VirtualBoard "
        f"(nicsoft/niclink/virtual_board.py) ou un faux plateau/transport "
        f"dédié au test, jamais le périphérique physique."
    )


@pytest.fixture(autouse=True)
def _guard_no_real_board_access(request, monkeypatch):
    """Neutralise `hid.device()`/`hid.enumerate()` pour la durée de chaque
    test non marqué "hardware" — ces deux appels sont l'unique point
    d'entrée par lequel `hid_backend.py` touche le périphérique USB réel
    (ouverture, puis bip/LED/lecture une fois ouvert ; sans ouverture
    réussie, ces commandes restent des no-ops silencieux côté hid_backend).
    Un test marqué "hardware" (jamais exécuté en CI ni en session normale)
    reste exempté."""
    if request.node.get_closest_marker("hardware") is not None:
        yield
        return

    test_id = request.node.nodeid

    def _guarded_enumerate(*args, **kwargs):
        raise RealBoardAccessError(_board_guard_message(test_id, "hid.enumerate()"))

    class _GuardedDevice:
        def __init__(self, *args, **kwargs):
            raise RealBoardAccessError(_board_guard_message(test_id, "hid.device()"))

    monkeypatch.setattr(_hid, "enumerate", _guarded_enumerate)
    monkeypatch.setattr(_hid, "device", _GuardedDevice)
    yield


# Chaque test qui lance un vrai sous-processus `python -m nicsoft.web`
# (nicsoft/tests/e2e/conftest.py, test_issue312_server_startup.py,
# test_issue320_single_instance.py, test_issue369_startup_js_guard.py) pose
# déjà ALCHESS_SKIP_BOARD=1 dans son propre env — mais rien n'empêchait un
# futur test de l'oublier et de laisser un sous-processus ouvrir le vrai
# échiquier. Filet de sécurité : `subprocess.Popen` (dont `subprocess.run`/
# `check_call`/`check_output` se servent tous, dans le même module) pose
# ALCHESS_SKIP_BOARD=1 dans l'environnement de TOUT sous-processus lancé
# pendant un test non "hardware", sans écraser une valeur déjà posée
# explicitement par le test ; `env=None` (héritage de l'environnement du
# process de test) est traité pareil, via une copie explicite d'os.environ.
_ORIGINAL_POPEN = _subprocess.Popen


def _is_alchess_server_launch(args) -> bool:
    """Vrai si cet appel `subprocess.Popen` lance un vrai serveur AlChess
    (`python -m nicsoft.web` ou équivalent) — jamais un process quelconque
    (faux process de test, commande système...) auquel ALCHESS_DIR n'aurait
    aucun sens."""
    cmd = args[0] if args else None
    if not isinstance(cmd, (list, tuple)):
        return False
    return any("nicsoft.web" in str(part) for part in cmd)


def _fresh_isolated_alchess_dir() -> str:
    """Nouveau dossier temporaire vide, jamais nettoyé explicitement ici —
    ce filet (voir _popen_with_skip_board) n'est censé se déclencher que si
    un futur test oublie de fixer ALCHESS_DIR lui-même, donc rarement ; le
    coût (un dossier vide de plus dans /tmp) est sans rapport avec le risque
    qu'il neutralise (sous-processus serveur lisant/écrivant les vraies
    données ou le vrai marqueur d'instance d'Alain, voir single_instance.py)."""
    return _tempfile.mkdtemp(prefix="alchess_server_isolation_")


def _popen_with_skip_board(*args, **kwargs):
    env = kwargs.get("env")
    env = dict(_os.environ) if env is None else dict(env)
    env.setdefault("ALCHESS_SKIP_BOARD", "1")
    # Filet (issue #419, point 1) : un sous-processus serveur AlChess lancé
    # SANS ALCHESS_DIR explicite n'a jamais démontré qu'il isole ses
    # données — il reçoit un dossier temporaire tout neuf ET
    # ALCHESS_SKIP_SINGLE_INSTANCE=1, pour ne jamais lire ni écrire le vrai
    # marqueur d'instance d'Alain (single_instance.py) ni ses vraies
    # données, même si le test l'a oublié. Un test qui a DÉJÀ posé
    # ALCHESS_DIR lui-même (même sans ce second réglage — ex.
    # test_issue320_single_instance.py, qui teste volontairement le vrai
    # comportement single-instance, PAS le filet, dans un dossier déjà
    # isolé) démontre qu'il a conscience de l'isolation : rien n'est ajouté
    # dans ce cas, pour ne pas fausser ce que le test vérifie réellement.
    if _is_alchess_server_launch(args):
        if "ALCHESS_DIR" not in env:
            env["ALCHESS_DIR"] = _fresh_isolated_alchess_dir()
            env.setdefault("ALCHESS_SKIP_SINGLE_INSTANCE", "1")
        # Issue #553 : même filet que ALCHESS_DIR ci-dessus, pour le port —
        # chaque test qui lance un vrai serveur pose déjà ALCHESS_TEST_PORT_BASE
        # lui-même, mais un futur test qui l'oublierait ne doit jamais pouvoir
        # écouter sur la plage 5000+ qu'utilise le vrai AlChess d'Alain.
        env.setdefault("ALCHESS_TEST_PORT_BASE", "23000")
        # Issue #494 : si le SIGABRT sporadique signalé en production se
        # reproduit pendant les tests, PYTHONFAULTHANDLER=1 fait écrire à
        # Python une pile C avant de s'arrêter — sinon aucune trace
        # exploitable (constaté lors du plantage du 23/12/2026). Un seul
        # endroit pour tout sous-processus serveur AlChess lancé par les
        # tests, plutôt qu'une variable à répéter dans chaque test.
        env.setdefault("PYTHONFAULTHANDLER", "1")
    kwargs["env"] = env
    return _ORIGINAL_POPEN(*args, **kwargs)


@pytest.fixture(autouse=True)
def _guard_subprocess_skip_board(request, monkeypatch):
    """Filet de sécurité (issue #372) — voir commentaire ci-dessus. Exempte
    les tests "hardware" par symétrie avec `_guard_no_real_board_access`,
    au cas où l'un d'eux aurait un jour besoin de lancer un sous-processus
    qui parle au vrai échiquier."""
    if request.node.get_closest_marker("hardware") is not None:
        yield
        return
    monkeypatch.setattr(_subprocess, "Popen", _popen_with_skip_board)
    yield


@pytest.fixture(autouse=True)
def _stub_check_board_presence_silent(monkeypatch):
    """launch_lichess()/_launch_lichess_human()/launch_lichess_resume()/
    launch_lichess_puzzle() (nicsoft/core/game_manager_modes/lichess.py) et
    _run_humain()/_run_lichess_resume (humain.py) lancent chacun, en fin de
    partie, un fil d'arrière-plan `check_board_presence_silent()` (rafraîchit
    juste le badge "échiquier" du menu, hors toute partie) — révélé par le
    garde ci-dessus (issue #372) comme une source réelle d'accès USB en fil
    séparé, non rattrapée par la plupart des tests qui exercent ces
    lanceurs : le fil se termine après le retour de la fonction testée, hors
    de portée de tout monkeypatch posé APRÈS l'appel, et pytest ne fait que
    l'avertir (`PytestUnhandledThreadExceptionWarning`), jamais échouer le
    test fautif. Neutralisé par défaut ; un test qui vérifie spécifiquement
    ce câblage (ex. test_issue299_check_board_presence_silent.py,
    test_issue299_humain_retour_menu_silencieux.py) repatche la même cible
    avec sa propre fausse implémentation traçante, qui prévaut (même
    fixture `monkeypatch`, dernière écriture gagnante)."""
    monkeypatch.setattr(_lichess_launcher, "check_board_presence_silent", lambda: None)
    monkeypatch.setattr(_humain_launcher, "check_board_presence_silent", lambda: None)
    yield


@pytest.fixture(autouse=True)
def _isolate_games_dir(tmp_path, monkeypatch):
    """Redirige vers tmp_path tous les alias connus de GAMES_DIR — chacun
    lié à l'import dans son module (`from nicsoft.config import GAMES_DIR`
    fige une référence locale ; patcher nicsoft.config.GAMES_DIR seul ne
    suffit pas)."""
    games_dir = tmp_path / "games"
    games_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(_config, "GAMES_DIR", games_dir)
    monkeypatch.setattr(_pgn_manager, "GAMES_DIR", games_dir)
    monkeypatch.setattr(_pgn_manager, "TMP_DIR", str(games_dir / "tmp"))
    monkeypatch.setattr(_server, "GAMES_DIR", games_dir)
    monkeypatch.setattr(_human, "GAMES_DIR", games_dir)
    monkeypatch.setattr(_retranscription, "GAMES_DIR", games_dir / "Transcription")

    yield games_dir


@pytest.fixture(autouse=True)
def _isolate_config_and_puzzle_history(tmp_path, monkeypatch):
    """Redirige vers tmp_path tous les alias connus de CONFIG_FILE (jeton
    Lichess, préférences) et PUZZLE_HISTORY_FILE (historique local des
    problèmes Lichess) — même principe que `_isolate_games_dir` ci-dessus
    (issue #419, point 2) : sans ce garde global, un test en process lancé
    directement depuis une vraie installation (`cd ~/NicLink && python -m
    pytest ...`, voir CLAUDE.md) écrirait dans le vrai data/config.json ou
    le vrai historique de problèmes, puisque DATA_DIR (nicsoft/config.py)
    vaut alors ~/NicLink/data par défaut (aucun ALCHESS_DIR explicite en
    process, contrairement aux sous-processus e2e).

    `config_manager.py` fait foi (`load_config`/`save_config`) ; `human.py`
    et `pedagogique.py` gardent chacun leur propre alias `CONFIG_FILE` (lecture
    seule, jamais de save_config local) qu'il faut rediriger séparément, par
    symétrie avec GAMES_DIR ci-dessus. Les fixtures locales `isolated_config`
    déjà présentes (ex. test_issue306_lichess.py, test_issue304_security.py)
    continuent de fonctionner normalement : posées APRÈS celle-ci (même
    fixture `monkeypatch`), elles redirigent une seconde fois vers leur
    propre tmp_path, sans aucun conflit."""
    config_guard_dir = tmp_path / "config_guard"
    config_guard_dir.mkdir(parents=True, exist_ok=True)
    config_file = config_guard_dir / "config.json"
    puzzle_history_file = config_guard_dir / "lichess_puzzle_history.jsonl"

    monkeypatch.setattr(_config_manager, "CONFIG_FILE", config_file)
    monkeypatch.setattr(_human, "CONFIG_FILE", config_file)
    monkeypatch.setattr(_pedagogique, "CONFIG_FILE", config_file)
    monkeypatch.setattr(_puzzle_history, "PUZZLE_HISTORY_FILE", puzzle_history_file)

    yield config_file, puzzle_history_file


def _guarded_open_tablebase(*args, **kwargs):
    raise RuntimeError(
        "chess.syzygy.open_tablebase() réel bloqué par la suite de tests "
        "(voir _guard_no_real_syzygy_tables, conftest.py)"
    )


@pytest.fixture(autouse=True)
def _guard_no_real_syzygy_tables(monkeypatch):
    """Garde-fou global (issue #487, point C/B — "Adversaire varié"/"Indice"
    sondent désormais syzygy_tables.py par défaut depuis le mode Finales) :
    toute tentative RÉELLE d'ouverture des tables (`chess.syzygy.
    open_tablebase`, appelée par `syzygy_tables._get_tablebase()` la
    première fois que son singleton paresseux `_tablebase` vaut encore
    None) échoue proprement, quel que soit le `SYZYGY_PATH` réel de la
    machine (Alain y dépose de vraies tables 3-4-5 pièces, voir
    docs/contexte/finales.md) — `_get_tablebase()` retombe alors sur son
    repli normal (None, "indisponible", jamais une exception propagée,
    voir syzygy_tables.py). Sans ce garde, un test de câblage utilisant
    une petite finale (K+P vs K...) déclencherait une vraie sonde de
    fichiers .rtbw/.rtbz dès que "Adversaire varié"/"Indice" sont actifs
    (cochés par défaut), en violation de la consigne de l'issue ("aucune
    vraie table Syzygy"). Patché sur `chess.syzygy` (jamais sur
    `syzygy_tables._get_tablebase` lui-même) pour ne jamais interférer
    avec les tests dédiés à syzygy_tables.py
    (test_issue458_finale_syzygy_tables.py), qui court-circuitent cette
    fonction en posant directement leur propre fausse table sur le
    singleton `st._tablebase` avant tout appel."""
    monkeypatch.setattr(_chess_syzygy, "open_tablebase", _guarded_open_tablebase)


@pytest.fixture(autouse=True)
def _isolate_finale_demos_dir(tmp_path, monkeypatch):
    """Garde-fou global (issue #496, étape 4a) : depuis cette issue,
    lancer N'IMPORTE QUELLE finale (launch_finale) cherche une recette de
    démonstration (finale_demo_session.lignes_demo_disponibles ->
    finale_demos.lister_lignes_demo), donc scanne désormais
    `config.FINALE_DEMOS_DIR` à chaque test de câblage du mode Finales, pas
    seulement ceux dédiés à finale_demos.py (qui redirigent déjà ce chemin
    eux-mêmes, voir test_issue464_finale_demos.py et consorts — posés
    APRÈS cette fixture, même `monkeypatch`, ils l'emportent sans conflit).
    Sans ce garde, un test lancé en process depuis une vraie installation
    (`cd ~/NicLink && python -m pytest ...`, voir CLAUDE.md) scannerait le
    VRAI dossier de recettes d'Alain (`DATA_DIR/finales/demos`), puisque
    DATA_DIR vaut alors ~/NicLink/data par défaut — même risque que
    `_isolate_config_and_puzzle_history` ci-dessus, pour FINALE_DEMOS_DIR.
    `finale_demos.py`/`finale_demo_session.py` font tous deux `from
    nicsoft import config` (jamais `from nicsoft.config import
    FINALE_DEMOS_DIR`) : un seul point à patcher, sur le module `config`
    lui-même."""
    monkeypatch.setattr(_config, "FINALE_DEMOS_DIR", tmp_path / "finale_demos_non_utilise")


_FINALE_BG_THREAD_NAMES = {
    "finale_session", "finale_actions_watcher", "finale_indice_worker",
    "finale_erreur_worker", "finale_repetition_verdict_worker", "finale_hasard_worker",
    "finale_tirage_worker", "finale_resultat_depart_worker", "finale_resultat_actuel_worker",
    "finale_bilan_verdict_worker",
}


@pytest.fixture(autouse=True)
def _trace_finale_thread_leaks(request):
    """Trace diagnostique optionnelle (issue #540, échec intermittent de
    test_issue508_finale_tirage.py::test_autre_position_coup_joue_pendant_
    le_dernier_essai_partie_preservee sous pytest-xdist, -n 8 --dist
    loadfile) — active SEULEMENT si ALCHESS_TRACE_BACKEND pointe un fichier
    (voir ihm_port.py::_trace) : journalise le nodeid de chaque test et, à
    sa fin, tout fil nommé comme un fil de session/calcul en arrière-plan
    de finales.py (core/game_manager_modes/finales.py) encore vivant —
    preuve directe qu'un tel fil, non rejoint par le test qui l'a lancé
    (ou par sa fixture), survit au-delà de sa propre fenêtre et peut
    ensuite émettre un événement vers le backend (basculé entre-temps)
    d'un AUTRE test. Inactif par défaut (variable absente) : aucun coût,
    jamais exécuté en usage normal ni en production."""
    if not _ihm_port._TRACE_PATH:
        yield
        return
    _ihm_port._trace(f"TEST_START {request.node.nodeid}")
    yield
    # Fenêtre de grâce bornée à 6s — strictement AU-DESSUS du pire cas du
    # correctif de _run_finale (1s + 4s avant qu'il n'abandonne lui-même
    # en journalisant un avertissement, voir finales.py) : un fil encore
    # dans CETTE fenêtre n'est pas une fuite, seulement ce correctif en
    # train d'agir normalement — ne compter comme fuite réelle que ce qui
    # survit au-delà.
    deadline = _time.time() + 6.0
    while _time.time() < deadline:
        if not any(t.name in _FINALE_BG_THREAD_NAMES and t.is_alive() for t in _threading.enumerate()):
            break
        _time.sleep(0.1)
    for t in _threading.enumerate():
        if t.name in _FINALE_BG_THREAD_NAMES and t.is_alive():
            _ihm_port._trace(
                f"LEFTOVER_THREAD after={request.node.nodeid} name={t.name} ident={t.ident}"
            )
    _ihm_port._trace(f"TEST_END {request.node.nodeid}")


@pytest.fixture(autouse=True)
def _reset_game_over_ack_pending():
    """Issue #395, point 1 : `_game_over_ack_pending` (game_manager_modes/
    state.py) est un drapeau GLOBAL au module, posé par LichessGame._finalize()
    dès qu'elle calcule opponent_caused_end=True — plusieurs tests
    (test_issue331_lichess_opponent_alerts.py notamment) appellent
    `_finalize()` directement, sans jamais passer par le `finally` de
    run() qui le retire normalement : sans cette remise à zéro systématique,
    un test laisserait le drapeau vrai pour tous les suivants, faussant à
    tort la classification "jamais abandonné" de _join_lichess_launcher_thread
    dans des tests sans aucun rapport (ex. la garde d'état de #392)."""
    _gm_state.set_game_over_ack_pending(False)
    yield
    _gm_state.set_game_over_ack_pending(False)


# ── Garde final (issue #419, point 3 ; rendu tolérant à une vraie instance
# par l'issue #420) ─────────────────────────────────────────────────────────
# Toutes les fixtures ci-dessus isolent les ÉCRITURES (GAMES_DIR, CONFIG_FILE,
# PUZZLE_HISTORY_FILE, sous-processus serveur) ; ce garde vérifie le résultat
# réel, indépendamment de l'implémentation : il compare une empreinte
# (taille + date de modification) des vrais fichiers d'Alain avant et après
# l'exécution de TOUTE la suite (hooks pytest, pas une fixture — ils tournent
# une seule fois, quel que soit l'ordre ou le sous-ensemble de tests exécuté,
# y compris en présence de pytest-randomly). Lu en lecture seule UNIQUEMENT
# (métadonnées du fichier, jamais son contenu) ; si absents (ex. copie propre
# du crochet pre-push, sans jamais exécuté AlChess), ne fait rien, comme
# demandé.
#
# `logs/niclink.log` n'est PLUS surveillé (issue #420) : une vraie instance
# AlChess y écrit EN CONTINU pendant qu'elle tourne (y compris pendant une
# partie en cours pendant l'issue/le push, autorisé par CLAUDE.md) — le
# surveiller rendait ce garde systématiquement en échec dès qu'Alain jouait
# pendant l'exécution de la suite, sans rapport avec une fuite d'isolation.
#
# `data/config.json`/`data/lichess_puzzle_history.jsonl` restent surveillés,
# mais un changement n'est traité comme une violation D'ISOLATION que si
# AUCUNE vraie instance AlChess ne tourne actuellement (détectée en lecture
# seule via le marqueur d'instance unique, `single_instance.is_real_instance_running()`
# — jamais d'arrêt ni de perturbation de cette instance) : avec une instance
# réelle en cours (réglage modifié par Alain, problème résolu pendant qu'il
# joue), le changement est attendu et seulement journalisé en avertissement.
# Sans instance réelle détectée, la garde reste strictement celle de #419.
_REAL_USER_HOME_FOR_GUARD = _os.path.expanduser("~/NicLink")
_REAL_FILES_TO_GUARD = {
    "data/config.json": _os.path.join(_REAL_USER_HOME_FOR_GUARD, "data", "config.json"),
    "data/lichess_puzzle_history.jsonl": _os.path.join(
        _REAL_USER_HOME_FOR_GUARD, "data", "lichess_puzzle_history.jsonl"
    ),
}


def _real_file_fingerprint_for_guard(path: str):
    """(taille, date de modification) du fichier réel, ou None s'il
    n'existe pas. Ne lit jamais le CONTENU du fichier (seulement ses
    métadonnées via os.stat) et ne l'ouvre jamais en écriture."""
    try:
        stat_result = _os.stat(path)
    except OSError:
        return None
    return (stat_result.st_size, stat_result.st_mtime_ns)


_real_files_snapshot_for_guard = {}


def pytest_sessionstart(session):
    for name, path in _REAL_FILES_TO_GUARD.items():
        _real_files_snapshot_for_guard[name] = _real_file_fingerprint_for_guard(path)


def _isolation_guard_message(changed, real_instance_running: bool) -> str:
    """Logique pure (testable sans vraie seconde session pytest, comme le
    reste de ce garde) : construit le message pour les deux issues (#419
    strict / #420 tolérant) — ne décide jamais seule d'échouer, voir
    `pytest_sessionfinish`."""
    if real_instance_running:
        return (
            "\n" + "=" * 70 + "\n"
            "GARDE ISOLATION (issue #419/#420) — AVERTISSEMENT (pas un echec) : "
            "fichier(s) REEL(S) modifie(s) pendant la suite de tests :\n"
            + "\n".join(f"  - {name}" for name in changed) + "\n"
            "Une vraie instance AlChess tourne actuellement (detectee via le "
            "marqueur d'instance unique) — changement attribue a cette "
            "instance (partie en cours, reglage modifie), pas a une fuite "
            "d'isolation des tests.\n"
            + "=" * 70
        )
    return (
        "\n" + "=" * 70 + "\n"
        "GARDE ISOLATION (issue #419) EN ECHEC : fichier(s) REEL(S) "
        "modifie(s) pendant l'execution de la suite de tests :\n"
        + "\n".join(f"  - {name}" for name in changed) + "\n"
        "Un test a ecrit dans de vraies donnees d'Alain au lieu d'un "
        "dossier temporaire isole (ou Alain a reellement joue pendant "
        "cette execution SANS qu'aucune instance reelle n'ait ete "
        "detectee — verifier le marqueur d'instance, voir le commentaire "
        "au-dessus de ce garde).\n"
        + "=" * 70
    )


def pytest_sessionfinish(session, exitstatus):
    changed = [
        name for name, path in _REAL_FILES_TO_GUARD.items()
        if _real_files_snapshot_for_guard.get(name) != _real_file_fingerprint_for_guard(path)
    ]
    if not changed:
        return
    real_instance_running = _single_instance.is_real_instance_running()
    print(_isolation_guard_message(changed, real_instance_running))
    if not real_instance_running:
        session.exitstatus = 1
