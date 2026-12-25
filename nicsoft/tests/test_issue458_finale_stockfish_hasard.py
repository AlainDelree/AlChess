"""
nicsoft/tests/test_issue458_finale_stockfish_hasard.py — AlChess (issue #458)

Socle du mode Finales (portage ChessCoach, voir docs/contexte/finales.md) :
mode "Finales aléatoires (Stockfish)"
(nicsoft/modes/finales/finale_stockfish_hasard.py). `evaluer_fn`/`jouer_fn`
sont entièrement simulées (injection explicite, voir le docstring du
module) — jamais de vrai Stockfish ici, conformément à la consigne de
l'issue.
"""

import random

import chess

from nicsoft import config
from nicsoft.modes.finales import finale_stockfish_hasard as fsh
from nicsoft.modes.finales import finale_tablebase as ft

MATERIEL_KQ = {"dame": {"blancs": 1, "noirs": 0}}
MATERIEL_K2Q = {"dame": {"blancs": 2, "noirs": 0}}  # 2 dames par camp -> invalide (max 1)


def _wdl_fixe(wdl):
    """evaluer_fn qui renvoie toujours le même WDL, quelle que soit la
    position (point de vue du camp au trait)."""
    return lambda board: wdl


# ── Matériel : plafond PAR CAMP (jamais un total) ────────────────────────

def test_materiel_valide():
    assert fsh.valider_materiel(MATERIEL_KQ) == (True, None)


def test_materiel_plein_depart_valide():
    materiel = {
        "dame": {"blancs": 1, "noirs": 1}, "tour": {"blancs": 2, "noirs": 2},
        "fou": {"blancs": 2, "noirs": 2}, "cavalier": {"blancs": 2, "noirs": 2},
        "pion": {"blancs": 8, "noirs": 8},
    }
    ok, msg = fsh.valider_materiel(materiel)
    assert ok, msg


def test_materiel_deux_dames_refuse():
    ok, msg = fsh.valider_materiel(MATERIEL_K2Q)
    assert not ok
    assert "dame" in msg


def test_materiel_neuf_pions_refuse():
    ok, msg = fsh.valider_materiel({"pion": {"blancs": 9, "noirs": 0}})
    assert not ok
    assert "pion" in msg


def test_materiel_trois_tours_refuse():
    ok, msg = fsh.valider_materiel({"tour": {"blancs": 3, "noirs": 0}})
    assert not ok
    assert "tour" in msg


def test_materiel_insuffisant_reutilise_finale_tablebase():
    assert ft.materiel_insuffisant({})


# ── Classification WDL + détection d'erreur avec marge ──────────────────

def test_categorie_gagnant_au_dela_du_seuil():
    assert fsh.categorie_estimee(700, 100) == "gagnant"


def test_categorie_perdant_au_dela_du_seuil():
    assert fsh.categorie_estimee(100, 700) == "perdant"


def test_categorie_nulle_entre_les_deux():
    assert fsh.categorie_estimee(500, 400) == "nulle"


def test_categorie_pile_au_seuil_est_decisive():
    seuil = config.FINALE_STOCKFISH_SEUIL_GAGNANT
    assert fsh.categorie_estimee(seuil, 0) == "gagnant"


def test_position_ecrasante_victoire():
    assert fsh.position_ecrasante(config.FINALE_STOCKFISH_SEUIL_ECRASANT, 0)


def test_position_ecrasante_defaite():
    assert fsh.position_ecrasante(0, config.FINALE_STOCKFISH_SEUIL_ECRASANT)


def test_position_non_ecrasante():
    assert not fsh.position_ecrasante(700, 100)


def test_info_pour_alain_oriente_selon_le_trait():
    board = chess.Board("4k3/8/4K3/8/8/8/8/7Q b - - 0 1")  # trait aux Noirs
    camp_alain_color = chess.WHITE
    info = fsh.info_pour_alain(board, camp_alain_color, _wdl_fixe((900, 50, 50)))
    # WDL (900,50,50) du point de vue du camp au trait (Noirs) -> pour
    # Alain (Blancs), gain/perte inversés : gain=50, perte=900.
    assert info["gain"] == 50
    assert info["perte"] == 900
    assert info["categorie"] == "perdant"


def test_info_pour_alain_indisponible_si_evaluer_fn_echoue():
    board = chess.Board()
    info = fsh.info_pour_alain(board, chess.WHITE, lambda b: None)
    assert info is None


