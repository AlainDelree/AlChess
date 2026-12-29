"""
nicsoft/tests/test_issue458_finale_tablebase.py — AlChess (issue #458)

Socle du mode Finales (portage ChessCoach, voir docs/contexte/finales.md) :
mode "Finales aléatoires (tables)" (nicsoft/modes/finales/finale_tablebase.py).
Aucun accès réseau ici (consigne de l'issue) : toute réponse du service
Lichess est simulée via unittest.mock.patch sur
finale_tablebase._requete_lichess — jamais un vrai urlopen ni un vrai
jeton. Les tests de repli local simulent aussi syzygy_tables.probe_dtz,
jamais une vraie table.

Issue #490 : distances_dtm_coups (vraie distance au mat, service Lichess
UNIQUEMENT — jamais les tables Syzygy locales, qui n'ont pas la DTM) et sa
pause après un échec réseau (ft._dtm_panne_jusqua, état de PROCESS remis à
zéro par la fixture _dtm_panne_isolee ci-dessous, jamais un vrai
time.sleep).
"""

import json
import random
import time
import urllib.request
from unittest.mock import patch

import chess
import pytest

from nicsoft.modes.finales import finale_tablebase as ft

# K + T (tour h1) contre K isolé, trait aux Blancs — 3 pièces, dans le
# périmètre du repli local (syzygy_tables.MAX_PIECES=5) ET du service en
# ligne (finale_tablebase.MAX_PIECES_TOTAL=7).
FEN_KR_VS_K = "4k3/8/4K3/8/8/8/8/7R w - - 0 1"

MATERIEL_KQ = {"dame": {"blancs": 1, "noirs": 0}}
MATERIEL_KR = {"tour": {"blancs": 1, "noirs": 0}}
# 6 pièces (rois compris) : AU-DELÀ du repli local (syzygy_tables.MAX_PIECES
# =5), toujours jugé en ligne — réutilisé par les tests "un_seul_coup"
# ci-dessous, qui ont besoin d'une liste de coups candidats EXACTE (donc du
# service simulé), pas du vrai échiquier sondé par le repli local.
MATERIEL_GROS = {
    "dame": {"blancs": 1, "noirs": 0}, "tour": {"blancs": 1, "noirs": 0},
    "fou": {"blancs": 1, "noirs": 0}, "cavalier": {"blancs": 1, "noirs": 0},
}


def _reponse(categorie, dtm=None, moves=None):
    """Fabrique une réponse Lichess /standard simulée."""
    return {"category": categorie, "dtm": dtm, "dtz": dtm, "moves": moves or []}


def _coup(uci, categorie, dtz):
    return {"uci": uci, "san": uci, "category": categorie, "dtm": dtz, "dtz": dtz}


# ── Matériel ──────────────────────────────────────────────────────────────

def test_materiel_valide():
    assert ft.valider_materiel(MATERIEL_KQ) == (True, None)


def test_materiel_trop_de_pieces_au_total():
    materiel = {
        "dame": {"blancs": 1, "noirs": 1}, "tour": {"blancs": 1, "noirs": 1},
        "fou": {"blancs": 1, "noirs": 1}, "cavalier": {"blancs": 1, "noirs": 0},
    }
    ok, msg = ft.valider_materiel(materiel)
    assert not ok
    assert "7 pièces" in msg


def test_materiel_trop_de_pions_par_camp():
    ok, msg = ft.valider_materiel({"pion": {"blancs": 9, "noirs": 0}})
    assert not ok
    assert "8 pions" in msg


def test_materiel_insuffisant_roi_seul_contre_roi():
    assert ft.materiel_insuffisant({})


def test_materiel_insuffisant_roi_plus_cavalier():
    assert ft.materiel_insuffisant({"cavalier": {"blancs": 1, "noirs": 0}})


def test_materiel_insuffisant_roi_plus_fou():
    assert ft.materiel_insuffisant({"fou": {"blancs": 0, "noirs": 1}})


def test_materiel_suffisant_roi_plus_tour():
    assert not ft.materiel_insuffisant(MATERIEL_KR)


def test_materiel_suffisant_deux_pieces_legeres():
    assert not ft.materiel_insuffisant({"fou": {"blancs": 1, "noirs": 0}, "cavalier": {"blancs": 1, "noirs": 0}})


