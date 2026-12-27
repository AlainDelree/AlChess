"""
nicsoft/tests/test_issue526_finale_recettes.py — AlChess (issue #526)

Étape 6 (1/2) du portage des Finales (« Garder une trace ») : ajouter et
supprimer une recette PGN depuis l'écran de choix des finales, sans déposer
le fichier à la main (nicsoft/modes/finales/finale_demo_add.py,
nicsoft/core/game_manager_modes/finales.py). Couvre :
  - l'orchestration d'ajout (ajouter_recettes) : prise en passant,
    promotion, roque, commentaires relus, titre avec guillemets, fins de
    ligne Windows, partie sans coup, doublon dans le même texte, deux
    finales sur la même position ;
  - la liste de gestion (lister_recettes_pour_gestion) et le compteur
    global (finale_demos.compter_recettes_valides_par_position) ;
  - la suppression (supprimer_recette) et ses noms de fichier hostiles ;
  - le câblage serveur (finale_recettes_ouvrir/finale_recette_ajouter/
    finale_recette_supprimer) : garde d'écran (point 16), rafraîchissement
    du panneau et des nombres sans recharger la page (point 14).

IMPORTANT : tous les PGN/FEN ci-dessous sont des fixtures ENTIÈREMENT
INVENTÉES pour ce fichier (jamais une ligne réelle d'Alain, jamais copiée
d'un site tiers), chacune vérifiée légale avec python-chess à l'écriture de
ce fichier.
"""

import threading

import chess
import pytest

import nicsoft.core.game_manager_modes.finales as finales_launcher
import nicsoft.core.ihm_port as ihm_port
from nicsoft import config
from nicsoft.modes.finales import finale_demo_add as fda
from nicsoft.modes.finales import finale_demos
from nicsoft.modes.finales import finales as finales_lib


# ═════════════════════════════════════════════════════════════════════════
# Fixtures communes
# ═════════════════════════════════════════════════════════════════════════

@pytest.fixture(autouse=True)
def _chemins_isoles(tmp_path, monkeypatch):
    demos_dir = tmp_path / "demos"
    monkeypatch.setattr(fda.config, "FINALE_DEMOS_DIR", demos_dir)
    monkeypatch.setattr(finale_demos.config, "FINALE_DEMOS_DIR", demos_dir)
    monkeypatch.setattr(finales_lib.config, "FINALES_PATH", tmp_path / "finales.json")
    return demos_dir


# Mat en 1 (Dame + Roi blancs contre Roi noir isolé) — position simple,
# réutilisée par plusieurs scénarios.
FEN_MAT_SIMPLE = "7k/8/6K1/8/8/8/8/1Q6 w - - 0 1"

# Prise en passant : pion blanc d5 prend en passant le pion noir qui vient
# de jouer c7-c5 (en passant sur c6).
FEN_EP = "4k3/8/8/2pP4/8/8/8/4K3 w - c6 0 1"

# Promotion : pion blanc en a7, un coup le promeut en dame avec mat.
FEN_PROMOTION = "6k1/P7/6K1/8/8/8/8/8 w - - 0 1"
PGN_PROMOTION = (
    '[Event "Promotion"]\n[SetUp "1"]\n'
    f'[FEN "{FEN_PROMOTION}"]\n[Result "1-0"]\n\n1. a8=Q# 1-0\n'
)

# Roque : les Blancs peuvent roquer côté roi.
FEN_ROQUE = "4k3/8/8/8/8/8/8/4K2R w K - 0 1"
PGN_ROQUE = (
    '[Event "Roque"]\n[SetUp "1"]\n'
    f'[FEN "{FEN_ROQUE}"]\n[Result "*"]\n\n1. O-O *\n'
)


def _lignes(board):
    return finale_demos.lister_lignes_demo(board)


# ═════════════════════════════════════════════════════════════════════════
# ajouter_recettes — cas demandés explicitement par l'issue
# ═════════════════════════════════════════════════════════════════════════

