"""
nicsoft/tests/test_issue487_finales_aides.py — AlChess (issue #487, étape 3a)

Disposition du panneau de l'écran de la partie, indice ("coup à jouer") et
défenses variées de l'adversaire. Aucun vrai moteur ni vraie table Syzygy
(garde globale `conftest.py::_guard_no_real_syzygy_tables`, doublée ici par
un `patch.object` explicite sur les tests qui exercent le chemin "tables")
— mêmes procédés que test_issue481_finales_wiring.py (`_FakeBackend`,
`_build_jouer_fn` substitué) et test_issue458_finale_adversaire_varie.py
(`syzygy_tables` patché).
"""

import queue as _queue
import threading
import time
from unittest.mock import patch

import chess
import pytest

import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft import config
from nicsoft.core.config_manager import load_config, save_config
from nicsoft.core.game_manager_modes.state import set_virtual_mode
from nicsoft.modes.finales import finale_indice
from nicsoft.modes.finales import finales as finales_lib
from nicsoft.modes.finales import syzygy_tables


def _attendre(predicat, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if predicat():
            return True
        time.sleep(0.02)
    return False


# ── A. Disposition du panneau (ordre statique du HTML) ──────────────────────

def _bloc_finale_playing() -> str:
    from pathlib import Path
    html = Path("nicsoft/web/templates/index.html").read_text(encoding="utf-8")
    debut = html.index('id="screen-finale-playing"')
    fin = html.index('id="screen-opening-explorer-select"')
    assert fin > debut
    return html[debut:fin]


def test_ordre_des_blocs_du_panneau():
    """Issue #498 : réglages répartis de part et d'autre de l'échiquier —
    à GAUCHE (avant le bloc échiquier dans le DOM) l'étape d'entraînement
    (titre, choix, menu "Ligne", Camps inversés, Recommencer l'étape), à
    DROITE (après le bloc échiquier) le jeu (boutons de sortie, nom,
    messages, Reprendre mon coup, coups) puis les aides. Remplace l'ordre
    à une seule colonne vérifié avant cette issue (#487/#496)."""
    bloc = _bloc_finale_playing()
    reperes = [
        # Colonne de gauche (.finale-col-left) — point 1.
        'data-i18n="finales.h2.etape"',
        'id="finale-etape-demonstration"',
        'id="finale-ligne-menu"',
        'id="finale-playing-camps-inverses"',
        'id="finale-recommencer-etape-btn"',
        # Colonne centrale — l'échiquier lui-même.
        'id="finale-board"',
        # Colonne de droite (.finale-col-right) — points 2/3.
        'class="finale-quit-btns"',
        'onclick="finaleChoisirAutre()"',
        'data-action="back_menu"',
        'id="finale-playing-titre"',
        'id="finale-reflexion-indicator"',
        'id="finale-cinquante-banner"',
        'id="finale-fin-panel"',
        'id="finale-reprendre-btn"',
        'id="finale-moves-list"',
        'data-i18n="finales.h2.aides"',
        'id="finale-playing-hachures"',
        'id="finale-playing-indice"',
        'id="finale-playing-adversaire-varie"',
    ]
    positions = [bloc.index(r) for r in reperes]
    assert positions == sorted(positions), (
        f"ordre inattendu dans #screen-finale-playing : {list(zip(reperes, positions))}"
    )


def test_camps_inverses_sans_parenthese_je_joue_la_defense():
    """Décision prise pour cette issue : le texte entre parenthèses
    "(je joue la défense)" n'est pas garanti vrai pour toute finale fournie
    (ex. une future entrée Philidor où Alain défend déjà au départ,
    camp_alain == camp_perdant dès la position de départ) — label gardé
    seul, SANS parenthèse (voir docs/contexte/finales.md)."""
    bloc = _bloc_finale_playing()
    debut = bloc.index('id="finale-playing-camps-inverses"')
    fin = bloc.index("</label>", debut)
    assert "je joue la défense" not in bloc[debut:fin]


def test_reflexion_indicator_display_none_par_defaut_dans_le_html():
    """Place réservée par "visibility" SEULE (issue #487) : obsolète depuis
    #498/#501, qui ont donné à #finale-messages (le parent de cet
    indicateur) une hauteur FIXE — "Reprendre mon coup"/les aides, placés
    APRÈS cette zone, ne bougent donc plus jamais selon son contenu
    INTERNE, quel qu'il soit. Corrigé par #525 (point 5) : avant ce
    correctif, "visibility:hidden" seul (jamais "display:none") laissait
    cet indicateur réserver sa ligne même inactif, creusant un vide
    constant au-dessus du message réellement affiché (ex. "Partie
    terminée") — le HTML porte donc désormais `display:none` par défaut
    (voir finaleMarkReflexion/_finaleRenderEtatIndicator, app_finales.js,
    qui posent `style.display` ET `style.visibility` ensemble)."""
    bloc = _bloc_finale_playing()
    debut = bloc.index('id="finale-reflexion-indicator"')
    fin = bloc.index(">", debut)
    assert "display:none" in bloc[debut:fin]


def test_css_moves_list_hauteur_limitee_et_defilement():
    """Issue #498, point 4 : hauteur FIXE (plus seulement max-height) — une
    borne haute seule laissait la liste grandir de 0 jusqu'à elle à mesure
    que la partie avance, ce qui poussait la carte "Aides" voisine vers le
    bas à chaque coup joué (.finale-col-right, bug reproduit par
    test_issue498_finale_layout_e2e.py)."""
    from pathlib import Path
    css = Path("nicsoft/web/static/css/main.css").read_text(encoding="utf-8")
    debut = css.index(".finale-moves-list")
    regle = css[debut:css.index("}", debut)]
    assert "height" in regle and "max-height" not in regle
    assert "overflow-y" in regle


# ── B. Indice : coup à jouer — logique pure (finale_indice.py) ──────────────

def test_finale_indice_syzygy_gagnant_coup_le_plus_rapide():
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={"resultat": 1, "distances": {"e4f5": 43, "e4d5": 21}},
    ):
        coup = finale_indice.meilleur_coup_alain(board, lambda b: None)
    assert coup == chess.Move.from_uci("e4d5")


