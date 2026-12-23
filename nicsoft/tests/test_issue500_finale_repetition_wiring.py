"""
nicsoft/tests/test_issue500_finale_repetition_wiring.py — AlChess (issue
#500, étape 4b)

Câblage serveur des étapes « Répétition guidée »/« Répétition sans filet »
(nicsoft/core/game_manager_modes/finales.py) : même harnais que
test_issue496_finales_etapes.py (_FakeBackend, `_build_jouer_fn` substitué,
jamais de vrai moteur/réseau, `config.FINALE_REPETITION_PAUSE_S` réduite
pour la vitesse des tests). Recettes PGN entièrement inventées pour ce
fichier, dans tmp_path (config.FINALE_DEMOS_DIR, déjà isolé).
"""

import queue as _queue
import threading
import time
from pathlib import Path

import chess
import pytest

import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft import config
from nicsoft.core.game_manager_modes.state import set_virtual_mode
from nicsoft.modes.finales import finales as finales_lib


class _FakeBackend(ihm_port._NullBackend):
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


def _attendre(predicat, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if predicat():
            return True
        time.sleep(0.02)
    return False


def _arreter_finale():
    ihm_port.get_action_queue().put({"type": "back_menu"})
    _attendre(
        lambda: finales_launcher._finale_thread is not None and not finales_launcher._finale_thread.is_alive()
    )


def _fake_build_jouer_fn(jouer_fn, engine=None):
    class _FakeEngine:
        def quit(self):
            pass

    moteur = engine if engine is not None else _FakeEngine()

    def _build(engine_holder):
        engine_holder.append(moteur)
        return jouer_fn

    return _build


def _premier_coup_legal(board):
    moves = list(board.legal_moves)
    return moves[0] if moves else None


def _dernier_etat(backend):
    for event_type, data in reversed(backend.events):
        if event_type == "finale_etat":
            return data
    return None


def _evenements(backend, event_type):
    return [data for et, data in backend.events if et == event_type]


def _ecrire_pgn(dossier: Path, nom: str, fen: str, sans: list[str], event: str | None = None) -> Path:
    board = chess.Board(fen)
    numero = board.fullmove_number
    texte_coups = []
    for san in sans:
        if board.turn == chess.WHITE:
            texte_coups.append(f"{numero}. {san}")
        else:
            texte_coups.append(san)
            numero += 1
        board.push_san(san)
    entetes = ['[SetUp "1"]\n', f'[FEN "{fen}"]\n', '[Result "*"]\n']
    if event is not None:
        entetes.insert(0, f'[Event "{event}"]\n')
    pgn = "".join(entetes) + "\n" + " ".join(texte_coups) + " *\n"
    path = dossier / nom
    path.write_text(pgn, encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def _finales_state_isolee(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FINALES_PATH", tmp_path / "finales.json")
    demos_dir = tmp_path / "demos"
    demos_dir.mkdir()
    monkeypatch.setattr(config, "FINALE_DEMOS_DIR", demos_dir)
    # Pause de visibilité de l'adversaire (point 6) réduite pour la vitesse
    # des tests — toujours > 0 pour exercer réellement le chemin
    # "reflexion=True" intermédiaire.
    monkeypatch.setattr(config, "FINALE_REPETITION_PAUSE_S", 0.03)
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


# Roi+Dame (Alain, Blancs) contre roi isolé — les Noirs ont le trait de
# départ (rule 6 : l'adversaire ouvre tout seul, avec une pause).
FEN_MAT_BLANCS = "7k/8/6K1/8/8/8/8/Q7 b - - 0 1"
SAN_MAT_BLANCS = ["Kg8", "Qg7#"]

# Même matériel, côté Alain = Noirs — les Blancs (l'adversaire, camp
# perdant) ont le trait de départ.
FEN_MAT_NOIRS = "7K/8/6k1/8/8/8/8/q7 w - - 0 1"
SAN_MAT_NOIRS = ["Kg8", "Qg7#"]


def _lancer(backend, fen, camp_alain, monkeypatch, jouer_fn=_premier_coup_legal, engine=None):
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn(jouer_fn, engine))
    entry = finales_lib.add_finale(fen=fen, camp_alain=camp_alain, nom="Finale test", description="d")
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    return entry


def _choisir_etape(etape):
    ihm_port.get_action_queue().put({"type": "finale_etape_choisir", "etape": etape})


# ── Grisage (point 3) ────────────────────────────────────────────────────

def test_repetition_refusee_sans_recette_valide(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    _lancer(backend, FEN_MAT_BLANCS, "blancs", monkeypatch)
    assert _dernier_etat(backend)["etape"] == "partie_libre"  # aucune recette -> partie libre direct (#496)

    _choisir_etape("repetition_guidee")
    assert _attendre(lambda: _evenements(backend, "finale_erreur"))
    assert _evenements(backend, "finale_erreur")[-1]["message_key"] == "finales.erreur.repetition_sans_ligne"
    # L'étape n'a PAS changé (session laissée strictement inchangée).
    assert _dernier_etat(backend)["etape"] == "partie_libre"
    _arreter_finale()


# ── Répétition guidée : Alain Blancs, adversaire ouvre avec pause (point 6) ──

def test_guidee_blancs_ligne_complete_sans_erreur_ni_aide(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_MAT_BLANCS, SAN_MAT_BLANCS, event="Mat à la dame")
    _lancer(backend, FEN_MAT_BLANCS, "blancs", monkeypatch)
    assert _dernier_etat(backend)["etape"] == "demonstration"  # recette valide -> démonstration d'abord (#496)

    _choisir_etape("repetition_guidee")
    # L'ouverture de l'adversaire (Kg8) se joue toute seule, avec une pause
    # visible (reflexion=True puis False) — jamais immédiatement.
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("etape") == "repetition_guidee")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8"])
    etat = _dernier_etat(backend)
    assert etat["trait"] == "blancs"
    assert etat["rep_erreurs"] == 0 and etat["rep_aides"] == 0

    vb = backend.virtual_boards[-1]
    vb.post_move("a1g7")  # Qg7# : coup de la recette
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("fin") is not None)
    etat_fin = _dernier_etat(backend)
    assert etat_fin["fin"] == {"gagnant": "blancs", "raison": "echec_et_mat"}
    assert etat_fin["rep_resume"] == {
        "ligne_titre": "Mat à la dame", "nb_coups": 1, "erreurs": 0, "aides": 0, "aussi_valables": 0,
    }
    _arreter_finale()


def test_guidee_noirs_ligne_complete(_finales_state_isolee, monkeypatch):
    """Même scénario, Alain joue les Noirs (point D : "Alain avec les
    Blancs et avec les Noirs")."""
    backend = _finales_state_isolee
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_MAT_NOIRS, SAN_MAT_NOIRS, event="Mat noirs")
    _lancer(backend, FEN_MAT_NOIRS, "noirs", monkeypatch)
    assert _dernier_etat(backend)["etape"] == "demonstration"

    _choisir_etape("repetition_guidee")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8"])
    assert _dernier_etat(backend)["trait"] == "noirs"

    vb = backend.virtual_boards[-1]
    vb.post_move("a1g7")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("fin") is not None)
    assert _dernier_etat(backend)["fin"]["gagnant"] == "noirs"
    _arreter_finale()


