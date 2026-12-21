"""
nicsoft/tests/test_issue458_finale_engine_options.py — AlChess (issue #458)

Socle du mode Finales : ce que le futur mode Finales (pas encore branché,
aucun écran) obtiendra d'engine_manager — un coup à PLEINE FORCE qui
utilise les tables Syzygy (option UCI SyzygyPath, `finale_engine_options()`
dans nicsoft/engine/uci_engine.py) et la réutilisation de
`EngineManager.get_multipv()`/`evaluate()` déjà existants pour les N
meilleurs coups et le WDL — jamais un vrai process moteur ici (même faux
moteur minimal que test_issue423_engine_options.py).

Vérifie aussi la non-régression explicitement exigée par l'issue : le
moteur bridé des parties pédagogiques (`_engine_play`, Elo limité) ne
reçoit JAMAIS SyzygyPath, et un appelant existant qui ne passe pas
`engine_options` n'a toujours aucune option envoyée (Maia/Rodent intacts,
déjà couvert par test_issue423_engine_options.py — ce fichier ajoute
seulement SyzygyPath aux garanties déjà en place).
"""

import chess
import chess.engine
import pytest

import nicsoft.engine.uci_engine as uci_engine_module
from nicsoft.engine.uci_engine import EngineManager, finale_engine_options


class _FakeUciEngine:
    """Remplace chess.engine.SimpleEngine — jamais de vrai process moteur."""

    def __init__(self, option_names, move_uci="e2e4"):
        self.options = {name: None for name in option_names}
        self.id = {"name": "Faux moteur"}
        self.configure_calls = []
        self._move_uci = move_uci

    def configure(self, options):
        self.configure_calls.append(dict(options))

    def play(self, board, limit):
        return chess.engine.PlayResult(chess.Move.from_uci(self._move_uci), None)

    def quit(self):
        pass


def _patch_popen_uci(monkeypatch, engines_by_call):
    it = iter(engines_by_call)
    monkeypatch.setattr(chess.engine.SimpleEngine, "popen_uci", staticmethod(lambda path: next(it)))


# ── finale_engine_options() : SyzygyPath seulement si le dossier existe ───

def test_syzygy_path_absent_aucune_option_ajoutee_warning_journalise(monkeypatch, tmp_path, caplog):
    monkeypatch.setattr(uci_engine_module, "SYZYGY_PATH", tmp_path / "n_existe_pas")
    monkeypatch.setattr(uci_engine_module.os, "cpu_count", lambda: 4)
    monkeypatch.setattr(uci_engine_module, "available_memory_bytes", lambda: None)
    with caplog.at_level("WARNING"):
        options = finale_engine_options()
    assert "SyzygyPath" not in options
    assert any("Syzygy" in rec.message for rec in caplog.records)


def test_syzygy_path_dossier_vide_aucune_option_ajoutee(monkeypatch, tmp_path):
    # Dossier dédié et vide — tmp_path lui-même n'est pas garanti vide
    # (conftest.py y crée déjà des sous-dossiers d'isolation pour tous les
    # tests, voir docs/contexte/architecture.md).
    dossier_vide = tmp_path / "syzygy_vide"
    dossier_vide.mkdir()
    monkeypatch.setattr(uci_engine_module, "SYZYGY_PATH", dossier_vide)
    monkeypatch.setattr(uci_engine_module.os, "cpu_count", lambda: 4)
    monkeypatch.setattr(uci_engine_module, "available_memory_bytes", lambda: None)
    options = finale_engine_options()
    assert "SyzygyPath" not in options


def test_syzygy_path_present_et_non_vide_est_ajoutee(monkeypatch, tmp_path):
    (tmp_path / "KQvK.rtbw").write_bytes(b"\x00")
    monkeypatch.setattr(uci_engine_module, "SYZYGY_PATH", tmp_path)
    monkeypatch.setattr(uci_engine_module.os, "cpu_count", lambda: 4)
    monkeypatch.setattr(uci_engine_module, "available_memory_bytes", lambda: None)
    options = finale_engine_options()
    assert options["SyzygyPath"] == str(tmp_path)
    # Threads/Hash toujours présents (même calcul qu'analysis_engine_options).
    assert "Threads" in options and "Hash" in options