def test_estimer_pour_alain_fen_invalide():
    assert fsh.estimer_pour_alain("ceci n'est pas une FEN", "blancs", _wdl_fixe((500, 500, 0))) is None


def test_erreur_estimee_gagnant_vers_nulle_avec_marge_suffisante():
    marge = config.FINALE_STOCKFISH_MARGE_ERREUR
    assert fsh.erreur_estimee("gagnant", 700, 100, "nulle", 700 - marge, 100)


def test_erreur_estimee_gagnant_vers_nulle_marge_insuffisante_pas_une_erreur():
    marge = config.FINALE_STOCKFISH_MARGE_ERREUR
    assert not fsh.erreur_estimee("gagnant", 700, 100, "nulle", 700 - marge + 1, 100)


def test_erreur_estimee_nulle_vers_perdant_avec_marge():
    marge = config.FINALE_STOCKFISH_MARGE_ERREUR
    assert fsh.erreur_estimee("nulle", 400, 300, "perdant", 400, 300 + marge)


def test_erreur_estimee_amelioration_jamais_une_erreur():
    assert not fsh.erreur_estimee("nulle", 400, 300, "gagnant", 700, 50)


def test_erreur_estimee_meme_categorie_jamais_une_erreur():
    assert not fsh.erreur_estimee("nulle", 400, 300, "nulle", 400, 350)


# ── Tirage + filtres (evaluer_fn/jouer_fn simulées) ─────────────────────

def test_position_toujours_legale_non_terminale_trait_a_alain():
    for seed in range(10):
        random.seed(seed)
        res = fsh.generer_position(
            MATERIEL_KQ, "hasard", "hasard", "camp",
            _wdl_fixe((700, 200, 100)), lambda b: None, max_essais=30,
        )
        assert "erreur" not in res, f"seed={seed}"
        board = chess.Board(res["fen"])
        assert board.is_valid()
        assert not board.is_game_over()
        camp_alain_color = chess.WHITE if res["camp_alain"] == "blancs" else chess.BLACK
        assert board.turn == camp_alain_color, "le trait doit toujours être à Alain"


def test_camp_alain_impose_est_respecte():
    random.seed(1)
    res = fsh.generer_position(
        MATERIEL_KQ, "noirs", "hasard", "camp", _wdl_fixe((700, 200, 100)), lambda b: None, max_essais=20,
    )
    assert "erreur" not in res
    assert res["camp_alain"] == "noirs"


def test_jamais_de_position_perdante_pour_alain():
    random.seed(2)
    res = fsh.generer_position(
        MATERIEL_KQ, "hasard", "hasard", "camp", _wdl_fixe((100, 100, 800)), lambda b: None, max_essais=5,
    )
    # Issue #514, point 2 : TOUTES les positions rencontrées sont perdantes
    # pour Alain (WDL fixe) — code dédié, pas le générique "impossible".
    assert res["erreur"] == "trop_desequilibre"


def test_position_ecrasante_jamais_retenue_meme_en_hasard():
    random.seed(3)
    res = fsh.generer_position(
        MATERIEL_KQ, "hasard", "hasard", "camp",
        _wdl_fixe((config.FINALE_STOCKFISH_SEUIL_ECRASANT, 10, 10)), lambda b: None, max_essais=5,
    )
    # Issue #514, point 2 : TOUTES les positions rencontrées sont écrasantes
    # (WDL fixe) — code dédié, pas le générique "impossible".
    assert res["erreur"] == "trop_desequilibre"


def test_resultat_voulu_avantage_exige_categorie_gagnant():
    random.seed(4)
    res = fsh.generer_position(
        MATERIEL_KQ, "hasard", "avantage", "camp", _wdl_fixe((700, 200, 100)), lambda b: None, max_essais=10,
    )
    assert "erreur" not in res
    assert res["resultat"] == "gagnant"


def test_resultat_voulu_avantage_rejette_nulle():
    random.seed(5)
    res = fsh.generer_position(
        MATERIEL_KQ, "hasard", "avantage", "camp", _wdl_fixe((500, 400, 100)), lambda b: None, max_essais=5,
    )
    assert res["erreur"] == "impossible"