def test_guidee_coup_refuse_plusieurs_fois_puis_accepte(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_MAT_BLANCS, SAN_MAT_BLANCS)
    _lancer(backend, FEN_MAT_BLANCS, "blancs", monkeypatch)
    _choisir_etape("repetition_guidee")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8"])
    fen_avant = _dernier_etat(backend)["fen"]

    vb = backend.virtual_boards[-1]
    # Deux essais hors recette, refusés — le plateau ne doit JAMAIS bouger.
    vb.post_move("g6h6")  # Kh6 : coup légal, pas celui de la recette
    assert _attendre(lambda: _evenements(backend, "finale_repetition_refus"))
    assert _dernier_etat(backend)["fen"] == fen_avant
    assert _dernier_etat(backend)["coups"] == ["Kg8"]  # pas de second coup ajouté

    vb.post_move("g6f6")  # autre coup légal, toujours pas la recette
    assert _attendre(lambda: len(_evenements(backend, "finale_repetition_refus")) >= 2)
    assert _dernier_etat(backend)["fen"] == fen_avant

    # Puis le bon coup : accepté, la ligne se termine.
    vb.post_move("a1g7")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("fin") is not None)
    _arreter_finale()


def test_guidee_voir_le_coup_compte_une_aide_une_seule_fois(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_MAT_BLANCS, SAN_MAT_BLANCS)
    _lancer(backend, FEN_MAT_BLANCS, "blancs", monkeypatch)
    _choisir_etape("repetition_guidee")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8"])

    ihm_port.get_action_queue().put({"type": "finale_repetition_voir_coup"})
    assert _attendre(lambda: _evenements(backend, "finale_repetition_coup_recette"))
    assert _evenements(backend, "finale_repetition_coup_recette")[-1]["move"] == "a1g7"
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_aides") == 1)

    ihm_port.get_action_queue().put({"type": "finale_repetition_voir_coup"})
    assert _attendre(lambda: len(_evenements(backend, "finale_repetition_coup_recette")) >= 2)
    assert _dernier_etat(backend)["rep_aides"] == 1  # pas recompté
    _arreter_finale()


