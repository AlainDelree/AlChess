"""
nicsoft/tests/test_issue489_finale_coup_du.py — AlChess (issue #489, étape 3b)

« Montrer le coup que j'aurais dû jouer » — jugement du coup d'Alain
(nicsoft/modes/finales/finale_coup_du.py) et câblage dans PartieFinale
(finale_partie.py) et le lanceur (core/game_manager_modes/finales.py).

Aucune vraie table Syzygy ni vrai moteur (consigne de l'issue) :
`syzygy_tables.distances_dtz_coups_preservant_resultat` est directement
patché avec un dict construit à la main (même procédé que
test_issue487_finales_aides.py::test_finale_indice_corrige_promotion_dame_avant_tour_issue488)
pour la branche "tables" ; un `evaluer_coup_fn` factice pour la branche
"hors tables". config.json de test isolé (tmp_path) pour les tests de
wiring.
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
from nicsoft.core.config_manager import save_config
from nicsoft.core.game_manager_modes.state import set_virtual_mode
from nicsoft.modes.finales import finale_coup_du, finale_partie as fp
from nicsoft.modes.finales import finales as finales_lib
from nicsoft.modes.finales import syzygy_tables


def _attendre(predicat, timeout=5.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if predicat():
            return True
        time.sleep(0.02)
    return False


# Position commune aux tests "tables" : Kd7+Pe7 (blancs, Alain) vs Kb2
# (noirs) — un pion sur le point de promouvoir ET des coups de roi lents,
# même position que test_issue487_finales_aides.py (issue #488).
_BOARD_PROMOTION = "8/3KP3/8/8/8/8/1k6/8 w - - 0 1"


def _jouer_fn_jamais_appele(board):
    raise AssertionError("jouer_fn ne doit être appelé que par le repli hors tables")


# ── A1. Faute (tables) : gagnant -> nulle/perte, nulle -> perte ────────────

def test_faute_gagnant_vers_nulle_bon_coup_est_celui_de_l_indice():
    distances_gagnantes = {
        "e7e8q": 1, "e7e8r": 1, "e7e8b": 1, "e7e8n": 1,
        "d7d8": 2, "d7c8": 2, "d7c7": 2, "d7e6": 2, "d7d6": 2, "d7c6": 2,
        # "d7e8" volontairement ABSENT : le coup qu'Alain va jouer ne
        # préserve pas le gain (dégradation gagnant -> nulle/perte).
    }
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={
            "resultat": 1, "distances": distances_gagnantes,
            "distances_phase_suivante": {
                "e7e8q": 14, "e7e8r": 24, "e7e8b": 30, "e7e8n": 40,
                "d7d8": 2, "d7c8": 2, "d7c7": 2, "d7e6": 2, "d7d6": 2, "d7c6": 2,
            },
            "zeroing": {"e7e8q", "e7e8r", "e7e8b", "e7e8n"},
            "mats": frozenset(),
        },
    ):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("d7e8"),
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
        )
    assert jugement == {"coup_uci": "e7e8q", "coup_san": "e8=Q", "raison": "gaffe"}


def test_faute_nulle_vers_perte():
    distances_nulles = {"d7c6": 0, "d7d6": 0}  # tiennent la nulle
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={"resultat": 0, "distances": distances_nulles},
    ):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("d7e8"),  # pas dans distances_nulles
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
        )
    assert jugement is not None
    assert jugement["raison"] == "gaffe"
    assert jugement["coup_uci"] == "d7c6"  # premier par ordre alphabétique (nulle, voir finale_indice)


def test_deja_perdant_jamais_signale_meme_coup_hors_distances():
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={"resultat": -1, "distances": {"d7c6": 5}},
    ):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("d7d8"),
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
        )
    assert jugement is None


def test_coup_qui_tient_la_nulle_jamais_signale():
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={"resultat": 0, "distances": {"d7c6": 0, "d7d6": 0}},
    ):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("d7c6"),  # tient la nulle
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
        )
    assert jugement is None


# ── A2. Gagnant mais inutile (tables seulement) ────────────────────────────

_INFO_PROMOTION = {
    "resultat": 1,
    "distances": {
        "e7e8q": 1, "e7e8r": 1, "e7e8b": 1, "e7e8n": 1,
        "d7d8": 2, "d7c8": 2, "d7c7": 2, "d7e6": 2, "d7d6": 2, "d7c6": 2, "d7e8": 2,
    },
    "distances_phase_suivante": {
        "e7e8q": 10, "e7e8r": 16, "e7e8b": 17, "e7e8n": 40,
        "d7d8": 2, "d7c8": 2, "d7c7": 2, "d7e6": 2, "d7d6": 2, "d7c6": 2, "d7e8": 2,
    },
    "zeroing": {"e7e8q", "e7e8r", "e7e8b", "e7e8n"},
    "mats": frozenset(),
}


def test_promotion_dame_jamais_signalee_gagnant_inutile():
    """La dame est la promotion la plus rapide (phase_suivante=10, la
    meilleure) — jamais signalée, quel que soit le seuil."""
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=_INFO_PROMOTION):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("e7e8q"),
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
        )
    assert jugement is None


def test_gagnant_inutile_juste_sous_le_seuil_pas_signale():
    # e7e8r : phase_suivante=16, meilleure (dame)=10 -> écart=6 (== seuil).
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=_INFO_PROMOTION):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("e7e8r"),
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
            seuil_gagnant_inutile=6,
        )
    assert jugement is None


def test_gagnant_inutile_juste_au_dessus_du_seuil_signale():
    # e7e8b : phase_suivante=17, meilleure (dame)=10 -> écart=7 (> seuil 6).
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=_INFO_PROMOTION):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("e7e8b"),
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
            seuil_gagnant_inutile=6,
        )
    assert jugement == {"coup_uci": "e7e8q", "coup_san": "e8=Q", "raison": "gagnant_mais_inutile"}


def test_gagnant_inutile_coup_non_zeroing_compare_au_minimum_global():
    # d7e8 (roi, distance 2) comparé au minimum global (1, une promotion)
    # -> écart = 1, sous le seuil par défaut (6) : pas signalé.
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=_INFO_PROMOTION):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("d7e8"),
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
        )
    assert jugement is None


def test_gagnant_inutile_en_cas_de_doute_rien_signale():
    """Coup de pion/prise annoncé "zeroing" mais absent de
    distances_phase_suivante (incohérence des données) : aucun jugement,
    jamais une distance inventée."""
    info = {
        "resultat": 1,
        "distances": {"e7e8q": 1, "d7d8": 2},
        "distances_phase_suivante": {"d7d8": 2},  # "e7e8q" absent exprès
        "zeroing": {"e7e8q"},
        "mats": frozenset(),
    }
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=info):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("e7e8q"),
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
        )
    assert jugement is None


# ── A2bis. Gagnant mais inutile AVEC LA VRAIE DISTANCE AU MAT (issue #490) ─
# Position et distances du tableau de l'issue #490 (8/3K2k1/8/4P3/8/8/8/8 w,
# juste avant 5. Kc8 du scénario rapporté par Alain) : e6 (meilleur)=19,
# Kd6=21, Ke7/Ke8=23, Kc8/Kd8/Kc7/Kc6=23 — toutes des distances RÉELLES au
# mat, en demi-coups, CE COUP COMPRIS (dtm_fn simulé : jamais un vrai appel
# réseau, consigne de l'issue). Seuil par défaut
# config.FINALE_SEUIL_GAGNANT_INUTILE_DTM_DEMI_COUPS = 4.

_BOARD_ISSUE490 = "8/3K2k1/8/4P3/8/8/8/8 w - - 0 1"

# distances_dtz_coups_preservant_resultat locale pour cette position : peu
# importe les valeurs exactes (jamais consultées une fois dtm_fn complet et
# disponible) — seul l'ENSEMBLE des clés de "distances" compte (détermine
# quels coups sont candidats "gagnant mais inutile").
_INFO_ISSUE490 = {
    "resultat": 1,
    "distances": {"e5e6": 1, "d7d6": 1, "d7e7": 1, "d7e8": 1, "d7c8": 1, "d7d8": 1, "d7c7": 1, "d7c6": 1},
    "distances_phase_suivante": {"e5e6": 1},
    "zeroing": {"e5e6"},
    "mats": frozenset(),
}

# "Enfant" (point de vue de l'adversaire après le coup, voir
# finale_tablebase.distances_dtm_coups) : dtm_enfant = distance_totale - 1,
# signe quelconque (abs() pris par distances_dtm_coups) — valeurs choisies
# ici déjà en magnitude "enfant" pour coller exactement au tableau de
# l'issue (distance totale = 1 + |dtm_enfant|).
def _dtm_fn_issue490(fen):
    return {"e5e6": 18, "d7d6": 20, "d7e7": 22, "d7e8": 22, "d7c8": 22, "d7d8": 22, "d7c7": 22, "d7c6": 22}


def test_dtm_e6_jamais_signale_est_le_meilleur():
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=_INFO_ISSUE490):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_ISSUE490, chess.Move.from_uci("e5e6"),
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
            dtm_fn=_dtm_fn_issue490,
        )
    assert jugement is None


def test_dtm_kd6_ecart_deux_sous_le_seuil_pas_signale():
    # Kd6 : 1 + |20| = 21, meilleure (e6) = 19 -> écart = 2, sous le seuil (4).
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=_INFO_ISSUE490):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_ISSUE490, chess.Move.from_uci("d7d6"),
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
            dtm_fn=_dtm_fn_issue490,
        )
    assert jugement is None


def test_dtm_kc8_ecart_quatre_signale_bon_coup_est_e6():
    # Kc8 : 1 + |22| = 23, meilleure (e6) = 19 -> écart = 4 (>= seuil 4).
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=_INFO_ISSUE490):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_ISSUE490, chess.Move.from_uci("d7c8"),
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
            dtm_fn=_dtm_fn_issue490,
        )
    assert jugement == {"coup_uci": "e5e6", "coup_san": "e6", "raison": "gagnant_mais_inutile"}


def test_dtm_egalite_entre_deux_coups_preferee_celle_de_lindice():
    """d7c7 et d7c8 sont à égalité de plus petite vraie distance au mat
    (20) — l'indice (ici forcé via syzygy_tables.coup_le_plus_rapide,
    consulté par finale_indice.meilleur_coup_alain) doit départager, PAS le
    premier par ordre alphabétique UCI (qui aurait choisi "d7c7")."""
    info = {
        "resultat": 1,
        "distances": {"d7c7": 1, "d7c8": 1, "d7d8": 1},
        "distances_phase_suivante": {"d7c7": 1, "d7c8": 1, "d7d8": 1},
        "zeroing": frozenset(),
        "mats": frozenset(),
    }
    dtm_fn = lambda fen: {"d7c7": 19, "d7c8": 19, "d7d8": 30}  # d7c7/d7c8 à égalité (20), d7d8 nettement plus lent
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=info,
    ), patch.object(syzygy_tables, "coup_le_plus_rapide", return_value=("d7c8", 1)):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("d7d8"),
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
            dtm_fn=dtm_fn,
        )
    assert jugement == {"coup_uci": "d7c8", "coup_san": "Kc8", "raison": "gagnant_mais_inutile"}


def test_dtm_seuil_personnalise():
    # Kd6 (écart=2) signalé si le seuil est abaissé à 2.
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=_INFO_ISSUE490):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_ISSUE490, chess.Move.from_uci("d7d6"),
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
            dtm_fn=_dtm_fn_issue490, seuil_gagnant_inutile_dtm=2,
        )
    assert jugement == {"coup_uci": "e5e6", "coup_san": "e6", "raison": "gagnant_mais_inutile"}


def test_dtm_absente_replie_sur_la_regle_locale_dtz():
    """`dtm_fn` renvoie None (service absent/lent) : repli silencieux sur
    la règle DTZ locale (#489) — même résultat qu'en l'absence totale de
    dtm_fn (voir test_gagnant_inutile_juste_au_dessus_du_seuil_signale)."""
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=_INFO_PROMOTION):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("e7e8b"),
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
            dtm_fn=lambda fen: None, seuil_gagnant_inutile=6,
        )
    assert jugement == {"coup_uci": "e7e8q", "coup_san": "e8=Q", "raison": "gagnant_mais_inutile"}


def test_dtm_incomplete_replie_sur_la_regle_locale_dtz():
    """`dtm_fn` répond, mais sans distance pour au moins un coup candidat
    (ex. position > 7 pièces pour le service, ou réponse inattendue) :
    repli, jamais une comparaison partielle."""
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=_INFO_PROMOTION):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("e7e8b"),
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
            dtm_fn=lambda fen: {"e7e8q": 20, "e7e8r": 28},  # "e7e8b" manquant exprès
            seuil_gagnant_inutile=6,
        )
    assert jugement == {"coup_uci": "e7e8q", "coup_san": "e8=Q", "raison": "gagnant_mais_inutile"}


def test_dtm_jamais_consultee_pour_une_faute():
    """`dtm_fn` n'est appelé QUE pour "gagnant mais inutile" — jamais pour
    une faute (gagnant -> nulle/perte), jugée sans attendre le réseau."""
    def _dtm_fn_jamais_appele(fen):
        raise AssertionError("dtm_fn ne doit être appelé que pour un coup qui garde le gain")

    distances_gagnantes = {
        "e7e8q": 1, "e7e8r": 1, "e7e8b": 1, "e7e8n": 1,
        "d7d8": 2, "d7c8": 2, "d7c7": 2, "d7e6": 2, "d7d6": 2, "d7c6": 2,
    }
    with patch.object(
        syzygy_tables, "distances_dtz_coups_preservant_resultat",
        return_value={
            "resultat": 1, "distances": distances_gagnantes,
            "distances_phase_suivante": {
                "e7e8q": 14, "e7e8r": 24, "e7e8b": 30, "e7e8n": 40,
                "d7d8": 2, "d7c8": 2, "d7c7": 2, "d7e6": 2, "d7d6": 2, "d7c6": 2,
            },
            "zeroing": {"e7e8q", "e7e8r", "e7e8b", "e7e8n"},
            "mats": frozenset(),
        },
    ):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("d7e8"),  # dégrade gagnant -> nulle/perte
            jouer_fn=lambda b: None, evaluer_coup_fn=_jouer_fn_jamais_appele,
            dtm_fn=_dtm_fn_jamais_appele,
        )
    assert jugement == {"coup_uci": "e7e8q", "coup_san": "e8=Q", "raison": "gaffe"}


def test_dtm_jamais_consultee_hors_tables():
    """`dtm_fn` n'est jamais appelé hors périmètre des tables locales."""
    def _dtm_fn_jamais_appele(fen):
        raise AssertionError("dtm_fn ne doit jamais être appelé hors tables")

    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("d7c6"),
            jouer_fn=lambda b: None,
            evaluer_coup_fn=_evaluer_coup_fn_fixe("blunder", 999, "d7d8"),
            dtm_fn=_dtm_fn_jamais_appele,
        )
    assert jugement == {"coup_uci": "d7d8", "coup_san": "Kd8", "raison": "gaffe"}


