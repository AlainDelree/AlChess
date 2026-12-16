"""
nicsoft/tests/test_issue423_engine_options.py — AlChess

Issue #423, point 3 : réglages Threads/Hash de l'instance moteur de
l'analyse après partie — jamais du moteur de jeu. Threads = nombre de
cœurs logiques moins un (minimum 1) ; Hash = 256 Mo, porté à 512 si au
moins 8 Go de mémoire sont disponibles. Envoyés seulement si le moteur les
supporte (Stockfish) ; rien envoyé à un moteur qui ne les a pas (Maia,
Rodent). Aucun vrai process moteur ici : `chess.engine.SimpleEngine.
popen_uci` est remplacé par un faux moteur minimal.
"""

import os

import chess.engine
import pytest

import nicsoft.engine.uci_engine as uci_engine_module
import nicsoft.platform_utils as platform_utils
from nicsoft.engine.uci_engine import (
    ANALYSIS_HASH_MB_DEFAUT,
    ANALYSIS_HASH_MB_LARGE,
    EngineManager,
    analysis_engine_options,
)


# ── analysis_engine_options() : calcul Threads/Hash ────────────────────────

def test_threads_egale_coeurs_moins_un(monkeypatch):
    monkeypatch.setattr(os, "cpu_count", lambda: 8)
    monkeypatch.setattr(uci_engine_module, "available_memory_bytes", lambda: None)
    options = analysis_engine_options()
    assert options["Threads"] == 7


def test_threads_minimum_1_meme_sur_1_seul_coeur(monkeypatch):
    monkeypatch.setattr(os, "cpu_count", lambda: 1)
    monkeypatch.setattr(uci_engine_module, "available_memory_bytes", lambda: None)
    assert analysis_engine_options()["Threads"] == 1


def test_hash_256_par_defaut_si_memoire_inconnue_ou_faible(monkeypatch):
    monkeypatch.setattr(os, "cpu_count", lambda: 4)
    monkeypatch.setattr(uci_engine_module, "available_memory_bytes", lambda: None)
    assert analysis_engine_options()["Hash"] == ANALYSIS_HASH_MB_DEFAUT

    monkeypatch.setattr(uci_engine_module, "available_memory_bytes", lambda: 4 * 1024 ** 3)
    assert analysis_engine_options()["Hash"] == ANALYSIS_HASH_MB_DEFAUT


def test_hash_512_si_au_moins_8_go_disponibles(monkeypatch):
    monkeypatch.setattr(os, "cpu_count", lambda: 4)
    monkeypatch.setattr(uci_engine_module, "available_memory_bytes", lambda: 8 * 1024 ** 3)
    assert analysis_engine_options()["Hash"] == ANALYSIS_HASH_MB_LARGE

    monkeypatch.setattr(uci_engine_module, "available_memory_bytes", lambda: 16 * 1024 ** 3)
    assert analysis_engine_options()["Hash"] == ANALYSIS_HASH_MB_LARGE


# ── platform_utils.available_memory_bytes() : lecture /proc/meminfo ───────

def test_available_memory_bytes_lit_memavailable(tmp_path):
    meminfo = tmp_path / "meminfo"
    meminfo.write_text(
        "MemTotal:       16384000 kB\nMemFree:         1000000 kB\n"
        "MemAvailable:    8388608 kB\nBuffers:          200000 kB\n",
        encoding="utf-8",
    )
    valeur = platform_utils.available_memory_bytes(meminfo_path=str(meminfo))
    assert valeur == 8388608 * 1024


def test_available_memory_bytes_fichier_absent_renvoie_none(tmp_path):
    chemin = tmp_path / "n_existe_pas"
    assert platform_utils.available_memory_bytes(meminfo_path=str(chemin)) is None


# ── EngineManager : Threads/Hash seulement si le moteur les supporte ──────

class _FakeUciEngine:
    """Remplace chess.engine.SimpleEngine — jamais de vrai process moteur.
    `options` ne contient que ce que le vrai moteur sous-jacent
    déclarerait (Threads/Hash pour Stockfish, absents pour Maia/Rodent)."""

    def __init__(self, option_names):
        self.options = {name: None for name in option_names}
        self.id = {"name": "Faux moteur"}
        self.configure_calls = []

    def configure(self, options):
        self.configure_calls.append(dict(options))

    def quit(self):
        pass


def _patch_popen_uci(monkeypatch, engines_by_call):
    """`engines_by_call` : liste d'instances renvoyées dans l'ordre à
    chaque appel de popen_uci (EngineManager en crée deux : _engine_play
    puis _engine_eval)."""
    it = iter(engines_by_call)
    monkeypatch.setattr(chess.engine.SimpleEngine, "popen_uci", staticmethod(lambda path: next(it)))


def test_options_envoyees_uniquement_a_engine_eval_jamais_engine_play(monkeypatch):
    play = _FakeUciEngine(["UCI_LimitStrength", "UCI_Elo", "Threads", "Hash"])
    ev = _FakeUciEngine(["UCI_LimitStrength", "UCI_Elo", "Threads", "Hash"])
    _patch_popen_uci(monkeypatch, [play, ev])

    EngineManager("stockfish-factice", engine_options={"Threads": 3, "Hash": 256})

    assert play.configure_calls == [
        {"UCI_LimitStrength": True, "UCI_Elo": 1500},
    ]
    assert {"Threads": 3, "Hash": 256} in ev.configure_calls


def test_options_non_supportees_ne_sont_jamais_envoyees_type_maia_rodent(monkeypatch):
    # Un moteur sans "Threads"/"Hash" déclarés (comme lc0/Rodent) ne doit
    # recevoir AUCUNE tentative de configuration de ces options.
    play = _FakeUciEngine([])
    ev = _FakeUciEngine([])
    _patch_popen_uci(monkeypatch, [play, ev])

    EngineManager("moteur-sans-options", engine_options={"Threads": 3, "Hash": 256})

    assert all("Threads" not in call and "Hash" not in call for call in ev.configure_calls)
    assert all("Threads" not in call and "Hash" not in call for call in play.configure_calls)


def test_une_seule_option_supportee_est_envoyee_seule(monkeypatch):
    play = _FakeUciEngine(["Threads"])
    ev = _FakeUciEngine(["Threads"])   # Hash absent, Threads présent
    _patch_popen_uci(monkeypatch, [play, ev])

    EngineManager("moteur-partiel", engine_options={"Threads": 5, "Hash": 512})

    assert {"Threads": 5} in ev.configure_calls
    assert all("Hash" not in call for call in ev.configure_calls)


def test_sans_engine_options_aucun_changement_de_comportement(monkeypatch):
    """Appelant existant (labo, pédagogique) qui ne passe pas
    engine_options : comportement strictement inchangé, jamais de
    configure({"Threads"/"Hash"}) envoyé."""
    play = _FakeUciEngine(["Threads", "Hash"])
    ev = _FakeUciEngine(["Threads", "Hash"])
    _patch_popen_uci(monkeypatch, [play, ev])

    EngineManager("stockfish-factice")

    assert all("Threads" not in call and "Hash" not in call for call in ev.configure_calls)
    assert all("Threads" not in call and "Hash" not in call for call in play.configure_calls)