def test_guidee_verdict_aussi_valable_versus_moins_bon(_finales_state_isolee, monkeypatch):
    """Point 10 : un coup hors recette "aussi valable" n'incrémente JAMAIS
    rep_erreurs (point 17) — seul "moins_bon" le fait. Utilise un faux
    moteur avec `evaluate()` pour forcer le repli Stockfish (aucune vraie
    table Syzygy dans cet environnement de test)."""
    backend = _finales_state_isolee

    class _FakeEngineEval:
        def quit(self):
            pass

        def evaluate(self, board, depth=8):
            # Dernier coup joué : utilisé pour distinguer les coups comparés
            # dans ce test précis (pas une vraie heuristique). "a1g7" (Qg7#,
            # coup de la recette) sert de référence intermédiaire entre les
            # deux coups hors recette, pour que la marge (point 10) tranche
            # dans un sens puis dans l'autre.
            dernier = board.peek().uci() if board.move_stack else None
            cp = {"g6h6": 1000, "a1g7": 500, "g6f6": 10}.get(dernier, 0)
            return {"cp": -cp, "mate": None, "wdl": None, "best_move": None}

    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_MAT_BLANCS, SAN_MAT_BLANCS)
    _lancer(backend, FEN_MAT_BLANCS, "blancs", monkeypatch, engine=_FakeEngineEval())
    _choisir_etape("repetition_guidee")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8"])

    vb = backend.virtual_boards[-1]
    vb.post_move("g6h6")  # évalué "aussi valable" par le faux moteur ci-dessus
    assert _attendre(lambda: _evenements(backend, "finale_repetition_verdict"))
    assert _evenements(backend, "finale_repetition_verdict")[-1]["verdict"] == "aussi_valable"
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_aussi_valables") == 1)
    assert _dernier_etat(backend)["rep_erreurs"] == 0

    vb.post_move("g6f6")  # évalué "moins_bon"
    assert _attendre(lambda: len(_evenements(backend, "finale_repetition_verdict")) >= 2)
    assert _evenements(backend, "finale_repetition_verdict")[-1]["verdict"] == "moins_bon"
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_erreurs") == 1)
    _arreter_finale()