# ── A3. Hors tables : classification existante d'AlChess ──────────────────

def _evaluer_coup_fn_fixe(qualite, delta_cp, best_uci):
    def _fn(board, move):
        return qualite, delta_cp, best_uci
    return _fn


@pytest.mark.parametrize("qualite, raison", [
    ("imprecision", "imprecision"),
    ("erreur", "erreur"),
    ("blunder", "gaffe"),
])
def test_hors_tables_classification_existante(qualite, raison):
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("d7c6"),
            jouer_fn=lambda b: None,
            evaluer_coup_fn=_evaluer_coup_fn_fixe(qualite, 123, "d7d8"),
        )
    assert jugement == {"coup_uci": "d7d8", "coup_san": "Kd8", "raison": raison}


def test_hors_tables_bon_coup_jamais_signale():
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("d7c6"),
            jouer_fn=lambda b: None,
            evaluer_coup_fn=_evaluer_coup_fn_fixe("bon", 0, "d7d8"),
        )
    assert jugement is None


def test_hors_tables_sans_meilleur_coup_rien_a_proposer():
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("d7c6"),
            jouer_fn=lambda b: None,
            evaluer_coup_fn=_evaluer_coup_fn_fixe("blunder", 999, None),
        )
    assert jugement is None


def test_jamais_le_coup_joue_comme_bon_coup_hors_tables():
    """Défensif : si le "meilleur coup" renvoyé par le moteur est,
    contre toute attente, identique au coup joué, aucun jugement (ne
    devrait jamais survenir en pratique, mais jamais fait confiance
    aveuglément — voir docstring de module)."""
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        jugement = finale_coup_du.juger_coup_alain(
            _BOARD_PROMOTION, chess.Move.from_uci("d7c6"),
            jouer_fn=lambda b: None,
            evaluer_coup_fn=_evaluer_coup_fn_fixe("blunder", 999, "d7c6"),
        )
    assert jugement is None


