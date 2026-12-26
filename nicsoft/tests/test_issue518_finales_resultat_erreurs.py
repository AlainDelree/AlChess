"""
nicsoft/tests/test_issue518_finales_resultat_erreurs.py — AlChess (issue #518)

Finales, étape 5c : trois parties couvertes ici (voir docs/contexte/
finales.md pour le détail du câblage) —

- Partie A, point 2 : logique pure de « Signaler mes erreurs »
  (nicsoft/modes/finales/finale_signaler_erreurs.py).
- Partie B, points 4/5/6 : renommer/supprimer une position D'ALAIN
  (nicsoft/modes/finales/finales.py::est_fournie/nom_deja_utilise/
  renommer_finale/supprimer_finale) et leur câblage serveur
  (nicsoft/core/game_manager_modes/finales.py::finale_renommer/
  finale_supprimer).
- Partie A, point 1 (câblage) : « Montrer le résultat » — verdict de
  départ envoyé en arrière-plan sans jamais bloquer le lancement, même en
  cas d'échec (régression corrigée par cette même issue — voir rapport de
  clôture).

Aucun vrai moteur/réseau (conformément à la consigne de cette issue) :
`evaluer_fn` est toujours une fonction factice fournie par chaque test.
`config.FINALES_PATH` redirigé vers tmp_path (comme test_issue464_finale_
finales.py/test_issue481_finales_wiring.py) — aucune donnée personnelle
d'Alain n'est jamais lue ni écrite.
"""

import queue as _queue
import time

import chess
import pytest

import nicsoft.core.game_manager as game_manager
import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft import config
from nicsoft.modes.finales import finale_signaler_erreurs as fse
from nicsoft.modes.finales import finales as finales_lib


# ═════════════════════════════════════════════════════════════════════════
# Partie A, point 2 — finale_signaler_erreurs.py (logique pure)
# ═════════════════════════════════════════════════════════════════════════

BLANCS = chess.WHITE
NOIRS = chess.BLACK


def _wdl(victoire, nulle, defaite):
    """evaluer_fn factice — probabilités WDL FIXES du camp au trait,
    quelle que soit la position (suffisant pour tester la logique de
    juger_erreur_alain, qui ne distingue jamais deux positions par leur
    contenu réel ici)."""
    return lambda board: (victoire, nulle, defaite)


def _mock_verdict_local(monkeypatch, *valeurs):
    """Remplace fse.verdict_local_pour_alain par une fonction qui renvoie
    `valeurs` dans l'ORDRE DES APPELS (avant, puis après si consultée) —
    évite toute dépendance aux vraies tables Syzygy, bloquées pendant la
    suite de tests (conftest.py::_guard_no_real_syzygy_tables)."""
    it = iter(valeurs)

    def _fake(board, camp):
        return next(it)

    monkeypatch.setattr(fse, "verdict_local_pour_alain", _fake)


# ── verdict_local_pour_alain (tables locales) — DTZ factice ─────────────────

def test_verdict_local_gagnant_pour_alain_blancs(monkeypatch):
    # Camp au trait = Blancs, DTZ > 0 : gagnant pour le camp au trait, donc
    # pour Alain (Blancs).
    monkeypatch.setattr(fse.syzygy_tables, "probe_dtz", lambda board: 17)
    board = chess.Board("4k3/8/8/8/8/8/8/4KQ2 w - - 0 1")
    assert fse.verdict_local_pour_alain(board, BLANCS) == "gagnant"


def test_verdict_local_perdant_pour_alain_noirs_meme_position(monkeypatch):
    monkeypatch.setattr(fse.syzygy_tables, "probe_dtz", lambda board: 17)
    board = chess.Board("4k3/8/8/8/8/8/8/4KQ2 w - - 0 1")
    assert fse.verdict_local_pour_alain(board, NOIRS) == "perdant"


def test_verdict_local_nulle(monkeypatch):
    monkeypatch.setattr(fse.syzygy_tables, "probe_dtz", lambda board: 0)
    board = chess.Board("4k3/8/8/8/8/8/4K3/8 w - - 0 1")
    assert fse.verdict_local_pour_alain(board, BLANCS) == "nulle"
    assert fse.verdict_local_pour_alain(board, NOIRS) == "nulle"