def test_guidee_verdict_arrive_apres_fin_de_ligne_jamais_affiche_mais_compte(_finales_state_isolee, monkeypatch):
    """Issue #502, point 1 : un verdict périmé (essai suivant déjà arrivé)
    n'est JAMAIS affiché (pas de "finale_repetition_verdict") — mais, tant
    que la MÊME répétition est en cours, il compte quand même, y compris
    quand il arrive APRÈS la fin de la ligne : les compteurs ET le résumé
    déjà affiché doivent alors se mettre à jour (avant #502 : jeté en
    entier, le résumé restait figé à tort sur "0 erreur"). Délai injecté
    dans evaluate() (calcul lent), coup correct envoyé tout de suite après,
    la ligne se termine avant que le verdict n'arrive."""
    backend = _finales_state_isolee

    class _FakeEngineLent:
        def quit(self):
            pass

        def evaluate(self, board, depth=8):
            time.sleep(0.4)
            return {"cp": -500, "mate": None, "wdl": None, "best_move": None}

    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_MAT_BLANCS, SAN_MAT_BLANCS)
    _lancer(backend, FEN_MAT_BLANCS, "blancs", monkeypatch, engine=_FakeEngineLent())
    _choisir_etape("repetition_guidee")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8"])

    vb = backend.virtual_boards[-1]
    vb.post_move("g6h6")  # refusé, verdict lent (0.4s) lancé en arrière-plan
    assert _attendre(lambda: _evenements(backend, "finale_repetition_refus"))

    # Nouvel essai IMMÉDIAT (coup correct, la ligne se termine) — le verdict
    # lent, encore en vol, devient périmé pour l'AFFICHAGE dès cet essai.
    vb.post_move("a1g7")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("fin") is not None)
    assert _dernier_etat(backend)["rep_resume"] == {
        "ligne_titre": "mat.pgn", "nb_coups": 1, "erreurs": 0, "aides": 0, "aussi_valables": 0,
    }

    # Le verdict périmé arrive ENSUITE (fake engine à valeur constante, donc
    # "aussi_valable" ici) : jamais affiché, mais compté — le résumé déjà
    # montré se met à jour avec le nouveau total.
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_aussi_valables") == 1)
    assert _evenements(backend, "finale_repetition_verdict") == []
    assert _dernier_etat(backend)["rep_erreurs"] == 0
    assert _dernier_etat(backend)["rep_resume"] == {
        "ligne_titre": "mat.pgn", "nb_coups": 1, "erreurs": 0, "aides": 0, "aussi_valables": 1,
    }
    _arreter_finale()


def test_guidee_verdict_lent_avec_plusieurs_essais_rapides_tous_comptes(_finales_state_isolee, monkeypatch):
    """Issue #502, point 1, scénario exact du rapport : trois coups refusés
    à la suite, verdict lent à chaque fois (table/service en ligne jusqu'à
    1s), puis la bonne ligne — le résumé doit annoncer les TROIS erreurs,
    jamais "0 erreur" (avant #502 : chaque verdict périmé par l'essai
    suivant était jeté en entier, perdant l'erreur qu'il aurait dû
    compter)."""
    backend = _finales_state_isolee

    class _FakeEngineLent:
        def quit(self):
            pass

        def evaluate(self, board, depth=8):
            time.sleep(0.15)
            dernier = board.peek().uci() if board.move_stack else None
            # Référence (recette, Qg7#) nettement meilleure que les trois
            # essais hors recette -> "moins_bon" à chaque fois.
            cp = {"a1g7": 500, "g6h6": 5, "g6f6": 4, "g6h5": 3}.get(dernier, 0)
            return {"cp": -cp, "mate": None, "wdl": None, "best_move": None}

    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_MAT_BLANCS, SAN_MAT_BLANCS)
    _lancer(backend, FEN_MAT_BLANCS, "blancs", monkeypatch, engine=_FakeEngineLent())
    _choisir_etape("repetition_guidee")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8"])

    vb = backend.virtual_boards[-1]
    vb.post_move("g6h6")
    assert _attendre(lambda: len(_evenements(backend, "finale_repetition_refus")) >= 1)
    vb.post_move("g6f6")
    assert _attendre(lambda: len(_evenements(backend, "finale_repetition_refus")) >= 2)
    vb.post_move("g6h5")
    assert _attendre(lambda: len(_evenements(backend, "finale_repetition_refus")) >= 3)
    # Bonne ligne, tout de suite derrière — les trois verdicts, encore en
    # vol, sont tous périmés pour l'affichage dès cet essai.
    vb.post_move("a1g7")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("fin") is not None)

    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_erreurs") == 3, timeout=3.0)
    assert _evenements(backend, "finale_repetition_verdict") == []  # jamais affichés
    assert _dernier_etat(backend)["rep_aussi_valables"] == 0
    assert _dernier_etat(backend)["rep_resume"]["erreurs"] == 3
    _arreter_finale()