def test_finale_indice_syzygy_perdant_coup_le_plus_lent():
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={"resultat": -1, "distances": {"e4f5": 5, "e4d5": 21}},
    ):
        coup = finale_indice.meilleur_coup_alain(board, lambda b: None)
    assert coup == chess.Move.from_uci("e4d5")


def test_finale_indice_syzygy_nulle_premier_alphabetique():
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={"resultat": 0, "distances": {"e4f5": 0, "e4d5": 0}},
    ):
        coup = finale_indice.meilleur_coup_alain(board, lambda b: None)
    assert coup == chess.Move.from_uci("e4d5")


def test_finale_indice_hors_perimetre_repli_moteur():
    board = chess.Board("7k/8/8/8/4K3/3N1B2/8/8 w - - 0 1")
    appele = []

    def jouer_fn(b):
        appele.append(b.fen())
        return chess.Move.from_uci("f3e4")

    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        coup = finale_indice.meilleur_coup_alain(board, jouer_fn)
    assert coup == chess.Move.from_uci("f3e4")
    assert appele == [board.fen()]


def test_finale_indice_corrige_promotion_dame_avant_tour_issue488():
    """Reproduction du rapport de l'issue #488 : le pion est sur le point
    de promouvoir (e8=Q gagne tout de suite), mais avant la correction la
    distance DTZ brute de la position obtenue (14 pour e8=Q, 24 pour e8=R)
    semblait plus LENTE qu'un simple coup de roi qui n'avance à rien (2) —
    l'indice promenait le roi au lieu de faire dame. Ce test échoue AVANT
    la correction (finale_indice appelait coup_le_plus_rapide SANS lui
    passer `distances_phase_suivante`/`zeroing`/`mats`, donc avec les
    distances déjà corrigées ci-dessous il choisirait "e7e8b", le premier
    par ordre alphabétique parmi les 4 promotions à distance 1) et réussit
    APRÈS (e7e8q, la phase suivante la plus rapide)."""
    board = chess.Board("8/3KP3/8/8/8/8/1k6/8 w - - 0 1")
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={
            "resultat": 1,
            "distances": {
                "e7e8q": 1, "e7e8r": 1, "e7e8b": 1, "e7e8n": 1,
                "d7e8": 4, "d7d8": 2, "d7c8": 2, "d7c7": 2,
                "d7e6": 2, "d7d6": 2, "d7c6": 2,
            },
            "distances_phase_suivante": {
                "e7e8q": 14, "e7e8r": 24, "e7e8b": 30, "e7e8n": 40,
                "d7e8": 4, "d7d8": 2, "d7c8": 2, "d7c7": 2,
                "d7e6": 2, "d7d6": 2, "d7c6": 2,
            },
            "zeroing": {"e7e8q", "e7e8r", "e7e8b", "e7e8n"},
            "mats": frozenset(),
        },
    ):
        coup = finale_indice.meilleur_coup_alain(board, lambda b: None)
    assert coup == chess.Move.from_uci("e7e8q")