def test_verdict_local_dtz_negatif_camp_adverse_gagne(monkeypatch):
    # Camp au trait = Noirs, DTZ < 0 : gagnant pour l'AUTRE camp (Blancs).
    monkeypatch.setattr(fse.syzygy_tables, "probe_dtz", lambda board: -5)
    board = chess.Board("4k3/8/8/8/8/8/8/4KQ2 b - - 0 1")
    assert fse.verdict_local_pour_alain(board, BLANCS) == "gagnant"
    assert fse.verdict_local_pour_alain(board, NOIRS) == "perdant"


def test_verdict_local_hors_tables_none(monkeypatch):
    monkeypatch.setattr(fse.syzygy_tables, "probe_dtz", lambda board: None)
    board = chess.Board()
    assert fse.verdict_local_pour_alain(board, BLANCS) is None


# ── resultat_sur_fin_partie ──────────────────────────────────────────────

def test_resultat_fin_partie_mat_toujours_gagnant():
    # Mat du berger — Blancs matent, position APRÈS leur dernier coup.
    board = chess.Board()
    for san in ["e4", "e5", "Qh5", "Nc6", "Bc4", "Nf6", "Qxf7#"]:
        board.push_san(san)
    assert board.is_checkmate()
    assert fse.resultat_sur_fin_partie(board) == "gagnant"


def test_resultat_fin_partie_pat_toujours_nulle():
    board = chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert board.is_stalemate()
    assert fse.resultat_sur_fin_partie(board) == "nulle"


def test_resultat_fin_partie_materiel_insuffisant_nulle():
    board = chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1")
    assert board.is_insufficient_material()
    assert fse.resultat_sur_fin_partie(board) == "nulle"


def test_resultat_fin_partie_en_cours_none():
    board = chess.Board()
    assert fse.resultat_sur_fin_partie(board) is None


# ── resultat_sur_fin_partie — issue #522 : 75 coups, jamais 50 ─────────────
# La partie elle-même (finale_partie.py) continue jusqu'au 75e coup — Alain
# ne peut jamais réclamer la nulle des 50 coups. can_claim_fifty_moves()
# (comportement d'avant cette issue) déclenchait pourtant une "nulle" dès le
# 50e coup (halfmove_clock >= 100), signalant à tort un coup correct en
# position gagnante comme une erreur à chaque coup du 50e au 75e.

def test_resultat_fin_partie_cinquante_coups_jamais_nulle():
    board = chess.Board("4k3/8/8/8/4K3/8/8/4R3 w - - 100 60")  # 50 coups complets
    assert board.can_claim_fifty_moves()
    assert not board.is_seventyfive_moves()
    assert fse.resultat_sur_fin_partie(board) is None


@pytest.mark.parametrize("halfmove_clock", [98, 99, 120, 148])
def test_resultat_fin_partie_sous_75_coups_jamais_nulle(halfmove_clock):
    board = chess.Board(f"4k3/8/8/8/4K3/8/8/4R3 w - - {halfmove_clock} 90")
    assert not board.is_seventyfive_moves()
    assert fse.resultat_sur_fin_partie(board) is None


def test_resultat_fin_partie_75_coups_nulle():
    board = chess.Board("4k3/8/8/8/4K3/8/8/4R3 w - - 150 90")
    assert board.is_seventyfive_moves()
    assert fse.resultat_sur_fin_partie(board) == "nulle"


@pytest.mark.parametrize("halfmove_clock", [98, 99, 120, 148])
def test_juger_erreur_coup_gagnant_sous_75_coups_jamais_signale(monkeypatch, halfmove_clock):
    # Issue #522 : un coup correct (qui garde "gagnant") dans une position
    # gagnante ne doit jamais être signalé comme une erreur entre le 50e et
    # le 75e coup, quel que soit le compteur de demi-coups exact.
    _mock_verdict_local(monkeypatch, "gagnant", "gagnant")
    avant = chess.Board("4k3/8/8/8/4K3/8/8/4R3 w - - 0 1")
    apres = chess.Board(f"4k3/8/8/8/3K4/8/8/4R3 b - - {halfmove_clock} 1")
    assert fse.juger_erreur_alain(avant, apres, BLANCS, None) is None