# ── Génération : légalité + filtres, service simulé ─────────────────────

def test_position_toujours_legale_non_terminale_trait_a_alain():
    # MATERIEL_KQ (3 pièces) : SOUS le repli local (issue #508, point 8) —
    # jugé par syzygy_tables.probe_dtz, jamais le service en ligne (aucun
    # mat_pas_avant_coups demandé ici).
    with patch.object(ft.syzygy_tables, "probe_dtz", return_value=10):
        for seed in range(15):
            random.seed(seed)
            res = ft.generer_position(MATERIEL_KQ, "hasard", "hasard", 0, False, max_essais=50)
            assert "erreur" not in res, f"seed={seed}"
            board = chess.Board(res["fen"])
            assert board.is_valid()
            assert not board.is_game_over()
            for sq, piece in board.piece_map().items():
                if piece.piece_type == chess.PAWN:
                    assert chess.square_rank(sq) not in (0, 7)
            camp_alain_color = chess.WHITE if res["camp_alain"] == "blancs" else chess.BLACK
            assert board.turn == camp_alain_color, "le trait doit toujours être à Alain"


def test_camp_alain_impose_est_respecte():
    with patch.object(ft.syzygy_tables, "probe_dtz", return_value=10):
        random.seed(1)
        res = ft.generer_position(MATERIEL_KQ, "noirs", "hasard", 0, False, max_essais=20)
    assert "erreur" not in res
    assert res["camp_alain"] == "noirs"


def test_jamais_de_position_perdante_pour_alain():
    with patch.object(ft.syzygy_tables, "probe_dtz", return_value=-5):
        random.seed(2)
        res = ft.generer_position(MATERIEL_KQ, "hasard", "hasard", 0, False, max_essais=5)
    assert res["erreur"] == "impossible"


def test_filtre_resultat_voulu_nulle_accepte():
    with patch.object(ft.syzygy_tables, "probe_dtz", return_value=0):
        random.seed(3)
        res = ft.generer_position(MATERIEL_KQ, "hasard", "nulle", 0, False, max_essais=10)
    assert res["resultat"] == "nulle"


def test_filtre_resultat_voulu_rejette_mauvais_resultat():
    with patch.object(ft.syzygy_tables, "probe_dtz", return_value=0):
        random.seed(4)
        res = ft.generer_position(MATERIEL_KQ, "hasard", "gagnant", 0, False, max_essais=5)
    assert res["erreur"] == "impossible"


def test_mat_pas_avant_rejette_mat_trop_rapide():
    # Petit matériel + "mat pas avant" demandé sur une position gagnante
    # (issue #508, point 8) : la VRAIE distance au mat est redemandée en
    # ligne UNE FOIS, sur la position déjà retenue par le repli local —
    # dtm=1 (mat en 1 demi-coup) < 2*4-1=7 exigé pour "mat pas avant 4 coups".
    with patch.object(ft.syzygy_tables, "probe_dtz", return_value=10), \
         patch.object(ft, "_requete_lichess", return_value=_reponse("win", dtm=1)):
        random.seed(5)
        res = ft.generer_position(MATERIEL_KQ, "hasard", "gagnant", 4, False, max_essais=5)
    assert res["erreur"] == "impossible"


def test_mat_pas_avant_accepte_mat_assez_lent():
    # dtm=7 >= 2*4-1=7 : accepté tout juste.
    with patch.object(ft.syzygy_tables, "probe_dtz", return_value=10), \
         patch.object(ft, "_requete_lichess", return_value=_reponse("win", dtm=7)):
        random.seed(6)
        res = ft.generer_position(MATERIEL_KQ, "hasard", "gagnant", 4, False, max_essais=5)
    assert "erreur" not in res
    assert res["dtm_verifie_en_ligne"]


def test_un_seul_coup_rejette_plusieurs_coups_preservants():
    # MATERIEL_GROS (6 pièces) : AU-DELÀ du repli local, toujours jugé en
    # ligne — nécessaire ici pour imposer une liste de coups EXACTE.
    with patch.object(ft, "_requete_lichess", return_value=_reponse(
        "win", dtm=5, moves=[_coup("a1a2", "loss", -4), _coup("a1b1", "loss", -6)],
    )):
        random.seed(7)
        res = ft.generer_position(MATERIEL_GROS, "hasard", "gagnant", 0, True, max_essais=5)
    assert res["erreur"] == "impossible"