def test_ajout_prise_en_passant():
    board = chess.Board(FEN_EP)
    texte = '[Event "Ligne EP"]\n[SetUp "1"]\n' f'[FEN "{FEN_EP}"]\n[Result "*"]\n\n1. dxc6 *\n'
    resultat = fda.ajouter_recettes("Finale EP", board, texte)
    assert len(resultat["ajoutees"]) == 1
    assert resultat["refusees"] == []
    lignes = _lignes(board)
    assert len(lignes) == 1 and lignes[0]["valide"] is True


def test_ajout_promotion():
    board = chess.Board(FEN_PROMOTION)
    resultat = fda.ajouter_recettes("Promotion", board, PGN_PROMOTION)
    assert len(resultat["ajoutees"]) == 1
    lignes = _lignes(board)
    assert lignes[0]["valide"] is True and lignes[0]["nb_demi_coups"] == 1


def test_ajout_roque():
    board = chess.Board(FEN_ROQUE)
    resultat = fda.ajouter_recettes("Roque", board, PGN_ROQUE)
    assert len(resultat["ajoutees"]) == 1
    lignes = _lignes(board)
    assert lignes[0]["valide"] is True


# ═════════════════════════════════════════════════════════════════════════
# ajouter_recettes — lecture unique des recettes existantes (issue #527,
# défaut A.4 : avant ce correctif, nom_doublon() relisait tout le dossier
# PAR PARTIE à ajouter, rendant l'ajout quadratique — mesuré ici en comptant
# les appels à lister_lignes_demo plutôt qu'en chronométrant, pour rester
# un test rapide et déterministe).
# ═════════════════════════════════════════════════════════════════════════

def test_ajouter_recettes_relit_les_lignes_existantes_une_seule_fois(monkeypatch):
    board = chess.Board(FEN_MAT_SIMPLE)
    appels = []
    original = finale_demos.lister_lignes_demo

    def _compte(board_depart):
        appels.append(1)
        return original(board_depart)

    monkeypatch.setattr(fda.finale_demos, "lister_lignes_demo", _compte)

    lignes_pgn = "\n".join(
        f'[Event "Ligne {i}"]\n[SetUp "1"]\n[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
        for i in range(1, 21)
    )
    # 20 parties IDENTIQUES : seule la première est acceptée, les 19
    # autres sont refusées comme doublons du MÊME texte (ucis_du_lot) —
    # peu importe ici, seul le nombre d'appels à lister_lignes_demo compte.
    resultat = fda.ajouter_recettes("Mat simple", board, lignes_pgn)
    assert len(resultat["ajoutees"]) == 1
    assert len(resultat["refusees"]) == 19
    assert len(appels) == 1


def test_commentaires_relus_apres_ecriture():
    board = chess.Board(FEN_MAT_SIMPLE)
    texte = (
        '[Event "Avec commentaire"]\n[SetUp "1"]\n'
        f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n'
        "{Introduction} 1. Qb8# {Mat !} 1-0\n"
    )
    resultat = fda.ajouter_recettes("Mat simple", board, texte)
    assert len(resultat["ajoutees"]) == 1
    fichier = resultat["ajoutees"][0]["fichier"]
    chemin = config.FINALE_DEMOS_DIR / fichier
    intro, commentaires = finale_demos.charger_commentaires_demo(chemin, 1)
    assert intro == "Introduction"
    assert commentaires == ["Mat !"]


def test_titre_avec_guillemets_etiquette_bien_formee():
    board = chess.Board(FEN_MAT_SIMPLE)
    # Étiquette Event portant elle-même un guillemet brut (PGN réel de
    # qualité inégale) — python-chess la relit correctement par
    # rétro-balayage (dernier `"]` de la ligne), voir finale_pgn_import.py.
    texte = (
        '[Event "Titre avec "citation""]\n[SetUp "1"]\n'
        f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
    )
    resultat = fda.ajouter_recettes("Mat simple", board, texte)
    assert len(resultat["ajoutees"]) == 1
    assert '"' not in resultat["ajoutees"][0]["titre"]
    fichier = resultat["ajoutees"][0]["fichier"]
    chemin = config.FINALE_DEMOS_DIR / fichier
    contenu = chemin.read_text(encoding="utf-8")
    ligne_event = next(l for l in contenu.splitlines() if l.startswith("[Event "))
    assert ligne_event.count('"') == 2  # une seule paire, rien à l'intérieur