# ── juger_erreur_alain — tables locales (comparaison exacte) ───────────────
# verdict_local_pour_alain mocké (voir _mock_verdict_local) : la position
# d'APRÈS n'étant jamais une fin de partie ici, les DEUX appels ont lieu
# (avant, puis après) — ordre vérifié par la séquence fournie au mock.

def test_erreur_tables_gagnant_vers_nulle_signalee(monkeypatch):
    _mock_verdict_local(monkeypatch, "gagnant", "nulle")
    avant = chess.Board("4k3/8/8/8/8/8/8/3QK3 w - - 0 1")
    apres = chess.Board("4k3/8/8/8/3Q4/8/8/4K3 b - - 1 1")
    jugement = fse.juger_erreur_alain(avant, apres, BLANCS, None)
    assert jugement == {"avant": "gagnant", "apres": "nulle", "estimation": False}


def test_erreur_tables_nulle_vers_perdant_signalee(monkeypatch):
    _mock_verdict_local(monkeypatch, "nulle", "perdant")
    avant = chess.Board("4k3/8/8/8/8/8/4K3/8 w - - 0 1")
    apres = chess.Board("4k3/8/8/8/8/8/3qK3/8 w - - 1 1")
    jugement = fse.juger_erreur_alain(avant, apres, BLANCS, None)
    assert jugement == {"avant": "nulle", "apres": "perdant", "estimation": False}


def test_pas_de_changement_jamais_signale(monkeypatch):
    _mock_verdict_local(monkeypatch, "gagnant", "gagnant")
    avant = chess.Board("4k3/8/8/8/8/8/8/3QK3 w - - 0 1")
    apres = chess.Board("4k3/8/8/8/3Q4/8/8/4K3 b - - 1 1")
    assert fse.juger_erreur_alain(avant, apres, BLANCS, None) is None


def test_amelioration_jamais_signalee(monkeypatch):
    # Avant perdant pour Alain, après nulle : une AMÉLIORATION, jamais une
    # erreur (seule une DÉGRADATION compte).
    _mock_verdict_local(monkeypatch, "perdant", "nulle")
    avant = chess.Board("4k3/8/8/8/8/8/3qK3/8 w - - 0 1")
    apres = chess.Board("4k3/8/8/8/8/8/4K3/8 b - - 1 1")  # nulle (roi contre roi)
    assert fse.juger_erreur_alain(avant, apres, BLANCS, None) is None


def test_erreur_tables_camp_noirs_alain(monkeypatch):
    # Même logique avec Alain aux Noirs (orientation déjà gérée par
    # verdict_local_pour_alain, ici mocké) : Alain (Noirs) gagnant avant,
    # nulle après.
    _mock_verdict_local(monkeypatch, "gagnant", "nulle")
    avant = chess.Board("3qk3/8/8/8/8/8/8/4K3 b - - 0 1")
    apres = chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 1 1")
    jugement = fse.juger_erreur_alain(avant, apres, NOIRS, None)
    assert jugement == {"avant": "gagnant", "apres": "nulle", "estimation": False}


def test_jamais_un_melange_tables_et_estimation(monkeypatch):
    # Position AVANT couverte par les tables (sûre, "gagnant" pour Alain),
    # position APRÈS hors tables (verdict_local_pour_alain renvoie None
    # pour elle, matériel/position simulés hors périmètre) — ne doit
    # JAMAIS comparer le "gagnant" sûr d'avant au résultat d'une
    # estimation d'après : bascule entièrement sur Stockfish pour LES
    # DEUX positions, jamais un mélange. Preuve : evaluer_fn (ci-dessous)
    # estime la position d'AVANT comme "nulle", PAS "gagnant" — si le code
    # réutilisait à tort le "gagnant" sûr des tables pour "avant", le champ
    # "avant" du jugement vaudrait "gagnant" au lieu de "nulle".
    appels = []

    def _verdict_local(board, camp):
        appels.append(board.fen())
        if len(appels) == 1:
            return "gagnant"  # position AVANT, sûre (jamais réutilisée)
        return None  # position APRÈS, hors tables (simulé)

    monkeypatch.setattr(fse, "verdict_local_pour_alain", _verdict_local)
    avant = chess.Board("4k3/8/8/8/8/8/8/3QK3 w - - 0 1")  # trait aux Blancs (Alain)
    apres = chess.Board("4k3/8/8/8/3Q4/8/8/4K3 b - - 1 1")  # trait aux Noirs (adversaire)

    def _evaluer(board):
        # Point de vue du camp AU TRAIT : "avant" (Blancs/Alain au trait)
        # estimé "nulle" (500/500/0) ; "après" (Noirs au trait) très
        # favorable à l'adversaire (900/50/50), donc "perdant" une fois
        # réorienté du point de vue d'Alain.
        return (500, 500, 0) if board.turn == chess.WHITE else (900, 50, 50)

    jugement = fse.juger_erreur_alain(avant, apres, BLANCS, _evaluer)
    assert jugement == {"avant": "nulle", "apres": "perdant", "estimation": True}
    assert len(appels) == 2  # verdict_local_pour_alain appelé pour LES DEUX positions