def test_guidee_verdict_arrive_apres_recommencer_entierement_ignore(_finales_state_isolee, monkeypatch):
    """Issue #502, point 1 : un verdict qui arrive après "Recommencer
    l'étape" (nouvelle SessionRepetition, session changée) doit être
    ENTIÈREMENT ignoré — ni compté, ni affiché, et sans jamais perturber la
    nouvelle session fraîchement relancée."""
    backend = _finales_state_isolee

    class _FakeEngineLent:
        def quit(self):
            pass

        def evaluate(self, board, depth=8):
            time.sleep(0.3)
            return {"cp": -5, "mate": None, "wdl": None, "best_move": None}

    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_MAT_BLANCS, SAN_MAT_BLANCS)
    _lancer(backend, FEN_MAT_BLANCS, "blancs", monkeypatch, engine=_FakeEngineLent())
    _choisir_etape("repetition_guidee")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8"])

    vb = backend.virtual_boards[-1]
    vb.post_move("g6h6")  # refusé, verdict lent (0.3s) lancé en arrière-plan
    assert _attendre(lambda: _evenements(backend, "finale_repetition_refus"))

    ihm_port.get_action_queue().put({"type": "finale_etape_recommencer"})
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8"])
    etat_relance = _dernier_etat(backend)
    assert etat_relance["rep_erreurs"] == 0 and etat_relance["rep_aussi_valables"] == 0

    time.sleep(0.5)  # laisse le temps au verdict périmé (ancienne session) d'arriver
    assert _evenements(backend, "finale_repetition_verdict") == []
    etat_final = _dernier_etat(backend)
    assert etat_final["rep_erreurs"] == 0 and etat_final["rep_aussi_valables"] == 0
    _arreter_finale()


def test_double_clic_pendant_la_pause_adversaire_ignore(_finales_state_isolee, monkeypatch):
    """Scénario demandé : double clic sur un coup (ici, deux coups envoyés
    coup sur coup pendant la pause de l'adversaire déclenchée par le coup
    accepté) — seul le premier doit compter."""
    backend = _finales_state_isolee
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "ligne.pgn", "8/8/8/8/4k3/8/4P3/4K3 w - - 0 1", ["Kd2", "Kd4"])
    _lancer(backend, "8/8/8/8/4k3/8/4P3/4K3 w - - 0 1", "blancs", monkeypatch)
    _choisir_etape("repetition_guidee")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("etape") == "repetition_guidee")

    vb = backend.virtual_boards[-1]
    vb.post_move("e1d2")  # Kd2 : coup correct -> pause avant la réponse (Kd4)
    vb.post_move("e1d2")  # second clic immédiat, pendant la pause : ignoré
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kd2", "Kd4"])
    assert _dernier_etat(backend)["coups"].count("Kd2") == 1
    _arreter_finale()


def test_changer_etape_pendant_la_pause_adversaire(_finales_state_isolee, monkeypatch):
    """Scénario demandé : changer d'étape pendant la pause de l'adversaire.
    `_actions_watcher` traite une action à la fois jusqu'au bout (y compris
    sa pause) avant de dépiler la suivante (core/game_manager_modes/
    finales.py) : les deux demandes sont donc traitées DANS L'ORDRE, jamais
    de plantage ni d'état incohérent — la seconde (partie_libre) l'emporte
    une fois l'ouverture de la répétition terminée."""
    backend = _finales_state_isolee
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_MAT_BLANCS, SAN_MAT_BLANCS)
    monkeypatch.setattr(config, "FINALE_REPETITION_PAUSE_S", 0.3)  # fenêtre large pour ce test précis
    _lancer(backend, FEN_MAT_BLANCS, "blancs", monkeypatch)
    _choisir_etape("repetition_guidee")  # lance -> pause de l'ouverture adverse (Kg8) en cours
    _choisir_etape("partie_libre")  # mise en file PENDANT cette pause : traitée ensuite, dans l'ordre
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("etape") == "partie_libre")
    # L'ouverture de la répétition a bien eu le temps de se jouer avant le
    # changement d'étape (rien perdu, rien dupliqué).
    assert _dernier_etat(backend)["coups"] == ["Kg8"]
    _arreter_finale()


# ── Répétition sans filet ────────────────────────────────────────────────