def test_fichier_fins_de_ligne_windows():
    board = chess.Board(FEN_MAT_SIMPLE)
    texte = (
        '[Event "CRLF"]\r\n[SetUp "1"]\r\n'
        f'[FEN "{FEN_MAT_SIMPLE}"]\r\n[Result "1-0"]\r\n\r\n1. Qb8# 1-0\r\n'
    )
    resultat = fda.ajouter_recettes("Mat simple", board, texte)
    assert len(resultat["ajoutees"]) == 1
    assert resultat["refusees"] == []


def test_partie_sans_coup_refusee():
    board = chess.Board(FEN_MAT_SIMPLE)
    texte = f'[Event "Vide"]\n[SetUp "1"]\n[FEN "{FEN_MAT_SIMPLE}"]\n[Result "*"]\n\n*\n'
    resultat = fda.ajouter_recettes("Mat simple", board, texte)
    assert resultat["ajoutees"] == []
    assert resultat["refusees"] == [{"titre": "Vide", "raison_key": "aucun_coup"}]


def test_deux_fois_la_meme_ligne_dans_le_meme_texte():
    board = chess.Board(FEN_MAT_SIMPLE)
    une_ligne = '[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
    texte = f'[Event "Premiere"]\n{une_ligne}\n[Event "Deuxieme"]\n{une_ligne}'
    resultat = fda.ajouter_recettes("Mat simple", board, texte)
    assert len(resultat["ajoutees"]) == 1
    assert len(resultat["refusees"]) == 1
    assert resultat["refusees"][0]["raison_key"] == "doublon"


def test_doublon_contre_une_recette_existante():
    board = chess.Board(FEN_MAT_SIMPLE)
    texte = '[Event "Ligne"]\n[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
    fda.ajouter_recettes("Mat simple", board, texte)
    resultat2 = fda.ajouter_recettes("Mat simple", board, texte)
    assert resultat2["ajoutees"] == []
    assert resultat2["refusees"][0]["raison_key"] == "doublon"


def test_autre_position_de_depart_refusee():
    board = chess.Board(FEN_MAT_SIMPLE)
    autre_fen = "4k3/8/8/4K3/4P3/8/8/8 w - - 0 1"
    texte = f'[Event "Autre"]\n[SetUp "1"]\n[FEN "{autre_fen}"]\n[Result "*"]\n\n1. Kd6 *\n'
    resultat = fda.ajouter_recettes("Mat simple", board, texte)
    assert resultat["ajoutees"] == []
    assert resultat["refusees"] == [{"titre": "Autre", "raison_key": "position_differente"}]


def test_coup_illisible_refuse_sans_bloquer_les_autres():
    board = chess.Board(FEN_MAT_SIMPLE)
    illisible = '[Event "Illisible"]\n[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "*"]\n\n1. Nb8 *\n'
    valide = '[Event "Valide"]\n[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
    resultat = fda.ajouter_recettes("Mat simple", board, illisible + "\n" + valide)
    assert len(resultat["ajoutees"]) == 1
    assert resultat["ajoutees"][0]["titre"] == "Valide"
    assert len(resultat["refusees"]) == 1
    assert resultat["refusees"][0]["raison_key"] == "illisible"