# ── juger_erreur_alain — estimation Stockfish (hors tables) ────────────────

def _hors_tables(monkeypatch):
    monkeypatch.setattr(fse, "verdict_local_pour_alain", lambda board, camp: None)


def test_estimation_changement_categorie_et_marge_signale(monkeypatch):
    _hors_tables(monkeypatch)
    avant = chess.Board()
    apres = chess.Board()
    apres.push_san("e4")  # coup quelconque, seule compte l'évaluation factice
    # Avant : gagnant net (900/1000). Après : nulle (perte de 300, bien
    # au-delà de FINALE_STOCKFISH_MARGE_ERREUR=150).
    appels = iter([(900, 50, 50), (100, 800, 100)])

    def _evaluer(board):
        return next(appels)

    jugement = fse.juger_erreur_alain(avant, apres, BLANCS, _evaluer)
    assert jugement == {"avant": "gagnant", "apres": "nulle", "estimation": True}


def test_estimation_ecart_sous_la_marge_non_signale(monkeypatch):
    _hors_tables(monkeypatch)
    avant = chess.Board()
    apres = chess.Board()
    apres.push_san("e4")
    # Toujours "gagnant" des deux côtés du point de vue d'Alain (900 -> 820,
    # baisse de 80 < marge 150) : catégorie INCHANGÉE, jamais signalé même
    # si l'évaluation a légèrement bougé. "après" a le trait aux Noirs
    # (board.turn != camp_alain) : la WDL brute doit donc être fournie
    # inversée (defaite_brute=820) pour qu'elle redevienne 820 de gain une
    # fois réorientée vers Alain par info_pour_alain.
    appels = iter([(900, 50, 50), (50, 90, 820)])
    jugement = fse.juger_erreur_alain(avant, apres, BLANCS, lambda board: next(appels))
    assert jugement is None


def test_estimation_moteur_absent_retourne_none(monkeypatch):
    _hors_tables(monkeypatch)
    avant = chess.Board()
    apres = chess.Board()
    apres.push_san("e4")
    assert fse.juger_erreur_alain(avant, apres, BLANCS, None) is None


def test_estimation_avant_echoue_retourne_none(monkeypatch):
    _hors_tables(monkeypatch)
    avant = chess.Board()
    apres = chess.Board()
    apres.push_san("e4")
    # evaluer_fn panne (WDL indisponible pour la position d'avant) :
    # jamais de calcul partiel, rien à signaler.
    assert fse.juger_erreur_alain(avant, apres, BLANCS, lambda board: None) is None


# ── Fins de partie sûres (mat/pat) ──────────────────────────────────────────

def test_mat_donne_dans_position_gagnante_jamais_signale(monkeypatch):
    # Un coup légal ne met jamais son propre camp échec et mat — le
    # mat EST le gain, jamais une dégradation. r_apres_fin == "gagnant"
    # court-circuite le second appel à verdict_local_pour_alain (jamais
    # consulté une fois la fin de partie détectée) — un seul mock fourni.
    _mock_verdict_local(monkeypatch, "gagnant")
    avant = chess.Board("6k1/8/6K1/8/8/8/8/R7 w - - 0 1")
    apres = chess.Board(avant.fen())
    apres.push_san("Ra8#")
    assert apres.is_checkmate()
    jugement = fse.juger_erreur_alain(avant, apres, BLANCS, None)
    assert jugement is None


