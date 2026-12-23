"""
nicsoft/tests/test_issue492_finale_promotion.py — AlChess (issue #492)

Fin de partie « promotion confirmée gagnante » (nicsoft/modes/finales/
finale_partie.py::_fin_promotion_confirmee, branchée dans _pousser_coup) :
juste après une promotion (Alain ou l'ordinateur), si les tables Syzygy
LOCALES confirment que le camp qui vient de promouvoir gagne dans la
position obtenue, la partie s'arrête là — SANS appel réseau, SANS vrai
moteur, SANS vraie table Syzygy sur disque (`syzygy_tables.probe_dtz` est
patché directement dans chaque test, même principe que
test_issue487_finales_aides.py). Toutes les positions sont construites et
vérifiées avec python-chess seul (mat/pat réels, jamais simulés).
"""

from unittest.mock import patch

import chess

from nicsoft.modes.finales import finale_partie as fp
from nicsoft.modes.finales import syzygy_tables


def _jamais_appele(board):
    raise AssertionError("jouer_fn ne doit jamais être appelé ici")


def _jouer_fn_scripte(coups_uci):
    it = iter(coups_uci)

    def _jouer(board):
        try:
            return chess.Move.from_uci(next(it))
        except StopIteration:
            return None

    return _jouer


# ── Promotion gagnante confirmée par les tables (les deux camps) ────────

def test_promotion_alain_gagnante_confirmee_par_tables():
    """Alain (blancs) promeut en dame ; les tables confirment le gain dans
    la position obtenue (DTZ négative du point de vue des noirs, au trait)
    -> fin immédiate, SANS réponse de l'ordinateur (_jamais_appele n'est
    jamais invoqué)."""
    fen = "8/1P6/8/8/8/2k5/8/2K5 w - - 0 1"
    partie = fp.PartieFinale(fen, "blancs", False, _jamais_appele, categorie="finale")
    with patch.object(syzygy_tables, "probe_dtz", return_value=-5):
        etat = partie.jouer_coup_alain(chess.Move.from_uci("b7b8q"))
    assert etat["fin"] == {"gagnant": "blancs", "raison": fp.RAISON_PROMOTION, "piece_promue": "dame"}
    assert etat["coups"] == ["b8=Q"]


def test_promotion_ordinateur_gagnante_confirmee_par_tables_perdue_pour_alain():
    """L'ordinateur (noirs) promeut en dame et les tables confirment SON
    gain -> fin immédiate, affichée comme une perte pour Alain (camp_alain
    = blancs ici) ; la réponse de l'ordinateur est jouée via le mécanisme
    normal d'ouverture de trait (__init__), jamais via jouer_coup_alain."""
    fen = "8/8/2k5/8/8/8/5p2/6K1 b - - 0 1"
    with patch.object(syzygy_tables, "probe_dtz", return_value=-5):
        partie = fp.PartieFinale(
            fen, "blancs", False, _jouer_fn_scripte(["f2f1q"]), categorie="finale",
        )
    assert partie.fin == {"gagnant": "noirs", "raison": fp.RAISON_PROMOTION, "piece_promue": "dame"}
    assert partie.coups_san == ["f1=Q+"]


def test_promotion_autre_piece_jamais_appelee_dame_dans_le_texte():
    """Promotion en tour : même règle, `piece_promue` reflète la pièce
    réelle (jamais "dame" en dur, voir docstring de module)."""
    fen = "8/1P6/8/8/8/2k5/8/2K5 w - - 0 1"
    partie = fp.PartieFinale(fen, "blancs", False, _jamais_appele, categorie="finale")
    with patch.object(syzygy_tables, "probe_dtz", return_value=-5):
        etat = partie.jouer_coup_alain(chess.Move.from_uci("b7b8r"))
    assert etat["fin"] == {"gagnant": "blancs", "raison": fp.RAISON_PROMOTION, "piece_promue": "tour"}


# ── Gain non confirmé : la partie continue comme avant cette issue ──────

def test_dame_aussitot_prise_ne_compte_jamais_comme_une_reussite():
    """Le roi noir peut reprendre la dame fraîchement promue au coup
    suivant (seul coup légal) : les tables (mockées) ne confirment PAS un
    gain pour les blancs dans la position obtenue (DTZ nulle/positive) ->
    aucune fin n'est posée sur le coup de promotion lui-même, la partie
    continue normalement jusqu'à son issue réelle (ici, matériel
    insuffisant après la reprise)."""
    fen = "k7/1P6/8/8/8/8/8/3K4 w - - 0 1"
    partie = fp.PartieFinale(
        fen, "blancs", False, _jouer_fn_scripte(["a8b8"]), categorie="finale",
    )
    with patch.object(syzygy_tables, "probe_dtz", return_value=0):
        etat = partie.jouer_coup_alain(chess.Move.from_uci("b7b8q"))
    assert etat["fin"] == {"gagnant": None, "raison": fp.RAISON_MATERIEL_INSUFFISANT}
    assert etat["coups"] == ["b8=Q+", "Kxb8"]


