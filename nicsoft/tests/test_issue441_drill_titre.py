"""
nicsoft/tests/test_issue441_drill_titre.py — AlChess

Issue #441, point 1 : titre d'un Drill multi-lignes.

Avant le fix, `_run_drill` (nicsoft/core/game_manager_modes/exercices.py)
envoyait au client un objet "ouverture" sans champ "eco" du tout — app.js
affichait alors littéralement "undefined — Drill (N lignes)" (`o.eco` vaut
`undefined` en JS). Le fix ajoute des champs structurés ("drill_lignes",
"drill_groupe") que le client utilise pour construire un titre traduit,
avec le nom du groupe/ouverture quand toutes les lignes sélectionnées en
viennent (`drill_groupe_unique`, nicsoft/modes/exercices/exercices.py).

Ce test vérifie, sans interface ni matériel :
1. `drill_groupe_unique` : un seul groupe → son nom ; plusieurs groupes → None.
2. `drill_groupe_unique` : groupe au nom vide (pas de PGN "Event") → None,
   jamais une chaîne vide (qui redonnerait un titre "— Drill (N lignes)").
3. `_run_drill` envoie bien "drill_lignes"/"drill_groupe" dans l'évènement
   "exercice_init" (cas "un seul groupe" et "deux groupes").
"""
import queue

from nicsoft.modes.exercices.exercices import drill_groupe_unique


def test_groupe_unique_toutes_lignes_meme_nom():
    lignes = [
        {"id": "l1", "nom": "Slave prépa 4.e3"},
        {"id": "l2", "nom": "Slave prépa 4.e3"},
        {"id": "l3", "nom": "Slave prépa 4.e3"},
    ]
    assert drill_groupe_unique(lignes) == "Slave prépa 4.e3"


def test_groupe_deux_groupes_distincts_retourne_none():
    lignes = [
        {"id": "l1", "nom": "Slave prépa 4.e3"},
        {"id": "l2", "nom": "Caro-Kann attaque Panov"},
    ]
    assert drill_groupe_unique(lignes) is None


def test_groupe_nom_vide_retourne_none_pas_chaine_vide():
    """Ligne sans [Event] PGN (nom vide) : jamais un "groupe" vide, qui
    redonnerait un titre "— Drill (N lignes)" côté client."""
    lignes = [{"id": "l1", "nom": ""}, {"id": "l2", "nom": ""}]
    assert drill_groupe_unique(lignes) is None


def test_groupe_liste_vide_retourne_none():
    assert drill_groupe_unique([]) is None


# ── Vérification du câblage _run_drill → évènement exercice_init ────────────

class _StopApresExerciceInit(Exception):
    """Lève volontairement une erreur juste après exercice_init, avant la
    construction de DrillSession (USB/moteur, hors périmètre de ce test —
    déjà couverts par test_exercices_book_missing.py)."""


class _RecordingBackend:
    """Backend de test minimal — capture tous les send_event() (même
    procédé que test_exercices_book_missing.py) ; implémente aussi les
    appels faits par _run_drill en dehors de send_event (set_app_state,
    set_virtual_board, (get/set)_raw_app_state)."""

    def __init__(self):
        self.events = []
        self.action_queue = queue.Queue()
        self._app_state = "menu"

    def send_event(self, event_type, data):
        self.events.append((event_type, data))

    def get_action(self, timeout=0.0):
        try:
            return self.action_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def set_app_state(self, state, data=None):
        self._app_state = state

    def get_app_state(self):
        return self._app_state

    def set_raw_app_state(self, state):
        self._app_state = state

    def set_virtual_board(self, vb):
        pass


class _FakeBoard:
    """Double minimal de l'échiquier renvoyé par create_board — seuls
    turn_off_all_leds/disconnect sont appelés (nettoyage de `finally`)."""

    def turn_off_all_leds(self):
        pass

    def disconnect(self):
        pass