# ── B. Câblage dans PartieFinale (deux temps, trace, péremption) ───────────

def _jouer_fn_premier_coup(board):
    moves = list(board.legal_moves)
    return moves[0] if moves else None


def _juger_coup_fn_fixe(jugement, appels=None):
    def _fn(fen_avant, move):
        if appels is not None:
            appels.append((fen_avant, move.uci()))
        return jugement
    return _fn


def test_jugement_calcule_en_deux_temps_jamais_avant_jouer_coup_alain_seul():
    """jouer_coup_alain_seul() ne doit JAMAIS appeler juger_coup_fn — sinon
    l'affichage du coup d'Alain (etat() qu'il renvoie) serait retardé par
    le calcul (issue #489, contrainte explicite)."""
    appels = []
    jugement_attendu = {"coup_uci": "d7d8", "coup_san": "Kd8", "raison": "gaffe"}
    partie = fp.PartieFinale(
        _BOARD_PROMOTION, "blancs", False, _jouer_fn_premier_coup,
        juger_coup_fn=_juger_coup_fn_fixe(jugement_attendu, appels),
    )
    etat = partie.jouer_coup_alain_seul(chess.Move.from_uci("d7e8"))
    assert not appels  # pas encore appelé
    assert etat["coup_du"][-1] is None
    assert etat["dernier_coup_du"] is None

    jugement = partie.juger_dernier_coup_alain()
    assert len(appels) == 1
    assert jugement == jugement_attendu
    etat_apres = partie.etat()
    assert etat_apres["coup_du"][-1] == jugement_attendu
    assert etat_apres["dernier_coup_du"] == jugement_attendu


