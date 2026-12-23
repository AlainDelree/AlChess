"""
nicsoft/tests/test_issue497_exercices_liste_refresh.py — AlChess

Issue #497 : la liste « ★ Mes lignes » (chiffres de groupe/ligne, repère
🔥) restait périmée après un Drill/exercice ou une remise à zéro, alors que
le bilan « Mes statistiques » (ex-« Mes points faibles ») affichait
toujours les bons chiffres — les deux lisent pourtant le même fichier
(data/mes_lignes_stats.json). Deux causes distinctes, toutes deux côté
serveur :

  (1) retour à la liste (exercice seul OU Drill, ligne terminée OU
      abandonnée) : "exercice_back" faisait passer l'état à "exercices"
      SANS les données de la liste, dans server.py::on_action (état
      "exercice_running") ET dans alchess.py::_handle_menu_action (même
      atype, routé par menu_queue) — le navigateur gardait donc l'ancien
      payload. La fin de session (_run_exercice/_run_drill,
      game_manager_modes/exercices.py) ne rattrapait jamais le coup : son
      propre envoi est gardé par
      `web_server._app_state not in ("menu", "exercices")`, déjà faux
      puisque l'état avait été mis à "exercices" juste avant.
  (2) remise à zéro (totale/groupe/ligne, on_exercice_stats_reset) : seul
      le bilan (exercice_bilan_data) était renvoyé, jamais la liste
      derrière.

Correctif : les 2 points d'entrée "exercice_back" ET
on_exercice_stats_reset appellent désormais
`_exercices_menu_payload()` (SEULE fonction qui construit les données de
la liste, game_manager_modes/exercices.py) et la renvoient avec l'état
"exercices" — jamais de re-calcul dupliqué ailleurs. Au moment où
"exercice_back" est traité, les statistiques de la ligne qui vient de
s'arrêter sont déjà sur disque : fin naturelle d'une ligne,
`_finalize_line_stats()` tourne et sauvegarde AVANT l'écran de fin (donc
avant que l'utilisateur ne puisse cliquer "back") ; abandon, aucune
écriture (#448) — `_exercices_menu_payload()` (qui recharge toujours
depuis le fichier, `ExerciceStats.load()`) est donc fiable à calculer
immédiatement, sans attendre l'arrêt complet du thread exercice.

Entièrement sans navigateur, réseau ni matériel : data/config.json et
mes_lignes_stats.json redirigés vers des fichiers temporaires (jamais les
vrais fichiers d'Alain, mêmes fixtures que #478/#449 :
test_issue478_drill_priorite_config.py / test_issue449_drill_priorite_neuves.py).
Le rendu/la conservation de la sélection côté client (JS) sont couverts
par test_issue497_mes_statistiques_e2e.py.
"""
import queue

import pytest

from nicsoft.core import config_manager as cm
import nicsoft.modes.exercices.exercices as exercices_impl
from nicsoft.modes.exercices import stats as ex_stats
import nicsoft.web.alchess as alchess
import nicsoft.web.server as server


@pytest.fixture
def isolated_config(tmp_path, monkeypatch):
    """Redirige config.json vers un fichier temporaire — jamais la vraie
    data/config.json d'Alain pendant les tests (même fixture que #478)."""
    cfg_file = tmp_path / "config.json"
    monkeypatch.setattr(cm, "CONFIG_FILE", cfg_file)
    return cfg_file


@pytest.fixture
def isole_stats(tmp_path, monkeypatch):
    """Redirige STATS_JSON vers un fichier temporaire — jamais le vrai
    fichier de statistiques de l'utilisateur (même fixture que #449)."""
    path = tmp_path / "mes_lignes_stats.json"
    monkeypatch.setattr(ex_stats, "STATS_JSON", path)
    return path


_LIGNE = {
    "id": "l1", "eco": "", "nom": "Groupe test", "desc": "",
    "init": [], "line": ["d2d4", "d7d5"], "camp_suggere": "white",
    "source": "l1.pgn",
}