# ── B. Indice : _IndiceCoordinator (calcul en arrière-plan, péremption) ─────

class _FaussePartie:
    def __init__(self, board, camp_alain, fin=None):
        self.board = board
        self.camp_alain = camp_alain
        self.fin = fin


@pytest.fixture
def _evenements(monkeypatch):
    evenements = []
    monkeypatch.setattr(finales_launcher, "send_event", lambda t, d: evenements.append((t, d)))
    return evenements


def test_indice_decochee_ne_calcule_ni_n_envoie_rien(_evenements):
    appele = []

    def jouer_fn(b):
        appele.append(1)
        return chess.Move.from_uci("e4e5")

    board = chess.Board("8/4k3/8/4K3/4P3/8/8/8 w - - 0 1")
    partie = _FaussePartie(board, chess.WHITE)
    coord = finales_launcher._IndiceCoordinator(jouer_fn, False)
    coord.notifier(partie, threading.Lock())

    time.sleep(0.2)
    assert not appele
    assert _evenements == []


def test_indice_cochee_mais_pas_le_trait_d_alain_ne_calcule_rien(_evenements):
    appele = []

    def jouer_fn(b):
        appele.append(1)
        return chess.Move.from_uci("e4e5")

    board = chess.Board("8/4k3/8/4K3/4P3/8/8/8 b - - 0 1")  # trait aux noirs, Alain = blancs
    partie = _FaussePartie(board, chess.WHITE)
    coord = finales_launcher._IndiceCoordinator(jouer_fn, True)
    coord.notifier(partie, threading.Lock())

    time.sleep(0.2)
    assert not appele
    assert _evenements == []


def test_indice_cochee_et_trait_d_alain_envoie_finale_indice(_evenements):
    board = chess.Board("8/4k3/8/4K3/4P3/8/8/8 w - - 0 1")
    partie = _FaussePartie(board, chess.WHITE)
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        coord = finales_launcher._IndiceCoordinator(lambda b: chess.Move.from_uci("e4e5"), True)
        coord.notifier(partie, threading.Lock())
        assert _attendre(lambda: any(t == "finale_indice" for t, _ in _evenements))
    assert _evenements[-1] == ("finale_indice", {"move": "e4e5"})