def test_titre_derive_event_sinon_ligne_n_avec_suffixe():
    board = chess.Board(FEN_MAT_SIMPLE)
    sans_event = '[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
    # Pas d'Event -> "Ligne 1" ; une deuxième ajoutée ensuite (texte séparé)
    # doit obtenir "Ligne 2", jamais "Ligne 1" une seconde fois.
    r1 = fda.ajouter_recettes("Mat simple", board, sans_event)
    assert r1["ajoutees"][0]["titre"] == "Ligne 1"

    autre_ligne = '[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "*"]\n\n1. Qh1 *\n'
    r2 = fda.ajouter_recettes("Mat simple", board, autre_ligne)
    assert r2["ajoutees"][0]["titre"] == "Ligne 2"

    # Un Event explicite réutilisant "Ligne 1" (déjà pris) reçoit (2).
    rejouee = '[Event "Ligne 1"]\n[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "*"]\n\n1. Qa1 *\n'
    r3 = fda.ajouter_recettes("Mat simple", board, rejouee)
    assert r3["ajoutees"][0]["titre"] == "Ligne 1 (2)"


def test_tronque_remonte_depuis_lister_parties(monkeypatch):
    board = chess.Board(FEN_MAT_SIMPLE)
    monkeypatch.setattr(
        fda.finale_pgn_import, "lister_parties",
        lambda texte: ([], True),
    )
    resultat = fda.ajouter_recettes("Mat simple", board, "peu importe")
    assert resultat["tronque"] is True
    assert resultat["ajoutees"] == []


# ═════════════════════════════════════════════════════════════════════════
# Deux finales sur la même position : comptage/liste partagés
# ═════════════════════════════════════════════════════════════════════════

def test_deux_finales_meme_position_partagent_les_recettes():
    board = chess.Board(FEN_MAT_SIMPLE)
    texte = '[Event "Ligne"]\n[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
    fda.ajouter_recettes("Mat simple (entrée A)", board, texte)

    compteur = finale_demos.compter_recettes_valides_par_position()
    cle = finale_demos.position_cle(board)
    assert compteur.get(cle) == 1

    # Une deuxième "finale" fictive avec EXACTEMENT la même position +
    # trait (même board_fen+turn) voit la même recette dans sa propre
    # liste de gestion — association par position, jamais par id/nom.
    autre_board = chess.Board(FEN_MAT_SIMPLE)
    lignes_autre = fda.lister_recettes_pour_gestion(autre_board)
    assert len(lignes_autre) == 1 and lignes_autre[0]["valide"] is True


# ═════════════════════════════════════════════════════════════════════════
# lister_recettes_pour_gestion — aperçu, ligne invalide
# ═════════════════════════════════════════════════════════════════════════

def test_lister_recettes_pour_gestion_apercu_et_cle_generique():
    board = chess.Board(FEN_MAT_SIMPLE)
    texte = '[Event "Ligne"]\n[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
    fda.ajouter_recettes("Mat simple", board, texte)
    lignes = fda.lister_recettes_pour_gestion(board)
    assert len(lignes) == 1
    entry = lignes[0]
    assert entry["valide"] is True
    assert entry["raison_invalide_key"] is None
    # Issue #527, défaut A.5 : aperçu numéroté façon PGN, jamais la SAN
    # brute seule.
    assert entry["apercu"] == ["1. Qb8#"]
    assert entry["apercu_tronque"] is False
    assert entry["nb_coups"] == 1
    assert "raison_invalide" not in entry  # jamais le texte brut français


def test_lister_recettes_pour_gestion_nb_coups_ligne_qui_commence_par_les_noirs():
    # Issue #527, défaut A.5 : "1... d5 2. exd6 Kd7" (3 demi-coups, le
    # trait est aux Noirs au départ, prise en passant sur le 2e coup) doit
    # s'annoncer 2 coups complets, jamais 3 (le nombre brut de demi-coups).
    fen = "4k3/3p4/8/4P3/8/8/8/4K3 b - - 0 1"
    board = chess.Board(fen)
    texte = (
        '[Event "Ligne noire"]\n[SetUp "1"]\n' f'[FEN "{fen}"]\n[Result "*"]\n\n1...d5 2.exd6 Kd7 *\n'
    )
    resultat = fda.ajouter_recettes("Finale noire", board, texte)
    assert resultat["refusees"] == []
    lignes = fda.lister_recettes_pour_gestion(board)
    assert len(lignes) == 1
    entry = lignes[0]
    assert entry["nb_coups"] == 2
    assert entry["apercu"] == ["1... d5", "2. exd6 e.p.", "Kd7"]