@pytest.fixture
def une_ligne(monkeypatch):
    """Catalogue/mes_lignes neutralisés sauf une ligne perso connue — jamais
    le vrai catalogue Polyglot ni le vrai mes_lignes.json d'Alain."""
    monkeypatch.setattr(exercices_impl, "get_ouvertures", lambda: [])
    monkeypatch.setattr(exercices_impl, "get_mes_lignes", lambda: [_LIGNE])


# ── server.py::on_action — retour depuis un exercice/Drill en cours ────────

def test_on_action_exercice_back_envoie_la_liste_a_jour(isolated_config, isole_stats, une_ligne, monkeypatch):
    es = ex_stats.ExerciceStats.load()
    es.record_line("l1.pgn", "Groupe test", True, 12)  # ligne déjà jouée : stats à transmettre

    captured = []
    monkeypatch.setattr(server, "set_app_state", lambda state, data=None: captured.append((state, data)))
    monkeypatch.setattr(server, "_app_state", "exercice_running")
    monkeypatch.setattr(server, "action_queue", queue.Queue())

    server.on_action({"type": "exercice_back"})

    assert len(captured) == 1, "set_app_state doit être appelé une seule fois, avec le payload à jour"
    state, data = captured[0]
    assert state == "exercices"
    assert data is not None, "sur l'ancien code, data est None : la liste reste périmée côté navigateur"
    assert data["mes_lignes"] == [_LIGNE]
    assert data["ligne_stats"]["l1.pgn"]["played"] == 1
    assert data["ligne_stats"]["l1.pgn"]["flawless"] == 1
    # Le thread exercice reçoit toujours l'action pour s'arrêter proprement.
    assert server.action_queue.get_nowait() == {"type": "exercice_back"}


def test_on_action_exercice_back_hors_exercice_running_route_vers_menu_queue(
    isolated_config, isole_stats, une_ligne, monkeypatch,
):
    """Hors session active, "exercice_back" suit le routage générique
    (menu_queue) — comportement inchangé, pas de court-circuit introduit
    par le correctif du cas exercice_running ci-dessus."""
    captured_state = []
    monkeypatch.setattr(server, "set_app_state", lambda state, data=None: captured_state.append((state, data)))
    monkeypatch.setattr(server, "_app_state", "menu")
    monkeypatch.setattr(server, "action_queue", queue.Queue())
    monkeypatch.setattr(server, "menu_queue", queue.Queue())

    server.on_action({"type": "exercice_back"})

    assert captured_state == []
    assert server.menu_queue.get_nowait() == {"type": "exercice_back"}
    assert server.action_queue.empty()


# ── alchess.py::_handle_menu_action — même action, routée par menu_queue ───

def test_handle_menu_action_exercice_back_envoie_la_liste_a_jour(
    isolated_config, isole_stats, une_ligne, monkeypatch,
):
    es = ex_stats.ExerciceStats.load()
    es.record_line("l1.pgn", "Groupe test", True, 12)

    captured_state = []
    captured_events = []
    monkeypatch.setattr(alchess, "set_app_state", lambda state, data=None: captured_state.append((state, data)))
    monkeypatch.setattr(alchess, "send_event", lambda event, data: captured_events.append((event, data)))

    alchess._handle_menu_action({"type": "exercice_back"})

    assert len(captured_state) == 1
    state, data = captured_state[0]
    assert state == "exercices"
    assert data is not None
    assert data["ligne_stats"]["l1.pgn"]["played"] == 1
    assert ("exercice_back", {}) in captured_events


# ── server.py::on_exercice_stats_reset — rafraîchit aussi la liste ─────────

