"""
nicsoft/tests/test_issue478_drill_priorite_config.py — AlChess

Issue #478 : les 2 cases « Jouer en priorité les lignes ratées » (#443) et
« Jouer en priorité les lignes jamais jouées » (#449), écran Exercices /
onglet ★ Mes lignes, sont désormais mémorisées CÔTÉ SERVEUR
(data/config.json, drill_prioritize_missed/drill_prioritize_new — même
mécanisme que show_review_arrows/lichess_favorite_cadence) et non plus dans
le localStorage du navigateur, lié à l'adresse complète de la page/port
qui peut changer d'un lancement d'AlChess à l'autre.

Couvre :
  (1) config_manager : défaut décoché pour les 2 réglages, y compris pour
      un fichier config.json existant qui ne les contient pas encore ;
      save_config indépendant (l'un n'efface jamais l'autre, ni aucun
      autre réglage déjà présent).
  (2) game_manager_modes/exercices.py::_exercices_menu_payload() : reprend
      bien les 2 valeurs enregistrées (ou décochées par défaut) à chaque
      (ré)affichage de l'écran Exercices — Python pur, get_ouvertures/
      get_mes_lignes/stats.lignes_summary_map remplacés (aucun accès aux
      vraies données d'Alain).

Le comportement navigateur (case cochée/décochée, combinaison des 2,
transmission dans l'action "start_drill") reste couvert par
test_issue443_drill_priorite_e2e.py / test_issue449_drill_priorite_neuves_e2e.py.

Entièrement sans réseau ni matériel, data/config.json redirigé vers un
fichier temporaire (jamais le vrai fichier d'Alain, même fixture que #454).
"""
import pytest

from nicsoft.core import config_manager as cm
from nicsoft.core.game_manager_modes import exercices as ex_mod
import nicsoft.modes.exercices.exercices as exercices_impl
from nicsoft.modes.exercices import stats as ex_stats


@pytest.fixture
def isolated_config(tmp_path, monkeypatch):
    """Redirige config.json vers un fichier temporaire — jamais la vraie
    data/config.json d'Alain pendant les tests (même fixture que #454)."""
    cfg_file = tmp_path / "config.json"
    monkeypatch.setattr(cm, "CONFIG_FILE", cfg_file)
    return cfg_file


@pytest.fixture
def sans_ouvertures_ni_lignes(monkeypatch):
    """Neutralise get_ouvertures/get_mes_lignes/lignes_summary_map pour
    isoler _exercices_menu_payload() — jamais le vrai catalogue ni le vrai
    mes_lignes.json/mes_lignes_stats.json d'Alain, hors propos ici."""
    monkeypatch.setattr(exercices_impl, "get_ouvertures", lambda: [])
    monkeypatch.setattr(exercices_impl, "get_mes_lignes", lambda: [])
    monkeypatch.setattr(ex_stats, "lignes_summary_map", lambda lignes: {})


# ── config_manager : valeurs par défaut ─────────────────────────────────────

def test_default_config_drill_priorite_decochees():
    assert cm.DEFAULT_CONFIG["drill_prioritize_missed"] is False
    assert cm.DEFAULT_CONFIG["drill_prioritize_new"] is False


def test_config_existant_sans_les_2_reglages_donne_decochees(isolated_config):
    isolated_config.write_text('{"show_review_arrows": false}', encoding="utf-8")
    cfg = cm.load_config()
    assert cfg["drill_prioritize_missed"] is False
    assert cfg["drill_prioritize_new"] is False
    assert cfg["show_review_arrows"] is False  # le réglage déjà présent n'est pas touché


# ── config_manager : enregistrement indépendant ─────────────────────────────

def test_save_config_drill_priorite_independant_et_sans_effacer_les_autres(isolated_config):
    cm.save_config({"show_review_arrows": False, "lichess_favorite_cadence": "60+0"})

    cm.save_config({"drill_prioritize_missed": True})
    cfg = cm.load_config()
    assert cfg["drill_prioritize_missed"] is True
    assert cfg["drill_prioritize_new"] is False  # l'autre case n'a pas bougé
    assert cfg["show_review_arrows"] is False  # réglage déjà présent préservé
    assert cfg["lichess_favorite_cadence"] == "60+0"

    cm.save_config({"drill_prioritize_new": True})
    cfg = cm.load_config()
    assert cfg["drill_prioritize_missed"] is True  # pas écrasé par l'enregistrement de l'autre case
    assert cfg["drill_prioritize_new"] is True

    cm.save_config({"drill_prioritize_missed": False})
    cfg = cm.load_config()
    assert cfg["drill_prioritize_missed"] is False
    assert cfg["drill_prioritize_new"] is True  # toujours indépendante


# ── _exercices_menu_payload() ────────────────────────────────────────────────

def test_payload_reprend_les_2_reglages_enregistres(isolated_config, sans_ouvertures_ni_lignes):
    cm.save_config({"drill_prioritize_missed": True, "drill_prioritize_new": False})
    payload = ex_mod._exercices_menu_payload()
    assert payload["drill_prioritize_missed"] is True
    assert payload["drill_prioritize_new"] is False


def test_payload_decochees_par_defaut_sans_config(isolated_config, sans_ouvertures_ni_lignes):
    payload = ex_mod._exercices_menu_payload()
    assert payload["drill_prioritize_missed"] is False
    assert payload["drill_prioritize_new"] is False


def test_payload_les_2_cochees_ensemble(isolated_config, sans_ouvertures_ni_lignes):
    cm.save_config({"drill_prioritize_missed": True, "drill_prioritize_new": True})
    payload = ex_mod._exercices_menu_payload()
    assert payload["drill_prioritize_missed"] is True
    assert payload["drill_prioritize_new"] is True