def test_tables_absentes_partie_continue_normalement():
    """probe_dtz indisponible (None, dossier Syzygy absent/hors périmètre)
    -> aucune fin posée sur la promotion, comportement IDENTIQUE à avant
    cette issue."""
    fen = "8/1P6/8/8/8/2k5/8/2K5 w - - 0 1"
    partie = fp.PartieFinale(fen, "blancs", False, _jamais_appele, categorie="finale")
    with patch.object(syzygy_tables, "probe_dtz", return_value=None):
        etat = partie.jouer_coup_alain_seul(chess.Move.from_uci("b7b8q"))
    assert etat["fin"] is None


# ── Fin officielle (mat/pat) toujours prioritaire ────────────────────────

def test_promotion_donnant_mat_reste_prioritaire():
    """b8=Q# : échec et mat réel (python-chess), jamais supplanté par la
    règle de l'issue #492 — les tables ne sont même jamais consultées
    (mat déjà détecté par etat_fin_partie avant toute sonde)."""
    fen = "k7/1PK5/8/8/8/8/8/8 w - - 0 1"
    partie = fp.PartieFinale(fen, "blancs", False, _jamais_appele, categorie="finale")
    with patch.object(syzygy_tables, "probe_dtz") as sonde:
        etat = partie.jouer_coup_alain(chess.Move.from_uci("b7b8q"))
        sonde.assert_not_called()
    assert etat["fin"] == {"gagnant": "blancs", "raison": fp.RAISON_ECHEC_ET_MAT}


def test_promotion_donnant_pat_reste_prioritaire():
    """c7=Q (ou toute promotion) donnant pat réel -> partie nulle, jamais
    une fin "promotion" (qui ne serait de toute façon jamais un gain pour
    personne ici)."""
    fen = "8/k1P5/8/K7/8/8/8/8 w - - 0 1"
    partie = fp.PartieFinale(fen, "blancs", False, _jamais_appele, categorie="finale")
    with patch.object(syzygy_tables, "probe_dtz") as sonde:
        etat = partie.jouer_coup_alain(chess.Move.from_uci("c7c8q"))
        sonde.assert_not_called()
    assert etat["fin"] == {"gagnant": None, "raison": fp.RAISON_PAT}


# ── Catégorie "mat" : jamais cette fin ───────────────────────────────────

def test_categorie_mat_jamais_cette_fin_meme_si_tables_confirment_le_gain():
    fen = "8/1P6/8/8/8/2k5/8/2K5 w - - 0 1"
    partie = fp.PartieFinale(fen, "blancs", False, _jamais_appele, categorie="mat")
    with patch.object(syzygy_tables, "probe_dtz", return_value=-5):
        etat = partie.jouer_coup_alain_seul(chess.Move.from_uci("b7b8q"))
    assert etat["fin"] is None


def test_nouvelle_partie_lit_la_categorie_depuis_l_entree():
    entree_finale = {"fen": "8/1P6/8/8/8/2k5/8/2K5 w - - 0 1", "camp_alain": "blancs", "categorie": "mat"}
    partie = fp.nouvelle_partie(entree_finale, False, _jamais_appele)
    with patch.object(syzygy_tables, "probe_dtz", return_value=-5):
        etat = partie.jouer_coup_alain_seul(chess.Move.from_uci("b7b8q"))
    assert etat["fin"] is None


def test_nouvelle_partie_sans_categorie_defaut_finale():
    entree_finale = {"fen": "8/1P6/8/8/8/2k5/8/2K5 w - - 0 1", "camp_alain": "blancs"}
    partie = fp.nouvelle_partie(entree_finale, False, _jamais_appele)
    with patch.object(syzygy_tables, "probe_dtz", return_value=-5):
        etat = partie.jouer_coup_alain_seul(chess.Move.from_uci("b7b8q"))
    assert etat["fin"] == {"gagnant": "blancs", "raison": fp.RAISON_PROMOTION, "piece_promue": "dame"}


# ── « Reprendre mon coup » reste possible après cette fin ────────────────

def test_reprendre_mon_coup_apres_promotion_gagnante():
    fen = "8/1P6/8/8/8/2k5/8/2K5 w - - 0 1"
    partie = fp.PartieFinale(fen, "blancs", False, _jamais_appele, categorie="finale")
    with patch.object(syzygy_tables, "probe_dtz", return_value=-5):
        partie.jouer_coup_alain(chess.Move.from_uci("b7b8q"))
    assert partie.fin is not None
    ok = partie.reprendre_mon_coup()
    assert ok is True
    assert partie.fin is None
    assert partie.coups_san == []
    assert partie.board.turn == chess.WHITE
