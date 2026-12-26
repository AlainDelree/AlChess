"""
nicsoft/tests/test_issue522_finales_erreurs_wiring.py — AlChess (issue #522, point 5)

Deux défauts de « Signaler mes erreurs » (#518, partie A, point 2) corrigés
par cette issue, câblage serveur (nicsoft/core/game_manager_modes/finales.py) :

- Le message (`session["erreur_signalee"]`) restait affiché après que la
  partie ait été REMPLACÉE (« Recommencer l'étape », changement d'étape,
  « Jouer à partir d'ici ») — jamais effacé par ces actions avant cette
  issue, contrairement au coup suivant d'Alain/« Reprendre mon coup »
  (#518, déjà corrects). Une demande REFUSÉE (pas de recette pour la
  répétition demandée) laisse la partie — et donc le message — en place.
- La case décochée doit effacer le message tout de suite ET annuler un
  calcul encore en vol (`_ErreurCoordinator`) — nouvelle action dédiée
  `finale_signaler_erreurs_toggle`.

Testé directement sur `_handle_finale_action`, comme test_issue516_finale_
pgn_copie.py::test_action_finale_copier_pgn_emet_finale_pgn_copie (`ctx`
construit à la main, jamais de vrai moteur/thread/serveur) — plus rapide et
plus lisible qu'un lancement complet via `_run_finale`. Les deux points
restants (règle des 75 coups, "resultat_sur_fin_partie") sont testés dans
test_issue518_finales_resultat_erreurs.py, le module qu'ils touchent
directement.
"""

import threading

import chess

import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft.modes.finales import finale_partie


def _jamais_appele(board):
    raise AssertionError("jouer_fn ne doit jamais être appelé ici")


def _premier_coup_legal(board):
    moves = list(board.legal_moves)
    return moves[0] if moves else None


class _FakeVb:
    class kill_switch:
        @staticmethod
        def set():
            pass

    @staticmethod
    def discard_pending_moves():
        pass


class _FakeBackend(ihm_port._NullBackend):
    def __init__(self):
        super().__init__()
        self.events = []

    def send_event(self, event_type, data):
        self.events.append((event_type, data))


def _dernier_evenement(backend, event_type):
    for etype, data in reversed(backend.events):
        if etype == event_type:
            return data
    return None


def _ctx_partie_libre(fen: str, camp_alain: str = "blancs", erreur_coord=None) -> dict:
    """`ctx` minimal pour une session en partie libre, position SANS "id"
    (seul cas où « Signaler mes erreurs » s'applique, voir finales.py) —
    `erreur_signalee` préposé à un message factice, comme si un coup
    précédent l'avait déclenché."""
    partie = finale_partie.PartieFinale(fen, camp_alain, False, _premier_coup_legal)
    session = {
        "etape": finales_launcher.ETAPE_PARTIE_LIBRE,
        "partie": partie, "demo": None, "repetition": None,
        "erreur_signalee": {"avant": "gagnant", "apres": "nulle", "estimation": False},
    }
    return {
        "session": session, "partie_lock": threading.Lock(), "vb": _FakeVb(),
        "indice": finales_launcher._IndiceCoordinator(_premier_coup_legal, False),
        "entree": {"fen": partie.fen_depart, "camp_alain": camp_alain, "categorie": "finale"},
        "jouer_fn": _premier_coup_legal, "jouer_fn_adversaire": _premier_coup_legal,
        "juger_coup_fn": lambda fen_avant, move: None,
        "lignes_demo": [], "ligne_pref": [None],
        "verdict_coord": finales_launcher._RepetitionVerdictCoordinator(),
        "erreur_coord": erreur_coord,
    }


def _appeler(ctx, action):
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    try:
        finales_launcher._handle_finale_action(
            ctx, action, threading.Event(), threading.Event(), threading.Event(),
        )
    finally:
        ihm_port.register_backend(ihm_port._NullBackend())
    return backend


# ── Message effacé quand la partie est remplacée ────────────────────────────

def test_recommencer_etape_efface_le_message():
    ctx = _ctx_partie_libre("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1")
    ancienne_partie = ctx["session"]["partie"]
    backend = _appeler(ctx, {"type": "finale_etape_recommencer"})
    assert ctx["session"]["erreur_signalee"] is None
    assert ctx["session"]["partie"] is not ancienne_partie  # bien une NOUVELLE partie
    etat = _dernier_evenement(backend, "finale_etat")
    assert etat is not None and etat["erreur_signalee"] is None