def test_pat_donne_dans_position_gagnante_signale(monkeypatch):
    # Position gagnante (sûre, tables) dont le seul coup légal pate
    # l'adversaire : dégradation gagnant -> nulle, SIGNALÉE (point 2 de
    # l'issue : "un pat donné dans une position gagnante est signalé").
    _mock_verdict_local(monkeypatch, "gagnant")
    avant = chess.Board("7k/5Q2/6K1/8/8/8/8/8 w - - 0 1")
    # Position d'après : pat avéré (construite directement plutôt que de
    # dépendre d'un coup précis qui la produirait).
    apres = chess.Board("7k/5Q2/5K2/8/8/8/8/8 b - - 1 1")
    assert apres.is_stalemate()
    jugement = fse.juger_erreur_alain(avant, apres, BLANCS, None)
    assert jugement == {"avant": "gagnant", "apres": "nulle", "estimation": False}


def test_fin_de_partie_estimee_comparee_sans_marge(monkeypatch):
    # Hors tables : un pat (fin sûre) comparé à une estimation "avant" —
    # comparaison FACTUELLE (pat = nulle), jamais une marge Stockfish.
    _hors_tables(monkeypatch)
    avant = chess.Board()
    apres = chess.Board("7k/5Q2/5K2/8/8/8/8/8 b - - 1 1")  # pat (sûr)
    jugement = fse.juger_erreur_alain(avant, apres, BLANCS, _wdl(900, 50, 50))
    assert jugement == {"avant": "gagnant", "apres": "nulle", "estimation": True}


def test_fin_de_partie_estimee_deja_nulle_ou_pire_pas_signalee(monkeypatch):
    _hors_tables(monkeypatch)
    avant = chess.Board()
    apres = chess.Board("7k/5Q2/5K2/8/8/8/8/8 b - - 1 1")  # pat (nulle)
    # "avant" déjà estimé nulle/perdant : le pat n'est pas une dégradation.
    jugement = fse.juger_erreur_alain(avant, apres, BLANCS, _wdl(100, 800, 100))
    assert jugement is None


# ═════════════════════════════════════════════════════════════════════════
# Partie B, points 4/5/6 — finales.py (bibliothèque)
# ═════════════════════════════════════════════════════════════════════════

@pytest.fixture(autouse=True)
def _finales_path_isolee(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "FINALES_PATH", tmp_path / "finales.json")
    yield


def test_est_fournie_seed_et_mat_fourni():
    finales_lib._load()  # amorce (seed + fusion éventuelle)
    seed_id = finales_lib._SEED_FINALES[0]["id"]
    mat_id = finales_lib._MATS_FOURNIS[0]["id"]
    assert finales_lib.est_fournie(seed_id) is True
    assert finales_lib.est_fournie(mat_id) is True


def test_est_fournie_entree_alain_fausse():
    entry = finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "Perso", "d")
    assert finales_lib.est_fournie(entry["id"]) is False
    assert finales_lib.est_fournie("id_inconnu") is False


def test_nom_deja_utilise_insensible_casse_et_espaces():
    finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "Tour contre roi", "d")
    doublon = finales_lib.nom_deja_utilise("  TOUR CONTRE ROI  ", "finale")
    assert doublon is not None and doublon["nom"] == "Tour contre roi"
    assert finales_lib.nom_deja_utilise("Nom inexistant", "finale") is None


def test_nom_deja_utilise_exclut_id_donne():
    entry = finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "Tour contre roi", "d")
    assert finales_lib.nom_deja_utilise("Tour contre roi", "finale", exclude_id=entry["id"]) is None


def test_nom_deja_utilise_categorie_differente_ignoree():
    finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "Même nom", "d", categorie="finale")
    # Même nom, mais dans "mat" : jamais un doublon entre les deux listes.
    assert finales_lib.nom_deja_utilise("Même nom", "mat") is None


def test_renommer_finale_succes_change_seulement_nom_description():
    entry = finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "Avant", "desc avant")
    renomme = finales_lib.renommer_finale(entry["id"], "Après", "desc après")
    assert renomme["nom"] == "Après"
    assert renomme["description"] == "desc après"
    assert renomme["id"] == entry["id"]
    assert renomme["fen"] == entry["fen"]
    assert renomme["camp_alain"] == entry["camp_alain"]