def _exercice_init_payload(monkeypatch, tmp_path, lignes):
    """Lance _run_drill(...) jusqu'à l'émission de exercice_init et retourne
    son payload. Depuis l'issue #499, _run_drill construit le vrai
    DrillSession et tire sa 1re ligne (prime_first_line) AVANT d'émettre
    "exercice_init" — le point de coupure (_StopApresExerciceInit) est donc
    désormais DrillSession.run(), appelée APRÈS cet envoi, jamais le
    constructeur lui-même. Stats et moteur isolés (tmp_path/moteur factice en
    échec) pour qu'aucune trace ni aucun vrai process ne touche le dossier
    réel d'Alain pendant ce tirage bien réel."""
    import nicsoft.core.game_manager_modes.exercices as drill_mod
    import nicsoft.modes.exercices.exercices as exercices_mod
    import nicsoft.engine.engine_manager as engine_mgr_mod
    from nicsoft.modes.exercices import stats as ex_stats
    from nicsoft.core import ihm_port

    monkeypatch.setattr(exercices_mod, "get_mes_lignes", lambda: lignes)
    monkeypatch.setattr(ex_stats, "STATS_JSON", tmp_path / "mes_lignes_stats.json")
    monkeypatch.setattr(drill_mod, "DATA_DIR", tmp_path)

    def _pas_de_moteur_en_test(*a, **k):
        raise RuntimeError("pas de moteur en test")

    monkeypatch.setattr(engine_mgr_mod, "find_stockfish", lambda: None)
    monkeypatch.setattr(engine_mgr_mod, "EngineManager", _pas_de_moteur_en_test)

    backend = _RecordingBackend()
    monkeypatch.setattr(ihm_port, "_backend", backend)
    monkeypatch.setattr(drill_mod, "create_board", lambda *a, **k: _FakeBoard())
    monkeypatch.setattr(drill_mod, "get_virtual_mode", lambda: True)

    def _raise_stop(self):
        raise _StopApresExerciceInit()

    monkeypatch.setattr(exercices_mod.DrillSession, "run", _raise_stop)

    drill_mod._exercice_running = False
    ligne_ids = [l["id"] for l in lignes]
    drill_mod._run_drill({"ligne_ids": ligne_ids, "human_color": "black"})

    event_types = [e for e, _ in backend.events]
    assert "exercice_init" in event_types
    _, data = next(e for e in backend.events if e[0] == "exercice_init")
    return data


def test_run_drill_envoie_drill_lignes_et_groupe_unique(monkeypatch, tmp_path):
    """Groupe unique (une seule ouverture, plusieurs lignes) : l'évènement
    exercice_init envoyé au client porte drill_groupe = nom du groupe."""
    lignes = [
        {"id": "l1", "nom": "Slave prépa 4.e3", "init": [], "line": [], "camp_suggere": "black"},
        {"id": "l2", "nom": "Slave prépa 4.e3", "init": [], "line": [], "camp_suggere": "black"},
    ]
    data = _exercice_init_payload(monkeypatch, tmp_path, lignes)
    assert data["ouverture"]["drill_lignes"] == 2
    assert data["ouverture"]["drill_groupe"] == "Slave prépa 4.e3"


def test_run_drill_deux_groupes_drill_groupe_none(monkeypatch, tmp_path):
    """Deux ouvertures différentes dans la sélection : drill_groupe = None,
    le client retombe alors sur le titre générique "Drill (N lignes)"."""
    lignes = [
        {"id": "l1", "nom": "Slave prépa 4.e3", "init": [], "line": [], "camp_suggere": "black"},
        {"id": "l2", "nom": "Caro-Kann attaque Panov", "init": [], "line": [], "camp_suggere": "black"},
    ]
    data = _exercice_init_payload(monkeypatch, tmp_path, lignes)
    assert data["ouverture"]["drill_lignes"] == 2
    assert data["ouverture"]["drill_groupe"] is None