def test_un_seul_coup_accepte_un_seul_coup_preservant():
    with patch.object(ft, "_requete_lichess", return_value=_reponse(
        "win", dtm=5, moves=[_coup("a1a2", "loss", -4), _coup("a1b1", "draw", 0)],
    )):
        random.seed(8)
        res = ft.generer_position(MATERIEL_GROS, "hasard", "gagnant", 0, True, max_essais=5)
    assert "erreur" not in res


def test_materiel_invalide_rejete_sans_tirage():
    res = ft.generer_position({"dame": {"blancs": 9, "noirs": 0}}, "hasard", "hasard", 0, False)
    assert res["erreur"] == "materiel_invalide"


def test_materiel_insuffisant_rejete_sans_tirage():
    res = ft.generer_position({}, "hasard", "hasard", 0, False)
    assert res["erreur"] == "materiel_insuffisant"


def test_hors_connexion_trop_de_pieces_message_clair():
    materiel = {"dame": {"blancs": 1, "noirs": 1}, "tour": {"blancs": 1, "noirs": 1},
                "fou": {"blancs": 1, "noirs": 0}}  # 7 pièces au total
    with patch.object(ft, "_requete_lichess", return_value=None):
        random.seed(9)
        res = ft.generer_position(materiel, "hasard", "hasard", 0, False, max_essais=10)
    assert res["erreur"] == "hors_connexion_trop_de_pieces"


def test_petit_materiel_jamais_de_requete_reseau_sans_mat_pas_avant():
    # Issue #508, point 8 : matériel dans le périmètre du repli local
    # (<=5 pièces) SANS "mat pas avant" demandé — jugé LOCALEMENT du
    # premier au dernier essai, AUCUN appel réseau (ménagement du service
    # Lichess), contrairement au comportement #458 d'origine ("un seul
    # essai réseau par tirage").
    appels = {"n": 0}

    def requete_qui_echoue_toujours(*a, **k):
        appels["n"] += 1
        return None

    with patch.object(ft, "_requete_lichess", side_effect=requete_qui_echoue_toujours), \
         patch.object(ft.syzygy_tables, "probe_dtz", return_value=10):
        random.seed(10)
        res = ft.generer_position(MATERIEL_KR, "hasard", "hasard", 0, False, max_essais=30)
    assert "erreur" not in res
    assert res["source"] == "local"
    assert not res["degrade"]
    assert appels["n"] == 0, "aucun appel réseau attendu pour un petit matériel sans mat_pas_avant"


def test_petit_materiel_sans_tables_locales_utilise_le_service_en_ligne():
    """Issue #513, point 8 : sans tables Syzygy locales (dossier absent/vide
    — cas normal sous Windows, `probe_dtz` renvoie alors toujours None), un
    matériel <=5 pièces doit quand même pouvoir être tiré via le service en
    ligne, au lieu d'échouer tout de suite sans jamais l'essayer (défaut
    #508 corrigé ici) — mêmes règles que >5 pièces (un appel à la fois)."""
    appels = {"n": 0}

    def requete_qui_reussit(*a, **k):
        appels["n"] += 1
        return _reponse("win", dtm=10)

    with patch.object(ft.syzygy_tables, "probe_dtz", return_value=None), \
         patch.object(ft, "_requete_lichess", side_effect=requete_qui_reussit):
        random.seed(11)
        res = ft.generer_position(MATERIEL_KR, "hasard", "hasard", 0, False, max_essais=10)
    assert "erreur" not in res
    assert appels["n"] >= 1, "le service en ligne doit avoir été essayé"


def test_petit_materiel_sans_tables_locales_et_service_indisponible_echoue_vite():
    """Même ménagement que pour >5 pièces (point 8) : un seul appel en
    ligne tenté puis panne retenue pour le RESTE du tirage (`panne`) —
    jamais une tentative par essai jusqu'à max_essais."""
    appels = {"n": 0}

    def requete_qui_echoue_toujours(*a, **k):
        appels["n"] += 1
        return None

    with patch.object(ft.syzygy_tables, "probe_dtz", return_value=None), \
         patch.object(ft, "_requete_lichess", side_effect=requete_qui_echoue_toujours):
        random.seed(12)
        res = ft.generer_position(MATERIEL_KR, "hasard", "hasard", 0, False, max_essais=30)
    assert res["erreur"] == "service_indisponible"
    assert appels["n"] == 1