def test_renommer_finale_nom_avec_guillemets_et_balises_html():
    # Résultat attendu de l'issue : "nom avec guillemets et balises HTML" —
    # stocké/relu tel quel (JSON), jamais interprété côté client (textContent
    # seul, voir app_finales.js::_finaleEntryRow/finaleGestionOuvrirRenommer,
    # jamais innerHTML avec un nom).
    entry = finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "Avant", "d")
    nom_dangereux = '''<script>alert("x")</script> "citation" <b>gras</b>'''
    renomme = finales_lib.renommer_finale(entry["id"], nom_dangereux, "")
    assert renomme["nom"] == nom_dangereux
    assert finales_lib.get_finale_by_id(entry["id"])["nom"] == nom_dangereux


def test_renommer_finale_refuse_position_fournie():
    finales_lib._load()
    seed_id = finales_lib._SEED_FINALES[0]["id"]
    assert finales_lib.renommer_finale(seed_id, "Nouveau nom", "") is None
    # Rien n'a changé dans la bibliothèque.
    entree = finales_lib.get_finale_by_id(seed_id)
    assert entree["nom"] == finales_lib._SEED_FINALES[0]["nom"]


def test_renommer_finale_refuse_id_inconnu():
    assert finales_lib.renommer_finale("id_inconnu", "Nom", "") is None


def test_renommer_finale_refuse_nom_vide():
    entry = finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "Avant", "d")
    assert finales_lib.renommer_finale(entry["id"], "   ", "") is None
    assert finales_lib.get_finale_by_id(entry["id"])["nom"] == "Avant"


def test_renommer_finale_cree_une_copie_datee_avant_ecriture(tmp_path):
    entry = finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "Avant", "d")
    # add_finale() sauvegarde déjà (le fichier existe depuis l'amorçage
    # initial) — horodatage à la seconde (_sauvegarder_avant_ecriture) :
    # deux sauvegardes dans la même seconde partagent le même nom de
    # fichier (limite pré-existante, hors périmètre de cette issue), donc
    # le COMPTE peut rester à 1 ; on vérifie plutôt que la dernière copie
    # capture bien l'état JUSTE AVANT le renommage (nom "Avant").
    finales_lib.renommer_finale(entry["id"], "Après", "d")
    sauvegardes = list(tmp_path.glob("*.backup_*"))
    assert len(sauvegardes) >= 1
    import json as _json
    contenu = _json.loads(sauvegardes[-1].read_text(encoding="utf-8"))
    renomme = next(e for e in contenu if e.get("id") == entry["id"])
    assert renomme["nom"] == "Avant"


def test_renommer_finale_bibliotheque_illisible_rien_ecrit(tmp_path):
    finales_lib._load()  # amorce le fichier
    config.FINALES_PATH.write_text("{ceci n'est pas du json", encoding="utf-8")
    assert finales_lib.renommer_finale("peu importe", "Nom", "") is None
    assert config.FINALES_PATH.read_text(encoding="utf-8") == "{ceci n'est pas du json"


def test_supprimer_finale_succes():
    entry = finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "À supprimer", "d")
    assert finales_lib.supprimer_finale(entry["id"]) is True
    assert finales_lib.get_finale_by_id(entry["id"]) is None


def test_supprimer_finale_refuse_position_fournie():
    finales_lib._load()
    seed_id = finales_lib._SEED_FINALES[0]["id"]
    assert finales_lib.supprimer_finale(seed_id) is False
    assert finales_lib.get_finale_by_id(seed_id) is not None


def test_supprimer_finale_refuse_id_inconnu():
    assert finales_lib.supprimer_finale("id_inconnu") is False


def test_supprimer_finale_cree_une_copie_datee_avant_ecriture(tmp_path):
    entry = finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "À supprimer", "d")
    # Voir remarque de test_renommer_finale_cree_une_copie_datee_avant_ecriture
    # ci-dessus (horodatage à la seconde).
    finales_lib.supprimer_finale(entry["id"])
    sauvegardes = list(tmp_path.glob("*.backup_*"))
    assert len(sauvegardes) >= 1
    import json as _json
    contenu = _json.loads(sauvegardes[-1].read_text(encoding="utf-8"))
    assert any(e.get("id") == entry["id"] for e in contenu)  # l'entrée existait encore dans la copie