def test_sans_filet_ecart_compte_une_erreur_et_continue_en_libre(_finales_state_isolee, monkeypatch):
    backend = _finales_state_isolee
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_MAT_BLANCS, SAN_MAT_BLANCS)
    _lancer(backend, FEN_MAT_BLANCS, "blancs", monkeypatch)
    _choisir_etape("repetition_sans_filet")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8"])
    assert _dernier_etat(backend)["rep_erreurs"] == 0

    vb = backend.virtual_boards[-1]
    vb.post_move("g6h6")  # écart : accepté, compté comme une erreur, continue en libre
    # La réponse de l'ordinateur qui suit (partie libre, pas de pause comme
    # pour la recette) peut déjà être jouée au moment où ceci est observé —
    # seul le préfixe ["Kg8", "Kh6"] est garanti, pas la longueur exacte.
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups", [])[:2] == ["Kg8", "Kh6"])
    etat = _dernier_etat(backend)
    assert etat["rep_erreurs"] == 1
    assert etat["rep_diverged"] is True
    assert etat["camps_inverses_modifiable"] is False  # seul Camps inversés reste grisé (point 15)
    # Point 15 : le message d'écart annonce le coup de la recette qu'il
    # fallait jouer (Qg7#, le seul coup de la recette à cette position).
    assert _evenements(backend, "finale_repetition_ecart")[-1]["attendu_san"] == "Qg7#"

    # « Camps inversés » reste sans effet, même après l'écart.
    ihm_port.get_action_queue().put({"type": "finale_camps_inverses", "value": True})
    time.sleep(0.2)
    assert _dernier_etat(backend)["camps_inverses"] is False

    # Indice redevient actif (point 15, "mêmes aides").
    ihm_port.get_action_queue().put({"type": "finale_indice_toggle", "value": True})
    assert _attendre(lambda: _evenements(backend, "finale_indice"))
    _arreter_finale()


def test_sans_filet_reprendre_avant_ecart_remet_sur_la_recette(_finales_state_isolee, monkeypatch):
    """Point 16 : « Reprendre mon coup » compte comme une aide ; revenir
    EXACTEMENT avant l'écart remet Alain sur la recette — l'erreur reste
    comptée."""
    backend = _finales_state_isolee
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_MAT_BLANCS, SAN_MAT_BLANCS)
    _lancer(backend, FEN_MAT_BLANCS, "blancs", monkeypatch)
    _choisir_etape("repetition_sans_filet")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8"])

    vb = backend.virtual_boards[-1]
    vb.post_move("g6h6")  # écart (Kh6 au lieu de Kg6xg7... ici juste un coup de roi différent)
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_diverged") is True)
    etat_apres_ecart = _dernier_etat(backend)
    assert etat_apres_ecart["rep_erreurs"] == 1
    assert etat_apres_ecart["rep_aides"] == 0

    ihm_port.get_action_queue().put({"type": "finale_reprendre_coup"})
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_diverged") is not True)
    etat_repris = _dernier_etat(backend)
    assert etat_repris["etape"] == "repetition_sans_filet"
    assert etat_repris["rep_aides"] == 1  # compte comme une aide (point 16)
    assert etat_repris["rep_erreurs"] == 1  # l'erreur reste comptée (point 16)
    assert etat_repris["coups"] == ["Kg8"]  # de retour exactement avant l'écart
    # Issue #502, point 2 : le coup de l'écart n'est plus compté parmi les
    # coups joués une fois revenu pile avant lui (Alain n'a encore, de
    # fait, joué aucun coup à cette position) — sinon le résumé final
    # gonflerait "nb_coups" à tort, et la confirmation "partie non
    # terminée" se déclencherait sans raison au moindre changement d'étape.
    assert etat_repris["coups_alain_joues"] == 0

    # De retour sur la recette : le bon coup est de nouveau accepté normalement.
    vb2 = backend.virtual_boards[-1]
    vb2.post_move("a1g7")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("fin") is not None)
    assert _dernier_etat(backend)["rep_resume"]["erreurs"] == 1
    assert _dernier_etat(backend)["rep_resume"]["aides"] == 1
    _arreter_finale()


