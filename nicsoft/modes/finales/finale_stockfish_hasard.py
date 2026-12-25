"""
nicsoft/modes/finales/finale_stockfish_hasard.py — AlChess (issue #458, socle A)
Portage quasi à l'identique de finale_stockfish_hasard.py (ChessCoach,
issue #195). Mode "Au hasard avec Stockfish" : comme "Au hasard avec les
tables Syzygy" (finale_tablebase.py), mais matériel QUELCONQUE par camp
(jusqu'au matériel de départ — 1 dame, 2 tours, 2 fous, 2 cavaliers, 8
pions, roi toujours présent), jugé par une ESTIMATION Stockfish
(probabilités WDL — gain/nulle/perte, /1000) plutôt qu'un verdict sûr :
au-delà de 7 pièces (rois compris), aucune table ne couvre la position.
Réutilise TEL QUEL le tirage de position de finale_tablebase.py
(_tirer_position/_pieces_liste/_choisir_camp/materiel_insuffisant) — seules
la validation du matériel (plafond par camp, pas de plafond total) et le
jugement de la position (estimation plutôt que verdict sûr) changent.

Classification en 3 catégories ("gagnant"/"nulle"/"perdant", toujours du
point de vue d'Alain) à partir des probabilités WDL :
  - config.FINALE_STOCKFISH_SEUIL_GAGNANT/_PERDANT (/1000) : au-delà,
    catégorie "gagnant"/"perdant" ; entre les deux, "nulle".
  - config.FINALE_STOCKFISH_SEUIL_ECRASANT (/1000) : gain OU perte au-delà
    de ce seuil → position écartée du tirage ("Écarter les positions déjà
    décidées de façon écrasante"), quel que soit l'équilibre voulu.
  - config.FINALE_STOCKFISH_MARGE_ERREUR (/1000) : marge appliquée en plus
    d'un changement de catégorie pour qu'un coup compte comme une "erreur" —
    évite les fausses alertes dues au bruit d'évaluation de Stockfish
    (notamment sur les forteresses et les finales de fou de mauvaise
    couleur) ou à une catégorie tout juste franchie de peu.

Aucune connaissance ici de nicsoft.web ni d'engine_manager (ARC-001, comme
finale_tablebase.py/finale_hasard.py) : le moteur d'évaluation/de jeu est
injecté par l'appelant —
  - `evaluer_fn(board) -> (int, int, int) | None` : probabilités WDL
    (victoire, nulle, défaite) /1000 DU POINT DE VUE DU CAMP AU TRAIT sur
    `board` — même convention que EngineManager.evaluate()["wdl"] — ou None
    si indisponible (panne moteur).
  - `jouer_fn(board) -> chess.Move | None` : coup choisi par Stockfish pour
    `board` (même convention que EngineManager.get_move()) — utilisé
    UNIQUEMENT quand le trait de départ tiré au sort revient à l'adversaire
    (voir generer_position), jamais pour le verdict lui-même.
Ce qui permet de tester tout ce module sans Stockfish réel.
"""

import random
import time

import chess

from nicsoft import config
from nicsoft.modes.finales import finale_tablebase as ft

# Plafond par camp : le matériel de départ — roi toujours présent, jamais
# compté dans ce dict (même convention que finale_tablebase.valider_materiel).
MAX_PAR_CAMP = {"dame": 1, "tour": 2, "fou": 2, "cavalier": 2, "pion": 8}

_LIBELLES_PLURIEL = {"dame": "dames", "tour": "tours", "fou": "fous", "cavalier": "cavaliers", "pion": "pions"}

# Ordre des catégories, du meilleur au pire pour Alain — réutilisé pour
# détecter une dégradation (erreur_estimee).
_ORDRE_CATEGORIE = {"gagnant": 2, "nulle": 1, "perdant": 0}


# ── Matériel ──────────────────────────────────────────────────────────────