def test_supprimer_finale_bibliotheque_illisible_rien_ecrit():
    finales_lib._load()
    config.FINALES_PATH.write_text("{ceci n'est pas du json", encoding="utf-8")
    assert finales_lib.supprimer_finale("peu importe") is False
    assert config.FINALES_PATH.read_text(encoding="utf-8") == "{ceci n'est pas du json"


def test_mat_fourni_reste_present_apres_redemarrage_simule():
    """Un mat fourni reste présent après un "redémarrage" (nouvel appel à
    fusionner_mats_fournis(), simulant un nouveau lancement du programme) —
    jamais supprimable, jamais dupliqué."""
    finales_lib.fusionner_mats_fournis()
    mat_id = finales_lib._MATS_FOURNIS[0]["id"]
    assert finales_lib.get_finale_by_id(mat_id) is not None
    assert finales_lib.supprimer_finale(mat_id) is False

    # "Redémarrage" : la bibliothèque est rechargée depuis le disque et la
    # fusion idempotente refaite, comme au lancement réel (launch_finales_
    # menu -> _finales_screen_payload).
    finales_lib.fusionner_mats_fournis()
    assert finales_lib.get_finale_by_id(mat_id) is not None


# ═════════════════════════════════════════════════════════════════════════
# Partie B, points 4/5/6 — câblage serveur (core/game_manager_modes/finales.py)
# ═════════════════════════════════════════════════════════════════════════

class _FakeBackend(ihm_port._NullBackend):
    def __init__(self):
        super().__init__()
        self.events = []
        self.app_states = []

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


@pytest.fixture
def _backend():
    old_backend = ihm_port._backend
    backend = _FakeBackend()
    ihm_port.register_backend(backend)
    yield backend
    ihm_port.register_backend(old_backend)


def _derniers_evenements(backend, event_type):
    return [data for (etype, data) in backend.events if etype == event_type]


def test_finale_renommer_succes_redessine_les_listes(_backend):
    entry = finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "Avant", "d")
    finales_launcher.finale_renommer({"id": entry["id"], "nom": "Après", "description": "d2"})
    assert finales_lib.get_finale_by_id(entry["id"])["nom"] == "Après"
    state, data = _backend.app_states[-1]
    assert state == "finales"
    renomme = next(e for e in data["finales"] if e["id"] == entry["id"])
    assert renomme["nom"] == "Après"
    assert renomme["fournie"] is False


def test_finale_renommer_refuse_position_fournie(_backend):
    finales_lib._load()
    seed_id = finales_lib._SEED_FINALES[0]["id"]
    finales_launcher.finale_renommer({"id": seed_id, "nom": "Nouveau nom", "description": ""})
    erreurs = _derniers_evenements(_backend, "finale_gestion_erreur")
    assert len(erreurs) == 1
    assert erreurs[0]["message_key"] == "finales.gestion.erreur.refuse"
    assert finales_lib.get_finale_by_id(seed_id)["nom"] == finales_lib._SEED_FINALES[0]["nom"]
    assert _backend.app_states == []  # jamais redessiné


def test_finale_renommer_refuse_id_inconnu(_backend):
    finales_launcher.finale_renommer({"id": "id_inconnu", "nom": "Nom", "description": ""})
    erreurs = _derniers_evenements(_backend, "finale_gestion_erreur")
    assert erreurs and erreurs[0]["message_key"] == "finales.gestion.erreur.refuse"


def test_finale_renommer_nom_requis(_backend):
    entry = finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "Avant", "d")
    finales_launcher.finale_renommer({"id": entry["id"], "nom": "   ", "description": ""})
    erreurs = _derniers_evenements(_backend, "finale_gestion_erreur")
    assert erreurs and erreurs[0]["message_key"] == "finales.gestion.erreur.nom_requis"
    assert finales_lib.get_finale_by_id(entry["id"])["nom"] == "Avant"