def test_reprendre_mon_coup_vide_la_trace_et_l_affichage_courant():
    partie = fp.PartieFinale(
        _BOARD_PROMOTION, "blancs", False, _jouer_fn_premier_coup,
        juger_coup_fn=_juger_coup_fn_fixe({"coup_uci": "d7d8", "coup_san": "Kd8", "raison": "gaffe"}),
    )
    partie.jouer_coup_alain_seul(chess.Move.from_uci("d7e8"))
    partie.juger_dernier_coup_alain()
    partie.jouer_coup_adversaire()
    assert partie.dernier_coup_du is not None
    assert any(j is not None for j in partie.coup_du)

    assert partie.reprendre_mon_coup() is True
    assert partie.dernier_coup_du is None
    assert all(j is None for j in partie.coup_du)
    assert len(partie.coup_du) == len(partie.coups_san)


def test_camps_inverses_vide_toute_la_trace():
    partie = fp.PartieFinale(
        "8/3KP3/8/8/8/8/1k6/8 w - - 0 1", "noirs", False, _jouer_fn_premier_coup,
        juger_coup_fn=_juger_coup_fn_fixe({"coup_uci": "d7d8", "coup_san": "Kd8", "raison": "gaffe"}),
    )
    # L'adversaire (blancs ici, Alain=noirs) a déjà joué son ouverture —
    # aucun coup d'Alain encore : "Camps inversés" reste modifiable.
    assert partie._coups_alain_joues == 0
    assert partie.changer_camps_inverses(True) is True
    assert partie.coup_du == []
    assert partie.dernier_coup_du is None