def valider_materiel(materiel: dict) -> tuple[bool, str | None]:
    """materiel = {"dame": {"blancs": int, "noirs": int}, ...} — plafond
    PAR CAMP (le matériel de départ), jamais de plafond total contrairement
    à finale_tablebase.valider_materiel. Retourne (True, None) si valide,
    (False, message clair) sinon — jamais d'exception, même sur des données
    mal formées (issue #508, point 11 : `materiel` n'est pas un dict, ou
    `materiel[champ]` est un nombre au lieu du détail par camp — voir
    ft._materiel_camp_valeur)."""
    if not isinstance(materiel, dict):
        return False, "Matériel invalide."
    for champ, maxi in MAX_PAR_CAMP.items():
        valeur_champ = materiel.get(champ)
        if valeur_champ is not None and not isinstance(valeur_champ, dict):
            # Issue #508, point 11 : voir le même correctif dans
            # finale_tablebase.valider_materiel.
            return False, "Nombre de pièces invalide."
        for camp in ("blancs", "noirs"):
            try:
                n = int(ft._materiel_camp_valeur(materiel, champ, camp) or 0)
            except (TypeError, ValueError):
                return False, "Nombre de pièces invalide."
            if n < 0:
                return False, "Nombre de pièces invalide."
            if n > maxi:
                return False, f"Maximum {maxi} {_LIBELLES_PLURIEL[champ]} par camp."
    return True, None


# ── Classification WDL ───────────────────────────────────────────────────

def categorie_estimee(gain_pour_mille: int, perte_pour_mille: int) -> str:
    """Catégorie estimée à partir des probabilités de gain/perte DÉJÀ
    orientées du point de vue à classer (voir info_pour_alain)."""
    if gain_pour_mille >= config.FINALE_STOCKFISH_SEUIL_GAGNANT:
        return "gagnant"
    if perte_pour_mille >= config.FINALE_STOCKFISH_SEUIL_PERDANT:
        return "perdant"
    return "nulle"


def position_ecrasante(gain_pour_mille: int, perte_pour_mille: int) -> bool:
    """Position déjà décidée de façon écrasante (gain OU perte au-delà de
    config.FINALE_STOCKFISH_SEUIL_ECRASANT) — écartée du tirage quel que
    soit l'équilibre voulu."""
    seuil = config.FINALE_STOCKFISH_SEUIL_ECRASANT
    return gain_pour_mille >= seuil or perte_pour_mille >= seuil


def info_pour_alain(board: chess.Board, camp_alain_color: bool, evaluer_fn) -> dict | None:
    """wdl = evaluer_fn(board) (point de vue du camp AU TRAIT) retourné du
    point de vue d'ALAIN — {"categorie", "gain", "nulle", "perte"} (/1000),
    ou None si evaluer_fn échoue (panne moteur)."""
    wdl = evaluer_fn(board)
    if wdl is None:
        return None
    victoire, nulle, defaite = wdl
    if board.turn != camp_alain_color:
        victoire, defaite = defaite, victoire
    return {
        "categorie": categorie_estimee(victoire, defaite),
        "gain": victoire,
        "nulle": nulle,
        "perte": defaite,
    }


def estimer_pour_alain(fen: str, camp_alain: str, evaluer_fn) -> dict | None:
    """Variante FEN de info_pour_alain (complète le mode "À la main" au-delà
    de 7 pièces) — None si la FEN est invalide ou si evaluer_fn échoue."""
    try:
        board = chess.Board(fen)
    except Exception:
        return None
    camp_alain_color = chess.WHITE if camp_alain == "blancs" else chess.BLACK
    return info_pour_alain(board, camp_alain_color, evaluer_fn)


