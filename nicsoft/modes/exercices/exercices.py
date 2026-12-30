"""
nicsoft/exercices/__main__.py — NicLink
Module d'entraînement aux ouvertures via livre Polyglot (gm2001.bin).

Flux :
  1. Joueur choisit une ouverture, son camp, la variété adversaire
  2. Position initiale sur le plateau physique
  3. Joueur joue un coup → vérifié dans le livre
     - Dans la théorie : accepté, adversaire répond (tiré parmi les N premiers)
     - Hors théorie : signal + proposition de reprendre
  4. Fin de ligne (plus de coups dans le livre) → message + option rejouer
"""

import contextlib
import chess
from nicsoft.utils.debug import DEBUG_MODE
from nicsoft.engine.board_utils import san_ep, pgn_move_number, pgn_moves_played
import chess.polyglot
import logging
import pathlib
from nicsoft.config import DATA_DIR
import threading
import time

from nicsoft.core.ihm_port import send_event, get_action, set_app_state, get_action_queue
from nicsoft.niclink.nl_exceptions import NoNicLinkFen
from nicsoft.modes.exercices import stats as ex_stats

logger = logging.getLogger("NL exercices")
logger.setLevel(logging.INFO)
_ch = logging.StreamHandler()
_ch.setFormatter(logging.Formatter("%(name)s | %(message)s"))
logger.addHandler(_ch)

# Dossier des livres Polyglot
BOOKS_DIR    = DATA_DIR / "books"
BOOK_DEFAULT = BOOKS_DIR / "gm2001.bin"