def test_jugement_perime_apres_reprise_jamais_applique():
    """Simule la course #489 : "Reprendre mon coup" arrive AVANT que le
    jugement différé n'ait eu la chance de s'appliquer — le jeton doit
    être invalidé, jamais appliqué à une position qui n'existe plus."""
    partie = fp.PartieFinale(
        _BOARD_PROMOTION, "blancs", False, _jouer_fn_premier_coup,
        juger_coup_fn=_juger_coup_fn_fixe({"coup_uci": "d7d8", "coup_san": "Kd8", "raison": "gaffe"}),
    )
    partie.jouer_coup_alain_seul(chess.Move.from_uci("d7e8"))
    # "Reprendre mon coup" reçu avant juger_dernier_coup_alain (ex. retour
    # en arrière déclenché pendant que le calcul tournait encore).
    assert partie.reprendre_mon_coup() is True
    jugement = partie.juger_dernier_coup_alain()
    assert jugement is None
    assert partie.dernier_coup_du is None
    assert all(j is None for j in partie.coup_du)


def test_coup_qui_termine_la_partie_peut_etre_juge_pat_dans_position_gagnee():
    """FEN/coup trouvés par recherche exhaustive (K+R vs K) : Rd1-d2 met
    pat le roi noir seul, alors que les blancs (Alain) étaient gagnants —
    doit être jugé comme les autres (issue #489, Résultat attendu)."""
    jugement_attendu = {"coup_uci": "d1a1", "coup_san": "Ra1+", "raison": "gaffe"}
    partie = fp.PartieFinale(
        "8/8/8/8/8/8/8/k1KR4 w - - 0 1", "blancs", False, _jouer_fn_premier_coup,
        juger_coup_fn=_juger_coup_fn_fixe(jugement_attendu),
    )
    etat = partie.jouer_coup_alain_seul(chess.Move.from_uci("d1d2"))
    assert etat["fin"] is not None and etat["fin"]["raison"] == fp.RAISON_PAT
    jugement = partie.juger_dernier_coup_alain()
    assert jugement == jugement_attendu
    assert partie.dernier_coup_du == jugement_attendu