def test_resultat_voulu_equilibre_exige_categorie_nulle():
    random.seed(6)
    res = fsh.generer_position(
        MATERIEL_KQ, "hasard", "equilibre", "camp", _wdl_fixe((500, 400, 100)), lambda b: None, max_essais=10,
    )
    assert "erreur" not in res
    assert res["resultat"] == "nulle"


def test_resultat_voulu_equilibre_rejette_gagnant():
    random.seed(7)
    res = fsh.generer_position(
        MATERIEL_KQ, "hasard", "equilibre", "camp", _wdl_fixe((700, 200, 100)), lambda b: None, max_essais=5,
    )
    assert res["erreur"] == "impossible"


def test_materiel_invalide_rejete_sans_tirage():
    res = fsh.generer_position(
        MATERIEL_K2Q, "hasard", "hasard", "camp", _wdl_fixe((700, 200, 100)), lambda b: None,
    )
    assert res["erreur"] == "materiel_invalide"


def test_materiel_insuffisant_rejete_sans_tirage():
    res = fsh.generer_position({}, "hasard", "hasard", "camp", _wdl_fixe((700, 200, 100)), lambda b: None)
    assert res["erreur"] == "materiel_insuffisant"


def test_stockfish_indisponible_remonte_une_erreur_claire():
    random.seed(8)
    res = fsh.generer_position(
        MATERIEL_KQ, "hasard", "hasard", "camp", lambda b: None, lambda b: None, max_essais=5,
    )
    assert res["erreur"] == "stockfish_indisponible"


def test_trait_adversaire_joue_avant_alain():
    def _jouer(board):
        return sorted(board.legal_moves, key=lambda m: m.uci())[0]

    random.seed(9)
    res = fsh.generer_position(
        MATERIEL_KQ, "blancs", "hasard", "noirs", _wdl_fixe((700, 200, 100)), _jouer, max_essais=20,
    )
    assert "erreur" not in res
    assert res["camp_alain"] == "blancs"
    assert res["trait_depart"] == "noirs"
    board = chess.Board(res["fen"])
    assert board.turn == chess.WHITE


# ── Issue #514, point 2 : code dédié "trop_desequilibre" ────────────────
#
# Distingue un échec dû au MATÉRIEL (toutes les positions valables
# rencontrées étaient écrasantes ou perdantes pour Alain, quel que soit le
# résultat visé) d'un échec dû à un réglage trop strict (resultat_voulu non
# satisfait alors que des positions ni écrasantes ni perdantes existaient
# bel et bien) — ce dernier reste "impossible", message inchangé.

def test_trop_desequilibre_perdant_et_ecrasant_melanges():
    """Un mélange de positions perdantes et écrasantes (jamais ni l'une ni
    l'autre) donne aussi "trop_desequilibre" — le code ne dépend pas d'une
    seule des deux causes."""
    appels = {"n": 0}

    def wdl_alterne(board):
        appels["n"] += 1
        return (100, 100, 800) if appels["n"] % 2 else (config.FINALE_STOCKFISH_SEUIL_ECRASANT, 10, 10)

    random.seed(11)
    res = fsh.generer_position(MATERIEL_KQ, "hasard", "hasard", "camp", wdl_alterne, lambda b: None, max_essais=10)
    assert res["erreur"] == "trop_desequilibre"


def test_resultat_voulu_trop_strict_reste_impossible_pas_trop_desequilibre():
    """Point 2 : « dans les autres cas d'échec, message inchangé » — ici,
    des positions NI écrasantes NI perdantes existent bien (catégorie
    "nulle", WDL fixe), seul le résultat visé ("avantage", qui exige
    "gagnant") les rejette : reste "impossible", jamais le nouveau code."""
    random.seed(12)
    res = fsh.generer_position(
        MATERIEL_KQ, "hasard", "avantage", "camp", _wdl_fixe((500, 400, 100)), lambda b: None, max_essais=5,
    )
    assert res["erreur"] == "impossible"


def test_wdl_retourne_est_du_point_de_vue_d_alain():
    random.seed(10)
    res = fsh.generer_position(
        MATERIEL_KQ, "noirs", "hasard", "camp", _wdl_fixe((400, 500, 100)), lambda b: None, max_essais=10,
    )
    assert "erreur" not in res
    # Trait et camp d'Alain coïncident ("camp") : WDL transmis tel quel.
    assert res["wdl"] == {"gain": 400, "nulle": 500, "perte": 100}
    assert res["resultat"] == fsh.categorie_estimee(400, 100)