def test_mat_pas_avant_hors_atteinte_limite_les_appels_en_ligne():
    """Issue #513, point 9a : une valeur de « Mat pas avant » hors
    d'atteinte avec le matériel choisi (ici dame seule) ne doit jamais
    déclencher un appel en ligne par essai (près de 200 mesurés pour un seul
    tirage avant ce correctif) — au plus
    config.FINALE_TABLEBASE_MAT_PAS_AVANT_MAX_APPELS, puis échec normal
    (même message que max_essais atteint, qui nomme « Mat pas avant »)."""
    appels = {"n": 0}

    def requete_dtm_toujours_trop_rapide(*a, **k):
        appels["n"] += 1
        return _reponse("win", dtm=1)  # toujours bien en-deçà de la valeur demandée

    with patch.object(ft.syzygy_tables, "probe_dtz", return_value=10), \
         patch.object(ft, "_requete_lichess", side_effect=requete_dtm_toujours_trop_rapide):
        random.seed(13)
        res = ft.generer_position(MATERIEL_KQ, "hasard", "gagnant", 12, False, max_essais=500)
    assert res["erreur"] == "impossible"
    assert appels["n"] == ft.config.FINALE_TABLEBASE_MAT_PAS_AVANT_MAX_APPELS


# ── Catégorie Lichess ────────────────────────────────────────────────────

def test_cursed_win_compte_comme_nulle():
    with patch.object(ft, "_requete_lichess", return_value=_reponse("cursed-win", dtm=50)):
        info = ft.interroger_position(FEN_KR_VS_K)
    assert info["resultat"] == "nulle"
    assert info["dtm_demi_coups"] is None


def test_blessed_loss_compte_comme_nulle():
    with patch.object(ft, "_requete_lichess", return_value=_reponse("blessed-loss", dtm=-50)):
        info = ft.interroger_position(FEN_KR_VS_K)
    assert info["resultat"] == "nulle"


def test_maybe_win_est_incertain_jamais_un_verdict_sur():
    with patch.object(ft, "_requete_lichess", return_value=_reponse("maybe-win")):
        info = ft.interroger_position(FEN_KR_VS_K)
    assert info["resultat"] == "incertain"


def test_win_pur_porte_bien_la_distance_au_mat():
    with patch.object(ft, "_requete_lichess", return_value=_reponse("win", dtm=11)):
        info = ft.interroger_position(FEN_KR_VS_K)
    assert info["resultat"] == "gagnant"
    assert info["dtm_demi_coups"] == 11


def test_choix_du_coup_adverse_en_ligne_est_le_premier_de_la_liste():
    with patch.object(ft, "_requete_lichess", return_value=_reponse(
        "loss", moves=[_coup("h1h8", "win", 9), _coup("h1a1", "win", 20)],
    )):
        info = ft.interroger_position(FEN_KR_VS_K)
    assert info["meilleur_coup_uci"] == "h1h8"


# ── Repli local (syzygy_tables simulé) ───────────────────────────────────

def test_repli_local_choisit_le_coup_le_plus_rapide():
    # Position choisie SANS mat immédiat disponible (contrairement à
    # FEN_KR_VS_K où h1h8 mate réellement) — ce test porte sur le
    # classement par distance, pas sur la priorité du mat (voir
    # test_repli_local_mat_immediat_priorite_sur_distance_et_phase_suivante
    # ci-dessous pour celle-ci).
    fen = "8/8/4k3/8/4K3/8/8/7R w - - 0 1"
    ref_board = chess.Board(fen)
    moves_uci = [m.uci() for m in ref_board.legal_moves]
    assert len(moves_uci) >= 2
    rapide_uci, lent_uci = moves_uci[0], moves_uci[1]

    def fake_probe(b):
        if not b.move_stack:
            return 10  # position de départ : gagnante pour le camp au trait
        dernier = b.move_stack[-1].uci()
        if dernier == rapide_uci:
            return -2  # mat très proche après ce coup
        return -8      # les autres coups gagnent aussi, mais plus lentement

    with patch.object(ft.syzygy_tables, "probe_dtz", side_effect=fake_probe), \
         patch.object(ft, "_requete_lichess", return_value=None):
        info = ft.interroger_position(fen)

    assert info["erreur"] is None
    assert info["source"] == "local"
    assert info["resultat"] == "gagnant"
    assert info["dtm_demi_coups"] is None, "jamais de DTM hors ligne"
    assert info["meilleur_coup_uci"] == rapide_uci