def test_indice_calcul_perime_jamais_affiche(_evenements):
    """Un calcul encore en cours pour une position dépassée (ex. coup joué
    pendant que l'indice se calculait) ne doit jamais être envoyé, même
    s'il se termine après coup (issue #487, point B)."""
    board_initial = chess.Board("8/4k3/8/4K3/4P3/8/8/8 w - - 0 1")
    partie = _FaussePartie(board_initial, chess.WHITE)
    partie_lock = threading.Lock()

    def jouer_fn_lent(b):
        time.sleep(0.3)
        return chess.Move.from_uci("e4e5")

    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        coord = finales_launcher._IndiceCoordinator(jouer_fn_lent, True)
        coord.notifier(partie, partie_lock)  # lance le calcul lent (0.3s)

        time.sleep(0.05)  # laisse le fil démarrer sa sonde
        # La position change avant la fin du calcul (coup joué) — plus le
        # trait d'Alain : notifier() invalide le calcul en cours.
        partie.board = chess.Board("8/5k2/8/4K3/4P3/8/8/8 b - - 1 1")
        coord.notifier(partie, partie_lock)

        time.sleep(0.6)  # largement plus que les 0.3s du calcul lent
    assert not any(t == "finale_indice" for t, _ in _evenements)


def test_indice_decochee_apres_lancement_invalide_calcul_en_cours(_evenements):
    """Décochée PENDANT qu'un calcul est en vol : le résultat ne doit
    jamais être envoyé, même s'il arrive après coup."""
    board = chess.Board("8/4k3/8/4K3/4P3/8/8/8 w - - 0 1")
    partie = _FaussePartie(board, chess.WHITE)

    def jouer_fn_lent(b):
        time.sleep(0.3)
        return chess.Move.from_uci("e4e5")

    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        coord = finales_launcher._IndiceCoordinator(jouer_fn_lent, True)
        coord.notifier(partie, threading.Lock())
        time.sleep(0.05)
        coord.set_enabled(False)
        time.sleep(0.6)
    assert _evenements == []


# ── C. Défenses variées de l'adversaire — wiring (_build_jouer_fn, config) ──

class _FakeBackend(ihm_port._NullBackend):
    """Même procédé que test_issue481_finales_wiring.py::_FakeBackend."""

    def __init__(self):
        super().__init__()
        self.events = []
        self.app_states = []
        self.virtual_boards = []

    def get_action(self, timeout=0.0):
        try:
            return self.action_queue.get(timeout=timeout)
        except _queue.Empty:
            return None

    def send_event(self, event_type, data):
        self.events.append((event_type, data))

    def set_app_state(self, state, data=None):
        self._app_state = state
        self.app_states.append((state, data or {}))

    def set_virtual_board(self, vb):
        self.virtual_boards.append(vb)


def _dernier_etat(backend):
    for event_type, data in reversed(backend.events):
        if event_type == "finale_etat":
            return data
    return None


def _premier_coup_legal(board):
    moves = list(board.legal_moves)
    return moves[0] if moves else None


class _FakeEngineAvecMultipv:
    def __init__(self, coups):
        self._coups = coups

    def quit(self):
        pass

    def get_multipv(self, board, n=3, depth=18):
        return self._coups


def _fake_build_jouer_fn(engine):
    def _build(engine_holder):
        engine_holder.append(engine)
        return _premier_coup_legal
    return _build


@pytest.fixture(autouse=True)
def _finales_state_isolee(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FINALES_PATH", tmp_path / "finales.json")
    old_backend = ihm_port._backend
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    set_virtual_mode(False)
    finales_launcher._finale_thread = None
    yield backend
    thread = finales_launcher._finale_thread
    if thread is not None and thread.is_alive():
        backend.action_queue.put({"type": "back_menu"})
        thread.join(timeout=3.0)
    set_virtual_mode(False)
    finales_launcher._finale_thread = None
    ihm_port.register_backend(old_backend)


def _lancer_finale_avec_adversaire_noir(backend, monkeypatch, engine):
    """FEN avec les noirs (adversaire) au trait d'ouverture — un seul roi
    noir (matériel K+P vs K), pour que la variété de défense ne porte que
    sur des coups de roi, faciles à distinguer par UCI."""
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(engine))
    entry = finales_lib.add_finale(
        fen="8/4k3/8/4K3/4P3/8/8/8 b - - 0 1", camp_alain="blancs",
        nom="Finale test", description="d",
    )
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    return entry


