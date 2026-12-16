"""
nicsoft/tests/test_issue424_pedagogique_headers.py — AlChess

Issue #424, point 4 : le mode pédagogique transmet désormais au navigateur
des en-têtes PGN pour l'écran d'analyse (Event/Site/Date/cote du moteur)
— jamais inventés pour le joueur humain. Même patron minimal que
test_pedagogique_nulle.py : objet SimpleNamespace portant seulement les
attributs lus par la méthode testée, aucun thread/moteur/échiquier réel.
"""
import re
from types import SimpleNamespace

import pytest

import nicsoft.modes.pedagogique.pedagogique as pedagogique
from nicsoft.modes.pedagogique.pedagogique import Game


def _fake_game(playing_white=True, player_name="Alain", engine_elo=1500, engine_name="Stockfish"):
    game = SimpleNamespace()
    game.player_name  = player_name
    game.engine_elo   = engine_elo
    game.playing_white = playing_white
    game.engine       = SimpleNamespace(engine_name=engine_name)
    return game


def test_headers_joueur_humain_aux_blancs_cote_moteur_sur_les_noirs():
    game = _fake_game(playing_white=True, engine_elo=1600)
    headers = Game._review_pgn_headers(game)
    assert headers["BlackElo"] == "1600"
    assert "WhiteElo" not in headers  # jamais une cote inventée pour l'humain


def test_headers_joueur_humain_aux_noirs_cote_moteur_sur_les_blancs():
    game = _fake_game(playing_white=False, engine_elo=1200)
    headers = Game._review_pgn_headers(game)
    assert headers["WhiteElo"] == "1200"
    assert "BlackElo" not in headers


def test_headers_event_et_site_toujours_connus():
    game = _fake_game(player_name="Alain", engine_name="Rodent IV")
    headers = Game._review_pgn_headers(game)
    assert "Alain" in headers["Event"]
    assert "Rodent IV" in headers["Event"]
    assert headers["Site"] == "Chessnut Air"


def test_date_au_format_pgn_pur_sans_heure():
    game = _fake_game()
    headers = Game._review_pgn_headers(game)
    assert re.fullmatch(r"\d{4}\.\d{2}\.\d{2}", headers["Date"])