def test_repli_local_mat_immediat_priorite_sur_distance_et_phase_suivante():
    """Issue #488 : un échec et mat immédiat (ici h1h8, qui mate RÉELLEMENT
    sur ce board — voir chess.Board.is_checkmate) passe avant toute autre
    distance, même une distance apparemment plus petite rendue par une
    sonde DTZ brute (jamais sondée pour un coup de mat, voir
    _info_depuis_syzygy/distance_corrigee)."""
    def fake_probe(b):
        if not b.move_stack:
            return 10
        # Toutes les autres sondes renvoient une distance apparemment très
        # rapide (-1 -> distance 1) : si le mat n'était pas détecté comme
        # tel, il ne se distinguerait pas forcément d'un simple coup de roi
        # à distance 1 — seul `mat` garantit la priorité.
        return -1

    with patch.object(ft.syzygy_tables, "probe_dtz", side_effect=fake_probe), \
         patch.object(ft, "_requete_lichess", return_value=None):
        info = ft.interroger_position(FEN_KR_VS_K)

    assert info["erreur"] is None
    assert info["meilleur_coup_uci"] == "h1h8"


def test_repli_local_indisponible_au_dela_de_cinq_pieces():
    fen_6_pieces = "4k3/8/4K3/8/8/8/2RRRR2/8 w - - 0 1"
    board = chess.Board(fen_6_pieces)
    assert board.is_valid()
    assert chess.popcount(board.occupied) == 6
    with patch.object(ft, "_requete_lichess", return_value=None):
        info = ft.interroger_position(fen_6_pieces)
    assert info["erreur"] == "trop_de_pieces_hors_connexion"
    assert info["source"] is None


def test_indisponible_si_tables_locales_aussi_en_echec():
    with patch.object(ft.syzygy_tables, "probe_dtz", return_value=None), \
         patch.object(ft, "_requete_lichess", return_value=None):
        info = ft.interroger_position(FEN_KR_VS_K)
    assert info["erreur"] == "indisponible"
    assert info["source"] is None


# ── trait_pref / verdict_pour_alain (issue ChessCoach #194) ──────────────

def test_trait_pref_camp_reproduit_le_comportement_par_defaut():
    # MATERIEL_KR (3 pièces) + aucun "mat pas avant" : jugé localement,
    # aucun appel réseau (issue #508, point 8).
    with patch.object(ft, "_requete_lichess") as mock_requete, \
         patch.object(ft.syzygy_tables, "probe_dtz", return_value=10):
        random.seed(7)
        res = ft.generer_position(MATERIEL_KR, "blancs", "gagnant", 0, False)

    assert "erreur" not in res
    assert res["camp_alain"] == "blancs"
    assert res["trait_depart"] == "blancs"
    mock_requete.assert_not_called()
    board = chess.Board(res["fen"])
    assert board.turn == chess.WHITE


def test_trait_pref_adversaire_coup_force_avant_alain():
    # Position tirée avec le trait aux Noirs (adversaire), perdante pour
    # lui (dtz<0) : il joue son meilleur coup (résistance la plus longue)
    # AVANT qu'Alain (Blancs) n'hérite de la position — toujours jugé
    # localement (MATERIEL_KR, 3 pièces, aucun "mat pas avant" ici).
    def fake_probe(b):
        return -5 if not b.move_stack else 5

    with patch.object(ft, "_requete_lichess") as mock_requete, \
         patch.object(ft.syzygy_tables, "probe_dtz", side_effect=fake_probe):
        random.seed(13)
        res = ft.generer_position(MATERIEL_KR, "blancs", "gagnant", 0, False, trait_pref="noirs")

    assert "erreur" not in res
    assert res["camp_alain"] == "blancs"
    assert res["trait_depart"] == "noirs"
    assert res["resultat"] == "gagnant"
    mock_requete.assert_not_called()
    board = chess.Board(res["fen"])
    assert board.is_valid()
    assert board.turn == chess.WHITE