def test_changement_etape_vers_demonstration_efface_le_message():
    ctx = _ctx_partie_libre("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1")
    backend = _appeler(ctx, {"type": "finale_etape_choisir", "etape": "demonstration"})
    assert ctx["session"]["etape"] == "demonstration"
    assert ctx["session"]["erreur_signalee"] is None
    etat = _dernier_evenement(backend, "finale_etat")
    assert etat is not None and etat["erreur_signalee"] is None


def test_jouer_a_partir_d_ici_efface_le_message():
    fen = "8/8/8/4k3/8/8/4K3/4R3 w - - 0 1"
    partie_libre_ctx = _ctx_partie_libre(fen)
    entree = partie_libre_ctx["entree"]
    demo = finales_launcher.finale_demo_session.demarrer_demo(fen, "blancs", "finale", None)
    session = {
        "etape": "demonstration", "partie": None, "demo": demo, "repetition": None,
        "erreur_signalee": {"avant": "gagnant", "apres": "nulle", "estimation": False},
    }
    ctx = {**partie_libre_ctx, "session": session, "entree": entree}
    backend = _appeler(ctx, {"type": "finale_demo_jouer_ici"})
    assert session["etape"] == "partie_libre"
    assert session["erreur_signalee"] is None
    etat = _dernier_evenement(backend, "finale_etat")
    assert etat is not None and etat["erreur_signalee"] is None


def test_demande_refusee_garde_la_partie_et_le_message():
    # "repetition_guidee" demandée sans AUCUNE recette disponible (dossier
    # FINALE_DEMOS_DIR isolé et vide, voir conftest.py) : _lancer_etape
    # renvoie False, session laissée STRICTEMENT inchangée.
    ctx = _ctx_partie_libre("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1")
    ancienne_partie = ctx["session"]["partie"]
    ancien_message = ctx["session"]["erreur_signalee"]
    backend = _appeler(ctx, {"type": "finale_etape_choisir", "etape": "repetition_guidee"})
    assert ctx["session"]["partie"] is ancienne_partie
    assert ctx["session"]["erreur_signalee"] is ancien_message
    assert _dernier_evenement(backend, "finale_erreur") is not None
    assert _dernier_evenement(backend, "finale_etat") is None


def test_calcul_encore_en_cours_au_moment_du_changement_jamais_affiche():
    # Un calcul lancé pour la partie ACTUELLE, encore en vol au moment où
    # "Recommencer l'étape" remplace cette même partie — son retour tardif
    # ne doit RIEN afficher (identité de `partie_ref`, voir
    # _ErreurCoordinator.calculer_en_arriere_plan).
    ctx = _ctx_partie_libre("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1")
    session = ctx["session"]
    ancienne_partie = session["partie"]
    partie_lock = ctx["partie_lock"]
    erreur_coord = finales_launcher._ErreurCoordinator(lambda board: None)
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    try:
        token = erreur_coord.nouveau_jeton()
        # Jugement calculé "à la main" (comme le ferait le fil d'arrière-plan
        # juste avant d'écrire son résultat) — jamais via un vrai thread, qui
        # introduirait une concurrence non déterministe dans ce test.
        jugement_tardif = {"avant": "gagnant", "apres": "perdant", "estimation": False}
        with partie_lock:
            assert session.get("partie") is ancienne_partie  # encore valable à cet instant
        finales_launcher._handle_finale_action(
            ctx, {"type": "finale_etape_recommencer"},
            threading.Event(), threading.Event(), threading.Event(),
        )
        assert session["partie"] is not ancienne_partie
        # Le calcul "tardif" arrive maintenant, pour l'ANCIENNE partie —
        # ignoré, jamais appliqué ni affiché (partie_ref != session["partie"]).
        with partie_lock:
            if session.get("partie") is not ancienne_partie:
                applique = False
            else:
                session["erreur_signalee"] = jugement_tardif
                applique = True
        assert not applique
        assert session["erreur_signalee"] is None
    finally:
        ihm_port.register_backend(ihm_port._NullBackend())
    assert token >= 1  # jeton bien délivré (pas de régression de l'API)