def erreur_estimee(categorie_avant: str, gain_avant: int, perte_avant: int,
                    categorie_apres: str, gain_apres: int, perte_apres: int) -> bool:
    """Une "erreur" est un changement NET de catégorie (gagnant → nulle/
    perdant, ou nulle → perdant) — avec une marge
    (config.FINALE_STOCKFISH_MARGE_ERREUR) appliquée à la probabilité qui a
    fait basculer la catégorie, pour ne jamais signaler un simple
    franchissement de peu du seuil ou un bruit d'évaluation."""
    if _ORDRE_CATEGORIE[categorie_apres] >= _ORDRE_CATEGORIE[categorie_avant]:
        return False
    marge = config.FINALE_STOCKFISH_MARGE_ERREUR
    if categorie_avant == "gagnant":
        return (gain_avant - gain_apres) >= marge
    if categorie_avant == "nulle":
        return (perte_apres - perte_avant) >= marge
    return False


# ── Tirage ────────────────────────────────────────────────────────────────

def generer_position(
    materiel: dict,
    camp_alain_pref: str,
    resultat_voulu: str,
    trait_pref: str,
    evaluer_fn,
    jouer_fn,
    rng=random,
    max_essais: int | None = None,
    should_continue=None,
) -> dict:
    """Tire une position légale avec `materiel` (voir valider_materiel) et
    ne garde que celles qui respectent les réglages demandés :
      - `camp_alain_pref`/`trait_pref` : mêmes conventions que
        finale_tablebase.generer_position ("blancs"/"noirs"/"hasard" pour
        le camp, plus "camp" pour le trait — trait toujours à Alain) ;
      - `resultat_voulu` : "hasard"/"avantage"/"equilibre" — "avantage"
        exige la catégorie "gagnant", "equilibre" la catégorie "nulle" ;
        "hasard" accepte "gagnant"/"nulle". Dans tous les cas, jamais une
        position estimée "perdant", ni une position "écrasante" — aucun
        réglage ne propose de jouer une position délibérément perdue.
      - `should_continue` : callable() -> bool, vérifié à CHAQUE essai
        (issue #508, point 7, même principe que finale_tablebase.
        generer_position) — un retour False arrête le tirage tout de suite
        ({"erreur": "annule"}). `None` (défaut) : jamais interrompu.

    Si le trait de départ revient à l'adversaire (trait_pref distinct de
    "camp"), `jouer_fn` lui fait jouer son coup AVANT que la position ne
    soit jugée — comme finale_tablebase.generer_position, Alain hérite
    toujours d'une position où c'est à LUI de jouer.

    Borné à config.FINALE_STOCKFISH_MAX_ESSAIS essais ET à
    config.FINALE_STOCKFISH_MAX_ESSAIS * config.FINALE_STOCKFISH_GENERATION_TEMPS_S
    secondes au total (issue #508, point 10 — déjà 6s avec les valeurs par
    défaut de config.py ; vérifié ICI en plus du nombre d'essais, au cas où
    `evaluer_fn` mettrait plus longtemps que prévu par essai) : message
    clair plutôt qu'un dépassement silencieux. `evaluer_fn` qui échoue
    (moteur en panne — voir EngineManager.evaluate(), qui renvoie un
    résultat VIDE plutôt qu'une exception) donne "stockfish_indisponible",
    jamais une position prise pour équilibrée (voir info_pour_alain : `wdl
    is None` -> None, déjà propagé tel quel ci-dessous).

    Retourne {"fen", "camp_alain", "trait_depart", "resultat", "wdl"
    ({"gain","nulle","perte"}, point de vue d'Alain, position renvoyée),
    "essais", "premier_coup_force_uci", "fen_avant_premier_coup_force"}
    (issue #512, point 9 : les deux derniers champs sont None sauf si le
    trait de départ revenait à l'adversaire) en cas de succès, ou
    {"erreur": <code>, "message": <texte>} sinon — jamais de "source"/
    "degrade" (pas de repli/service en ligne ici, contrairement au mode
    tables)."""
    if max_essais is None:
        max_essais = config.FINALE_STOCKFISH_MAX_ESSAIS

    ok, message = valider_materiel(materiel)
    if not ok:
        return {"erreur": "materiel_invalide", "message": message}
    if ft.materiel_insuffisant(materiel):
        return {
            "erreur": "materiel_insuffisant",
            "message": "Ce matériel ne permet jamais de mater (roi seul, ou roi + une seule pièce légère, contre roi seul).",
        }

    pieces = ft._pieces_liste(materiel)
    debut = time.monotonic()
    timeout_global = max_essais * config.FINALE_STOCKFISH_GENERATION_TEMPS_S
    # Issue #514, point 2 : au moins une position jugée NI écrasante NI
    # perdante pour Alain rencontrée au fil des essais (avant le filtre
    # resultat_voulu) — si aucune ne l'a jamais été, l'échec final vient du
    # MATÉRIEL lui-même (trop déséquilibré pour cette méthode), pas d'un
    # réglage trop strict : message dédié plutôt que le générique
    # "impossible" (voir le `return` final).
    vu_non_ecrasant_non_perdant = False

    for essai in range(1, max_essais + 1):
        if time.monotonic() - debut > timeout_global:
            return {
                "erreur": "temps_depasse",
                "message": "Délai maximal de tirage dépassé — essayez des réglages moins stricts.",
                "essais": essai - 1,
            }
        if should_continue is not None and not should_continue():
            return {"erreur": "annule", "message": "Tirage annulé.", "essais": essai - 1}
        camp_alain_color = ft._choisir_camp(camp_alain_pref, rng)
        trait_color = camp_alain_color if trait_pref == "camp" else ft._choisir_camp(trait_pref, rng)
        board = ft._tirer_position(pieces, trait_color, rng)
        if board is None or not board.is_valid() or board.is_game_over():
            continue

        trait_depart = trait_color
        premier_coup_force_uci = None
        fen_avant_premier_coup_force = None
        if trait_color != camp_alain_color:
            coup = jouer_fn(board)
            if coup is None or coup not in board.legal_moves:
                continue
            # Issue #512, point 9 : conservé pour que l'appelant rejoue ce
            # coup dans l'historique affiché (PartieFinale.depuis_demo),
            # même principe que finale_tablebase.generer_position.
            fen_avant_premier_coup_force = board.fen()
            premier_coup_force_uci = coup.uci()
            board.push(coup)
            if board.is_game_over():
                continue

        info = info_pour_alain(board, camp_alain_color, evaluer_fn)
        if info is None:
            return {
                "erreur": "stockfish_indisponible",
                "message": "Stockfish indisponible sur ce système : impossible d'estimer une position.",
            }

        if info["categorie"] == "perdant":
            continue
        if position_ecrasante(info["gain"], info["perte"]):
            continue
        vu_non_ecrasant_non_perdant = True
        if resultat_voulu == "avantage" and info["categorie"] != "gagnant":
            continue
        if resultat_voulu == "equilibre" and info["categorie"] != "nulle":
            continue

        return {
            "fen": board.fen(),
            "camp_alain": "blancs" if camp_alain_color == chess.WHITE else "noirs",
            "trait_depart": "blancs" if trait_depart == chess.WHITE else "noirs",
            "resultat": info["categorie"],
            "wdl": {"gain": info["gain"], "nulle": info["nulle"], "perte": info["perte"]},
            "essais": essai,
            # Issue #512, point 9 : None sauf si le trait de départ revenait
            # à l'adversaire (voir ci-dessus).
            "premier_coup_force_uci": premier_coup_force_uci,
            "fen_avant_premier_coup_force": fen_avant_premier_coup_force,
        }

    if not vu_non_ecrasant_non_perdant:
        # Issue #514, point 2 : toutes les positions valables rencontrées
        # étaient écrasantes ou perdantes pour Alain — le matériel choisi
        # est trop déséquilibré pour cette méthode, quel que soit le
        # résultat visé.
        return {
            "erreur": "trop_desequilibre",
            "message": "Matériel trop déséquilibré pour cette méthode (estimation Stockfish) — "
                        "ajoutez des pièces au camp le plus faible, ou utilisez la méthode avec les tables.",
            "essais": max_essais,
        }
    return {
        "erreur": "impossible",
        "message": "Impossible de générer une position valable avec ce matériel et ces réglages (estimation Stockfish).",
        "essais": max_essais,
    }