def test_jamais_d_exception_meme_si_le_dossier_est_illisible(monkeypatch):
    class _CheminQuiExplose:
        def is_dir(self):
            raise OSError("permission refusée (simulée)")

    monkeypatch.setattr(uci_engine_module, "SYZYGY_PATH", _CheminQuiExplose())
    monkeypatch.setattr(uci_engine_module.os, "cpu_count", lambda: 4)
    monkeypatch.setattr(uci_engine_module, "available_memory_bytes", lambda: None)
    options = finale_engine_options()  # ne doit jamais lever
    assert "SyzygyPath" not in options


# ── SyzygyPath/Threads/Hash : jamais sur le moteur de jeu bridé ─────────

def test_syzygy_path_jamais_envoyee_a_engine_play(monkeypatch, tmp_path):
    (tmp_path / "KQvK.rtbw").write_bytes(b"\x00")
    monkeypatch.setattr(uci_engine_module, "SYZYGY_PATH", tmp_path)
    monkeypatch.setattr(uci_engine_module.os, "cpu_count", lambda: 4)
    monkeypatch.setattr(uci_engine_module, "available_memory_bytes", lambda: None)
    options = finale_engine_options()

    play = _FakeUciEngine(["UCI_LimitStrength", "UCI_Elo", "SyzygyPath", "Threads", "Hash"])
    ev = _FakeUciEngine(["UCI_LimitStrength", "UCI_Elo", "SyzygyPath", "Threads", "Hash"])
    _patch_popen_uci(monkeypatch, [play, ev])

    EngineManager("stockfish-factice", engine_options=options)

    assert all("SyzygyPath" not in call for call in play.configure_calls), (
        "SyzygyPath ne doit jamais atteindre le moteur de jeu bridé (Elo) — "
        "comportement des autres modes inchangé (issue #458)"
    )
    assert any("SyzygyPath" in call for call in ev.configure_calls)


def test_moteur_sans_option_syzygypath_ne_recoit_rien_maia_rodent(monkeypatch, tmp_path):
    """Un moteur qui ne déclare pas SyzygyPath (comme Maia/Rodent) ne doit
    jamais recevoir de tentative de configuration — même garantie
    générique que test_issue423 pour Threads/Hash."""
    (tmp_path / "KQvK.rtbw").write_bytes(b"\x00")
    monkeypatch.setattr(uci_engine_module, "SYZYGY_PATH", tmp_path)
    monkeypatch.setattr(uci_engine_module.os, "cpu_count", lambda: 4)
    monkeypatch.setattr(uci_engine_module, "available_memory_bytes", lambda: None)
    options = finale_engine_options()

    play = _FakeUciEngine([])
    ev = _FakeUciEngine([])
    _patch_popen_uci(monkeypatch, [play, ev])

    EngineManager("moteur-sans-options", engine_options=options)

    assert all("SyzygyPath" not in call for call in ev.configure_calls)
    assert all("SyzygyPath" not in call for call in play.configure_calls)


def test_sans_engine_options_aucune_option_syzygy_envoyee(monkeypatch):
    """Appelant existant (labo, pédagogique) qui ne passe pas
    engine_options : comportement strictement inchangé."""
    play = _FakeUciEngine(["SyzygyPath"])
    ev = _FakeUciEngine(["SyzygyPath"])
    _patch_popen_uci(monkeypatch, [play, ev])

    EngineManager("stockfish-factice")

    assert all("SyzygyPath" not in call for call in ev.configure_calls)
    assert all("SyzygyPath" not in call for call in play.configure_calls)


# ── get_move_full_strength() : coup pleine force via _engine_eval ───────

def test_get_move_full_strength_utilise_engine_eval_jamais_engine_play(monkeypatch):
    play = _FakeUciEngine(["UCI_LimitStrength", "UCI_Elo"], move_uci="a2a3")
    ev = _FakeUciEngine([], move_uci="e2e4")
    _patch_popen_uci(monkeypatch, [play, ev])

    manager = EngineManager("stockfish-factice")
    move = manager.get_move_full_strength(chess.Board())
    assert move == chess.Move.from_uci("e2e4")


def test_get_move_full_strength_none_si_engine_eval_absent(monkeypatch):
    play = _FakeUciEngine([])
    ev = _FakeUciEngine([])
    _patch_popen_uci(monkeypatch, [play, ev])

    manager = EngineManager("stockfish-factice")
    manager._engine_eval = None
    assert manager.get_move_full_strength(chess.Board()) is None


# ── Export depuis engine_manager.py (façade) ────────────────────────────

def test_finale_engine_options_exporte_par_engine_manager():
    import nicsoft.engine.engine_manager as em
    assert em.finale_engine_options is finale_engine_options