def test_reset_total_rafraichit_la_liste_derriere_le_bilan(isolated_config, isole_stats, une_ligne, monkeypatch):
    es = ex_stats.ExerciceStats.load()
    es.record_line("l1.pgn", "Groupe test", True, 12)

    captured_emit = []
    captured_state = []
    monkeypatch.setattr(server, "emit", lambda event, data: captured_emit.append((event, data)))
    monkeypatch.setattr(server, "set_app_state", lambda state, data=None: captured_state.append((state, data)))
    monkeypatch.setattr(server, "_app_state", "exercices")

    server.on_exercice_stats_reset({"scope": "all", "locale": "fr"})

    # Le bilan (exercice_bilan_data) est toujours renvoyé en premier, inchangé (#442/#448).
    assert captured_emit[0][0] == "exercice_bilan_data"

    # Et désormais la liste derrière lui, à jour (issue #497).
    assert len(captured_state) == 1, "sur l'ancien code, la liste n'est jamais rafraîchie après une remise à zéro"
    state, data = captured_state[0]
    assert state == "exercices"
    assert "l1.pgn" not in data["ligne_stats"]  # remise à zéro totale : plus "jouée" sur la période


def test_reset_groupe_rafraichit_la_liste_avec_les_bons_chiffres(isolated_config, isole_stats, monkeypatch):
    ligne_a = {**_LIGNE, "id": "a1", "nom": "Groupe A", "source": "a1.pgn"}
    ligne_b = {**_LIGNE, "id": "b1", "nom": "Groupe B", "source": "b1.pgn"}
    monkeypatch.setattr(exercices_impl, "get_ouvertures", lambda: [])
    monkeypatch.setattr(exercices_impl, "get_mes_lignes", lambda: [ligne_a, ligne_b])

    es = ex_stats.ExerciceStats.load()
    es.record_line("a1.pgn", "Groupe A", True, 10)
    es.record_line("b1.pgn", "Groupe B", True, 10)

    monkeypatch.setattr(server, "emit", lambda event, data: None)
    captured_state = []
    monkeypatch.setattr(server, "set_app_state", lambda state, data=None: captured_state.append((state, data)))
    monkeypatch.setattr(server, "_app_state", "exercices")

    server.on_exercice_stats_reset({"scope": "group", "groupe": "Groupe A", "locale": "fr"})

    assert len(captured_state) == 1
    _, data = captured_state[0]
    assert "a1.pgn" not in data["ligne_stats"]       # remis à zéro
    assert data["ligne_stats"]["b1.pgn"]["played"] == 1  # jamais touché par la remise à zéro du groupe A


def test_reset_ligne_rafraichit_la_liste_avec_les_bons_chiffres(isolated_config, isole_stats, une_ligne, monkeypatch):
    es = ex_stats.ExerciceStats.load()
    es.record_line("l1.pgn", "Groupe test", True, 12)

    monkeypatch.setattr(server, "emit", lambda event, data: None)
    captured_state = []
    monkeypatch.setattr(server, "set_app_state", lambda state, data=None: captured_state.append((state, data)))
    monkeypatch.setattr(server, "_app_state", "exercices")

    server.on_exercice_stats_reset({"scope": "line", "source": "l1.pgn", "locale": "fr"})

    assert len(captured_state) == 1
    _, data = captured_state[0]
    assert "l1.pgn" not in data["ligne_stats"]


def test_reset_ne_force_jamais_l_etat_si_deja_ailleurs(isolated_config, isole_stats, une_ligne, monkeypatch):
    """Course rare : l'utilisateur a déjà quitté l'écran Exercices avant que
    le serveur ne traite la remise à zéro — jamais le forcer en arrière
    depuis un autre écran."""
    monkeypatch.setattr(server, "emit", lambda event, data: None)
    captured_state = []
    monkeypatch.setattr(server, "set_app_state", lambda state, data=None: captured_state.append((state, data)))
    monkeypatch.setattr(server, "_app_state", "menu")

    server.on_exercice_stats_reset({"scope": "all", "locale": "fr"})

    assert captured_state == []