def test_lister_recettes_pour_gestion_ligne_invalide_cle_dediee():
    board = chess.Board(FEN_MAT_SIMPLE)
    config.FINALE_DEMOS_DIR.mkdir(parents=True, exist_ok=True)
    (config.FINALE_DEMOS_DIR / "manuel.pgn").write_text(
        '[Event "Manuel"]\n[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "*"]\n\n1. Nb8 *\n',
        encoding="utf-8",
    )
    lignes = fda.lister_recettes_pour_gestion(board)
    assert len(lignes) == 1
    assert lignes[0]["valide"] is False
    assert lignes[0]["raison_invalide_key"] == "finales.recettes.ligne_invalide"
    assert lignes[0]["apercu"] == []


# ═════════════════════════════════════════════════════════════════════════
# supprimer_recette — noms hostiles, sous-dossier jamais relu
# ═════════════════════════════════════════════════════════════════════════

def test_supprimer_recette_deplace_vers_supprimees():
    board = chess.Board(FEN_MAT_SIMPLE)
    texte = '[Event "Ligne"]\n[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
    resultat = fda.ajouter_recettes("Mat simple", board, texte)
    fichier = resultat["ajoutees"][0]["fichier"]
    assert fda.supprimer_recette(board, fichier) is True
    assert not (config.FINALE_DEMOS_DIR / fichier).exists()
    assert (config.FINALE_DEMOS_DIR / "supprimees" / fichier).exists()
    # Le sous-dossier n'est jamais relu par le reste du module.
    assert finale_demos.lister_lignes_demo(board) == []


def test_supprimer_recette_jamais_ecrase(tmp_path):
    board = chess.Board(FEN_MAT_SIMPLE)
    texte = '[Event "Ligne"]\n[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
    resultat = fda.ajouter_recettes("Mat simple", board, texte)
    fichier = resultat["ajoutees"][0]["fichier"]
    corbeille = config.FINALE_DEMOS_DIR / "supprimees"
    corbeille.mkdir(parents=True, exist_ok=True)
    (corbeille / fichier).write_text("déjà là", encoding="utf-8")

    assert fda.supprimer_recette(board, fichier) is True
    assert (corbeille / fichier).read_text(encoding="utf-8") == "déjà là"
    autres = [p for p in corbeille.iterdir() if p.name != fichier]
    assert len(autres) == 1  # nouveau nom suffixé, rien écrasé


@pytest.mark.parametrize("nom_hostile", [
    "../demos.pgn", "../../etc/passwd", "/etc/passwd", "autre_finale.pgn",
    "..\\..\\windows\\win.ini", "", "   ",
    # Issue #527, défaut A.6 : un nom qui n'est pas un texte (JSON envoyé
    # par un client hostile) devait lever un TypeError (set d'un type non
    # hashable) au lieu d'être refusé comme les autres noms inconnus.
    None, 123, ["x"], {"a": 1},
])
def test_supprimer_recette_refuse_nom_hostile(nom_hostile):
    board = chess.Board(FEN_MAT_SIMPLE)
    texte = '[Event "Ligne"]\n[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
    fda.ajouter_recettes("Mat simple", board, texte)
    # "autre_finale.pgn" : fichier d'une AUTRE position, jamais accepté ici.
    if nom_hostile == "autre_finale.pgn":
        config.FINALE_DEMOS_DIR.mkdir(parents=True, exist_ok=True)
        (config.FINALE_DEMOS_DIR / nom_hostile).write_text(
            '[Event "x"]\n[SetUp "1"]\n[FEN "4k3/8/8/4K3/4P3/8/8/8 w - - 0 1"]\n'
            '[Result "*"]\n\n1. Kd6 *\n',
            encoding="utf-8",
        )
    assert fda.supprimer_recette(board, nom_hostile) is False
    # Rien n'a disparu de la vraie liste.
    assert len(finale_demos.lister_lignes_demo(board)) == 1