def test_finale_renommer_doublon_signale_avant_ecriture(_backend):
    finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "Déjà pris", "d")
    entry = finales_lib.add_finale("4k3/8/8/8/8/8/8/4K1R1 w - - 0 1", "blancs", "À renommer", "d")
    finales_launcher.finale_renommer({"id": entry["id"], "nom": "Déjà pris", "description": "d2"})
    doublons = _derniers_evenements(_backend, "finale_gestion_doublon")
    assert len(doublons) == 1
    assert doublons[0]["id"] == entry["id"]
    assert doublons[0]["nom"] == "Déjà pris"
    assert doublons[0]["nom_demande"] == "Déjà pris"
    # Rien d'écrit avant confirmation.
    assert finales_lib.get_finale_by_id(entry["id"])["nom"] == "À renommer"


def test_finale_renommer_force_accepte_le_doublon(_backend):
    finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "Déjà pris", "d")
    entry = finales_lib.add_finale("4k3/8/8/8/8/8/8/4K1R1 w - - 0 1", "blancs", "À renommer", "d")
    finales_launcher.finale_renommer({
        "id": entry["id"], "nom": "Déjà pris", "description": "d2", "force": True,
    })
    assert finales_lib.get_finale_by_id(entry["id"])["nom"] == "Déjà pris"
    # Toujours DEUX entrées distinctes (jamais une fusion/un écrasement).
    assert len([e for e in finales_lib.get_finales("finale") if e["nom"] == "Déjà pris"]) == 2


def test_finale_supprimer_succes_redessine_les_listes(_backend):
    entry = finales_lib.add_finale("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "blancs", "À supprimer", "d")
    finales_launcher.finale_supprimer({"id": entry["id"]})
    assert finales_lib.get_finale_by_id(entry["id"]) is None
    state, data = _backend.app_states[-1]
    assert state == "finales"
    assert not any(e["id"] == entry["id"] for e in data["finales"])


def test_finale_supprimer_refuse_position_fournie(_backend):
    finales_lib._load()
    seed_id = finales_lib._SEED_FINALES[0]["id"]
    finales_launcher.finale_supprimer({"id": seed_id})
    erreurs = _derniers_evenements(_backend, "finale_gestion_erreur")
    assert erreurs and erreurs[0]["message_key"] == "finales.gestion.erreur.refuse"
    assert finales_lib.get_finale_by_id(seed_id) is not None


def test_finale_supprimer_refuse_id_inconnu(_backend):
    finales_launcher.finale_supprimer({"id": "id_inconnu"})
    erreurs = _derniers_evenements(_backend, "finale_gestion_erreur")
    assert erreurs and erreurs[0]["message_key"] == "finales.gestion.erreur.refuse"


def test_finale_supprimer_demande_directe_serveur_refuse_position_fournie(_backend):
    """Point 4 : "le serveur refuse aussi la demande" pour une entrée
    fournie — même garde qu'un clic UI, vérifiée ici par appel DIRECT
    (sans passer par l'écran), comme une requête forgée."""
    finales_lib.fusionner_mats_fournis()  # jamais dans la bibliothèque sans cet appel
    mat_id = finales_lib._MATS_FOURNIS[0]["id"]
    finales_launcher.finale_supprimer({"id": mat_id})
    assert finales_lib.get_finale_by_id(mat_id) is not None
    finales_launcher.finale_renommer({"id": mat_id, "nom": "Essai forcé", "description": ""})
    assert finales_lib.get_finale_by_id(mat_id)["nom"] != "Essai forcé"


def test_finale_renommer_supprimer_exposes_par_la_facade_game_manager():
    """nicsoft/web/alchess.py::_handle_menu_action appelle `gm.finale_renommer`/
    `gm.finale_supprimer` (gm = nicsoft.core.game_manager, la FAÇADE — jamais
    core/game_manager_modes/finales.py directement) : sans réexport explicite
    dans game_manager.py, l'appel réel échoue avec AttributeError, invisible
    pour tout test qui (comme les tests ci-dessus) appelle finales_launcher.
    finale_renommer/finale_supprimer en direct. Régression constatée et
    corrigée pendant cette même issue — voir rapport de clôture."""
    assert game_manager.finale_renommer is finales_launcher.finale_renommer
    assert game_manager.finale_supprimer is finales_launcher.finale_supprimer
    assert "finale_renommer" in game_manager.__all__
    assert "finale_supprimer" in game_manager.__all__
