"""
nicsoft/tests/test_issue408_retrans_rename_copy.py — AlChess

Issue #408 : plus de noms/événement aléatoires au lancement d'une
retranscription, et nouveau renommage du fichier PGN depuis l'écran de fin
(#406) — `rename_file()` (nicsoft/modes/retranscription/retranscription.py).

Couvre : renommage réussi (accents/espaces conservés), nom invalide (vide
après nettoyage), nom déjà existant (suffixe numérique), extension .pgn
ajoutée si absente, chemin source hors GAMES_DIR refusé, fichier source
absent refusé, nom identique au nom actuel traité comme un succès sans
opération.
"""
import pathlib

from nicsoft.modes.retranscription.retranscription import rename_file, _sanitize_filename


def _make_source(games_dir: pathlib.Path, name: str = "Blancs_vs_Noirs_1.pgn") -> pathlib.Path:
    games_dir.mkdir(parents=True, exist_ok=True)
    path = games_dir / name
    path.write_text("[Event \"?\"]\n\n*\n", encoding="utf-8")
    return path


def test_renommage_reussi_conserve_accents_et_espaces(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    games_dir = tmp_path / "games" / "Transcription"
    monkeypatch.setattr(retr, "GAMES_DIR", games_dir)
    src = _make_source(games_dir)

    result = rename_file(str(src), "Finale Tour et Pions à é ô")

    assert result["ok"] is True
    assert result["fname"] == "Finale Tour et Pions à é ô.pgn"
    assert not src.exists()
    assert pathlib.Path(result["path"]).exists()
    assert pathlib.Path(result["path"]).read_text(encoding="utf-8") == "[Event \"?\"]\n\n*\n"


def test_extension_pgn_ajoutee_si_absente(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    games_dir = tmp_path / "games" / "Transcription"
    monkeypatch.setattr(retr, "GAMES_DIR", games_dir)
    src = _make_source(games_dir)

    result = rename_file(str(src), "SansExtension")
    assert result["ok"] is True
    assert result["fname"] == "SansExtension.pgn"


def test_nom_vide_refuse(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    games_dir = tmp_path / "games" / "Transcription"
    monkeypatch.setattr(retr, "GAMES_DIR", games_dir)
    src = _make_source(games_dir)

    result = rename_file(str(src), "   ")
    assert result["ok"] is False
    assert result["error"] == "empty_name"
    assert src.exists()  # rien n'a été déplacé


def test_nom_uniquement_caracteres_interdits_refuse(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    games_dir = tmp_path / "games" / "Transcription"
    monkeypatch.setattr(retr, "GAMES_DIR", games_dir)
    src = _make_source(games_dir)

    result = rename_file(str(src), "///???***")
    assert result["ok"] is False
    assert result["error"] == "empty_name"


def test_caracteres_interdits_retires_mais_accents_et_espaces_conserves():
    assert _sanitize_filename('Fin"ale/de\\tour:à <l\'étude>') == "Finaledetourà l'étude"
    assert _sanitize_filename("  Partie du club  ") == "Partie du club"


def test_nom_deja_existant_recoit_un_suffixe_numerique(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    games_dir = tmp_path / "games" / "Transcription"
    monkeypatch.setattr(retr, "GAMES_DIR", games_dir)
    src = _make_source(games_dir)
    (games_dir / "Finale.pgn").write_text("existant", encoding="utf-8")

    result = rename_file(str(src), "Finale")
    assert result["ok"] is True
    assert result["renamed_suffix"] is True
    assert result["fname"] == "Finale_2.pgn"
    # Le fichier déjà présent n'est jamais écrasé.
    assert (games_dir / "Finale.pgn").read_text(encoding="utf-8") == "existant"


def test_nom_identique_au_nom_actuel_ne_fait_rien(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    games_dir = tmp_path / "games" / "Transcription"
    monkeypatch.setattr(retr, "GAMES_DIR", games_dir)
    src = _make_source(games_dir, "Finale.pgn")

    result = rename_file(str(src), "Finale.pgn")
    assert result["ok"] is True
    assert result["renamed_suffix"] is False
    assert src.exists()


def test_chemin_hors_games_dir_refuse(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    games_dir = tmp_path / "games" / "Transcription"
    monkeypatch.setattr(retr, "GAMES_DIR", games_dir)
    games_dir.mkdir(parents=True, exist_ok=True)
    ailleurs = tmp_path / "ailleurs.pgn"
    ailleurs.write_text("*", encoding="utf-8")

    result = rename_file(str(ailleurs), "Nouveau")
    assert result["ok"] is False
    assert result["error"] == "invalid_path"
    assert ailleurs.exists()


def test_fichier_source_absent_refuse(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    games_dir = tmp_path / "games" / "Transcription"
    monkeypatch.setattr(retr, "GAMES_DIR", games_dir)
    games_dir.mkdir(parents=True, exist_ok=True)

    result = rename_file(str(games_dir / "inexistant.pgn"), "Nouveau")
    assert result["ok"] is False
    assert result["error"] == "source_missing"
