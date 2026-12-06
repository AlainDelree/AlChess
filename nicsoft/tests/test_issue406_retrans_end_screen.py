"""
nicsoft/tests/test_issue406_retrans_end_screen.py — AlChess

Issue #406 : à la fin d'une retranscription (mat/pat/nulle/fin choisie), le
serveur ne doit plus se contenter de sauvegarder puis revenir au menu — il
doit fournir à l'écran de fin (résultat, fichier créé, actions) tout ce dont
le frontend a besoin, dans l'évènement "retranscription_saved" : le PGN
EXACT tel qu'écrit sur disque (pour "Ouvrir dans l'analyse", sans jamais le
reconstruire côté client), le nom de fichier et le dossier lisible, et les
champs de la partie/ligne (pour "Nouvelle retranscription").

Le format/contenu du PGN produit (`_build_pgn`/`export_partie`/
`export_exercice`) ne doit pas changer (contrainte de l'issue) : verrouillé
ici par une comparaison littérale pour une suite de coups fixe.
"""
import pathlib

from nicsoft.modes.retranscription.retranscription import (
    _build_pgn, _display_dir, export_partie, run_retranscription,
)


# ── PGN inchangé (comparaison littérale pour une même suite de coups) ──────

def test_build_pgn_sortie_litterale_inchangee():
    pgn = _build_pgn(
        ["e2e4", "e7e5", "g1f3"],
        {"Event": "Club", "Date": "2026.12.07", "White": "Alice", "Black": "Bob", "Result": "*"},
    )
    assert pgn == (
        '[Event "Club"]\n[Site "?"]\n[Date "2026.12.07"]\n[Round "?"]\n'
        '[White "Alice"]\n[Black "Bob"]\n[Result "*"]\n\n1. e4 e5 2. Nf3 *\n'
    )


def test_display_dir_relatif_a_app_dir():
    import nicsoft.modes.retranscription.retranscription as retr
    assert _display_dir(retr.APP_DIR / "games" / "Transcription" / "x.pgn") == str(
        pathlib.Path("games") / "Transcription"
    )


def test_display_dir_hors_app_dir_retombe_sur_le_parent():
    # Chemin hors APP_DIR (ex. ALCHESS_DIR surchargé en test) : pas d'échec,
    # simple repli sur le dossier parent tel quel.
    assert _display_dir("/tmp/ailleurs/x.pgn") == str(pathlib.Path("/tmp/ailleurs"))


# ── run_retranscription() de bout en bout, sans socket réel (même motif que
# test_issue401_retranscription_start_fen.py) ───────────────────────────────

def _fake_queues(actions):
    events = []

    def fake_send_event(name, data):
        events.append((name, data))

    it = iter(actions)

    def fake_get_action(timeout=0.2):
        return next(it, None)

    class FakeWebServer:
        _app_state = "retranscription"

    return events, fake_send_event, fake_get_action, FakeWebServer()


def test_retranscription_saved_porte_le_pgn_identique_au_fichier(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, web_server = _fake_queues([
        {"type": "retranscription_end", "result": "0-1", "reason": "checkmate"},
    ])
    run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob",
         "date": "2026.12.07", "event": "Club", "result": "*"},
        send_event, get_action, lambda vb: None, web_server,
    )

    saved = [d for (n, d) in events if n == "retranscription_saved"]
    assert saved, "retranscription_saved jamais envoyé"
    data = saved[0]

    # Le PGN envoyé est EXACTEMENT celui écrit sur disque — jamais reconstruit.
    on_disk = pathlib.Path(data["path"]).read_text(encoding="utf-8")
    assert data["pgn"] == on_disk

    assert data["result"] == "0-1"
    assert data["reason"] == "checkmate"
    assert data["mode"] == "partie"
    assert data["white"] == "Alice"
    assert data["black"] == "Bob"
    assert data["event"] == "Club"
    assert data["date"] == "2026.12.07"
    assert data["fname"] == pathlib.Path(data["path"]).name
    assert data["fname"].endswith(".pgn")
    # GAMES_DIR est monkeypatché hors APP_DIR ici (tmp_path) : _display_dir()
    # retombe donc sur le dossier parent tel quel (voir
    # test_display_dir_hors_app_dir_retombe_sur_le_parent ci-dessus pour le
    # cas nominal, relatif à APP_DIR).
    assert data["dir_display"] == str(pathlib.Path(data["path"]).parent)


def test_retranscription_saved_sans_reason_pour_une_fin_choisie(tmp_path, monkeypatch):
    """Fin décidée par l'utilisateur (bouton, pas une détection automatique
    mat/pat) : aucune "reason" dans le payload, le frontend retombe alors sur
    le libellé du résultat seul (voir _retransEndResultLabel, app.js)."""
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path / "games")

    events, send_event, get_action, web_server = _fake_queues([
        {"type": "retranscription_end", "result": "*"},
    ])
    run_retranscription(
        {"mode": "partie", "white": "Alice", "black": "Bob"},
        send_event, get_action, lambda vb: None, web_server,
    )
    data = next(d for (n, d) in events if n == "retranscription_saved")
    assert data["reason"] is None
    assert data["result"] == "*"


def test_retranscription_saved_mode_exercice_porte_nom_et_camp(tmp_path, monkeypatch):
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "SAVE_PATH", tmp_path / "retranscription_en_cours.json")
    monkeypatch.setattr(retr, "LIGNES_DIR", tmp_path / "mes_lignes")

    events, send_event, get_action, web_server = _fake_queues([
        {"type": "retranscription_end", "result": "1/2-1/2", "reason": "stalemate"},
    ])
    run_retranscription(
        {"mode": "exercice", "nom": "MaLigne", "camp_suggere": "black"},
        send_event, get_action, lambda vb: None, web_server,
    )
    data = next(d for (n, d) in events if n == "retranscription_saved")
    assert data["mode"] == "exercice"
    assert data["nom"] == "MaLigne"
    assert data["camp_suggere"] == "black"
    assert data["reason"] == "stalemate"
    on_disk = pathlib.Path(data["path"]).read_text(encoding="utf-8")
    assert data["pgn"] == on_disk


def test_export_partie_toujours_identique_hors_pipeline_fin(tmp_path, monkeypatch):
    """Garde-fou indépendant du nouvel écran de fin : export_partie() elle-même
    n'a reçu aucune modification de signature ni de contenu."""
    import nicsoft.modes.retranscription.retranscription as retr
    monkeypatch.setattr(retr, "GAMES_DIR", tmp_path)
    path = export_partie(["e2e4", "e7e5"], "Alice", "Bob", "2026.12.07", "Club", "1-0")
    content = pathlib.Path(path).read_text(encoding="utf-8")
    assert content == (
        '[Event "Club"]\n[Site "?"]\n[Date "2026.12.07"]\n[Round "?"]\n'
        '[White "Alice"]\n[Black "Bob"]\n[Result "1-0"]\n\n1. e4 e5 1-0\n'
    )