# ── C. Câblage complet (_run_finale, config.json, timing) ──────────────────
# Même procédé que test_issue482_finales_reflexion.py/test_issue487_finales_aides.py
# (_FakeBackend, _build_jouer_fn substitué, aucun vrai Stockfish/vraie table).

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


def _dernier_etat(backend):
    for event_type, data in reversed(backend.events):
        if event_type == "finale_etat":
            return data
    return None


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


class _FakeEngineAvecEvaluateMove:
    """`evaluate_move` factice — jamais le vrai moteur ni de vraie
    recherche. `release` (optionnel) : bloque jusqu'à ce que le test le
    libère, pour observer un calcul "en vol" de façon déterministe (même
    procédé que test_issue482_finales_reflexion.py::_bloque_jusqua)."""

    def __init__(self, qualite="bon", delta_cp=0, best_uci=None, release=None, appels=None):
        self._qualite = qualite
        self._delta_cp = delta_cp
        self._best_uci = best_uci
        self._release = release
        self.appels = appels if appels is not None else []
        self.quit_calls = 0

    def quit(self):
        self.quit_calls += 1

    def evaluate_move(self, board, move, depth=8, n_lines=3):
        self.appels.append(move.uci())
        if self._release is not None:
            self._release.wait(timeout=5.0)
        return self._qualite, self._delta_cp, self._best_uci


def _fake_build_jouer_fn_avec_engine(engine, jouer_fn):
    def _build(engine_holder):
        engine_holder.append(engine)
        return jouer_fn
    return _build


def _premier_coup_legal(board):
    moves = list(board.legal_moves)
    return moves[0] if moves else None