def test_sans_filet_ecart_au_dernier_coup(_finales_state_isolee, monkeypatch):
    """Point : "écart ... au dernier coup" — une divergence sur le DERNIER
    demi-coup de la recette doit, elle aussi, être acceptée/comptée et
    basculer en partie libre (jamais un crash en fin de ligne)."""
    backend = _finales_state_isolee
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "mat.pgn", FEN_MAT_BLANCS, SAN_MAT_BLANCS)
    _lancer(backend, FEN_MAT_BLANCS, "blancs", monkeypatch)
    _choisir_etape("repetition_sans_filet")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8"])

    vb = backend.virtual_boards[-1]
    autre_coup = next(
        m for m in chess.Board(_dernier_etat(backend)["fen"]).legal_moves if m.uci() != "a1g7"
    )
    vb.post_move(autre_coup.uci())
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_diverged") is True)
    assert _dernier_etat(backend)["rep_erreurs"] == 1
    _arreter_finale()


def test_sans_filet_ecart_au_premier_coup(_finales_state_isolee, monkeypatch):
    """Point : "écart ... au premier coup" — Alain a le trait de départ
    (aucune ouverture automatique de l'adversaire) et diverge dès son tout
    premier coup."""
    backend = _finales_state_isolee
    fen = "8/8/8/8/4k3/8/4P3/4K3 w - - 0 1"
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "ligne.pgn", fen, ["Kd2", "Kd4"])
    _lancer(backend, fen, "blancs", monkeypatch)
    _choisir_etape("repetition_sans_filet")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("etape") == "repetition_sans_filet")
    assert _dernier_etat(backend)["coups"] == []  # Alain a le trait, rien joué encore

    vb = backend.virtual_boards[-1]
    vb.post_move("e1f1")  # Kf1 : différent du Kd2 attendu
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_diverged") is True)
    assert _dernier_etat(backend)["rep_erreurs"] == 1
    # La réponse de l'ordinateur qui suit peut déjà être jouée au moment où
    # ceci est observé (pas de pause comme pour la recette) — seul le
    # premier coup d'Alain est garanti, pas la longueur exacte de la liste.
    assert _dernier_etat(backend)["coups"][0] == "Kf1"
    _arreter_finale()


def test_sans_filet_reprendre_ecart_au_premier_coup_remet_coups_alain_joues_a_zero(
    _finales_state_isolee, monkeypatch,
):
    """Issue #502, point 2 : écart au tout premier coup (aucune ouverture
    automatique de l'adversaire, comme test_sans_filet_ecart_au_premier_coup
    ci-dessus), puis repris — `coups_alain_joues` doit revenir à 0 pile
    comme avant l'écart, pas rester à 1 (sinon la confirmation "partie non
    terminée" se déclenche à tort au moindre changement d'étape, exactement
    le symptôme du rapport)."""
    backend = _finales_state_isolee
    fen = "8/8/8/8/4k3/8/4P3/4K3 w - - 0 1"
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "ligne.pgn", fen, ["Kd2", "Kd4"])
    _lancer(backend, fen, "blancs", monkeypatch)
    _choisir_etape("repetition_sans_filet")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("etape") == "repetition_sans_filet")
    assert _dernier_etat(backend)["coups_alain_joues"] == 0

    vb = backend.virtual_boards[-1]
    vb.post_move("e1f1")  # Kf1 : différent du Kd2 attendu
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_diverged") is True)

    ihm_port.get_action_queue().put({"type": "finale_reprendre_coup"})
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_diverged") is not True)
    etat_repris = _dernier_etat(backend)
    assert etat_repris["coups"] == []
    assert etat_repris["coups_alain_joues"] == 0
    assert etat_repris["rep_erreurs"] == 1  # l'erreur reste comptée
    assert etat_repris["rep_aides"] == 1
    _arreter_finale()


# Recette à 4 demi-coups (adversaire, Alain, adversaire, Alain) utilisée par
# les deux tests suivants — permet une divergence APRÈS au moins un coup
# réellement accepté par Alain ("plus loin" que le tout premier coup).
SAN_LIGNE_4_DEMI_COUPS = ["Kg8", "Qa2+", "Kh8", "Qa1+"]