def test_supprimer_recette_fichier_inexistant():
    board = chess.Board(FEN_MAT_SIMPLE)
    assert fda.supprimer_recette(board, "inexistant.pgn") is False


# ═════════════════════════════════════════════════════════════════════════
# Câblage serveur — garde d'écran, rafraîchissement
# ═════════════════════════════════════════════════════════════════════════

class _FakeBackend(ihm_port._NullBackend):
    def __init__(self):
        super().__init__()
        self.events = []

    def send_event(self, event_type, data):
        self.events.append((event_type, data))

    def set_app_state(self, state, data=None):
        super().set_app_state(state, data)
        self.events.append(("app_state", {"state": state, "data": data}))


def _dernier(backend, event_type):
    for etype, data in reversed(backend.events):
        if etype == event_type:
            return data
    return None


@pytest.fixture
def backend():
    b = _FakeBackend()
    ihm_port.register_backend(b)
    yield b
    ihm_port.register_backend(ihm_port._NullBackend())


def _finale_de_test():
    return finales_lib.add_finale(FEN_MAT_SIMPLE, "blancs", "Mat simple", "d")


def test_ouvrir_refuse_hors_ecran_finales(backend):
    ihm_port.set_app_state("menu")
    entree = _finale_de_test()
    finales_launcher.finale_recettes_ouvrir({"id": entree["id"]})
    assert _dernier(backend, "finale_recettes_etat") is None
    erreur = _dernier(backend, "finale_recette_erreur")
    assert erreur == {"message_key": "finales.recettes.erreur.ecran"}


def test_ouvrir_finale_inconnue(backend):
    ihm_port.set_app_state("finales")
    finales_launcher.finale_recettes_ouvrir({"id": "introuvable"})
    erreur = _dernier(backend, "finale_recette_erreur")
    assert erreur == {"message_key": "finales.recettes.erreur.finale_inconnue"}


def test_ouvrir_liste_vide_par_defaut(backend):
    ihm_port.set_app_state("finales")
    entree = _finale_de_test()
    finales_launcher.finale_recettes_ouvrir({"id": entree["id"]})
    etat = _dernier(backend, "finale_recettes_etat")
    assert etat["recettes"] == []
    assert etat["nom"] == "Mat simple"
    # Issue #527, partie B, point 7 : "fen"/"camp_alain" ajoutés au
    # payload — l'écran de saisie "Jouer les coups" en a besoin pour
    # afficher la position de départ et l'orienter du bon côté SANS aucun
    # aller-retour serveur supplémentaire à l'ouverture.
    assert etat["fen"] == FEN_MAT_SIMPLE
    assert etat["camp_alain"] == "blancs"


def test_ajouter_met_a_jour_panneau_et_badge(backend):
    ihm_port.set_app_state("finales")
    entree = _finale_de_test()
    texte = '[Event "Ligne"]\n[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
    finales_launcher.finale_recette_ajouter({"id": entree["id"], "texte": texte})

    resultat = _dernier(backend, "finale_recette_resultat")
    assert len(resultat["ajoutees"]) == 1

    panneau = _dernier(backend, "finale_recettes_etat")
    assert len(panneau["recettes"]) == 1
    assert panneau["fen"] == FEN_MAT_SIMPLE  # issue #527, partie B

    # Point 14 : le nombre affiché à côté de 📖 (badge "recettes" de la
    # liste) suit sans recharger — via le même set_app_state("finales",
    # ...) qui sert aussi aux autres mises à jour de la liste.
    app_state = _dernier(backend, "app_state")
    assert app_state["state"] == "finales"
    toutes = app_state["data"]["finales"]
    cible = next(e for e in toutes if e["id"] == entree["id"])
    assert cible["recettes"] == 1