def _lancer_finale(backend, monkeypatch, fen, camp_alain, engine, jouer_fn=_premier_coup_legal):
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn_avec_engine(engine, jouer_fn))
    entry = finales_lib.add_finale(fen=fen, camp_alain=camp_alain, nom="Finale test", description="d")
    set_virtual_mode(True)
    finales_launcher.launch_finale({"id": entry["id"]})
    assert _attendre(lambda: backend.virtual_boards)
    assert _attendre(lambda: _dernier_etat(backend) is not None)
    return entry


def test_integration_case_decochee_aucun_calcul_moteur(monkeypatch):
    backend = ihm_port._backend
    engine = _FakeEngineAvecEvaluateMove(qualite="blunder", best_uci="d7d8")
    save_config({"finales_coup_du": False})
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        _lancer_finale(backend, monkeypatch, _BOARD_PROMOTION, "blancs", engine)
        vb = backend.virtual_boards[-1]
        etat0 = _dernier_etat(backend)
        nb_avant = len(etat0["coups"])
        vb.post_move("d7c6")
        assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) >= nb_avant + 1)
        time.sleep(0.2)  # laisse le temps à un éventuel (mauvais) calcul de se déclencher
    assert engine.appels == []  # « aucun calcul » — jamais un appel moteur, case décochée
    assert _dernier_etat(backend)["dernier_coup_du"] is None


def test_integration_jugement_ne_retarde_pas_l_affichage_du_coup_d_alain(monkeypatch):
    backend = ihm_port._backend
    release = threading.Event()
    engine = _FakeEngineAvecEvaluateMove(qualite="blunder", best_uci="d7d8", release=release)
    save_config({"finales_coup_du": True})
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        _lancer_finale(backend, monkeypatch, _BOARD_PROMOTION, "blancs", engine)
        vb = backend.virtual_boards[-1]
        vb.post_move("d7c6")
        # Le coup d'Alain doit déjà être affiché (reflexion=True) alors que
        # le jugement (evaluate_move) reste volontairement bloqué — la
        # preuve qu'il ne retarde jamais cet affichage (issue #489).
        assert _attendre(
            lambda: _dernier_etat(backend) is not None
            and _dernier_etat(backend)["coups"]
            and _dernier_etat(backend)["reflexion"] is True,
            timeout=2.0,
        )
        assert _attendre(lambda: engine.appels, timeout=2.0)  # le calcul a bien démarré, mais reste bloqué
        release.set()
        assert _attendre(lambda: _dernier_etat(backend)["reflexion"] is False)


def test_integration_trace_ajoutee_puis_retiree_apres_reprise(monkeypatch):
    backend = ihm_port._backend
    engine = _FakeEngineAvecEvaluateMove(qualite="blunder", best_uci="d7d8")
    save_config({"finales_coup_du": True})
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        _lancer_finale(backend, monkeypatch, _BOARD_PROMOTION, "blancs", engine)
        vb = backend.virtual_boards[-1]
        vb.post_move("d7c6")  # différent de "d7d8" (meilleur coup factice) -> jugé fautif
        assert _attendre(lambda: _dernier_etat(backend) and _dernier_etat(backend)["dernier_coup_du"] is not None)
        etat_avec_jugement = _dernier_etat(backend)
        assert etat_avec_jugement["dernier_coup_du"]["coup_uci"] == "d7d8"
        # coup_du[-1] est l'éventuelle réponse de l'adversaire (toujours
        # None) ; le coup JUGÉ d'Alain est l'avant-dernier de la liste.
        assert etat_avec_jugement["coup_du"][-2] is not None

        backend.action_queue.put({"type": "finale_reprendre_coup"})
        assert _attendre(lambda: _dernier_etat(backend) and _dernier_etat(backend)["dernier_coup_du"] is None)
    etat_apres_reprise = _dernier_etat(backend)
    assert all(j is None for j in etat_apres_reprise["coup_du"])


# ── D. Fermeture du moteur pendant un calcul en cours (issue #489, point C,
# croisement signalé — jamais testé — par le rapport de clôture de #487) ──