def test_verdict_pour_alain_inverse_si_trait_adverse():
    # K+D (Blancs) vs K (Noirs), trait aux Noirs : perdante pour le mover
    # (Noirs), donc gagnante pour Alain s'il joue les Blancs.
    fen = "7k/8/6K1/8/8/8/8/1Q6 b - - 0 1"
    assert chess.Board(fen).is_valid()
    with patch.object(ft, "_requete_lichess", return_value=_reponse("loss", moves=[])):
        verdict = ft.verdict_pour_alain(fen, "blancs")
    assert verdict is not None
    assert verdict["resultat"] == "gagnant"


def test_verdict_pour_alain_none_au_dela_de_sept_pieces():
    fen = "4k3/8/8/8/3pppp1/3PPPP1/8/4K3 w - - 0 1"
    board = chess.Board(fen)
    assert board.is_valid()
    assert chess.popcount(board.occupied) > ft.MAX_PIECES_TOTAL
    with patch.object(ft, "_requete_lichess", return_value=_reponse("win", dtm=5, moves=[])):
        verdict = ft.verdict_pour_alain(fen, "blancs")
    assert verdict is None


def test_verdict_pour_alain_none_si_incertain():
    fen = "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1"
    with patch.object(ft, "_requete_lichess", return_value=_reponse("maybe-win", moves=[])):
        verdict = ft.verdict_pour_alain(fen, "blancs")
    assert verdict is None


# ── Adresse https vérifiée avant tout urlopen (famille B de l'audit) ─────

def test_requete_lichess_refuse_une_adresse_non_https(monkeypatch):
    monkeypatch.setattr(ft.config, "FINALE_TABLEBASE_URL", "http://tablebase.lichess.ovh")
    with pytest.raises(ValueError):
        ft._requete_lichess("/standard", FEN_KR_VS_K)


# ── ALCHESS_FINALES_FAKE_TABLEBASE (issue #539) ──────────────────────────
# Garde-fou dédié : un test qui laisserait `_requete_lichess` RÉEL (non
# patché par `patch.object(ft, "_requete_lichess", ...)` comme tout le
# reste de ce fichier) tenter un vrai urlopen avec ce réglage actif doit
# échouer clairement, plutôt que de dépendre du réseau ou d'un timeout. Le
# serveur lancé pour les tests e2e pose ce réglage (voir
# nicsoft/tests/e2e/conftest.py) pour que le verdict informatif de
# "Nouvelle position"/le tirage par matériel ne contactent plus jamais le
# vrai tablebase.lichess.ovh.

def _urlopen_interdit(*args, **kwargs):
    raise AssertionError(
        "ALCHESS_FINALES_FAKE_TABLEBASE=1 doit couper _requete_lichess "
        "AVANT tout urlopen — un appel réseau réel a été tenté (issue #539)."
    )


def test_requete_lichess_coupee_par_alchess_finales_fake_tablebase(monkeypatch):
    monkeypatch.setenv("ALCHESS_FINALES_FAKE_TABLEBASE", "1")
    monkeypatch.setattr(urllib.request, "urlopen", _urlopen_interdit)
    assert ft._requete_lichess("/standard", FEN_KR_VS_K) is None


def test_requete_lichess_appelle_urlopen_sans_le_reglage_de_test(monkeypatch):
    """Comportement de production inchangé (réglage absent par défaut) :
    `_requete_lichess` atteint bien `urlopen` — vérifié ici avec un faux
    urlopen (jamais un vrai réseau, cohérent avec le reste du fichier)."""
    monkeypatch.delenv("ALCHESS_FINALES_FAKE_TABLEBASE", raising=False)
    appele = []

    class _FauxReponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps({"category": "win", "moves": []}).encode("utf-8")

    def _faux_urlopen(*args, **kwargs):
        appele.append(True)
        return _FauxReponse()

    monkeypatch.setattr(urllib.request, "urlopen", _faux_urlopen)
    resultat = ft._requete_lichess("/standard", FEN_KR_VS_K)
    assert appele == [True]
    assert resultat == {"category": "win", "moves": []}