def _coup_different_du_premier(board):
    moves = list(board.legal_moves)
    return moves[-1] if len(moves) > 1 else moves[0]


def test_adversaire_varie_cochee_utilise_get_multipv(monkeypatch):
    backend = ihm_port._backend
    board0 = chess.Board("8/4k3/8/4K3/4P3/8/8/8 b - - 0 1")
    coup_varie = _coup_different_du_premier(board0)
    assert coup_varie != _premier_coup_legal(board0), "il faut un coup DIFFERENT du repli déterministe"
    save_config({"finales_adversaire_varie": True})
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        _lancer_finale_avec_adversaire_noir(
            backend, monkeypatch,
            _FakeEngineAvecMultipv([{"move": coup_varie.uci(), "cp": 50, "mate": None}]),
        )
        assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) >= 1)
    etat = _dernier_etat(backend)
    board_apres = chess.Board("8/4k3/8/4K3/4P3/8/8/8 b - - 0 1")
    board_apres.push(coup_varie)
    assert etat["fen"] == board_apres.fen()


def test_adversaire_varie_decochee_repli_deterministe(monkeypatch):
    backend = ihm_port._backend
    board0 = chess.Board("8/4k3/8/4K3/4P3/8/8/8 b - - 0 1")
    coup_varie = _coup_different_du_premier(board0)
    coup_deterministe = _premier_coup_legal(board0)
    save_config({"finales_adversaire_varie": False})
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        _lancer_finale_avec_adversaire_noir(
            backend, monkeypatch,
            _FakeEngineAvecMultipv([{"move": coup_varie.uci(), "cp": 50, "mate": None}]),
        )
        assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) >= 1)
    etat = _dernier_etat(backend)
    board_apres = chess.Board("8/4k3/8/4K3/4P3/8/8/8 b - - 0 1")
    board_apres.push(coup_deterministe)
    assert etat["fen"] == board_apres.fen()


def test_adversaire_varie_cochee_mais_module_sans_reponse_repli_deterministe(monkeypatch):
    """Case cochée mais le moteur ne sait pas répondre (ex. faux moteur de
    test sans get_multipv) : repli sur le coup déterministe, comme avant
    cette issue — jamais une exception, jamais un coup inventé."""
    backend = ihm_port._backend
    board0 = chess.Board("8/4k3/8/4K3/4P3/8/8/8 b - - 0 1")
    coup_deterministe = _premier_coup_legal(board0)

    class _FakeEngineSansMultipv:
        def quit(self):
            pass

    save_config({"finales_adversaire_varie": True})
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        _lancer_finale_avec_adversaire_noir(backend, monkeypatch, _FakeEngineSansMultipv())
        assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) >= 1)
    etat = _dernier_etat(backend)
    board_apres = chess.Board("8/4k3/8/4K3/4P3/8/8/8 b - - 0 1")
    board_apres.push(coup_deterministe)
    assert etat["fen"] == board_apres.fen()


# ── D. Réglages relus au lancement suivant (config.json, jamais localStorage) ─

def test_launch_finale_lit_indice_et_adversaire_varie_depuis_config(monkeypatch):
    backend = ihm_port._backend
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(
        _FakeEngineAvecMultipv([]),
    ))
    entry = finales_lib.add_finale(
        fen="8/4k3/8/4K3/4P3/8/8/8 b - - 0 1", camp_alain="blancs",
        nom="Finale test", description="d",
    )
    save_config({"finales_indice": True, "finales_adversaire_varie": False})
    set_virtual_mode(True)

    finales_launcher.launch_finale({"id": entry["id"]})

    _, data = backend.app_states[-1]
    assert data["indice_pref"] is True
    assert data["adversaire_varie_pref"] is False
    # Rechargé : l'autre combinaison doit aussi être lue correctement (pas
    # de valeur figée par le premier appel).
    assert load_config()["finales_indice"] is True
    assert load_config()["finales_adversaire_varie"] is False
