# Changelog — Issue #494

## Main, arrêt du programme : supprimer le plantage SIGABRT des serveurs AlChess à leur fermeture

### Contexte

Pendant les push d'Alain, Ubuntu signalait régulièrement « python3.12 s'est arrêté de façon
inattendue » (signal 6, SIGABRT) au moment où un serveur `python -m nicsoft.web` lancé par les
tests se fermait. L'issue #337 avait déjà corrigé la cause la plus probable identifiée à
l'époque (un `os._exit()` appelé depuis un fil daemon, sans nettoyage, court-circuitant le
chemin de sortie normal) — insuffisant : le plantage est revenu le 23 décembre 2026. Hypothèse
non prouvée, toujours la même : l'arrêt survient pendant la fermeture de l'interpréteur Python
lui-même, où un fil daemon qui disparaît (ex. threads OpenBLAS/numpy) peut détenir le verrou
d'un flux (sortie standard, fichier journal) et déclencher l'auto-arrêt SIGABRT de Python 3.12.
**Cette hypothèse reste non prouvée** — ni Claude Chat (≈1200 démarrages/arrêts variés, Python
3.12 et 3.13) ni cette tâche n'ont reproduit le plantage.

### Correctif

Plutôt que de chercher à prouver la cause, le correctif évite complètement la phase à risque :
tout arrêt NORMAL du programme (SIGTERM, SIGHUP, Ctrl+C, action menu « Quitter AlChess »,
fermeture automatique 30s après la dernière page — qui s'envoie déjà un SIGTERM à elle-même,
voir `server.py::on_disconnect`, #337) converge désormais sur un point de sortie unique,
`nicsoft/web/alchess.py::_finalize_and_exit()` :

1. LEDs éteintes si demandé (Ctrl+C, « Quitter »).
2. Tout callback `atexit` déjà enregistré (`atexit._run_exitfuncs()`) — relance ModemManager,
   suppression du marqueur d'instance unique — une erreur dans l'un d'eux est journalisée puis
   ignorée, jamais bloquante.
3. `logging.shutdown()` + vidage explicite de `sys.stdout`/`sys.stderr`.
4. `os._exit(code)` — en tout dernier, depuis le fil principal, APRÈS le nettoyage complet, avec
   le même code de sortie qu'avant. Jamais de retour à la fermeture normale de l'interpréteur.

Différence avec ce que #337 avait retiré : `os._exit()` était alors appelé depuis un fil
secondaire et SANS nettoyage ; ici il vient en tout dernier, depuis le fil principal, après le
nettoyage — toujours un seul chemin de sortie, jamais deux concurrents.

Protections : un verrou + drapeau (`_exit_in_progress`) garantit que le nettoyage ne s'exécute
qu'une seule fois, même si un second signal arrive pendant son déroulement (il voit le drapeau
déjà posé et revient aussitôt, sans interrompre ni relancer le nettoyage en cours). Un filet
d'arrière-plan (`_arm_force_exit_watchdog`, 15s) force la sortie si un callback de nettoyage
venait un jour à bloquer. Une vraie exception non gérée ne passe PAS par ce chemin : elle
continue de traverser normalement (`sys.excepthook`, code de sortie d'erreur), jamais masquée.

### Tests (`nicsoft/tests/`)

- `test_issue494_shutdown_sigabrt.py` : `_finalize_and_exit()` en process (tout monkeypatché,
  jamais de vrai `os._exit()`) — ordre nettoyage puis sortie, code de sortie transmis tel quel,
  un second appel ne relance rien, une erreur de callback `atexit` n'empêche pas la sortie,
  LEDs éteintes seulement si demandé.
- `test_issue494_shutdown_sigterm_e2e.py` : preuve avec un VRAI sous-processus `python -m
  nicsoft.web` — un vrai SIGTERM supprime le marqueur d'instance et garde le code de sortie 0 ;
  deux SIGTERM rapprochés ne nettoient qu'une seule fois ; un vrai SIGINT (Ctrl+C) écrit
  pleinement « Au revoir ! » sur la sortie standard malgré l'absence de `flush=True` sur ce
  `print()` (seul `_finalize_and_exit()` le garantit désormais, l'ancienne fermeture normale de
  l'interpréteur le faisait implicitement).
- `test_issue494_crash_signal_guard.py` : le nouveau garde commun
  `nicsoft/tests/e2e/conftest.py::_kill_process()`/`_assert_no_crash_signal()` fait échouer un
  test dont le (faux) serveur serait sorti par SIGABRT/SIGSEGV, avec les dernières lignes de
  sortie dans le message, sans jamais faire planter un vrai process — et n'échoue jamais sur un
  arrêt normal (code 0) ni un arrêt forcé volontaire (SIGKILL).

### Visibilité du plantage dans les tests

`nicsoft/tests/e2e/conftest.py::_kill_process()` (déjà le point commun réutilisé par tous les
tests qui lancent un vrai serveur AlChess — `server_url`, `test_issue312_server_startup.py`,
`test_issue320_single_instance.py`, `test_issue369_startup_js_guard.py`) vérifie désormais,
après avoir arrêté le process, qu'il ne s'est pas en réalité terminé par SIGABRT/SIGSEGV — sans
jamais recopier cette vérification dans chaque test. `nicsoft/tests/conftest.py::
_popen_with_skip_board()` pose `PYTHONFAULTHANDLER=1` sur tout sous-processus serveur AlChess
lancé pendant les tests, pour obtenir une pile C exploitable si le plantage devait un jour s'y
reproduire.

### Windows

Comportement vérifié par lecture du code (non exécuté sous Windows) : `_finalize_and_exit()`
n'utilise que `threading`/`time`/`os`/`sys`/`atexit`/`logging`, tous disponibles sous Windows ;
l'enregistrement du handler SIGHUP reste conditionné à `hasattr(signal, "SIGHUP")` (absent sous
Windows) et les appels ModemManager restent conditionnés à `sys.platform == "linux"` — aucun des
deux n'est affecté par ce correctif.

### Fichiers modifiés

- `nicsoft/web/alchess.py` — point de sortie unique `_finalize_and_exit()` +
  `_arm_force_exit_watchdog()`, appelés par `_handle_termination_signal`, l'action menu « quit »
  et `KeyboardInterrupt` (`main()`).
- `nicsoft/tests/e2e/conftest.py` — `_kill_process()` accepte désormais `line_queue` et vérifie
  l'absence de SIGABRT/SIGSEGV (`_assert_no_crash_signal`, `_drain_available_lines`).
- `nicsoft/tests/conftest.py` — `_popen_with_skip_board()` pose `PYTHONFAULTHANDLER=1`.
- `nicsoft/tests/test_issue312_server_startup.py`, `test_issue320_single_instance.py`,
  `nicsoft/tests/e2e/test_issue369_startup_js_guard.py` — transmettent leur `line_queue` à
  `_kill_process()` pour des messages d'échec plus complets.
- `nicsoft/tests/test_issue494_shutdown_sigabrt.py`, `test_issue494_shutdown_sigterm_e2e.py`,
  `test_issue494_crash_signal_guard.py` — nouveaux tests (voir ci-dessus).
- `docs/contexte/architecture.md` — point « Arrêt du processus » mis à jour (os._exit() après
  nettoyage, voir `_finalize_and_exit`).

### Non prouvé

La cause d'origine du SIGABRT (fermeture de l'interpréteur avec un fil daemon qui détiendrait un
verrou de flux) reste une hypothèse plausible mais **non prouvée** — ni reproduite par Claude
Chat (≈1200 essais) ni par cette tâche. Ce correctif ne cherche pas à la prouver : il évite
complètement la phase où elle pourrait se produire.