# ── distances_dtm_coups (issue #490) ────────────────────────────────────
# Vraie distance au mat, via le service Lichess UNIQUEMENT — jamais un
# vrai réseau (_requete_lichess patché, comme tout le reste du fichier) ni
# une vraie pause réelle (ft._dtm_panne_jusqua manipulé directement, jamais
# un vrai time.sleep).

@pytest.fixture(autouse=True)
def _dtm_panne_isolee():
    """État de PROCESS (module-level) — jamais laissé fuiter d'un test à
    l'autre, dans un sens ou dans l'autre."""
    ft._dtm_panne_jusqua = 0.0
    yield
    ft._dtm_panne_jusqua = 0.0


def _coup_dtm(uci, dtm=None, checkmate=False):
    return {"uci": uci, "dtm": dtm, "checkmate": checkmate}


def test_distances_dtm_coup_normal_est_un_plus_la_valeur_absolue_enfant():
    with patch.object(ft, "_requete_lichess",
                       return_value={"moves": [_coup_dtm("d7d8", dtm=-18)]}):
        distances = ft.distances_dtm_coups(FEN_KR_VS_K)
    assert distances == {"d7d8": 19}


def test_distances_dtm_mat_immediat_vaut_un_meme_sans_champ_dtm():
    with patch.object(ft, "_requete_lichess",
                       return_value={"moves": [_coup_dtm("h1h8", dtm=None, checkmate=True)]}):
        distances = ft.distances_dtm_coups(FEN_KR_VS_K)
    assert distances == {"h1h8": 1}


def test_distances_dtm_coup_sans_champ_dtm_exploitable_est_omis():
    with patch.object(ft, "_requete_lichess", return_value={"moves": [
        _coup_dtm("d7d8", dtm=-18), _coup_dtm("d7c8", dtm=None),
    ]}):
        distances = ft.distances_dtm_coups(FEN_KR_VS_K)
    assert distances == {"d7d8": 19}


def test_distances_dtm_aucune_dtm_exploitable_retourne_none_sans_pause():
    with patch.object(ft, "_requete_lichess", return_value={"moves": [_coup_dtm("d7d8", dtm=None)]}):
        distances = ft.distances_dtm_coups(FEN_KR_VS_K)
    assert distances is None
    # Réponse jointe mais inexploitable : jamais un problème de
    # lenteur/jonction réseau -> aucune pause déclenchée (prochain appel
    # retente tout de suite).
    assert ft._dtm_panne_jusqua == 0.0


def test_distances_dtm_echec_reseau_retourne_none_et_declenche_la_pause():
    with patch.object(ft, "_requete_lichess", return_value=None) as mock_requete:
        distances = ft.distances_dtm_coups(FEN_KR_VS_K)
        assert distances is None
        assert mock_requete.call_count == 1
        # Pendant la pause (~1 minute) : aucune nouvelle tentative, même si
        # le service redevenait joignable entre-temps.
        mock_requete.return_value = {"moves": [_coup_dtm("d7d8", dtm=-18)]}
        assert ft.distances_dtm_coups(FEN_KR_VS_K) is None
        assert mock_requete.call_count == 1


def test_distances_dtm_pause_expiree_retente_le_service():
    ft._dtm_panne_jusqua = time.monotonic() - 1  # pause déjà expirée
    with patch.object(ft, "_requete_lichess",
                       return_value={"moves": [_coup_dtm("d7d8", dtm=-18)]}) as mock_requete:
        distances = ft.distances_dtm_coups(FEN_KR_VS_K)
    assert distances == {"d7d8": 19}
    assert mock_requete.call_count == 1


def test_distances_dtm_timeout_par_defaut_et_personnalise():
    with patch.object(ft, "_requete_lichess", return_value={"moves": []}) as mock_requete:
        ft.distances_dtm_coups(FEN_KR_VS_K)
        assert mock_requete.call_args.kwargs["timeout"] == ft.config.FINALE_TABLEBASE_DTM_TIMEOUT_S
        ft.distances_dtm_coups(FEN_KR_VS_K, timeout=0.25)
        assert mock_requete.call_args.kwargs["timeout"] == 0.25
