"""
nicsoft/tests/test_issue419_real_data_isolation_guard.py — AlChess

Issue #419 : l'audit #417 (lecture seule) a identifié trois protections qui
reposaient sur de la discipline manuelle plutôt que sur une garantie
structurelle — un incident réel du même type s'était déjà produit (#326 :
jeton Lichess réel utilisé en e2e). Ce fichier vérifie les mécanismes
ajoutés dans nicsoft/tests/conftest.py pour centraliser ces protections :

(1) `_popen_with_skip_board`/`_is_alchess_server_launch` : un sous-processus
    serveur AlChess lancé sans ALCHESS_DIR explicite reçoit par défaut un
    dossier isolé ET ALCHESS_SKIP_SINGLE_INSTANCE=1 — jamais un simple
    sous-processus quelconque (faux process de test, commande système).
(2) `_isolate_config_and_puzzle_history` : CONFIG_FILE/PUZZLE_HISTORY_FILE
    pointent vers tmp_path pour toute la suite en process, même sans
    fixture locale dédiée.
(3) `_real_file_fingerprint_for_guard`/hooks pytest_sessionstart/
    pytest_sessionfinish : logique d'empreinte utilisée par le garde final
    de la suite (jamais testée ici en lançant une vraie seconde session
    pytest — seulement sa logique pure, avec des fichiers de test, jamais
    les vrais fichiers d'Alain en écriture).

Sans réseau, sans matériel, sans sous-processus réel (Popen est remplacé par
un faux enregistreur pour le point 1 — aucun `python -m nicsoft.web` n'est
réellement lancé par ce fichier).
"""
import os
import sys

from nicsoft.tests.conftest import (
    _fresh_isolated_alchess_dir,
    _is_alchess_server_launch,
    _popen_with_skip_board,
    _real_file_fingerprint_for_guard,
    _REAL_FILES_TO_GUARD,
)

REAL_CONFIG_JSON_PATH = os.path.join(os.path.expanduser("~/NicLink"), "data", "config.json")
REAL_PUZZLE_HISTORY_PATH = os.path.join(
    os.path.expanduser("~/NicLink"), "data", "lichess_puzzle_history.jsonl"
)


# ── _is_alchess_server_launch ──────────────────────────────────────────────

def test_is_alchess_server_launch_vrai_pour_module_nicsoft_web():
    assert _is_alchess_server_launch(([sys.executable, "-m", "nicsoft.web"],)) is True


def test_is_alchess_server_launch_faux_pour_process_quelconque():
    assert _is_alchess_server_launch(([sys.executable, "-c", "pass"],)) is False
    assert _is_alchess_server_launch((["ls", "-la"],)) is False


def test_is_alchess_server_launch_faux_si_aucun_argument():
    assert _is_alchess_server_launch(()) is False


# ── _popen_with_skip_board : filet ALCHESS_DIR/ALCHESS_SKIP_SINGLE_INSTANCE ─

class _FakePopenRecorder:
    """Remplace subprocess.Popen : enregistre l'environnement reçu, ne lance
    jamais de vrai process."""

    def __init__(self):
        self.calls = []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs.get("env")))
        return "fake-proc"


def test_filet_isole_alchess_dir_et_single_instance_si_test_les_oublie(monkeypatch):
    fake = _FakePopenRecorder()
    monkeypatch.setattr("nicsoft.tests.conftest._ORIGINAL_POPEN", fake)

    _popen_with_skip_board([sys.executable, "-m", "nicsoft.web"])

    (_args, env), = fake.calls
    assert env["ALCHESS_SKIP_BOARD"] == "1"
    assert env["ALCHESS_SKIP_SINGLE_INSTANCE"] == "1"
    assert env["ALCHESS_DIR"], "un dossier isolé doit avoir été attribué par défaut"
    assert env["ALCHESS_DIR"] != os.path.expanduser("~/NicLink")


def test_filet_ne_touche_pas_single_instance_si_alchess_dir_deja_pose(monkeypatch, tmp_path):
    """Un test qui a déjà isolé ALCHESS_DIR lui-même (ex.
    test_issue320_single_instance.py, qui teste volontairement le vrai
    comportement single-instance SANS le skip) ne doit pas se voir imposer
    ALCHESS_SKIP_SINGLE_INSTANCE par ce filet."""
    fake = _FakePopenRecorder()
    monkeypatch.setattr("nicsoft.tests.conftest._ORIGINAL_POPEN", fake)

    env_du_test = dict(os.environ)
    env_du_test["ALCHESS_DIR"] = str(tmp_path)
    env_du_test.pop("ALCHESS_SKIP_SINGLE_INSTANCE", None)

    _popen_with_skip_board([sys.executable, "-m", "nicsoft.web"], env=env_du_test)

    (_args, env), = fake.calls
    assert env["ALCHESS_DIR"] == str(tmp_path)
    assert "ALCHESS_SKIP_SINGLE_INSTANCE" not in env