def test_integration_retour_au_menu_pendant_un_calcul_indice_sans_blocage_ni_erreur(monkeypatch):
    """« Indice » cochée : _IndiceCoordinator lance un calcul en arrière-plan
    (fil démon jamais joint) qui appelle jouer_fn — ce même jouer_fn est
    aussi celui que ferme engine_holder[0].quit() en fin de session. Un
    "Retour au menu" déclenché PENDANT que ce calcul est encore bloqué ne
    doit laisser ni blocage (le fil PRINCIPAL de la session se termine quand
    même, sans attendre le fil démon), ni erreur affichée (aucun
    "unexpected_error") — correctif du verrou testé séparément au niveau
    EngineManager (test_issue489_finale_engine_shutdown.py), ici vérifié au
    niveau de l'orchestration (core/game_manager_modes/finales.py)."""
    backend = ihm_port._backend
    release = threading.Event()
    appels = []

    def jouer_fn_bloque(board):
        appels.append(board.fen())
        release.wait(timeout=5.0)
        moves = list(board.legal_moves)
        return moves[0] if moves else None

    engine = _FakeEngineAvecEvaluateMove(qualite="bon")
    save_config({"finales_indice": True})

    try:
        monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn_avec_engine(engine, jouer_fn_bloque))
        with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
            entry = finales_lib.add_finale(fen=_BOARD_PROMOTION, camp_alain="blancs", nom="Finale test", description="d")
            set_virtual_mode(True)
            finales_launcher.launch_finale({"id": entry["id"]})
            assert _attendre(lambda: backend.virtual_boards)
            assert _attendre(lambda: _dernier_etat(backend) is not None)
            # L'indice se calcule tout de suite au lancement (c'est déjà le
            # trait d'Alain) : le fil démon est maintenant bloqué dans
            # jouer_fn_bloque, comme un appel réel qui prendrait son temps.
            assert _attendre(lambda: appels)

            thread = finales_launcher._finale_thread
            backend.action_queue.put({"type": "back_menu"})
            # Le fil PRINCIPAL de la session n'est PAS celui qui est bloqué
            # (fil démon de l'indice, jamais joint) : il doit se terminer
            # sans attendre release.set() — sinon « retour au menu » reste
            # bloqué tant qu'un calcul d'indice traîne, ce que l'issue
            # interdit.
            thread.join(timeout=3.0)
            assert not thread.is_alive()
    finally:
        release.set()  # libère le fil démon de l'indice, pour ne pas le laisser tourner après le test

    assert not any(t == "unexpected_error" for t, _ in backend.events)
    assert engine.quit_calls == 1


def test_integration_quit_du_faux_moteur_appele_sans_exception_a_la_fermeture(monkeypatch):
    """Vérifie, au niveau orchestration, que engine_holder[0].quit() est
    bien appelé (fermeture propre, aucun Stockfish orphelin) même quand la
    session s'arrête juste après un coup jugé — jamais d'exception non
    rattrapée qui empêcherait _run_finale de finir son nettoyage."""
    backend = ihm_port._backend
    engine = _FakeEngineAvecEvaluateMove(qualite="bon")
    save_config({"finales_coup_du": True})
    monkeypatch.setattr(finales_launcher, "_build_jouer_fn", _fake_build_jouer_fn_avec_engine(engine, _premier_coup_legal))
    with patch.object(syzygy_tables, "distances_dtz_coups_preservant_resultat", return_value=None):
        entry = finales_lib.add_finale(fen=_BOARD_PROMOTION, camp_alain="blancs", nom="Finale test", description="d")
        set_virtual_mode(True)
        finales_launcher.launch_finale({"id": entry["id"]})
        assert _attendre(lambda: backend.virtual_boards)
        vb = backend.virtual_boards[-1]
        vb.post_move("d7c6")
        assert _attendre(lambda: len(_dernier_etat(backend)["coups"]) >= 2)
        thread = finales_launcher._finale_thread
        backend.action_queue.put({"type": "back_menu"})
        thread.join(timeout=3.0)
        assert not thread.is_alive()
    assert engine.quit_calls == 1
    assert not any(t == "unexpected_error" for t, _ in backend.events)