def test_ajouter_texte_trop_grand_refuse(backend, monkeypatch):
    ihm_port.set_app_state("finales")
    entree = _finale_de_test()
    monkeypatch.setattr(finales_launcher.finale_pgn_import, "MAX_TAILLE_OCTETS", 10)
    finales_launcher.finale_recette_ajouter({"id": entree["id"], "texte": "x" * 100})
    erreur = _dernier(backend, "finale_recette_erreur")
    assert erreur == {"message_key": "finales.np.erreur.pgn_trop_grand"}
    assert finale_demos.lister_lignes_demo(chess.Board(FEN_MAT_SIMPLE)) == []


def test_supprimer_via_cablage_refuse_hors_ecran(backend):
    ihm_port.set_app_state("finales")
    entree = _finale_de_test()
    texte = '[Event "Ligne"]\n[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
    finales_launcher.finale_recette_ajouter({"id": entree["id"], "texte": texte})
    fichier = _dernier(backend, "finale_recette_resultat")["ajoutees"][0]["fichier"]

    ihm_port.set_app_state("autre_ecran")
    finales_launcher.finale_recette_supprimer({"id": entree["id"], "fichier": fichier})
    assert (config.FINALE_DEMOS_DIR / fichier).exists()  # rien déplacé


def test_supprimer_via_cablage_met_a_jour_badge(backend):
    ihm_port.set_app_state("finales")
    entree = _finale_de_test()
    texte = '[Event "Ligne"]\n[SetUp "1"]\n' f'[FEN "{FEN_MAT_SIMPLE}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
    finales_launcher.finale_recette_ajouter({"id": entree["id"], "texte": texte})
    fichier = _dernier(backend, "finale_recette_resultat")["ajoutees"][0]["fichier"]

    finales_launcher.finale_recette_supprimer({"id": entree["id"], "fichier": fichier})
    panneau = _dernier(backend, "finale_recettes_etat")
    assert panneau["recettes"] == []
    app_state = _dernier(backend, "app_state")
    cible = next(e for e in app_state["data"]["finales"] if e["id"] == entree["id"])
    assert cible["recettes"] == 0


def test_autres_finales_meme_position_signalees(backend):
    ihm_port.set_app_state("finales")
    entree_a = finales_lib.add_finale(FEN_MAT_SIMPLE, "blancs", "Mat simple A", "d")
    entree_b = finales_lib.add_finale(FEN_MAT_SIMPLE, "blancs", "Mat simple B", "d")
    finales_launcher.finale_recettes_ouvrir({"id": entree_a["id"]})
    etat = _dernier(backend, "finale_recettes_etat")
    assert etat["autres_finales"] == ["Mat simple B"]
    finales_launcher.finale_recettes_ouvrir({"id": entree_b["id"]})
    etat_b = _dernier(backend, "finale_recettes_etat")
    assert etat_b["autres_finales"] == ["Mat simple A"]


# ═════════════════════════════════════════════════════════════════════════
# Point D.15 — l'étape initiale (démonstration/partie libre) suit toujours
# la présence d'une recette VALIDE, comportement EXISTANT jamais changé ici
# (finale_demo_session.lignes_demo_disponibles) : simple vérification.
# ═════════════════════════════════════════════════════════════════════════

def test_premiere_recette_ajoutee_rend_la_demonstration_disponible():
    from nicsoft.modes.finales import finale_demo_session

    fen = FEN_MAT_SIMPLE
    assert finale_demo_session.lignes_demo_disponibles(fen) == []

    board = chess.Board(fen)
    texte = '[Event "Ligne"]\n[SetUp "1"]\n' f'[FEN "{fen}"]\n[Result "1-0"]\n\n1. Qb8# 1-0\n'
    resultat = fda.ajouter_recettes("Mat simple", board, texte)
    fichier = resultat["ajoutees"][0]["fichier"]

    lignes = finale_demo_session.lignes_demo_disponibles(fen)
    assert any(l["valide"] for l in lignes)

    fda.supprimer_recette(board, fichier)
    assert finale_demo_session.lignes_demo_disponibles(fen) == []