def test_sans_filet_reprendre_ecart_plus_loin_decompte_coups_alain_joues(
    _finales_state_isolee, monkeypatch,
):
    """Issue #502, point 2 : même correctif, mais la divergence a lieu
    APRÈS un premier coup d'Alain déjà accepté normalement (pas sur le tout
    premier) — `coups_alain_joues` doit revenir à 1 (le seul coup
    réellement joué), pas à 2."""
    backend = _finales_state_isolee
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "ligne.pgn", FEN_MAT_BLANCS, SAN_LIGNE_4_DEMI_COUPS)
    _lancer(backend, FEN_MAT_BLANCS, "blancs", monkeypatch)
    _choisir_etape("repetition_sans_filet")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8"])

    vb = backend.virtual_boards[-1]
    vb.post_move("a1a2")  # Qa2+ : coup de la recette, accepté
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8", "Qa2+", "Kh8"])
    assert _dernier_etat(backend)["coups_alain_joues"] == 1

    vb2 = backend.virtual_boards[-1]
    vb2.post_move("a2b2")  # Qb2+ : écart (recette attendait Qa1+)
    # Pendant l'écart, "coups_alain_joues" (champ racine) vient de la
    # PartieFinale de continuation (_rep_overlay_libre ne le recouvre
    # jamais) — seul le coup de l'écart lui-même, jamais le cumul avec
    # rep.coups_alain_joues (qui n'apparaît qu'au résumé final).
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_diverged") is True)

    ihm_port.get_action_queue().put({"type": "finale_reprendre_coup"})
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_diverged") is not True)
    etat_repris = _dernier_etat(backend)
    assert etat_repris["coups"] == ["Kg8", "Qa2+", "Kh8"]  # de retour exactement avant l'écart
    assert etat_repris["coups_alain_joues"] == 1  # le coup de l'écart n'est plus compté
    assert etat_repris["rep_erreurs"] == 1
    assert etat_repris["rep_aides"] == 1
    _arreter_finale()


def test_sans_filet_deux_ecarts_successifs_premier_repris_second_jusqu_au_mat(
    _finales_state_isolee, monkeypatch,
):
    """Issue #502, point 2 : deux écarts successifs — le premier repris
    (coup de l'écart retiré du compte), le second suivi jusqu'à la fin
    RÉELLE de la partie (mat immédiat sur le coup divergent lui-même,
    jamais besoin de la réponse de l'adversaire). Le résumé final doit
    compter exactement les DEUX coups réellement joués par Alain (le coup
    de la recette accepté entre les deux écarts, puis le coup du second
    écart, qui mate) — jamais le coup du premier écart, repris."""
    backend = _finales_state_isolee
    _ecrire_pgn(config.FINALE_DEMOS_DIR, "ligne.pgn", FEN_MAT_BLANCS, SAN_LIGNE_4_DEMI_COUPS)
    _lancer(backend, FEN_MAT_BLANCS, "blancs", monkeypatch)
    _choisir_etape("repetition_sans_filet")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8"])

    # Premier écart (Qb1, au lieu de Qa2+) — repris ensuite.
    vb = backend.virtual_boards[-1]
    vb.post_move("a1b1")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_diverged") is True)

    ihm_port.get_action_queue().put({"type": "finale_reprendre_coup"})
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("rep_diverged") is not True)
    etat_repris = _dernier_etat(backend)
    assert etat_repris["coups"] == ["Kg8"]
    assert etat_repris["coups_alain_joues"] == 0
    assert etat_repris["rep_erreurs"] == 1
    assert etat_repris["rep_aides"] == 1

    # De retour sur la recette : le coup normal, accepté.
    vb2 = backend.virtual_boards[-1]
    vb2.post_move("a1a2")  # Qa2+
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("coups") == ["Kg8", "Qa2+", "Kh8"])
    assert _dernier_etat(backend)["coups_alain_joues"] == 1

    # Second écart (Qa8#, au lieu de Qa1+) : mate IMMÉDIATEMENT sur ce coup
    # lui-même — jamais repris cette fois, suivi jusqu'à la fin réelle.
    vb3 = backend.virtual_boards[-1]
    vb3.post_move("a2a8")
    assert _attendre(lambda: (_dernier_etat(backend) or {}).get("fin") is not None)
    etat_fin = _dernier_etat(backend)
    assert etat_fin["fin"] == {"gagnant": "blancs", "raison": "echec_et_mat"}
    assert etat_fin["rep_resume"] == {
        "ligne_titre": "ligne.pgn", "nb_coups": 2, "erreurs": 2, "aides": 1, "aussi_valables": None,
    }
    _arreter_finale()