# ── Catalogue des ouvertures ──────────────────────────────────────────────────
# Chaque entrée : (eco, nom, description, moves_blancs_suggestion)
OUVERTURES = [
    {
        "id":   "e4_sicilienne",
        "eco":  "B20-B99",
        "nom":  "Défense Sicilienne",
        "desc": "1.e4 c5 — La défense la plus populaire contre 1.e4. Jeu déséquilibré.",
        "init": ["e2e4", "c7c5"],
        "camp_suggere": "black",
    },
    {
        "id":   "e4_francaise",
        "eco":  "C00-C19",
        "nom":  "Défense Française",
        "desc": "1.e4 e6 — Solide et fermée. Bon choix défensif pour les Noirs.",
        "init": ["e2e4", "e7e6"],
        "camp_suggere": "black",
    },
    {
        "id":   "e4_caro_kann",
        "eco":  "B10-B19",
        "nom":  "Défense Caro-Kann",
        "desc": "1.e4 c6 — Très solide. Les Noirs visent une structure de pions saine.",
        "init": ["e2e4", "c7c6"],
        "camp_suggere": "black",
    },
    {
        "id":   "e4_italienne",
        "eco":  "C50-C59",
        "nom":  "Partie Italienne",
        "desc": "1.e4 e5 2.Nf3 Nc6 3.Bc4 — Ouverture classique, développement rapide.",
        "init": ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4"],
        "camp_suggere": "white",
    },
    {
        "id":   "e4_ruy_lopez",
        "eco":  "C60-C99",
        "nom":  "Partie Espagnole (Ruy Lopez)",
        "desc": "1.e4 e5 2.Nf3 Nc6 3.Bb5 — L'une des ouvertures les plus étudiées.",
        "init": ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5"],
        "camp_suggere": "white",
    },
    {
        "id":   "e4_petroff",
        "eco":  "C42-C43",
        "nom":  "Défense Petroff",
        "desc": "1.e4 e5 2.Nf3 Nf6 — Très solide, mène souvent à l'égalité.",
        "init": ["e2e4", "e7e5", "g1f3", "g8f6"],
        "camp_suggere": "black",
    },
    {
        "id":   "d4_gambit_dame",
        "eco":  "D06-D69",
        "nom":  "Gambit Dame",
        "desc": "1.d4 d5 2.c4 — Blanc offre un pion pour le contrôle du centre.",
        "init": ["d2d4", "d7d5", "c2c4"],
        "camp_suggere": "white",
    },
    {
        "id":   "d4_indienne_roi",
        "eco":  "E60-E99",
        "nom":  "Défense Indienne du Roi",
        "desc": "1.d4 Nf6 2.c4 g6 — Jeu hypermoderne, contrôle indirect du centre.",
        "init": ["d2d4", "g8f6", "c2c4", "g7g6"],
        "camp_suggere": "black",
    },
    {
        "id":   "d4_nimzo",
        "eco":  "E20-E59",
        "nom":  "Défense Nimzo-Indienne",
        "desc": "1.d4 Nf6 2.c4 e6 3.Nc3 Bb4 — Très populaire à haut niveau.",
        "init": ["d2d4", "g8f6", "c2c4", "e7e6", "b1c3", "f8b4"],
        "camp_suggere": "black",
    },
    {
        "id":   "d4_hollandaise",
        "eco":  "A80-A99",
        "nom":  "Défense Hollandaise",
        "desc": "1.d4 f5 — Ouverture agressive pour les Noirs, vise l'attaque.",
        "init": ["d2d4", "f7f5"],
        "camp_suggere": "black",
    },
    {
        "id":   "nf3_anglaise",
        "eco":  "A10-A39",
        "nom":  "Partie Anglaise",
        "desc": "1.c4 — Ouverture de flanchetto, jeu flexible et positionnelle.",
        "init": ["c2c4"],
        "camp_suggere": "white",
    },
    {
        "id":   "e4_moderne",
        "eco":  "B06",
        "nom":  "Défense Moderne",
        "desc": "La défense moderne est une ouverture d'échecs hypermoderne (noirs) caractérisée par 1...g6 et le développement du Fou en g7 (fianchetto)",
        "init": ["e2e4", "g7g6"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "french_defense_normal_variation",
        "eco":  "C00",
        "nom":  "French Defense: Normal Variation",
        "desc": "French Defense: Normal Variation",
        "init": ["e2e4", "e7e6", "d2d4"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "french_defense",
        "eco":  "C00",
        "nom":  "French Defense",
        "desc": "French Defense",
        "init": ["e2e4", "e7e6", "d2d4", "d7d5"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "french_defense_tarrasch_variation",
        "eco":  "C03",
        "nom":  "French Defense: Tarrasch Variation",
        "desc": "French Defense: Tarrasch Variation",
        "init": ["e2e4", "e7e6", "d2d4", "d7d5", "b1d2"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "king_s_gambit",
        "eco":  "C30",
        "nom":  "King's Gambit",
        "desc": "King's Gambit",
        "init": ["e2e4", "e7e5", "f2f4"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
    },

    {
        "id":   "king_s_gambit_accepted",
        "eco":  "C33",
        "parent_eco": "C30",
        "nom":  "King's Gambit Accepted",
        "desc": "King's Gambit Accepted",
        "init": ["e2e4", "e7e5", "f2f4", "e5f4"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
    },

    {
        "id":   "king_s_gambit_accepted_king_s_knight_s",
        "eco":  "C34",
        "parent_eco": "C30",
        "nom":  "King's Gambit Accepted: King's Knight's Gambit",
        "desc": "King's Gambit Accepted: King's Knight's Gambit",
        "init": ["e2e4", "e7e5", "f2f4", "e5f4", "g1f3"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
    },

    {
        "id":   "king_s_gambit_accepted_modern_defense",
        "eco":  "C36",
        "parent_eco": "C30",
        "nom":  "King's Gambit Accepted: Modern Defense",
        "desc": "King's Gambit Accepted: Modern Defense",
        "init": ["e2e4", "e7e5", "f2f4", "e5f4", "g1f3", "d7d5", "e4d5"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
    },

    {
        "id":   "ruy_lopez_morphy_defense",
        "eco":  "C78",
        "nom":  "Ruy Lopez: Morphy Defense",
        "desc": "Ruy Lopez: Morphy Defense",
        "init": ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6", "b5a4", "g8f6", "e1g1"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "ruy_lopez_morphy_defense_2",
        "eco":  "C70",
        "nom":  "Ruy Lopez: Morphy Defense",
        "desc": "Ruy Lopez: Morphy Defense",
        "init": ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "ruy_lopez_closed",
        "eco":  "C88",
        "nom":  "Ruy Lopez: Closed",
        "desc": "Ruy Lopez: Closed",
        "init": ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6", "b5a4", "g8f6", "e1g1", "f8e7", "f1e1", "b7b5", "a4b3"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "ruy_lopez_closed_2",
        "eco":  "C84",
        "nom":  "Ruy Lopez: Closed",
        "desc": "Ruy Lopez: Closed",
        "init": ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6", "b5a4", "g8f6", "e1g1", "f8e7"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "ruy_lopez_berlin_defense",
        "eco":  "C65",
        "nom":  "Ruy Lopez: Berlin Defense",
        "desc": "Ruy Lopez: Berlin Defense",
        "init": ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "g8f6"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "ruy_lopez_berlin_defense_2",
        "eco":  "C65",
        "nom":  "Ruy Lopez: Berlin Defense",
        "desc": "Ruy Lopez: Berlin Defense",
        "init": ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "g8f6", "e1g1"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "ruy_lopez_berlin_defense_rio_gambit_ac",
        "eco":  "C67",
        "nom":  "Ruy Lopez: Berlin Defense, Rio Gambit Accepted",
        "desc": "Ruy Lopez: Berlin Defense, Rio Gambit Accepted",
        "init": ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "g8f6", "e1g1", "f6e4"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "ruy_lopez_closed_3",
        "eco":  "C88",
        "nom":  "Ruy Lopez: Closed",
        "desc": "Ruy Lopez: Closed",
        "init": ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6", "b5a4", "g8f6", "e1g1", "f8e7", "f1e1", "b7b5", "a4b3", "e8g8"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "ruy_lopez_berlin_defense_l_hermet_vari",
        "eco":  "C67",
        "nom":  "Ruy Lopez: Berlin Defense, l'Hermet Variation",
        "desc": "Ruy Lopez: Berlin Defense, l'Hermet Variation",
        "init": ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "g8f6", "e1g1", "f6e4", "d2d4", "e4d6"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "ruy_lopez_berlin_defense_l_hermet_vari_2",
        "eco":  "C67",
        "nom":  "Ruy Lopez: Berlin Defense, l'Hermet Variation, Berlin Wall Defense",
        "desc": "Ruy Lopez: Berlin Defense, l'Hermet Variation, Berlin Wall Defense",
        "init": ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "g8f6", "e1g1", "f6e4", "d2d4", "e4d6", "b5c6", "d7c6", "d4e5", "d6f5", "d1d8", "e8d8"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "queen_s_pawn_game",
        "eco":  "A40",
        "nom":  "London System",
        "desc": "Queen's Pawn Game",
        "init": ["d2d4"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
    },

    {
        "id":   "dutch_defense_fianchetto_attack",
        "eco":  "A81",
        "nom":  "Dutch Defense: Fianchetto Attack",
        "desc": "Dutch Defense: Fianchetto Attack",
        "init": ["d2d4", "f7f5", "g2g3"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
        "parent_eco": "A80",
    },

    {
        "id":   "dutch_defense_semi_leningrad_variation",
        "eco":  "A81",
        "nom":  "Dutch Defense: Semi-Leningrad Variation",
        "desc": "Dutch Defense: Semi-Leningrad Variation",
        "init": ["d2d4", "f7f5", "g2g3", "g8f6", "f1g2", "g7g6"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
        "parent_eco": "A80",
    },

    {
        "id":   "dutch_defense",
        "eco":  "A84",
        "nom":  "Dutch Defense",
        "desc": "Dutch Defense",
        "init": ["d2d4", "f7f5", "c2c4"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
        "parent_eco": "A80",
    },

    {
        "id":   "dutch_defense_raphael_variation",
        "eco":  "A80",
        "nom":  "Dutch Defense: Raphael Variation",
        "desc": "Dutch Defense: Raphael Variation",
        "init": ["d2d4", "f7f5", "b1c3"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "dutch_defense_queen_s_knight_variation",
        "eco":  "A85",
        "nom":  "Dutch Defense: Queen's Knight Variation",
        "desc": "Dutch Defense: Queen's Knight Variation",
        "init": ["d2d4", "f7f5", "c2c4", "g8f6", "b1c3"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
        "parent_eco": "A84",
    },

    {
        "id":   "dutch_defense_leningrad_variation_wars",
        "eco":  "A88",
        "nom":  "Dutch Defense: Leningrad Variation, Warsaw Variation",
        "desc": "Dutch Defense: Leningrad Variation, Warsaw Variation",
        "init": ["d2d4", "f7f5", "g2g3", "g8f6", "f1g2", "g7g6", "g1f3", "f8g7", "e1g1", "e8g8", "c2c4", "d7d6", "b1c3", "c7c6"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
        "parent_eco": "A87",
    },

    {
        "id":   "dutch_defense_normal_variation",
        "eco":  "A84",
        "nom":  "Dutch Defense: Normal Variation",
        "desc": "Dutch Defense: Normal Variation",
        "init": ["d2d4", "f7f5", "c2c4", "g8f6"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
        "parent_eco": "A80",
    },

    {
        "id":   "dutch_defense_rubinstein_variation",
        "eco":  "A84",
        "nom":  "Dutch Defense: Rubinstein Variation",
        "desc": "Dutch Defense: Rubinstein Variation",
        "init": ["d2d4", "f7f5", "c2c4", "e7e6", "b1c3"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
        "parent_eco": "A80",
    },

    {
        "id":   "london_system",
        "eco":  "A48",
        "nom":  "London System",
        "desc": "London System",
        "init": ["d2d4", "g8f6", "g1f3", "g7g6", "c1f4"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
        "parent_eco": "A40",
    },

    {
        "id":   "london_system_2",
        "eco":  "A48",
        "nom":  "London System",
        "desc": "London System",
        "init": ["d2d4", "g8f6", "g1f3", "g7g6", "c1f4", "f8g7", "e2e3"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
        "parent_eco": "A40",
    },

    {
        "id":   "london_system_3",
        "eco":  "A48",
        "nom":  "London System",
        "desc": "London System",
        "init": ["d2d4", "g8f6", "g1f3", "g7g6", "c1f4", "f8g7", "e2e3", "d7d6"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
        "parent_eco": "A40",
    },

    {
        "id":   "english_opening_caro_kann_defensive_sy",
        "eco":  "A11",
        "nom":  "English Opening: Caro-Kann Defensive System",
        "desc": "English Opening: Caro-Kann Defensive System",
        "init": ["c2c4", "c7c6"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
        "parent_eco": "A10",
    },

    {
        "id":   "reti_opening_anglo_slav_variation_gure",
        "eco":  "A11",
        "nom":  "Réti Opening: Anglo-Slav Variation, Gurevich System",
        "desc": "Réti Opening: Anglo-Slav Variation, Gurevich System",
        "init": ["c2c4", "c7c6", "g1f3", "d7d5", "e2e3"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
        "parent_eco": "A10",
    },

    {
        "id":   "english_opening_anglo_indian_defense",
        "eco":  "A15",
        "nom":  "English Opening: Anglo-Indian Defense",
        "desc": "English Opening: Anglo-Indian Defense",
        "init": ["c2c4", "g8f6"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
        "parent_eco": "A10",
    },

    {
        "id":   "english_opening_anglo_indian_defense_q",
        "eco":  "A16",
        "nom":  "English Opening: Anglo-Indian Defense, Queen's Knight Variation",
        "desc": "English Opening: Anglo-Indian Defense, Queen's Knight Variation",
        "init": ["c2c4", "g8f6", "b1c3"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
        "parent_eco": "A15",
    },

    {
        "id":   "english_opening_king_s_english_variati",
        "eco":  "A20",
        "nom":  "English Opening: King's English Variation",
        "desc": "English Opening: King's English Variation",
        "init": ["c2c4", "e7e5"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
    },

    {
        "id":   "english_opening_anglo_indian_defense_k",
        "eco":  "A15",
        "nom":  "English Opening: Anglo-Indian Defense, King's Indian Formation",
        "desc": "English Opening: Anglo-Indian Defense, King's Indian Formation",
        "init": ["c2c4", "g8f6", "g1f3", "g7g6"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
        "parent_eco": "A10",
    },

    {
        "id":   "english_opening_king_s_english_variati_2",
        "eco":  "A21",
        "nom":  "English Opening: King's English Variation, Reversed Sicilian",
        "desc": "English Opening: King's English Variation, Reversed Sicilian",
        "init": ["c2c4", "e7e5", "b1c3"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
        "parent_eco": "A20",
    },

    {
        "id":   "english_opening_agincourt_defense",
        "eco":  "A13",
        "nom":  "English Opening: Agincourt Defense",
        "desc": "English Opening: Agincourt Defense",
        "init": ["c2c4", "e7e6"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
        "parent_eco": "A10",
    },

    {
        "id":   "english_opening_king_s_english_variati_3",
        "eco":  "A28",
        "nom":  "English Opening: King's English Variation, Four Knights Variation",
        "desc": "English Opening: King's English Variation, Four Knights Variation",
        "init": ["c2c4", "e7e5", "b1c3", "g8f6", "g1f3", "b8c6"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
        "parent_eco": "A27",
    },

    {
        "id":   "english_opening_king_s_english_variati_4",
        "eco":  "A29",
        "nom":  "English Opening: King's English Variation, Four Knights Variation, Fianchetto Line",
        "desc": "English Opening: King's English Variation, Four Knights Variation, Fianchetto Line",
        "init": ["c2c4", "e7e5", "b1c3", "g8f6", "g1f3", "b8c6", "g2g3"],
        "camp_suggere": "white",
        "book": "gm2001.bin",
        "parent_eco": "A28",
    },

    {
        "id":   "king_s_pawn_game",
        "eco":  "C20",
        "nom":  "King's Pawn Game",
        "desc": "King's Pawn Game",
        "init": ["e2e4", "e7e5"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },

    {
        "id":   "french_defense_paulsen_variation",
        "eco":  "C10",
        "nom":  "French Defense: Paulsen Variation",
        "desc": "French Defense: Paulsen Variation",
        "init": ["e2e4", "e7e6", "d2d4", "d7d5", "b1c3"],
        "camp_suggere": "black",
        "book": "gm2001.bin",
    },
]


MES_LIGNES_JSON = DATA_DIR / "mes_lignes.json"

def get_ouvertures() -> list:
    return OUVERTURES

def get_mes_lignes() -> list:
    """Charge les lignes personnelles depuis mes_lignes.json, en y posant
    le champ "sousgroupe" de chacune (issue #517 — data/mes_lignes_sousgroupes.json,
    fichier séparé car mes_lignes.json est entièrement réécrit à chaque
    import PGN)."""
    if not MES_LIGNES_JSON.exists():
        return []
    try:
        import json
        lignes = json.loads(MES_LIGNES_JSON.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning(f"get_mes_lignes : JSON corrompu ({MES_LIGNES_JSON}) : {e}")
        return []
    from nicsoft.modes.exercices import sousgroupes as ex_sousgroupes
    ex_sousgroupes.apply_sousgroupes(lignes)
    return lignes


# ── Session d'exercice ────────────────────────────────────────────────────────

class ExerciceSession:
    """
    Session d'entraînement aux ouvertures.
    Le livre Polyglot guide les coups théoriques.
    """

    def __init__(self, nl_inst, ouverture: dict,
                 human_color: str = "white",
                 variete: int = 3,
                 engine=None) -> None:
        """
        ouverture : entrée du catalogue OUVERTURES
        human_color : 'white' ou 'black'
        variete : nombre de réponses adverses parmi lesquelles choisir
        engine : EngineManager optionnel — utilisé pour continuer après fin de livre
        """
        self.nl_inst      = nl_inst
        self.ouverture    = ouverture
        self.human_color  = chess.WHITE if human_color == "white" else chess.BLACK
        self.variete      = max(1, variete)
        self.board        = chess.Board()
        self._running     = False
        self._engine      = engine

        # Mode "ligne perso" : source = mes_lignes.json, pas de livre Polyglot
        # Si "source" est présent dans l'entrée, on utilise les coups d'init comme ligne unique
        self._init_only   = bool(ouverture.get("source", ""))

        # Statistiques d'essais/erreurs (issue #442) — uniquement pour les
        # lignes personnelles et les Drills (ouverture.get("source") truthy :
        # nom de fichier PGN pour une ligne seule, "drill" pour un Drill via
        # DrillSession ci-dessous) ; jamais pour le catalogue Polyglot.
        self._stats_enabled    = bool(ouverture.get("source"))
        self._lignes_for_stats = [ouverture] if self._stats_enabled else []
        self._stats            = None    # ExerciceStats, chargé au premier run()
        self._cur_wrong        = []       # coups ratés de la position en cours
        self._cur_good         = []       # « bons coups aussi » de la position en cours (#450)
        self._line_timer_start = None     # time.monotonic() du 1er coup humain de la ligne
        self._this_line_bilan  = []       # passages de CETTE ligne (pour le bilan de fin)
        # Passages de positions de CETTE ligne, en attente d'écriture dans les
        # statistiques persistées — jamais écrits tant que la ligne n'est pas
        # terminée (_finalize_line_stats) : un abandon (retour menu, exercice
        # quitté avant la fin) les jette purement et simplement, pour ne
        # laisser AUCUNE trace d'une tentative inachevée (issue #448, décision
        # d'Alain — avant cette issue, chaque position réussie était écrite
        # immédiatement, même si la ligne finissait ensuite abandonnée).
        self._this_line_passages = []
        # Passage en cours à ne PAS écrire dans les statistiques persistées
        # à sa fin (bouton « Recommencer cette ligne (non comptée) »,
        # issue #493) — posé par _restart(uncounted=True), lu par
        # _finalize_line_stats. Jamais touché ailleurs : il ne retombe à
        # False que via un _restart(uncounted=False) explicite (bouton
        # normal « Recommencer l'exercice », qui tire toujours une
        # nouvelle ligne de Drill et recompte).
        self._uncounted_pass      = False

        # Livre associé à l'ouverture (champ 'book') ou fallback gm2001.bin
        book_name = ouverture.get('book', '')
        if book_name:
            book_candidate = BOOKS_DIR / book_name
            self._book_path = str(book_candidate if book_candidate.exists() else BOOK_DEFAULT)
        else:
            self._book_path = str(BOOK_DEFAULT)

        # Fichier du livre introuvable (ex. dossier data/ absent) : signalé une seule
        # fois, au démarrage — ne concerne pas le mode "ligne perso" (_init_only,
        # pas de livre Polyglot).
        self._book_missing = (not self._init_only) and not pathlib.Path(self._book_path).exists()
        if self._book_missing:
            logger.error(f"Livre d'ouvertures introuvable : {self._book_path}")
        self._book_error_logged = False

        # Rejouer les coups d'init pour placer la position de départ
        self._init_moves: list[chess.Move] = []
        for uci in ouverture.get("init", []):
            try:
                mv = chess.Move.from_uci(uci)
                if mv in self.board.legal_moves:
                    self.board.push(mv)
                    self._init_moves.append(mv)
            except Exception as e:
                logger.warning(f"__init__ : coup d'init invalide '{uci}' : {e}")

    @property
    def human_color_str(self) -> str:
        """Camp du joueur humain POUR LE PASSAGE EN COURS, en chaîne
        ("white"/"black") — seule forme transmise aux évènements envoyés au
        navigateur (issue #499) : jamais recalculé côté client, qui n'a pas
        accès à chess.WHITE/BLACK. Pour DrillSession, suit la ligne tirée
        (voir DrillSession._apply_current_camp) ; constant pour une ligne
        seule/le catalogue (ExerciceSession ne retire jamais de ligne)."""
        return "white" if self.human_color == chess.WHITE else "black"

    # ── Statistiques d'essais/erreurs (issue #442) ────────────────────────────

    def _stats_possible_lines(self, played: list[str] | None = None) -> list[str]:
        """Clés (champ "source") des lignes personnelles encore possibles —
        celles dont les coups déjà joués (self.board.move_stack, ou `played`
        si fourni — utilisé par DrillSession pour évaluer un coup pas
        encore joué) sont un préfixe exact et qui continuent au-delà. Une
        erreur sur une position partagée par plusieurs lignes compte alors
        pour toutes."""
        if not self._stats_enabled:
            return []
        if played is None:
            played = [m.uci() for m in self.board.move_stack]
        n = len(played)
        keys = []
        for l in self._lignes_for_stats:
            full = l.get("line", l.get("init", []))
            if full[:n] == played and len(full) > n:
                key = l.get("source")
                if key:
                    keys.append(key)
        return keys

    def _drill_line_source(self) -> str | None:
        """Clé ("source") de la ligne tirée pour ce passage, à joindre
        UNIQUEMENT aux évènements de fin de ligne (issue #491) — jamais
        pendant la ligne, pour ne pas influencer Alain. None hors Drill :
        une ligne seule ou une ouverture du catalogue affiche déjà son nom
        pendant toute la session, rien à ajouter ici."""
        return None

    def _on_line_completed(self, keys: list[str]) -> None:
        """Hook appelé par _finalize_line_stats ci-dessous à CHAQUE vraie fin
        de ligne comptée (jamais sur abandon ni passage "non compté" - déjà
        filtré par l'appelant), avec la liste des clés "source" des lignes
        personnelles dont les coups correspondent exactement (plusieurs clés
        si des doublons exacts sont sélectionnés, issue #521) : no-op hors
        Drill (issue #519). Voir DrillSession._on_line_completed pour les
        compteurs "Lignes jouées"/"Lignes vues au moins une fois"."""

    def _drill_progress(self) -> dict | None:
        """Compteurs du Drill en cours (issue #519) : None hors Drill (ligne
        seule/catalogue), jamais affichés pour elles. Voir
        DrillSession._drill_progress."""
        return None

    def _on_real_line_end(self, played_ucis: list[str]) -> None:
        """Hook appelé par _finalize_line_stats ci-dessous à CHAQUE vraie fin
        de ligne COMPTÉE (jamais sur abandon ni passage "non compté", même
        filtre que _on_line_completed), avec les coups réellement joués :
        no-op hors Drill (issue #529). Voir DrillSession._on_real_line_end
        pour le 1er tour qui joue toutes les lignes avant d'en répéter."""

    def _on_drill_line_result(self, flawless: bool, total_moves: int, wrong_moves: int) -> None:
        """Hook appelé par _finalize_line_stats ci-dessous à CHAQUE vraie fin
        de ligne COMPTÉE (même filtre que _on_real_line_end ci-dessus), avec
        le nombre de coups du passage et combien ont été ratés (attempts > 1,
        "bon coup aussi" exclu) : no-op hors Drill (issue #541, courbe des
        erreurs de la séance). Voir DrillSession._on_drill_line_result."""

    def _record_stats_wrong(self, move: chess.Move) -> None:
        """Un coup hors théorie complet (jamais un simple survol/repose de
        pièce) — mémorisé pour le passage en cours sur cette position."""
        if self._stats_enabled:
            self._cur_wrong.append(move.uci())

    def _record_stats_good(self, move: chess.Move) -> None:
        """Un coup hors théorie mais « bon coup aussi » (issue #450, perte
        < BON_COUP_AUSSI_SEUIL_PIONS selon Stockfish) — mémorisé à part,
        jamais dans `_cur_wrong` : ne doit ni augmenter le poids de la
        ligne, ni apparaître dans les erreurs les plus fréquentes, ni
        empêcher la ligne d'être « réussie sans faute »."""
        if self._stats_enabled:
            self._cur_good.append(move.uci())

    def _is_bon_coup_aussi(self, move: chess.Move, reference: chess.Move) -> bool:
        """Issue #450 : le coup joué, différent du coup préparé
        (`reference`), est-il « bon coup aussi » — perte de moins de
        BON_COUP_AUSSI_SEUIL_PIONS pion, mesurée par une évaluation rapide
        (_BON_COUP_AUSSI_TIME_LIMIT) de Stockfish ? Repli silencieux sur
        False (comportement actuel : erreur) si aucun moteur n'est
        disponible, si l'évaluation échoue ou si elle est trop lente —
        jamais de blocage ni d'arrêt du programme."""
        if self._engine is None:
            return False
        try:
            perte = self._engine.evaluate_move_loss_vs(
                self.board, move, reference, time_limit=_BON_COUP_AUSSI_TIME_LIMIT,
            )
        except Exception as e:
            logger.warning(f"_is_bon_coup_aussi : évaluation échouée, traité comme une erreur : {e}")
            return False
        if perte is None:
            return False
        return perte < BON_COUP_AUSSI_SEUIL_PIONS

    def _record_stats_success(self, move: chess.Move) -> None:
        """Le coup théorique attendu vient d'être trouvé — clôt le passage
        en cours sur cette position (appelé AVANT de pousser `move`).
        Le passage n'est que BUFFÉRISÉ (self._this_line_passages) : il n'est
        écrit dans les statistiques persistées qu'à la fin réelle de la
        ligne (_finalize_line_stats ci-dessous) — un abandon avant la fin ne
        doit laisser aucune trace, même pour une position déjà réussie
        (issue #448)."""
        if not self._stats_enabled or self._stats is None:
            return
        path_uci  = [m.uci() for m in self.board.move_stack]
        line_keys = self._stats_possible_lines()
        try:
            expected_san = san_ep(self.board, move)
        except Exception:
            expected_san = move.uci()
        wrong_sans = []
        for uci in self._cur_wrong:
            try:
                wrong_sans.append(san_ep(self.board, chess.Move.from_uci(uci)))
            except Exception as e:
                logger.debug(f"_record_stats_success : SAN d'un coup raté échouée : {e}")
                wrong_sans.append(uci)
        good_sans = []
        for uci in self._cur_good:
            try:
                good_sans.append(san_ep(self.board, chess.Move.from_uci(uci)))
            except Exception as e:
                logger.debug(f"_record_stats_success : SAN d'un bon coup aussi échouée : {e}")
                good_sans.append(uci)
        self._this_line_passages.append({
            "pos_key":    ex_stats.position_key(self.board),
            "path_uci":   path_uci,
            "expected_uci": move.uci(),
            "wrong_uci":  list(self._cur_wrong),
            "good_uci":   list(self._cur_good),
            "line_keys":  line_keys,
        })
        self._this_line_bilan.append({
            "expected_san": expected_san,
            "wrong_sans":   wrong_sans,
            "good_sans":    good_sans,
            "attempts":     len(self._cur_wrong) + 1,
        })
        self._cur_wrong = []
        self._cur_good  = []

    def _finalize_line_stats(self) -> dict | None:
        """Appelé UNIQUEMENT à une vraie fin de ligne (jamais sur abandon,
        retour menu ou changement d'ouverture) : écrit dans les statistiques
        persistées tous les passages de position bufférisés depuis le début
        de cette ligne, enregistre la/les lignes personnelles correspondant
        exactement aux coups joués, et retourne le bilan de cette ligne pour
        l'évènement exercice_end_of_line."""
        if not self._stats_enabled or self._stats is None:
            return None
        # Passage « non compté » (issue #493, bouton « Recommencer cette
        # ligne (non comptée) ») : ni essai de position, ni ligne jouée —
        # le bilan ci-dessous reste calculé et affiché normalement, avec
        # juste cette mention, pour qu'Alain sache qu'il s'entraîne sans
        # impact sur ses statistiques.
        uncounted = self._uncounted_pass
        if not uncounted:
            for p in self._this_line_passages:
                self._stats.record_passage(
                    p["pos_key"], p["path_uci"], p["expected_uci"], p["wrong_uci"], p["line_keys"],
                    good_ucis=p.get("good_uci"),
                )
        duration = None
        if self._line_timer_start is not None:
            duration = time.monotonic() - self._line_timer_start
        # « Bons coups aussi » (issue #450) : ne comptent jamais comme une
        # faute, même quand ils précèdent le coup préparé sur un passage —
        # seuls les VRAIS coups ratés (_cur_wrong, "attempts" > 1) rendent
        # une ligne non « réussie sans faute ».
        flawless = all(b["attempts"] == 1 for b in self._this_line_bilan)
        played_ucis = [m.uci() for m in self.board.move_stack]
        if not uncounted:
            completed_keys = []
            for l in self._lignes_for_stats:
                full = l.get("line", l.get("init", []))
                if full == played_ucis:
                    key = l.get("source")
                    if key:
                        self._stats.record_line(key, l.get("nom", ""), flawless, duration)
                        completed_keys.append(key)
            # Compteurs du Drill en cours (issue #519) — appelé UNE SEULE
            # fois ici, hors de la boucle ci-dessus, avec la liste complète
            # des clés correspondantes : deux lignes personnelles aux coups
            # strictement identiques (doublons exacts) matchent toutes les
            # deux `played_ucis`, mais ne forment qu'UNE seule fin de ligne
            # réelle — "Lignes jouées" ne doit donc augmenter que de 1, pas
            # une fois par clé (issue #521, point 3 ; chaque clé reste
            # comptée dans "Lignes vues", voir DrillSession._on_line_completed).
            # Même ligne "réellement terminée et comptée" que ci-dessus,
            # jamais recalculée séparément : les DEUX points d'appel de
            # _finalize_line_stats (fin après un coup d'Alain ou de
            # l'adversaire, _play_line_loop) passent forcément par ici,
            # jamais deux fois pour la même ligne.
            if completed_keys:
                self._on_line_completed(completed_keys)
            # Issue #529 : hook du 1er tour du Drill — appelé inconditionnellement
            # (contrairement à _on_line_completed ci-dessus), y compris pour une
            # ligne sans "source" ou dont les coups ne correspondent à aucune
            # entrée de _lignes_for_stats (voir DrillSession._on_real_line_end).
            self._on_real_line_end(played_ucis)
            # Issue #541 : courbe des erreurs de la séance de Drill — même
            # gate que _on_real_line_end ci-dessus (inconditionnel, jamais
            # filtré sur completed_keys), avec le compte de coups ratés
            # (attempts > 1) de CE passage, jamais la ligne en cours.
            wrong_moves = sum(1 for b in self._this_line_bilan if b["attempts"] > 1)
            self._on_drill_line_result(flawless, len(self._this_line_bilan), wrong_moves)
        bilan = {
            "flawless":     flawless,
            "errors":       [b for b in self._this_line_bilan if b["attempts"] > 1],
            "goods":        [b for b in self._this_line_bilan if b["good_sans"]],
            "duration_sec": duration,
            "uncounted":    uncounted,
        }
        self._line_timer_start   = None
        self._this_line_bilan    = []
        self._this_line_passages = []
        self._cur_wrong          = []
        self._cur_good           = []
        return bilan

    def _reset_stats_passage_state(self, redraw: bool = True) -> None:
        """Remet à zéro l'état d'un passage/ligne en cours, sans toucher aux
        statistiques déjà enregistrées — appelé à chaque (re)départ de ligne
        (run(), _restart()) pour ne jamais mélanger deux passages. Jette
        aussi les passages bufférisés non écrits (ligne abandonnée/
        recommencée avant sa fin — issue #448, aucune trace).
        `redraw` : sans effet ici (une ligne perso/catalogue ne tire jamais
        de ligne) — seul DrillSession s'en sert pour sauter son tirage
        (bouton « Recommencer cette ligne (non comptée) », issue #493)."""
        self._cur_wrong          = []
        self._cur_good           = []
        self._line_timer_start   = None
        self._this_line_passages = []
        self._this_line_bilan    = []

    def _line_pass_started(self) -> bool:
        """Vrai si au moins un coup (humain ou adversaire) a déjà été joué
        dans le passage EN COURS de cette ligne — distingue, pour le bouton
        « Recommencer cette ligne (non comptée) » (issue #493), un simple
        clic sur l'écran d'attente avant tout coup (qui ne doit rien
        changer : la ligne n'a pas commencé, elle reste comptée) d'un vrai
        recommencement en cours de ligne, pendant l'attente du coup
        adverse, en fin de ligne ou après « Continuer avec Stockfish »."""
        return len(self.board.move_stack) > len(self._init_moves)

    def _restart_same_line(self) -> None:
        """Point commun unique pour tout clic sur « Recommencer cette ligne
        (non comptée) » (`exercice_retry_same`) : avant tout coup du passage
        en cours (`_line_pass_started()` faux), garde le statut déjà acquis
        (`_uncounted_pass`) au lieu de le remettre à "compté" — un second
        clic (ou plus), sur l'écran d'attente ou à son tour avant le premier
        coup, ne doit pas faire regagner son statut compté à une ligne déjà
        non comptée (issue #495, suite de #493)."""
        self._restart(keep_line=True,
                       uncounted=self._line_pass_started() or self._uncounted_pass)

    # ── Livre Polyglot ou ligne perso ─────────────────────────────────────────

    def _get_book_moves(self, board: chess.Board) -> list:
        """Retourne les coups du livre pour la position, triés par poids décroissant.
        En mode init_only : retourne un pseudo-entry avec le prochain coup de la ligne."""
        if self._init_only:
            # Le prochain coup de la ligne perso est le coup n° len(board.move_stack)
            n = len(board.move_stack)
            all_line = self.ouverture.get("line", self.ouverture.get("init", []))
            if n < len(all_line):
                try:
                    move = chess.Move.from_uci(all_line[n])
                    if move in board.legal_moves:
                        class _FakeEntry:
                            def __init__(self, m): self.move = m; self.weight = 1
                        return [_FakeEntry(move)]
                except Exception as e:
                    logger.debug(f"_get_book_moves (init_only) : coup invalide : {e}")
            return []
        if self._book_missing:
            return []
        try:
            with chess.polyglot.open_reader(self._book_path) as reader:
                entries = list(reader.find_all(board))
            entries.sort(key=lambda e: e.weight, reverse=True)
            return entries
        except Exception as e:
            if not self._book_error_logged:
                logger.warning(f"Livre : {e}")
                self._book_error_logged = True
            return []

    def _pick_book_move(self, board: chess.Board) -> chess.Move | None:
        """Choisit un coup adverse parmi les N premiers coups du livre."""
        import random
        entries = self._get_book_moves(board)
        if not entries:
            return None
        if self._init_only:
            return entries[0].move
        pool = entries[:self.variete]
        # Pondération par poids
        total = sum(e.weight for e in pool)
        if total == 0:
            return pool[0].move
        # Pondération du choix d'ouverture, jamais un secret
        r = random.randint(0, total - 1)  # noqa: S311  # nosec B311
        cumul = 0
        for e in pool:
            cumul += e.weight
            if r < cumul:
                return e.move
        return pool[0].move

    def _is_in_book(self, board: chess.Board) -> bool:
        """Vérifie si la position courante a des coups dans le livre."""
        return len(self._get_book_moves(board)) > 0

    # ── Attente plateau physique ──────────────────────────────────────────────

    def sync_from_physical(self) -> bool:
        """Synchronise self.board depuis le plateau physique.
        
        On repart depuis la position initiale et on repousse les coups d'init
        pour conserver les droits de roque et le hash Zobrist correct pour le livre.
        Si le plateau physique correspond à la position d'init → on utilise self._init_board.
        Sinon on tente de repartir des coups d'init sur board frais.
        """
        try:
            raw  = self.nl_inst.current_fen
            phys = raw.strip().split()[0] if raw else ""
            if not phys:
                return False

            # Reconstruire depuis position initiale + coups d'init
            # pour garder les droits de roque et le hash Polyglot correct
            board_fresh = chess.Board()
            for mv in self._init_moves:
                board_fresh.push(mv)

            # Vérifier que la position physique correspond EXACTEMENT aux coups d'init
            if board_fresh.board_fen() != phys:
                send_event("exercice_sync_error", {
                    "message":      "Pièces mal placées — corrigez et resynchronisez",
                    "message_key":  "exercices.sync_error_msg",
                    "expected_fen": board_fresh.board_fen(),
                    "physical_fen": phys,
                })
                if DEBUG_MODE: print(f"[EX] Sync refusée — FEN physique ≠ init")
                return False

            self.board = board_fresh
            self.nl_inst.game_board = self.board.copy()
            self._send_position()
            send_event("exercice_synced", {"fen": phys, "turn": "w" if self.board.turn == chess.WHITE else "b"})
            if DEBUG_MODE: print(f"[EX] Synchro plateau → {phys[:40]}")
            return True
        except Exception as e:
            logger.warning(f"sync_from_physical : {e}")
            return False

    def _wait_position(self, target_fen: str, initial_delay: float = 0.0) -> bool:
        """Attend que le plateau corresponde au FEN cible via get_fen()."""
        # Vérifier d'abord si déjà correct
        try:
            raw = self.nl_inst.get_fen()
            if raw and raw.strip().split()[0] == target_fen:
                self.nl_inst.turn_off_all_leds()
                return True
        except (NoNicLinkFen, ValueError, IndexError):
            pass  # Lecture FEN physique — erreur transitoire normale (plateau non lu /
            # course USB sur déconnexion), on retente plus bas ; IndexError : raw non vide
            # mais composé uniquement d'espaces → .split() renvoie une liste vide.

        # Délai initial avant d'afficher les cases rouges
        if initial_delay > 0:
            t_start = time.time()
            while self._running and time.time() - t_start < initial_delay:
                time.sleep(0.2)
                try:
                    raw = self.nl_inst.get_fen()
                    if raw and raw.strip().split()[0] == target_fen:
                        self.nl_inst.turn_off_all_leds()
                        return True
                except (NoNicLinkFen, ValueError, IndexError):
                    pass  # Lecture FEN physique — erreur transitoire normale (plateau non lu /
                    # course USB sur déconnexion), on retente plus bas ; IndexError : raw non vide
                    # mais composé uniquement d'espaces → .split() renvoie une liste vide.

        last_bad  = None
        bad_since = None
        STABLE    = 0.8

        while self._running:
            try:
                raw  = self.nl_inst.get_fen()
                phys = raw.strip().split()[0] if raw else ""
            except Exception:
                # Boucle de polling rapide (0.2s) — erreur transitoire USB normale, pas de log
                time.sleep(0.2)
                continue

            if phys == target_fen:
                self.nl_inst.turn_off_all_leds()
                return True

            now = time.time()
            if phys != last_bad:
                last_bad  = phys
                bad_since = now
            elif phys and bad_since and now - bad_since >= STABLE:
                send_event("position_error", {
                    "expected_fen": target_fen,
                    "physical_fen": phys,
                })
            time.sleep(0.3)
        return False

    def _wait_human_move(self) -> chess.Move | None:
        """Attend un coup légal via await_move() — même méthode que pédagogique."""
        from nicsoft.niclink.nl_exceptions import ExitNicLink
        _aq = get_action_queue()

        # Watcher actions web dans un thread séparé
        stop_watch = threading.Event()

        def _watch_actions():
            while not stop_watch.is_set():
                try:
                    if not _aq.empty():
                        action = _aq.get_nowait()
                        atype = action.get("type", "")
                        if atype in ("exercice_back", "back_menu"):
                            self._running = False
                            while not stop_watch.is_set():
                                self.nl_inst.kill_switch.set()
                                time.sleep(0.005)
                            return
                        elif atype == "exercice_retry":
                            self._retry_requested = True
                            self.nl_inst.kill_switch.set()
                        elif atype == "exercice_retry_same":
                            # Bouton « Recommencer cette ligne (non comptée) »
                            # (issue #493) — même position de départ, jamais
                            # un nouveau tirage de Drill.
                            self._retry_same_requested = True
                            self.nl_inst.kill_switch.set()
                        elif atype == "exercice_sync":
                            self.sync_from_physical()
                            # Pas d'interruption — juste mettre à jour game_board
                            self.nl_inst.kill_switch.set()
                            self._sync_requested = True
                except Exception as e:
                    logger.warning(f"_watch_actions : action web mal traitée : {e}")
                time.sleep(0.2)

        self._retry_requested      = False
        self._retry_same_requested = False
        self._sync_requested       = False
        watcher = threading.Thread(target=_watch_actions, daemon=True)
        watcher.start()

        move_uci = None
        while self._running:
            try:
                self.nl_inst.game_board = self.board.copy()
                self.nl_inst.kill_switch.clear()
                move_uci = self.nl_inst.await_move()
            except ExitNicLink:
                pass  # Exception de contrôle de flux — sortie demandée (kill_switch), rien à faire
            except Exception as e:
                logger.warning(f"await_move : {e}")

            if self._retry_requested or self._retry_same_requested:
                break
            if self._sync_requested:
                # Sync effectué — relancer await_move avec le nouveau board
                self._sync_requested = False
                self.nl_inst.kill_switch.clear()
                continue
            # Coup reçu ou interruption
            break

        stop_watch.set()
        self.nl_inst.kill_switch.clear()
        watcher.join(timeout=1.0)

        if self._retry_requested:
            return "RETRY"
        if self._retry_same_requested:
            return "RETRY_SAME"
        if not self._running or move_uci is None:
            return None

        # Convertir en Move — chercher dans les coups légaux depuis self.board
        try:
            move = chess.Move.from_uci(move_uci)
            if move in self.board.legal_moves:
                return move
            # Essayer aussi depuis la position physique
            # (le FEN physique peut avoir plus de contexte)
        except Exception as e:
            logger.warning(f"_wait_human_move : conversion move_uci→Move échouée : {e}")

        # Chercher le coup par comparaison de FEN
        try:
            raw = self.nl_inst.get_fen()
            phys = raw.strip().split()[0] if raw else ""
            if phys:
                for m in self.board.legal_moves:
                    test = self.board.copy()
                    test.push(m)
                    if test.board_fen() == phys:
                        return m
        except Exception as e:
            logger.warning(f"_wait_human_move : recherche du coup par FEN échouée : {e}")

        return None

    def _wait_placement_adv(self, uci: str) -> "bool | str":
        """Attend que le joueur place la pièce adverse — lecture passive du
        FEN. Retourne True (position atteinte), False (back_menu/
        exercice_back — session arrêtée), ou "RETRY"/"RETRY_SAME" si un
        recommencement a été demandé pendant cette attente — SANS arrêter
        la session (`self._running` inchangé) : avant l'issue #493, un
        "exercice_retry" ici mettait `self._running` à False, ce qui
        terminait run() au lieu de recommencer (renvoi à la liste des
        exercices au lieu du recommencement attendu) — l'appelant décide
        maintenant du recommencement, comme pour _wait_human_move."""
        import queue as _q
        _aq = get_action_queue()
        expected = self.board.board_fen()
        while self._running:
            try:
                with contextlib.suppress(_q.Empty):
                    action = _aq.get_nowait()
                    atype = action.get("type", "")
                    if atype in ("exercice_back", "back_menu"):
                        self._running = False
                        return False
                    elif atype == "exercice_retry":
                        return "RETRY"
                    elif atype == "exercice_retry_same":
                        return "RETRY_SAME"
            except AttributeError:
                pass  # Boucle de polling — action mal formée (pas un dict), ignorée
            try:
                raw  = self.nl_inst.current_fen
                phys = raw.strip().split()[0] if raw else ""
                if phys == expected:
                    return True
            except (AttributeError, IndexError):
                # Boucle de polling physique — current_fen indisponible transitoirement, ignorée ;
                # IndexError : raw non vide mais composé uniquement d'espaces → .split() renvoie une liste vide.
                pass
            time.sleep(0.15)
        return False

    # ── Boucle principale ─────────────────────────────────────────────────────

    def _wait_initial_sync(self) -> None:
        """Attend l'action exercice_sync du joueur avant de démarrer la boucle.
        Gère aussi exercice_back/back_menu/exercice_retry/exercice_retry_same
        (ce dernier depuis l'issue #493)."""
        _aq = get_action_queue()
        while self._running:
            try:
                action = _aq.get(timeout=0.5)
            except Exception as e:
                logger.debug(f"_wait_initial_sync : {e}")
                continue
            atype = action.get("type", "")
            if atype == "exercice_sync":
                synced = self.sync_from_physical()
                if synced:
                    return
                # Sync refusée (mauvaise position) — rester en attente
            elif atype == "exercice_retry":
                # Recommencer demandé depuis l'écran d'attente — aucun coup
                # n'a encore été joué dans ce passage (_line_pass_started()
                # est toujours faux ici), donc toujours compté ; _restart()
                # retire aussi un nouveau tirage de Drill (point 4, issue
                # #493 — avant cette issue, aucune ligne n'était retirée
                # ici, cette remise en place ne différait en pratique pas
                # du recommencement "même ligne" ci-dessous puisque seul
                # le préfixe commun à toutes les lignes était redessiné).
                self._restart(keep_line=False, uncounted=False)
                return
            elif atype == "exercice_retry_same":
                # Bouton « Recommencer cette ligne (non comptée) » cliqué
                # avant tout coup (écran d'attente) — no-op de fait, la
                # ligne n'a pas commencé : elle garde son statut déjà
                # acquis, compté ou non (point 5, issue #493 ;
                # _line_pass_started() vaut toujours faux ici — voir
                # _restart_same_line(), issue #495, pour les clics répétés).
                self._restart_same_line()
                return
            elif atype in ("exercice_back", "back_menu"):
                self._running = False
                return

    def run(self) -> None:
        self._running = True
        self.nl_inst.turn_off_all_leds()

        if self._stats_enabled and self._stats is None:
            self._stats = ex_stats.ExerciceStats.load()
        self._reset_stats_passage_state()

        # Livre introuvable : le signaler clairement plutôt que de laisser
        # croire à une ligne terminée (plus aucun coup théorique disponible).
        # On affiche la position de départ de CET exercice (pas l'échiquier
        # de l'exercice précédent) et on attend une action utilisateur — le
        # retour à la liste ne doit jamais être automatique.
        if self._book_missing:
            self._send_position()
            error_payload = {
                "message":       f"Livre d'ouvertures introuvable : {self._book_path}",
                "message_key":   "exercices.book_missing_msg",
                "vars":          {"path": self._book_path},
                "status_key":    "exercices.book_missing_status",
                "show_sync_btn": False,
            }
            while self._running:
                send_event("exercice_sync_error", error_payload)
                if self._wait_action_end() != "RETRY":
                    break
            self.nl_inst.turn_off_all_leds()
            return

        # Envoyer la position de départ — juste l'afficher, pas vérifier
        self._send_position()
        send_event("exercice_wait_position", {
            "fen":         self.board.board_fen(),
            "nom":         self.ouverture["nom"],
            "move_count":  pgn_moves_played(len(self._init_moves)),
            # Issue #499 : le camp du passage à venir, pour que le client
            # retourne l'échiquier et les noms AVANT le premier coup — jamais
            # calculé en double côté navigateur.
            "human_color": self.human_color_str,
        })
        # Attendre la synchro explicite du joueur avant de démarrer
        # (obligatoire si le premier tour est celui de l'adversaire)
        self._wait_initial_sync()

        self._play_line_loop()

    def _play_line_loop(self) -> None:
        """Boucle des coups d'une ligne — extraite de run() (issue #493)
        pour pouvoir la ré-enchaîner directement après un recommencement
        demandé pendant « Continuer avec Stockfish » (_run_free), SANS
        repasser par le préambule de run() (rechargement des stats, et
        surtout un second _reset_stats_passage_state() qui, pour un Drill,
        retirerait une second ligne à la suite de celle déjà retirée par
        _restart() — ce qui perdrait l'indicateur « même ligne, non
        comptée » du bouton « Recommencer cette ligne (non comptée) »)."""
        while self._running:
            in_book = self._is_in_book(self.board)

            # Plus de coups dans le livre → fin de ligne
            if not in_book:
                end_payload = {
                    "fen":       self.board.board_fen(),
                    "moves":     pgn_moves_played(len(self.board.move_stack)),
                    "nom":       self.ouverture["nom"],
                    "can_continue": self._engine is not None,
                }
                bilan = self._finalize_line_stats()
                if bilan is not None:
                    end_payload["bilan"] = bilan
                drill_line_source = self._drill_line_source()
                if drill_line_source is not None:
                    end_payload["drill_line_source"] = drill_line_source
                drill_progress = self._drill_progress()
                if drill_progress is not None:
                    end_payload["drill_progress"] = drill_progress
                send_event("exercice_end_of_line", end_payload)
                # Attendre action (rejouer, continuer ou retour)
                result = self._wait_action_end()
                if result == "RETRY":
                    self._restart(keep_line=False, uncounted=False)
                    continue
                if result == "RETRY_SAME":
                    self._restart_same_line()
                    continue
                if result == "CONTINUE" and self._engine is not None:
                    self._run_free()
                return

            # Tour humain ou adversaire ?
            if self.board.turn == self.human_color:
                # Tour humain — statut déjà affiché par exercice_wait_position
                # (premier tour) ou exercice_adv_move (après un coup adverse) ;
                # pas d'évènement dédié ici (issue #359/#360 : aucun gestionnaire
                # JS, aucune information supplémentaire à transmettre).
                if self._stats_enabled and self._line_timer_start is None:
                    self._line_timer_start = time.monotonic()
                move = self._wait_human_move()
                if move is None:
                    return
                if move == "RETRY":
                    self._restart(keep_line=False, uncounted=False)
                    continue
                if move == "RETRY_SAME":
                    self._restart_same_line()
                    continue

                # Vérifier si dans le livre
                book_moves = self._get_book_moves(self.board)
                book_ucis  = [e.move.uci() for e in book_moves]

                if move.uci() in book_ucis:
                    # Coup théorique
                    self._record_stats_success(move)
                    san = san_ep(self.board, move)
                    self.board.push(move)
                    self.nl_inst.game_board = self.board.copy()
                    send_event("exercice_move_ok", {
                        "san":    san,
                        "uci":    move.uci(),
                        "color":  "white" if not (self.board.turn == chess.WHITE) else "black",
                        "rank":   book_ucis.index(move.uci()) + 1,
                        "total":  len(book_moves),
                    })
                    self._send_position(move.uci())
                else:
                    # Hors théorie
                    san = san_ep(self.board, move)
                    best_move = book_moves[0].move if book_moves else None
                    best_san  = san_ep(self.board, best_move) if best_move else "?"
                    # Issue #450 : un coup différent du coup préparé qui ne
                    # perd quasiment rien (Stockfish, repli silencieux sur
                    # "erreur" si indisponible) est un « bon coup aussi » —
                    # jamais compté comme une faute, mais le coup préparé
                    # reste exigé pour continuer (uniquement dans le
                    # périmètre des lignes personnelles/Drill, _stats_enabled).
                    bon_coup_aussi = (
                        self._stats_enabled and best_move is not None
                        and self._is_bon_coup_aussi(move, best_move)
                    )
                    if bon_coup_aussi:
                        self._record_stats_good(move)
                    else:
                        self._record_stats_wrong(move)
                    # Revenir en arrière physiquement (ne pas pousser)
                    # Construire la liste des coups valides
                    valid_moves = []
                    for e in book_moves[:5]:
                        try: valid_moves.append({"san": san_ep(self.board, e.move), "uci": e.move.uci()})
                        except Exception as e2: logger.warning(f"run : construction valid_moves : {e2}")
                    send_event("exercice_out_of_book", {
                        "san":            san,
                        "uci":            move.uci(),
                        "best_san":       best_san,
                        "best_uci":       best_move.uci() if best_move else "",
                        "valid_moves":    valid_moves,
                        "bon_coup_aussi": bon_coup_aussi,
                    })
                    # Attendre que le joueur replace la pièce (via await_move)
                    # NicLink détectera le retour à la position correcte

            else:
                # Tour adversaire (livre)
                adv_move = self._pick_book_move(self.board)
                if adv_move is None:
                    # Livre vide pour cet adversaire — fin de ligne
                    end_payload = {
                        "fen":          self.board.board_fen(),
                        "moves":        pgn_moves_played(len(self.board.move_stack)),
                        "nom":          self.ouverture["nom"],
                        "can_continue": self._engine is not None,
                    }
                    bilan = self._finalize_line_stats()
                    if bilan is not None:
                        end_payload["bilan"] = bilan
                    drill_line_source = self._drill_line_source()
                    if drill_line_source is not None:
                        end_payload["drill_line_source"] = drill_line_source
                    drill_progress = self._drill_progress()
                    if drill_progress is not None:
                        end_payload["drill_progress"] = drill_progress
                    send_event("exercice_end_of_line", end_payload)
                    result = self._wait_action_end()
                    if result == "RETRY":
                        self._restart(keep_line=False, uncounted=False)
                        continue
                    if result == "RETRY_SAME":
                        self._restart_same_line()
                        continue
                    if result == "CONTINUE" and self._engine is not None:
                        self._run_free()
                    return

                san = san_ep(self.board, adv_move)
                uci = adv_move.uci()
                self.board.push(adv_move)
                self.nl_inst.game_board = self.board.copy()

                # Pause en mode virtuel — donne l'impression que le livre réfléchit
                from nicsoft.niclink.virtual_board import VirtualBoard
                if isinstance(self.nl_inst, VirtualBoard):
                    time.sleep(1.0)

                self.nl_inst.set_move_leds(uci)
                adv_color = "black" if self.human_color == chess.WHITE else "white"
                _f = "abcdefgh"
                send_event("exercice_adv_move", {
                    "san":   san,
                    "uci":   uci,
                    "color": adv_color,
                    "fen":   self.board.board_fen(),
                    "from":  f"{_f.index(uci[0])}-{int(uci[1])-1}",
                    "to":    f"{_f.index(uci[2])}-{int(uci[3])-1}",
                })
                result = self._wait_placement_adv(uci)
                if result == "RETRY":
                    self._restart(keep_line=False, uncounted=False)
                    continue
                if result == "RETRY_SAME":
                    self._restart_same_line()
                    continue
                if not result:
                    return
                self.nl_inst.turn_off_all_leds()
                self._send_position(uci)
                send_event("position_ok", {"fen": self.board.board_fen()})

        self.nl_inst.turn_off_all_leds()

    def _restart(self, keep_line: bool = False, uncounted: bool = False) -> None:
        """Recommencer depuis la position de départ de l'ouverture.
        `keep_line` : ne tire PAS une nouvelle ligne de Drill — garde
        `_current_line_ligne` (bouton « Recommencer cette ligne (non
        comptée) », issue #493) ; sans effet sur ExerciceSession (pas de
        tirage). `uncounted` : le passage qui suit n'écrira rien dans les
        statistiques persistées à sa fin (voir _finalize_line_stats)."""
        self._uncounted_pass = uncounted
        self._reset_stats_passage_state(redraw=not keep_line)
        self.board = chess.Board()
        for mv in self._init_moves:
            self.board.push(mv)
        self.nl_inst.game_board = self.board.copy()
        self.nl_inst.turn_off_all_leds()
        self._send_position()
        send_event("exercice_wait_position", {
            "fen":         self.board.board_fen(),
            "nom":         self.ouverture["nom"],
            "move_count":  pgn_moves_played(len(self._init_moves)),
            # Issue #499 : self._reset_stats_passage_state() ci-dessus a déjà
            # tiré la nouvelle ligne (keep_line=False) et posé son camp AVANT
            # cet envoi — jamais celui de la ligne précédente.
            "human_color": self.human_color_str,
        })
        self._wait_initial_sync()

    def _run_free(self) -> None:
        """
        Continue la partie librement après la fin du livre.
        Le moteur joue pour l'adversaire, le joueur humain joue ses coups normalement.
        """
        send_event("exercice_free_mode", {
            "fen": self.board.board_fen(),
            "message": "Théorie terminée — continuez la partie !",
            "message_key": "exercices.theorie_terminee",
        })

        while self._running:
            if self.board.is_game_over():
                reason = "Partie terminée"
                reason_key = "exercices.partie_terminee"
                if self.board.is_checkmate():
                    reason = "Échec et mat"
                    reason_key = "server.popup.mat"
                elif self.board.is_stalemate():
                    reason = "Pat"
                    reason_key = "server.popup.pat"
                send_event("exercice_free_gameover", {"reason": reason, "reason_key": reason_key})
                # Issue #493, point 6 : le recommencement (bouton normal ou
                # « non comptée ») doit aussi fonctionner partie finie —
                # avant cette issue, le résultat de _wait_action_end() était
                # ignoré ici (toujours un retour inconditionnel juste après),
                # ce qui rendait "Recommencer l'exercice" sans effet sur cet
                # écran précis.
                result = self._wait_action_end()
                if result == "RETRY":
                    self._restart(keep_line=False, uncounted=False)
                    self._play_line_loop()
                elif result == "RETRY_SAME":
                    self._restart_same_line()
                    self._play_line_loop()
                return

            if self.board.turn == self.human_color:
                # Tour humain
                self._send_position()
                move = self._wait_human_move()
                if move is None or not self._running:
                    return
                if move == "RETRY":
                    # _restart() tire une nouvelle ligne de Drill et remet
                    # à zéro les tampons ; _play_line_loop() (et non run(),
                    # qui referait un second _reset_stats_passage_state —
                    # un second tirage pour un Drill, voir son docstring)
                    # reprend directement la boucle des coups de théorie.
                    self._restart(keep_line=False, uncounted=False)
                    self._play_line_loop()
                    return
                if move == "RETRY_SAME":
                    self._restart_same_line()
                    self._play_line_loop()
                    return
                san = san_ep(self.board, move)
                self.board.push(move)
                self.nl_inst.game_board = self.board.copy()
                send_event("move", {
                    "fen":    self.board.board_fen(),
                    "san":    san,
                    "uci":    move.uci(),
                    "color":  "white" if self.human_color == chess.WHITE else "black",
                    "player": "Joueur",
                    "qualite": None,
                })
            else:
                # Tour moteur
                try:
                    adv_move = self._engine.get_move(self.board, think_time=1.0)
                    if adv_move is None:
                        return
                    uci = adv_move.uci()
                    san = san_ep(self.board, adv_move)
                    self.board.push(adv_move)
                    self.nl_inst.game_board = self.board.copy()
                    from nicsoft.niclink.virtual_board import VirtualBoard
                    if isinstance(self.nl_inst, VirtualBoard):
                        time.sleep(1.0)
                    self.nl_inst.set_move_leds(uci)
                    adv_color = "black" if self.human_color == chess.WHITE else "white"
                    _f = "abcdefgh"
                    send_event("exercice_adv_move", {
                        "san":   san,
                        "uci":   uci,
                        "color": adv_color,
                        "fen":   self.board.board_fen(),
                        "from":  f"{_f.index(uci[0])}-{int(uci[1])-1}",
                        "to":    f"{_f.index(uci[2])}-{int(uci[3])-1}",
                    })
                    result = self._wait_placement_adv(uci)
                    if result == "RETRY":
                        self._restart(keep_line=False, uncounted=False)
                        self._play_line_loop()
                        return
                    if result == "RETRY_SAME":
                        self._restart_same_line()
                        self._play_line_loop()
                        return
                    if not result:
                        return
                    self.nl_inst.turn_off_all_leds()
                    self._send_position(uci)
                except Exception as e:
                    logger.error(f"_run_free moteur : {e}")
                    return

    def _wait_action_end(self) -> str:
        """Attend une action de fin (retry, retry_same, continue ou back).
        Retourne 'RETRY', 'RETRY_SAME' (issue #493), 'CONTINUE' ou None."""
        while self._running:
            _ga = get_action
            action = _ga(timeout=1.0)
            if action is None:
                continue
            atype = action.get("type", "")
            if atype == "exercice_retry":
                return "RETRY"
            if atype == "exercice_retry_same":
                return "RETRY_SAME"
            if atype == "exercice_continue":
                return "CONTINUE"
            if atype in ("exercice_back", "back_menu"):
                self._running = False
                return None
        return None

    def _send_position(self, last_uci: str = None) -> None:
        files = "abcdefgh"
        from_sq = to_sq = None
        if last_uci and len(last_uci) >= 4:
            from_sq = f"{files.index(last_uci[0])}-{int(last_uci[1])-1}"
            to_sq   = f"{files.index(last_uci[2])}-{int(last_uci[3])-1}"
        # Coups du livre pour la position courante (pour affichage)
        book_entries = self._get_book_moves(self.board)
        book_moves = []
        for e in book_entries[:5]:
            try:
                book_moves.append({
                    "san": san_ep(self.board, e.move),
                    "uci": e.move.uci(),
                })
            except Exception as e2:
                logger.debug(f"_send_position : construction book_moves : {e2}")
        send_event("exercice_position", {
            "fen":        self.board.fen(),
            "from":       from_sq,
            "to":         to_sq,
            "turn":       "white" if self.board.turn == chess.WHITE else "black",
            "human_turn": self.board.turn == self.human_color,
            "book_moves": book_moves,
            "move_num":   pgn_move_number(len(self.board.move_stack)),
        })


# ── Drill multi-lignes ────────────────────────────────────────────────────────

def drill_groupe_unique(lignes: list[dict]) -> str | None:
    """
    Nom du groupe (champ "nom", partagé par les lignes d'un même PGN/ouverture)
    si TOUTES les lignes sélectionnées en viennent, sinon None (issue #441 :
    permet au titre du Drill d'afficher le nom de l'ouverture quand il est
    unique, au lieu de toujours "Drill (N lignes)").
    """
    noms = {l.get("nom", "") for l in lignes}
    if len(noms) == 1:
        return next(iter(noms)) or None
    return None


def drill_sousgroupe_unique(lignes: list[dict]) -> str | None:
    """
    Nom du sous-groupe (issue #517) si TOUTES les lignes sélectionnées en
    viennent — seulement pertinent quand drill_groupe_unique() ci-dessus
    renvoie déjà un groupe commun, sinon None (un sous-groupe n'a de sens
    qu'à l'intérieur d'un seul groupe à la fois).
    """
    if drill_groupe_unique(lignes) is None:
        return None
    sousgroupes = {l.get("sousgroupe") for l in lignes}
    if len(sousgroupes) == 1:
        return next(iter(sousgroupes)) or None
    return None


def common_init_moves(lignes: list[dict]) -> list[str]:
    """
    Calcule les coups d'init communs à toutes les lignes sélectionnées.
    Retourne le préfixe commun le plus long.
    """
    if not lignes:
        return []
    inits = [l.get("init", []) for l in lignes]
    common = []
    for moves in zip(*inits):
        if len(set(moves)) == 1:
            common.append(moves[0])
        else:
            break
    return common


# Issue #443 : poids maximum d'une ligne récemment ratée, par rapport au
# poids normal (1.0) — garde de la variété même quand une ligne est très
# ratée, au lieu de ne plus jouer qu'elle.
_DRILL_PRIORITY_CAP = 4.0

# Vitesse d'oubli du score de rate récent (voir DrillSession._line_weight) —
# poids du dernier passage dans la moyenne mobile : plus proche de 1, une
# poignée de réussites d'affilée suffit à faire redescendre le poids vers
# la normale ; plus proche de 0, l'historique ancien compte plus longtemps.
_DRILL_PRIORITY_DECAY = 0.4

# Issue #450 : perte maximale (en pions, évaluation Stockfish rapide) pour
# qu'un coup différent du coup préparé soit annoncé « bon coup aussi »
# plutôt que compté comme une erreur — décision d'Alain : la ligne préparée
# reste exigée pour continuer, seules les statistiques (poids des lignes,
# "Mes statistiques", "réussie sans faute") ne doivent pas être gonflées
# par un coup qui n'était pas vraiment une faute. Constante nommée pour
# rester facile à ajuster.
BON_COUP_AUSSI_SEUIL_PIONS = 0.3

# Limite de TEMPS (jamais de profondeur fixe, pour s'adapter à la machine)
# de cette évaluation — assez courte pour ne jamais bloquer l'interface ni
# l'échiquier physique (voir EngineAnalysisMixin.evaluate_move_loss_vs).
_BON_COUP_AUSSI_TIME_LIMIT = 0.5


class DrillSession(ExerciceSession):
    """
    Session de drill multi-lignes.
    Tire UNE ligne entière du groupe au début de chaque passage
    (_pick_drill_line, issue #456) et la suit jusqu'à sa fin — jamais un
    livre fusionné indexé par position, qui faussait le tirage et
    empêchait certaines lignes courtes de se terminer (voir _get_book_moves).
    """

    def __init__(self, nl_inst, lignes: list[dict],
                 human_color: str = "white",
                 engine=None,
                 prioritize_missed: bool = False,
                 prioritize_new: bool = False,
                 on_curve_point=None,
                 on_line_point=None) -> None:
        # Construire une ouverture synthétique pour ExerciceSession
        init = common_init_moves(lignes)
        camp = lignes[0].get("camp_suggere", human_color) if lignes else human_color
        ouverture = {
            "id":           "drill_multi",
            "nom":          f"Drill ({len(lignes)} lignes)",
            "init":         init,
            "line":         [],
            "camp_suggere": camp,
            "book":         "",
            "source":       "drill",
        }
        super().__init__(nl_inst, ouverture, human_color, variete=1, engine=engine)
        self._init_only    = True  # désactive le livre Polyglot
        # Issue #442 : les statistiques s'enregistrent par ligne personnelle
        # réelle (chacune avec son propre "source"), pas sur l'ouverture
        # synthétique "drill_multi" ci-dessus (qui n'a pas de "line" complète).
        self._lignes_for_stats = lignes
        # Issue #443 : case « Jouer en priorité les lignes ratées » — décochée
        # par défaut (comportement inchangé, choix à poids égaux).
        self._prioritize_missed = bool(prioritize_missed)
        # Issue #449 : case « Jouer en priorité les lignes jamais jouées » —
        # indépendante de la précédente, combinable avec elle (voir
        # _line_weight ci-dessous).
        self._prioritize_new    = bool(prioritize_new)
        # Issue #456 : la ligne tirée pour CE passage (un seul
        # membre de `self._lignes_for_stats`) — voir _pick_drill_line.
        # Tirée au tout début de chaque passage (_reset_stats_passage_state
        # ci-dessous), jamais recalculée coup par coup : l'ancien tirage
        # (un choix indépendant à CHAQUE embranchement, voir _get_book_moves
        # d'avant cette issue) favorisait mécaniquement les groupes de
        # lignes qui se ramifient tôt/souvent, au lieu de donner la même
        # chance de base à chaque ligne entière du groupe.
        self._current_line_ligne: dict | None = None
        # Issue #499 : camp par défaut d'une ligne sans "camp_suggere"
        # enregistré — même valeur par défaut qu'avant cette issue (le
        # paramètre human_color transmis au lancement du Drill, lui-même
        # "white" si rien n'est envoyé), appliquée maintenant À CHAQUE
        # ligne tirée plutôt qu'une seule fois pour toute la session (voir
        # _apply_current_camp ci-dessous).
        self._default_camp = human_color
        # Consommé par le 1er appel de _reset_stats_passage_state(redraw=True)
        # depuis run() — posé par prime_first_line() (appelée par _run_drill
        # AVANT l'envoi de "exercice_init", pour que son camp corresponde
        # déjà à la ligne réellement tirée, sans flash de l'ancien sens de
        # l'échiquier) pour éviter un second tirage à la place de celui déjà
        # fait.
        self._primed = False
        # Compteurs du Drill EN COURS (issue #519) — propres à CETTE session,
        # jamais lus depuis l'historique persisté de "Mes statistiques" :
        # repartent de zéro à chaque lancement, mis à jour uniquement par
        # _on_line_completed (appelé depuis _finalize_line_stats, jamais sur
        # abandon ni passage "non compté"). "_drill_lines_seen" est un
        # ensemble de clés "source" (dédoublonne naturellement une même
        # ligne terminée plusieurs fois) ; "_drill_lines_played" compte
        # chaque fin de ligne comptée, même répétée.
        self._drill_lines_played = 0
        self._drill_lines_seen: set[str] = set()
        self._drill_total_lines = len(lignes)
        # Issue #529 : indices de `_lignes_for_stats` pas encore vus UNE
        # SEULE fois dans CE Drill — restreint le tirage de
        # _pick_drill_line ci-dessous tant que non vide (1er tour, ordre
        # toujours random, les 2 cases de priorité gardant leur effet dans
        # ce sous-ensemble). Jamais réinitialisé ensuite : une fois vidé,
        # le tirage redevient pour toujours celui d'avant cette issue (poids
        # égaux par défaut, parmi TOUTES les lignes). Comportement toujours
        # actif, aucune case ni réglage dédié (demande explicite de l'issue).
        self._drill_round_remaining: set[int] = set(range(len(lignes)))
        # Index dans `_lignes_for_stats` de la ligne tirée pour CE passage
        # (posé par _pick_drill_line) — par IDENTITÉ, jamais par contenu :
        # sert à retirer du 1er tour une ligne sans "source" ou dont la fin
        # n'est reconnue par aucune entrée de _lignes_for_stats (point 5 de
        # l'issue), que _on_real_line_end ci-dessous ne pourrait pas
        # retrouver autrement.
        self._current_line_index: int | None = None
        # Courbe des erreurs de la séance (issue #541) — callback optionnel
        # fourni par _run_drill (nicsoft/core/game_manager_modes/exercices.py),
        # appelé à CHAQUE fin de ligne comptée via _on_drill_line_result
        # ci-dessous ; jamais stocké ici (aucune donnée persistée par cette
        # session elle-même, voir ce module pour l'accumulation en mémoire).
        self._on_curve_point = on_curve_point
        # Détail par ligne de la séance (issue #542) — callback optionnel
        # distinct du précédent (jamais fusionné dans le même point, pour ne
        # rien changer à la forme de _on_curve_point/la courbe elle-même),
        # appelé au même moment avec la clé "source" de la ligne tirée pour
        # ce passage : permet de reconstituer, par ligne, la liste ordonnée
        # de ses passages réussis/ratés dans la séance.
        self._on_line_point = on_line_point

    def _apply_current_camp(self) -> None:
        """Pose self.human_color d'après `_current_line_ligne` (issue #499)
        — seule source du camp du passage, relue à chaque tirage/maintien de
        ligne (_reset_stats_passage_state, prime_first_line). Jamais
        recalculé côté client : _send_position/exercice_wait_position
        transmettent `self.human_color_str`, seule forme envoyée."""
        ligne = self._current_line_ligne
        camp = ligne.get("camp_suggere", self._default_camp) if ligne else self._default_camp
        self.human_color = chess.WHITE if camp == "white" else chess.BLACK

    def prime_first_line(self) -> None:
        """Tire la toute première ligne du Drill et pose son camp
        IMMÉDIATEMENT (issue #499) — appelée par _run_drill AVANT l'envoi de
        "exercice_init", pour que son human_color corresponde déjà à cette
        ligne (sinon "exercice_init" annoncerait le camp par défaut, corrigé
        une fraction de seconde plus tard par "exercice_wait_position" :
        l'ancien sens de l'échiquier apparaîtrait un instant). Charge les
        statistiques en avance si besoin — le tirage pondéré (cases
        "priorité", issues #443/#449) doit en disposer dès ce premier
        tirage, comme avant cette issue."""
        if self._stats is None:
            self._stats = ex_stats.ExerciceStats.load()
        self._current_line_ligne = self._pick_drill_line()
        self._apply_current_camp()
        self._primed = True

    def _reset_stats_passage_state(self, redraw: bool = True) -> None:
        """Comme la classe de base, en tirant EN PLUS la ligne qui sera
        suivie pour ce passage (issue #456) — un tirage par ligne
        entière, jamais coup par coup (voir _pick_drill_line) — et en
        posant le camp de CE passage d'après la ligne retenue (issue #499,
        voir _apply_current_camp).
        `redraw=False` (bouton « Recommencer cette ligne (non comptée) »,
        issue #493) : garde `_current_line_ligne` tel quel, aucun nouveau
        tirage ni changement de camp — c'est tout l'intérêt de ce bouton
        par rapport à « Recommencer l'exercice », qui tire toujours une
        nouvelle ligne (et prend son camp)."""
        super()._reset_stats_passage_state()
        if redraw:
            if self._primed:
                # Déjà tirée par prime_first_line(), AVANT "exercice_init" —
                # ne pas retirer une 2e ligne à la place de celle-ci.
                self._primed = False
            else:
                self._current_line_ligne = self._pick_drill_line()
            self._apply_current_camp()

    def _pick_drill_line(self) -> dict | None:
        """Tire UNE ligne entière parmi `self._lignes_for_stats`, à poids
        égaux (comportement d'origine : chaque ligne du groupe a la même
        chance de base, quelle que soit la forme de son arbre de coups —
        issue #456) ou pondérée vers les lignes récemment ratées et/ou
        jamais jouées si l'une des cases correspondantes est cochée (issues
        #443 et #449, voir _line_weight).

        Issue #529 : tant que `_drill_round_remaining` n'est pas vide (1er
        tour du Drill), le tirage se restreint aux lignes qu'il contient —
        même logique de poids ci-dessus, appliquée à ce seul sous-ensemble,
        pour que les 2 cases de priorité gardent leur effet SUR L'ORDRE à
        l'intérieur du 1er tour. Dès que vide (toutes vues une fois, ou
        jamais — hors Drill ce champ n'existe pas), `pool` redevient
        `lignes` en entier : tirage inchangé par rapport à avant l'issue."""
        import random
        lignes = self._lignes_for_stats
        if not lignes:
            return None
        remaining = self._drill_round_remaining
        pool = sorted(remaining) if remaining else list(range(len(lignes)))
        candidates = [lignes[i] for i in pool]
        if not self._prioritize_missed and not self._prioritize_new:
            # Tirage de la ligne à jouer, jamais un secret
            ligne = random.choice(candidates)  # noqa: S311  # nosec B311
            self._current_line_index = pool[candidates.index(ligne)]
            return ligne
        weights = [self._line_weight(l) for l in candidates]
        total = sum(weights)
        # Tirage de la ligne à jouer, jamais un secret
        r = random.uniform(0.0, total)  # noqa: S311  # nosec B311
        cumul = 0.0
        for idx, ligne, weight in zip(pool, candidates, weights):
            cumul += weight
            if r < cumul:
                self._current_line_index = idx
                return ligne
        self._current_line_index = pool[-1]
        return candidates[-1]

    def _line_weight(self, ligne: dict) -> float:
        """Poids d'une ligne entière selon les cases cochées : 1.0 (poids
        normal) si aucune règle active ne la favorise, jusqu'à
        _DRILL_PRIORITY_CAP si l'une d'elles la favorise au maximum — jamais
        moins que 1.0, pour qu'une ligne jamais favorisée garde toujours une
        vraie chance d'être tirée.

        « Lignes ratées » (issue #443) : score = moyenne mobile de rate
        récent (0..1) de CETTE ligne, qui redescend progressivement vers 0
        après des réussites — jamais toute l'historique.

        « Lignes jamais jouées » (issue #449) : score = 1.0 tant que cette
        ligne n'a jamais été terminée une seule fois
        (ExerciceStats.line_ever_played), 0.0 dès qu'elle l'a été —
        contrairement à la règle précédente, ce score ne redescend jamais
        progressivement, il bascule net à sa 1ère fin de ligne.

        Les deux cases cochées ensemble ne s'additionnent pas : le score
        retenu est le plus grand des deux (une ligne neuve pèse alors
        autant qu'une ligne très ratée, jamais plus). Même formule que
        l'ancien DrillSession._fork_weight (issue #456 : appliquée
        directement à la ligne tirée, plus à un embranchement partagé par
        plusieurs lignes — cause du tirage déséquilibré d'origine)."""
        if self._stats is None:
            return 1.0
        key = ligne.get("source")
        if not key:
            return 1.0
        score = 0.0
        if self._prioritize_missed:
            score = max(score, self._stats.line_recent_miss_score(key, _DRILL_PRIORITY_DECAY))
        if self._prioritize_new and not self._stats.line_ever_played(key):
            score = 1.0
        return 1.0 + score * (_DRILL_PRIORITY_CAP - 1.0)

    def _get_book_moves(self, board) -> list:
        """Le seul coup suivant de la ligne tirée pour ce passage (issue
        #456) — jamais un choix fusionné entre les coups possibles de
        PLUSIEURS lignes à la position courante. Une fois la ligne tirée
        (_pick_drill_line), l'adversaire ET le joueur suivent ses coups
        jusqu'à la fin de CETTE ligne (liste épuisée, _is_in_book devient
        faux), même si sa position finale est partagée avec une ligne plus
        longue : la ligne courte s'arrête bien là où elle s'arrête, sans
        être allongée par les coups d'une autre ligne qui transposerait sur
        la même position (indice supplémentaire du point 1 de l'issue #456
        — les deux lignes courtes 4.Bf4 qui ne « sortaient » jamais dans
        les statistiques, faute de pouvoir se terminer sur une position
        partagée avec les lignes plus longues)."""
        ligne = self._current_line_ligne
        if ligne is None:
            return []
        moves = ligne.get("line", ligne.get("init", []))
        n = len(board.move_stack)
        if n >= len(moves):
            return []
        try:
            move = chess.Move.from_uci(moves[n])
        except Exception as e:
            logger.debug(f"DrillSession._get_book_moves : coup invalide : {e}")
            return []
        if move not in board.legal_moves:
            return []

        class _FakeEntry:
            def __init__(self, m): self.move = m; self.weight = 1

        return [_FakeEntry(move)]

    def _stats_possible_lines(self, played: list[str] | None = None) -> list[str]:
        """Pendant un Drill, la ligne « encore possible » est TOUJOURS
        exactement celle tirée pour ce passage (issue #456) — jamais
        l'ensemble des lignes du groupe partageant le même préfixe de coups
        (ExerciceSession._stats_possible_lines ci-dessus), qui faisait
        apparaître une même erreur sous CHAQUE ligne passant par cette
        position dans « Mes statistiques », même quand une seule ligne
        était réellement en cours (issue #456, bug n°2)."""
        ligne = self._current_line_ligne
        if ligne is None:
            return []
        key = ligne.get("source")
        return [key] if key else []

    def _drill_line_source(self) -> str | None:
        """Clé de la ligne tirée pour ce passage (issue #491) — le client
        connaît déjà le nom complet (groupe + numéro + description) via le
        cache « Mes lignes » déjà chargé pour construire les cartes de
        sélection du Drill ; seule cette clé transite, jamais le nom en
        clair recalculé ici."""
        ligne = self._current_line_ligne
        if ligne is None:
            return None
        return ligne.get("source") or None

    def _on_line_completed(self, keys: list[str]) -> None:
        """Compteurs du Drill (issue #519) — "lignes jouées" augmente de 1 à
        CHAQUE fin de ligne comptée, même pour une ligne déjà vue ET même si
        plusieurs lignes personnelles identiques (doublons exacts) y
        correspondent à la fois (issue #521, point 3 — une seule vraie fin
        de ligne, un seul point) ; "lignes vues" est un ensemble de clés
        "source", qui reçoit TOUTES les clés de `keys` (chaque doublon
        compte bien comme vu séparément) et dédoublonne naturellement les
        fins suivantes de la même clé. Jamais appelé sur abandon ni passage
        "non compté" (filtré par _finalize_line_stats avant son appel)."""
        self._drill_lines_played += 1
        self._drill_lines_seen.update(keys)

    def _on_real_line_end(self, played_ucis: list[str]) -> None:
        """1er tour du Drill (issue #529) — retire de `_drill_round_remaining`
        la ligne réellement tirée pour ce passage (`_current_line_index`, par
        IDENTITÉ : sort du tour même sans "source" ou si sa fin n'est
        reconnue par aucune entrée de `_lignes_for_stats`, point 5 de
        l'issue) ET toute autre ligne au contenu identique (même matching
        que la boucle `completed_keys` de `_finalize_line_stats`, mais sans
        filtrer sur une clé "source" présente — "doublons vus ensemble",
        point 4). No-op dès que le tour est déjà terminé — ne revient
        jamais en arrière (pas de second tour)."""
        remaining = self._drill_round_remaining
        if not remaining:
            return
        remaining.discard(self._current_line_index)
        for i, l in enumerate(self._lignes_for_stats):
            full = l.get("line", l.get("init", []))
            if full == played_ucis:
                remaining.discard(i)

    def _on_drill_line_result(self, flawless: bool, total_moves: int, wrong_moves: int) -> None:
        """Courbe des erreurs de la séance (issue #541) — transmet un point
        {flawless, total, wrong} au callback `_on_curve_point` (posé par
        _run_drill), s'il y en a un : rien n'est stocké dans cette instance
        elle-même, pour que la courbe reste accessible après la fin de la
        session (voir nicsoft/core/game_manager_modes/exercices.py). No-op
        si aucun callback n'a été fourni (ex. DrillSession créée directement
        par un test).

        Issue #542 : transmet EN PLUS, au callback distinct `_on_line_point`
        s'il y en a un, la clé "source" de la ligne tirée pour CE passage —
        jamais ajouté au point ci-dessus, pour ne rien changer à la forme de
        la courbe. Rien n'est transmis si la ligne tirée n'a pas de clé
        "source" (cas normalement jamais rencontré pour une ligne
        personnelle réelle) : un tel passage ne peut pas être rattaché de
        façon fiable à une ligne précise dans le détail."""
        if self._on_curve_point is not None:
            self._on_curve_point({"total": total_moves, "wrong": wrong_moves, "flawless": flawless})
        if self._on_line_point is not None:
            ligne = self._current_line_ligne
            key = ligne.get("source") if ligne else None
            if key:
                self._on_line_point({"key": key, "flawless": flawless})

    def _drill_progress(self) -> dict:
        """Snapshot des compteurs du Drill en cours, envoyé au client dès le
        lancement (à zéro) puis après chaque fin de ligne comptée (issue
        #519) — le pourcentage "vues" est calculé côté client (arrondi vers
        le bas), jamais ici : seuls les comptes bruts, seule donnée dont la
        définition doit rester celle du serveur."""
        return {
            "played": self._drill_lines_played,
            "seen":   len(self._drill_lines_seen),
            "total":  self._drill_total_lines,
        }