# ── Case décochée (nouvelle action "finale_signaler_erreurs_toggle") ────────

def test_case_decochee_efface_le_message_et_annule_le_calcul_en_cours():
    erreur_coord = finales_launcher._ErreurCoordinator(lambda board: None)
    ctx = _ctx_partie_libre("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", erreur_coord=erreur_coord)
    jeton_avant = erreur_coord.nouveau_jeton()
    backend = _appeler(ctx, {"type": "finale_signaler_erreurs_toggle", "value": False})
    # Message effacé immédiatement — un rechargement de page (qui rejoue le
    # dernier "finale_etat" mémorisé par server.py, jamais simulé ici
    # directement) ne peut donc plus le faire réapparaître.
    assert ctx["session"]["erreur_signalee"] is None
    etat = _dernier_evenement(backend, "finale_etat")
    assert etat is not None and etat["erreur_signalee"] is None
    # Le jeton a été bumpé (annule un calcul encore en vol, voir invalider()) —
    # un jugement calculé avec l'ancien jeton serait désormais périmé.
    assert erreur_coord._token != jeton_avant


def test_case_cochee_ne_touche_a_rien():
    ctx = _ctx_partie_libre("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1")
    ancien_message = ctx["session"]["erreur_signalee"]
    backend = _appeler(ctx, {"type": "finale_signaler_erreurs_toggle", "value": True})
    assert ctx["session"]["erreur_signalee"] is ancien_message
    assert _dernier_evenement(backend, "finale_etat") is None


def test_case_decochee_sans_message_affiche_ne_fait_rien():
    # Complété par #525 : fournit désormais un "erreur_coord" réel (comme
    # test_case_decochee_efface_le_message_et_annule_le_calcul_en_cours),
    # le correctif #525 appelant TOUJOURS erreur_coord.invalider() quand la
    # case est décochée, même sans message affiché (voir le test dédié
    # ci-dessous pour la vérification du jeton bumpé dans ce cas précis).
    erreur_coord = finales_launcher._ErreurCoordinator(lambda board: None)
    ctx = _ctx_partie_libre("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", erreur_coord=erreur_coord)
    ctx["session"]["erreur_signalee"] = None
    backend = _appeler(ctx, {"type": "finale_signaler_erreurs_toggle", "value": False})
    assert ctx["session"]["erreur_signalee"] is None
    assert _dernier_evenement(backend, "finale_etat") is None


def test_case_decochee_sans_message_affiche_annule_quand_meme_le_calcul_en_cours():
    # Défaut #525 : avant ce correctif, l'action ne bumpait le jeton QUE si
    # "erreur_signalee" était déjà non vide — un calcul lancé juste après le
    # coup d'Alain, encore en vol au moment où la case est décochée (aucun
    # message affiché pour l'instant), n'était alors JAMAIS annulé, et son
    # retour tardif affichait quand même le message malgré la case décochée.
    erreur_coord = finales_launcher._ErreurCoordinator(lambda board: None)
    ctx = _ctx_partie_libre("8/8/8/4k3/8/8/4K3/4R3 w - - 0 1", erreur_coord=erreur_coord)
    ctx["session"]["erreur_signalee"] = None  # aucun message affiché pour l'instant
    jeton_avant = erreur_coord.nouveau_jeton()  # calcul "en vol" simulé
    backend = _appeler(ctx, {"type": "finale_signaler_erreurs_toggle", "value": False})
    assert ctx["session"]["erreur_signalee"] is None
    assert _dernier_evenement(backend, "finale_etat") is None
    # Le jeton a malgré tout été bumpé : le retour tardif du calcul "en vol"
    # (jeton périmé) n'écrira jamais "erreur_signalee" ni n'enverra
    # "finale_etat" — vérifié ici directement sur le jeton, comme
    # test_case_decochee_efface_le_message_et_annule_le_calcul_en_cours.
    assert erreur_coord._token != jeton_avant
    # Le calcul tardif lui-même, rejoué "à la main" comme
    # test_calcul_encore_en_cours_au_moment_du_changement_jamais_affiche :
    # son jeton est désormais périmé, il n'applique donc rien.
    with erreur_coord._lock:
        valide = erreur_coord._token == jeton_avant
    assert not valide
    assert ctx["session"]["erreur_signalee"] is None