def test_filet_ignore_les_sous_processus_non_serveur(monkeypatch):
    """Un sous-processus sans rapport avec nicsoft.web (faux process de
    test, commande système) ne doit jamais se voir attribuer un ALCHESS_DIR
    — il n'en a aucun usage."""
    fake = _FakePopenRecorder()
    monkeypatch.setattr("nicsoft.tests.conftest._ORIGINAL_POPEN", fake)

    _popen_with_skip_board([sys.executable, "-c", "pass"])

    (_args, env), = fake.calls
    assert env["ALCHESS_SKIP_BOARD"] == "1"
    assert "ALCHESS_DIR" not in env
    assert "ALCHESS_SKIP_SINGLE_INSTANCE" not in env


def test_fresh_isolated_alchess_dir_cree_un_dossier_vide_et_different_a_chaque_appel():
    d1 = _fresh_isolated_alchess_dir()
    d2 = _fresh_isolated_alchess_dir()
    try:
        assert d1 != d2
        assert os.path.isdir(d1) and os.path.isdir(d2)
        assert os.listdir(d1) == []
    finally:
        os.rmdir(d1)
        os.rmdir(d2)


# ── CONFIG_FILE/PUZZLE_HISTORY_FILE isolés pour toute la suite en process ──

def test_config_manager_config_file_jamais_le_vrai_fichier():
    from nicsoft.core import config_manager
    assert str(config_manager.CONFIG_FILE) != REAL_CONFIG_JSON_PATH
    assert not config_manager.CONFIG_FILE.exists(), (
        "le fichier isolé doit démarrer absent (comportement par défaut d'un "
        "config.json jamais sauvegardé pendant ce test)"
    )


def test_puzzle_history_file_jamais_le_vrai_fichier():
    from nicsoft.modes.lichess import puzzle_history
    assert str(puzzle_history.PUZZLE_HISTORY_FILE) != REAL_PUZZLE_HISTORY_PATH


def test_config_save_ecrit_seulement_dans_le_fichier_isole():
    """save_config() (la seule écriture réelle de config.json, voir
    server.py::config_save) doit écrire dans le fichier isolé par la
    fixture autouse, jamais dans le vrai config.json d'Alain — même sans
    fixture locale `isolated_config` dédiée dans ce test."""
    from nicsoft.core import config_manager

    config_manager.save_config({"stockfish_level": 7})

    assert str(config_manager.CONFIG_FILE) != REAL_CONFIG_JSON_PATH
    assert config_manager.CONFIG_FILE.exists()


# ── Logique d'empreinte utilisée par le garde final (pytest_sessionstart/
# pytest_sessionfinish, nicsoft/tests/conftest.py) ─────────────────────────

def test_fingerprint_absent_renvoie_none(tmp_path):
    assert _real_file_fingerprint_for_guard(str(tmp_path / "jamais_cree.txt")) is None


def test_fingerprint_identique_si_fichier_inchange(tmp_path):
    f = tmp_path / "f.txt"
    f.write_text("contenu")
    assert _real_file_fingerprint_for_guard(str(f)) == _real_file_fingerprint_for_guard(str(f))


def test_fingerprint_different_si_contenu_modifie(tmp_path):
    f = tmp_path / "f.txt"
    f.write_text("contenu")
    avant = _real_file_fingerprint_for_guard(str(f))
    f.write_text("contenu modifie, bien plus long qu'avant")
    apres = _real_file_fingerprint_for_guard(str(f))
    assert avant != apres


def test_fichiers_reels_surveilles_sont_les_bons():
    """Les chemins surveillés par le garde final correspondent bien à
    config.json et l'historique local des problèmes — jamais un autre
    fichier. `logs/niclink.log` n'est plus surveillé depuis l'issue #420
    (écrit en continu par une vraie instance AlChess en cours de partie,
    voir test_issue420_isolation_guard_live_instance.py)."""
    noms = set(_REAL_FILES_TO_GUARD)
    assert noms == {"data/config.json", "data/lichess_puzzle_history.jsonl"}


def test_lecture_des_vrais_fichiers_ne_les_modifie_jamais():
    """Seule lecture explicitement autorisée des vrais fichiers d'Alain
    (empreinte, jamais le contenu) : appeler deux fois de suite ne doit
    jamais rien modifier (la fonction n'ouvre jamais ces chemins en
    écriture) — vérifié ici avec les VRAIS chemins surveillés, en lecture
    seule, sans jamais rien y écrire ; ne fait rien s'ils sont absents
    (ex. copie propre du crochet pre-push)."""
    for path in _REAL_FILES_TO_GUARD.values():
        avant = _real_file_fingerprint_for_guard(path)
        apres = _real_file_fingerprint_for_guard(path)
        assert avant == apres
