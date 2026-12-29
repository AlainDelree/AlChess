"""
nicsoft/modes/finales/finale_tablebase.py — AlChess (issue #458, socle A)
Portage quasi à l'identique de finale_tablebase.py (ChessCoach, issues
#193/#194). Mode "Finales aléatoires (tables)" : Alain choisit le matériel
de chaque camp (tableau dame/tour/fou/cavalier/pion), une position légale
est tirée au hasard avec ce matériel, jugée par le service GRATUIT de
tables de Lichess (host `tablebase.lichess.ovh`, endpoint `/standard`,
jusqu'à 7 pièces rois compris) puis jouée jusqu'au mat/à la nulle contre un
adversaire qui répond TOUJOURS le meilleur coup des tables — jamais
Stockfish pour juger ou jouer ici. Repli sur les tables Syzygy LOCALES déjà
utilisées par syzygy_tables.py (5 pièces maximum, verdict + meilleur coup
seulement — jamais la distance au mat, indisponible dans ces fichiers hors
ligne) si le service est injoignable.

Aucune donnée personnelle envoyée : seul le FEN de la position, aucune clé
ni jeton (service public, n'en demande aucun — ne jamais en ajouter).
Adresse vérifiée en https par nicsoft.utils.net_safety.ensure_https avant
toute ouverture (famille B de l'audit sécurité, comme le reste d'AlChess).

Convention de catégorie : "gain"/"perte limité(e) par la règle des 50 coups"
(catégories Lichess "cursed-win"/"blessed-loss") compte comme NULLE pour
tous les filtres/affichages de ce module. "maybe-win"/"maybe-loss"/
"unknown" (7 pièces sans DTZ précis, verdict WDL non sûr) sont classées
"incertain" et jamais proposées par generer_position — un verdict sûr est
le point de départ même de ce mode.

Convention DTM : demi-coups, point de vue du camp au trait — dtm=1 pour un
mat en 1 coup, dtm=3 pour un mat en 2 coups (coup Blanc, coup Noir, mat
Blanc = 3 demi-coups), toujours impair quand le camp au trait est celui qui
mate. "Mat pas avant N coups complets" ⟺ dtm >= 2*N - 1.

Aucune connaissance ici de nicsoft.web (comme finale_hasard.py/
syzygy_tables.py, ARC-001) : chaque fonction réseau/fichier est isolée et
peut être testée sans serveur ni réseau (urlopen/syzygy_tables injectables
ou monkeypatchés par les tests).
"""

import json
import logging
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request

import chess

from nicsoft import config
from nicsoft.modes.finales import syzygy_tables
from nicsoft.utils.net_safety import ensure_https

logger = logging.getLogger("FinaleTablebase")

# Rois compris — limite du service en ligne (tables Syzygy standard
# jusqu'à 7 pièces).
MAX_PIECES_TOTAL = 7
MAX_PAWNS_PAR_CAMP = 8

_PIECE_CHAMPS = (
    ("dame", chess.QUEEN),
    ("tour", chess.ROOK),
    ("fou", chess.BISHOP),
    ("cavalier", chess.KNIGHT),
    ("pion", chess.PAWN),
)

# Catégories Lichess → résultat pour le camp AU TRAIT dans la position
# interrogée (voir commentaire de module : les catégories "limitées par la
# règle des 50 coups" comptent comme nulle). Absente du dict (maybe-win/
# maybe-loss/unknown) → "incertain", jamais un verdict sûr.
_CATEGORIE_VERS_RESULTAT = {
    "win": "gagnant",
    "loss": "perdant",
    "draw": "nulle",
    "cursed-win": "nulle",
    "blessed-loss": "nulle",
}

# Coup qui PRÉSERVE le résultat courant : catégorie attendue de l'ENFANT
# (position après ce coup, point de vue de l'adversaire qui doit alors
# jouer) pour chaque résultat du camp au trait avant le coup.
_RESULTAT_ENFANT_ATTENDU = {"gagnant": "perdant", "perdant": "gagnant", "nulle": "nulle"}

# Résultat d'un camp vu par l'AUTRE camp (même position) — réutilisé par
# generer_position/verdict_pour_alain pour convertir le résultat du camp AU
# TRAIT en résultat du point de vue d'Alain, quand ce n'est pas le même
# camp (trait de départ donné à l'adversaire).
_RESULTAT_OPPOSE = {"gagnant": "perdant", "perdant": "gagnant", "nulle": "nulle"}


# ── Matériel (interface) ─────────────────────────────────────────────────

def _materiel_camp_valeur(materiel: dict, champ: str, camp: str):
    """Valeur brute `materiel[champ][camp]` — jamais d'exception même si
    `materiel[champ]` n'est pas un dict (issue #508, point 11 : un nombre
    envoyé à la place du détail par camp faisait planter `.get(camp, 0)` sur
    cet entier, AttributeError jamais rattrapée). Retourne 0 par défaut."""
    valeur_champ = materiel.get(champ)
    if not isinstance(valeur_champ, dict):
        return 0
    return valeur_champ.get(camp, 0)


def valider_materiel(materiel: dict) -> tuple[bool, str | None]:
    """materiel = {"dame": {"blancs": int, "noirs": int}, ...} (une entrée
    par PIECE_CHAMPS, les rois ne sont jamais dans ce dict). Vérifie le
    total <= MAX_PIECES_TOTAL pièces (rois compris) et <= MAX_PAWNS_PAR_CAMP
    pions par camp. Retourne (True, None) si valide, (False, message clair)
    sinon — jamais d'exception, même sur des données mal formées (issue
    #508, point 11 : `materiel` n'est pas un dict, ou `materiel[champ]` est
    un nombre au lieu du détail par camp)."""
    if not isinstance(materiel, dict):
        return False, "Matériel invalide."
    total = 2  # les deux rois, toujours présents
    for champ, _ in _PIECE_CHAMPS:
        valeur_champ = materiel.get(champ)
        if valeur_champ is not None and not isinstance(valeur_champ, dict):
            # Issue #508, point 11 : un nombre (ou toute autre valeur) à la
            # place du détail par camp — signalé explicitement, jamais
            # silencieusement traité comme 0 pièce (contrairement à
            # _materiel_camp_valeur, utilisée APRÈS cette validation par
            # _pieces_liste, qui doit elle rester tolérante).
            return False, "Nombre de pièces invalide."
        for camp in ("blancs", "noirs"):
            try:
                n = int(_materiel_camp_valeur(materiel, champ, camp) or 0)
            except (TypeError, ValueError):
                return False, "Nombre de pièces invalide."
            if n < 0:
                return False, "Nombre de pièces invalide."
            if champ == "pion" and n > MAX_PAWNS_PAR_CAMP:
                return False, f"Maximum {MAX_PAWNS_PAR_CAMP} pions par camp."
            total += n
    if total > MAX_PIECES_TOTAL:
        return False, f"Maximum {MAX_PIECES_TOTAL} pièces au total (rois compris) — {total} demandées."
    return True, None


def reglages_tables_actifs(reglages: dict) -> list[str]:
    """Issue #512, point 6 : codes (jamais de texte — règle i18n absolue)
    des réglages de filtrage ACTIFS d'un tirage par matériel aux TABLES
    (« Un seul bon coup »/« Mat pas avant ») — utilisé par l'écran
    « Nouvelle position » ET par l'écran de la partie (« Autre position »
    d'une position tirée) pour nommer, dans le message d'échec fixe, les
    réglages qu'Alain pourrait assouplir. `reglages` : mêmes clés que
    `generer_position` ci-dessous (`un_seul_coup`/`mat_pas_avant_coups`/
    `resultat_voulu`) — jamais appelé pour la méthode Stockfish, qui n'a
    aucun filtre de ce genre."""
    cles = []
    if reglages.get("un_seul_coup"):
        resultat = reglages.get("resultat_voulu")
        suffixe = "nulle" if resultat == "nulle" else "hasard" if resultat == "hasard" else "gagnant"
        cles.append(f"un_seul_coup_{suffixe}")
    if reglages.get("mat_pas_avant_coups"):
        cles.append("mat_pas_avant")
    return cles


def _pieces_liste(materiel: dict) -> list[tuple[int, bool]]:
    """Liste (piece_type, color) hors rois, à partir du tableau de matériel."""
    pieces = []
    for champ, piece_type in _PIECE_CHAMPS:
        for camp, color in (("blancs", chess.WHITE), ("noirs", chess.BLACK)):
            n = int(_materiel_camp_valeur(materiel, champ, camp) or 0)
            pieces.extend([(piece_type, color)] * n)
    return pieces


def materiel_insuffisant(materiel: dict) -> bool:
    """Roi seul contre roi, ou roi + une seule pièce légère (fou/cavalier)
    contre roi seul (matériel explicitement écarté du tirage) — ne couvre
    QUE ces deux cas, pas la notion générale de matériel insuffisant (ex.
    deux fous de même couleur, qui reste acceptée ici mais sera de toute
    façon écartée au tirage par la détection de fin de partie immédiate,
    voir generer_position)."""
    pieces = _pieces_liste(materiel)
    if len(pieces) == 0:
        return True
    if len(pieces) == 1 and pieces[0][0] in (chess.BISHOP, chess.KNIGHT):
        return True
    return False


def _choisir_camp(pref: str, rng) -> bool:
    """`pref` : "blancs"/"noirs" imposent la couleur, toute autre valeur
    (dont "hasard") tire au sort — réutilisée à la fois pour le camp
    d'Alain et pour le trait de départ (indépendants l'un de l'autre, voir
    generer_position)."""
    if pref == "blancs":
        return chess.WHITE
    if pref == "noirs":
        return chess.BLACK
    return rng.choice((chess.WHITE, chess.BLACK))


def _tirer_position(pieces: list[tuple[int, bool]], trait_color: bool, rng) -> chess.Board | None:
    """Place les deux rois + `pieces` sur un échiquier vide, une case libre
    tirée au hasard à la fois (jamais deux pièces sur la même case), en
    excluant la 1ère et la 8e rangée pour un pion — même mécanique que
    finale_hasard._tirer_position. `trait_color` : camp au trait sur la
    position tirée — pas forcément le camp d'Alain (voir generer_position :
    si c'est l'adversaire, il joue immédiatement son meilleur coup avant
    qu'Alain ne voie la position). Retourne None si une pièce ne trouve
    plus aucune case candidate (matériel qui sature presque l'échiquier)."""
    board = chess.Board.empty()
    board.turn = trait_color
    cases_libres = set(chess.SQUARES)
    toutes_pieces = [(chess.KING, chess.WHITE), (chess.KING, chess.BLACK)] + pieces
    for piece_type, color in toutes_pieces:
        candidats = cases_libres
        if piece_type == chess.PAWN:
            candidats = {sq for sq in cases_libres if chess.square_rank(sq) not in (0, 7)}
        if not candidats:
            return None
        sq = rng.choice(sorted(candidats))
        board.set_piece_at(sq, chess.Piece(piece_type, color))
        cases_libres.discard(sq)
    return board


# ── Interrogation du service en ligne / repli local ─────────────────────────

def _requete_lichess(path: str, fen: str, timeout: float | None = None) -> dict | None:
    """GET https://tablebase.lichess.ovh<path>?fen=... — retourne le JSON
    décodé, ou None sur TOUTE erreur (réseau, timeout, HTTP, JSON invalide) :
    jamais d'exception propagée, l'appelant doit alors se comporter comme si
    le service était indisponible. Service public SANS clé ni jeton — n'en
    envoie ni n'en demande jamais. Seule donnée transmise : le FEN (aucune
    donnée personnelle).

    `ALCHESS_FINALES_FAKE_TABLEBASE=1` (issue #539, même famille que
    ALCHESS_FINALES_FAKE_ENGINE, server.py/conftest.py) : coupe ce SEUL
    point d'appel réseau réel du module (verdict, DTM, tirage, meilleur
    coup adverse en passent tous par ici) — utilisé par le serveur lancé
    pour les tests e2e, jamais en usage normal. Retourne None comme un
    service réellement injoignable (repli local déjà existant, jamais
    bloquant), sans jamais tenter la moindre connexion."""
    if os.environ.get("ALCHESS_FINALES_FAKE_TABLEBASE") == "1":
        return None
    if timeout is None:
        timeout = config.FINALE_TABLEBASE_TIMEOUT_S
    url = f"{config.FINALE_TABLEBASE_URL}{path}?{urllib.parse.urlencode({'fen': fen})}"
    ensure_https(url)
    req = urllib.request.Request(url, headers={"User-Agent": "AlChess/1.0"})
    try:
        # Adresse vérifiée en https par ensure_https juste au-dessus ; FEN
        # seul transmis, service public sans authentification.
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310  # nosec B310
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError, OSError):
        logger.info("finale_tablebase : service Lichess injoignable (%s)", path, exc_info=True)
        return None


def _resultat_depuis_categorie(categorie) -> str:
    return _CATEGORIE_VERS_RESULTAT.get(categorie, "incertain")


def _resultat_depuis_dtz(dtz: int) -> str:
    if dtz > 0:
        return "gagnant"
    if dtz < 0:
        return "perdant"
    return "nulle"


def _info_depuis_lichess_json(data: dict) -> dict:
    """Normalise la réponse brute de /standard : {"resultat", "dtm_demi_coups",
    "moves": [{"uci","resultat","dtz"}, ...] (point de vue de l'ENFANT, donc
    de l'adversaire du camp au trait avant le coup — même convention que le
    repli local ci-dessous), "meilleur_coup_uci"}. Les coups sont déjà
    classés "le meilleur en premier" par le service — aucun second tri ici."""
    resultat = _resultat_depuis_categorie(data.get("category"))
    moves = [
        {"uci": m["uci"], "resultat": _resultat_depuis_categorie(m.get("category")), "dtz": m.get("dtz")}
        for m in (data.get("moves") or [])
        if m.get("uci")
    ]
    return {
        "resultat": resultat,
        "dtm_demi_coups": data.get("dtm") if resultat == "gagnant" else None,
        "moves": moves,
        "meilleur_coup_uci": moves[0]["uci"] if moves else None,
    }


def _meilleur_coup_local(resultat: str, moves: list[dict]) -> str | None:
    """Les coups du repli local ne sont PAS pré-triés (simple parcours des
    coups légaux, voir _info_depuis_syzygy) — classement explicite ici,
    parmi les coups qui préservent `resultat` : le plus lent (meilleure
    défense) si perdant, alphabétique (déterministe) si nul — INCHANGÉ.
    Si gagnant (issue #488) : SEUL ENDROIT partagé avec finale_indice.py/
    finale_adversaire_varie.py (syzygy_tables.distance_corrigee +
    coup_le_plus_rapide) — un mat immédiat d'abord, puis la plus petite
    distance corrigée (un coup de pion/une prise qui garde le gain vaut 1,
    jamais la DTZ brute de la position obtenue, voir distance_corrigee),
    puis, entre eux, la plus petite distance de la phase suivante (dame
    plutôt que tour)."""
    attendu = _RESULTAT_ENFANT_ATTENDU.get(resultat)
    candidats = [m for m in moves if m["resultat"] == attendu]
    if not candidats:
        return None
    if resultat == "gagnant":
        distances: dict[str, int] = {}
        distances_phase_suivante: dict[str, int] = {}
        zeroing_uci: set[str] = set()
        mats_uci: set[str] = set()
        for m in candidats:
            distance, phase_suivante = syzygy_tables.distance_corrigee(
                abs(m["dtz"]), m.get("zeroing", False), m.get("mat", False)
            )
            distances[m["uci"]] = distance
            distances_phase_suivante[m["uci"]] = phase_suivante
            if m.get("zeroing"):
                zeroing_uci.add(m["uci"])
            if m.get("mat"):
                mats_uci.add(m["uci"])
        uci, _ = syzygy_tables.coup_le_plus_rapide(
            distances,
            distances_phase_suivante=distances_phase_suivante,
            zeroing=zeroing_uci,
            mats=mats_uci,
        )
        return uci
    if resultat == "perdant":
        return sorted(candidats, key=lambda m: (-abs(m["dtz"]), m["uci"]))[0]["uci"]
    return sorted(candidats, key=lambda m: m["uci"])[0]["uci"]


def _info_depuis_syzygy(board: chess.Board) -> dict | None:
    """Repli local (≤5 pièces, syzygy_tables) : même forme normalisée que
    _info_depuis_lichess_json, SANS dtm_demi_coups (indisponible dans ces
    fichiers — seule la distance DTZ existe). Chaque coup porte aussi
    "zeroing" (coup de pion ou une prise, voir chess.Board.is_zeroing) et
    "mat" (échec et mat immédiat) QUAND `resultat` (du camp au trait avant
    le coup) est "gagnant" (False sinon, jamais utile — issue #488, voir
    _meilleur_coup_local) — un coup "mat" n'est JAMAIS sondé après coup
    (aucun coup légal depuis une position de mat ; "dtz" vaut alors -1, une
    sentinelle, "resultat" "perdant" comme tout coup qui met l'adversaire
    échec et mat). Retourne None si hors périmètre local ou si UNE SEULE
    sonde échoue (repli total, jamais une liste de coups incomplète — même
    garantie que syzygy_tables.py)."""
    dtz_avant = syzygy_tables.probe_dtz(board)
    if dtz_avant is None:
        return None
    resultat = _resultat_depuis_dtz(dtz_avant)
    gagnant = resultat == "gagnant"
    moves = []
    for move in board.legal_moves:
        zeroing = gagnant and board.is_zeroing(move)
        board.push(move)
        mat = gagnant and board.is_checkmate()
        d = None if mat else syzygy_tables.probe_dtz(board)
        board.pop()
        if mat:
            moves.append(
                {"uci": move.uci(), "resultat": "perdant", "dtz": -1, "zeroing": zeroing, "mat": True}
            )
            continue
        if d is None:
            return None
        moves.append(
            {"uci": move.uci(), "resultat": _resultat_depuis_dtz(d), "dtz": d, "zeroing": zeroing, "mat": False}
        )
    return {
        "resultat": resultat,
        "dtm_demi_coups": None,
        "moves": moves,
        "meilleur_coup_uci": _meilleur_coup_local(resultat, moves),
    }


def nb_coups_preservant(info: dict) -> int | None:
    """Nombre de coups légaux (parmi `info["moves"]`) qui préservent le
    résultat courant — None si `info["resultat"]` est "incertain" (pas de
    notion de "préserver" un verdict qui n'est déjà pas sûr)."""
    attendu = _RESULTAT_ENFANT_ATTENDU.get(info.get("resultat"))
    if attendu is None:
        return None
    return sum(1 for m in info["moves"] if m["resultat"] == attendu)


def coups_preservant_uci(info: dict) -> list[str]:
    """UCI de tous les coups qui préservent le résultat courant — utilisé
    pour afficher "les coups qui gardent la nulle"."""
    attendu = _RESULTAT_ENFANT_ATTENDU.get(info.get("resultat"))
    if attendu is None:
        return []
    return [m["uci"] for m in info["moves"] if m["resultat"] == attendu]


def interroger_position(fen: str) -> dict:
    """Point d'entrée pour une requête en PARTIE DÉJÀ LANCÉE (coup de
    l'adversaire, indice, "Voir la solution") : essaie le service en ligne
    à CHAQUE appel, jamais de mémoire d'un échec précédent — c'est ce qui
    fait disparaître l'avertissement hors connexion dès que le service
    répond de nouveau. `generer_position` ci-dessous a sa PROPRE logique,
    volontairement différente (un seul essai réseau par tirage, pour borner
    le délai d'une génération à essais multiples).

    Retourne le dict normalisé (voir _info_depuis_lichess_json/
    _info_depuis_syzygy) avec en plus "source" ("online"/"local") et
    "erreur" (None si disponible, sinon "trop_de_pieces_hors_connexion" ou
    "indisponible" — jamais les deux présents en même temps qu'un résultat
    exploitable)."""
    board = chess.Board(fen)
    total_pieces = chess.popcount(board.occupied)
    if total_pieces <= MAX_PIECES_TOTAL:
        data = _requete_lichess("/standard", fen)
        if data is not None:
            info = _info_depuis_lichess_json(data)
            info["source"] = "online"
            info["erreur"] = None
            return info
    if total_pieces > syzygy_tables.MAX_PIECES:
        return {"source": None, "erreur": "trop_de_pieces_hors_connexion"}
    info = _info_depuis_syzygy(board)
    if info is None:
        return {"source": None, "erreur": "indisponible"}
    info["source"] = "local"
    info["erreur"] = None
    return info


def verdict_pour_alain(fen: str, camp_alain: str) -> dict | None:
    """Verdict sûr DU POINT DE VUE D'ALAIN pour une position quelconque (pas
    forcément tirée par ce module) — réutilisable pour "Montrer le résultat"/
    "Signaler mes erreurs" en mode "À la main" quand la position a 7 pièces
    ou moins (rois compris). `interroger_position` ci-dessus donne un
    résultat du point de vue du camp AU TRAIT dans `fen` ; ce camp n'est pas
    forcément celui d'Alain (ex. juste après le coup d'ouverture automatique
    de l'adversaire) — retourné/inversé ici pour toujours parler du point de
    vue d'Alain. None si hors périmètre (plus de 7 pièces) ou service/
    tables indisponibles, ou verdict non sûr ("incertain")."""
    try:
        board = chess.Board(fen)
    except Exception:
        return None
    if chess.popcount(board.occupied) > MAX_PIECES_TOTAL:
        return None
    info = interroger_position(fen)
    if info.get("erreur"):
        return None
    resultat_mover = info.get("resultat")
    if resultat_mover in (None, "incertain"):
        return None
    camp_alain_color = chess.WHITE if camp_alain == "blancs" else chess.BLACK
    resultat_alain = resultat_mover if board.turn == camp_alain_color else _RESULTAT_OPPOSE[resultat_mover]
    return {"resultat": resultat_alain, "source": info.get("source")}


def obtenir_mainline(fen: str) -> list[str] | None:
    """/standard/mainline — ligne complète de coups UCI jusqu'au mat
    (gagnant/perdant uniquement, service EN LIGNE uniquement : aucune
    notion de ligne complète hors connexion). Retourne None si
    indisponible/non applicable."""
    data = _requete_lichess("/standard/mainline", fen)
    if not data or not data.get("mainline"):
        return None
    return [m["uci"] for m in data["mainline"] if m.get("uci")]


# État de PROCESS (issue #490) : horodatage (time.monotonic) jusqu'auquel
# distances_dtm_coups ci-dessous refuse toute nouvelle requête, après un
# échec RÉSEAU (service injoignable ou trop lent) — jamais remis à zéro par
# position/partie, pour ne pas ralentir CHAQUE coup d'une partie jouée hors
# connexion (voir config.FINALE_TABLEBASE_DTM_PANNE_S). Non protégé par un
# verrou : au pire une requête de trop en cas de course entre deux fils
# (jamais appelé par plus d'un fil à la fois en pratique, un seul jugement
# de coup à la fois par partie), jamais une incohérence.
_dtm_panne_jusqua = 0.0


def distances_dtm_coups(fen: str, timeout: float | None = None) -> dict[str, int] | None:
    """Distance RÉELLE au mat (DTM, EN DEMI-COUPS, CE COUP COMPRIS) de
    chaque coup légal de la position `fen`, via le service Lichess
    UNIQUEMENT (jamais les tables Syzygy locales : la DTM n'existe pas dans
    ces fichiers hors ligne) — utilisée par finale_coup_du.py (case
    « Montrer le coup que j'aurais dû jouer », issue #490) pour juger un
    coup "gagnant mais inutile" avec la vraie distance au mat plutôt que
    l'estimation DTZ locale (#488/#489), qui ne reflète que la distance
    jusqu'au prochain coup de pion/la prochaine prise — presque toujours
    petite dans une finale de pions, donc quasi inutilisable pour ce
    verdict (voir docs/contexte/finales.md).

    Chaque coup de la réponse /standard porte sa propre DTM DU POINT DE VUE
    DE L'ENFANT (position après ce coup, point de vue de l'adversaire qui
    doit alors jouer — même convention que les "moves" de
    _info_depuis_lichess_json/_meilleur_coup_local, qui en prennent déjà la
    valeur absolue). La distance retournée ICI, pour chaque coup, est
    recomptée du point de vue d'AVANT ce coup, CE COUP COMPRIS : 1 +
    |dtm_enfant| (un coup qui met échec et mat immédiatement vaut 1,
    "dtm_enfant" valant alors 0 — pas de position enfant à sonder).

    Coups omis du dict retourné : ceux sans DTM exploitable (champ "dtm"
    absent/null, et pas un mat) — à l'appelant de constater qu'un candidat
    qui l'intéresse manque et de se replier en conséquence (jamais une
    liste partielle traitée comme complète).

    Timeout borné à 1s par défaut (config.FINALE_TABLEBASE_DTM_TIMEOUT_S),
    propre à CET appel — n'affecte aucun autre usage de _requete_lichess.
    Après un échec RÉSEAU (service injoignable ou trop lent, `data is
    None` ci-dessous), aucune nouvelle tentative n'est faite avant
    config.FINALE_TABLEBASE_DTM_PANNE_S secondes (~1 minute). Une réponse
    qui arrive mais sans aucune DTM exploitable (service joignable mais
    incomplet pour cette position précise) retourne aussi None, mais SANS
    déclencher cette pause (ce n'est pas un problème de lenteur/jonction
    réseau, donc rien à ménager). Retourne None dans les deux cas —
    jamais d'exception, jamais de message d'erreur : l'appelant doit se
    comporter comme si la DTM était indisponible (repli silencieux sur la
    règle locale, voir finale_coup_du.py)."""
    global _dtm_panne_jusqua
    now = time.monotonic()
    if now < _dtm_panne_jusqua:
        return None
    if timeout is None:
        timeout = config.FINALE_TABLEBASE_DTM_TIMEOUT_S
    data = _requete_lichess("/standard", fen, timeout=timeout)
    if data is None:
        _dtm_panne_jusqua = now + config.FINALE_TABLEBASE_DTM_PANNE_S
        return None
    distances: dict[str, int] = {}
    for m in data.get("moves") or []:
        uci = m.get("uci")
        if not uci:
            continue
        if m.get("checkmate"):
            distances[uci] = 1
            continue
        dtm = m.get("dtm")
        if dtm is None:
            continue
        distances[uci] = 1 + abs(dtm)
    return distances or None


# ── Tirage + filtrage ────────────────────────────────────────────────────

def generer_position(
    materiel: dict,
    camp_alain_pref: str,
    resultat_voulu: str,
    mat_pas_avant_coups: int,
    un_seul_coup: bool,
    rng=random,
    max_essais: int | None = None,
    trait_pref: str = "camp",
    should_continue=None,
) -> dict:
    """Tire une position légale avec `materiel` (voir valider_materiel) et
    ne garde que celles qui respectent les réglages demandés :
      - `camp_alain_pref` : "blancs"/"noirs"/"hasard" ;
      - `trait_pref` : "camp" (défaut — le trait est TOUJOURS celui
        d'Alain) / "blancs" / "noirs" / "hasard" — indépendant de
        `camp_alain_pref`. Si le trait de départ revient à l'adversaire,
        celui-ci joue IMMÉDIATEMENT son meilleur coup (résiste le plus
        longtemps s'il perd) pour qu'Alain hérite toujours d'une position
        où c'est à LUI de jouer — ce coup est intégré directement dans la
        FEN retournée, jamais un coup à pousser côté client ;
      - `resultat_voulu` : "gagnant"/"nulle"/"hasard" — toujours jugé du
        POINT DE VUE D'ALAIN, quel que soit le camp au trait ; une position
        perdante pour Alain n'est JAMAIS retenue ;
      - `mat_pas_avant_coups` : 0 pour désactiver, sinon nombre de coups
        COMPLETS (converti en demi-coups, voir commentaire de module) —
        uniquement appliqué à une position gagnante, évalué sur la position
        TELLE QUE PRÉSENTÉE À ALAIN (après l'éventuel coup forcé de
        l'adversaire ci-dessus) ;
      - `un_seul_coup` : exactement un coup légal doit préserver le
        résultat, sur cette même position présentée à Alain ;
      - `should_continue` : callable() -> bool, vérifié à CHAQUE essai
        (issue #508, point 7) — un retour False arrête le tirage tout de
        suite ({"erreur": "annule"}), pour qu'un coup joué entre-temps par
        Alain (ou une demande de tirage plus récente) interrompe la
        recherche au lieu de la laisser courir jusqu'à max_essais/au délai
        global ci-dessous. `None` (défaut) : jamais interrompu avant la fin.

    Ménagement du service Lichess (issue #508, point 8, remplace l'ancien
    "un seul essai réseau par tirage, sinon repli local définitif") :
      - jusqu'à syzygy_tables.MAX_PIECES pièces (rois compris), QUAND les
        tables Syzygy locales sont présentes : chaque essai est jugé
        LOCALEMENT (aucun appel réseau) — le service en ligne n'est
        sollicité qu'une fois, pour la VRAIE distance au mat (DTM) d'une
        position DÉJÀ retenue par tous les autres filtres, et SEULEMENT si
        `mat_pas_avant_coups` est demandé sur une position gagnante (sinon
        aucun appel réseau n'est jamais fait pour ce matériel) ;
      - jusqu'à syzygy_tables.MAX_PIECES pièces mais SANS tables Syzygy
        locales (dossier absent/vide, cas normal sous Windows — issue #513,
        point 8, corrige #508 qui échouait alors tout de suite sans jamais
        essayer le service) : repli sur le service en ligne pour CES
        positions aussi, avec les MÊMES règles que >5 pièces ci-dessous (un
        appel à la fois, arrêt au premier refus) ;
      - au-delà, un appel en ligne par essai, toujours SÉQUENTIEL (jamais
        en parallèle) — le matériel dépassant syzygy_tables.MAX_PIECES n'a
        aucun repli local possible ;
      - dès qu'un appel échoue ou refuse (service injoignable), plus aucun
        appel n'est retenté pour le RESTE de cet appel (`_panne` ci-dessous,
        état LOCAL à cette fonction, jamais un état de process partagé) —
        au-delà de syzygy_tables.MAX_PIECES pièces, cet échec est alors
        immédiatement fatal (point 9 : jamais de position proposée dans ce
        cas) ; en-dessous AVEC des tables locales présentes, le tirage
        continue localement, `mat_pas_avant_coups` étant simplement ignoré
        s'il avait été demandé (`mat_pas_avant_ignore`) — SANS tables
        locales, cet échec est tout aussi fatal qu'au-delà de
        syzygy_tables.MAX_PIECES (plus aucun repli possible) ;
      - 15 secondes au plus pour TOUT le tirage (config.
        FINALE_TABLEBASE_TIRAGE_TIMEOUT_S, tous essais confondus), au-delà
        desquelles un message clair est retourné plutôt que de continuer
        jusqu'à max_essais ; issue #513, point 9 : au plus
        config.FINALE_TABLEBASE_MAT_PAS_AVANT_MAX_APPELS appels en ligne
        dédiés à `mat_pas_avant_coups` par tirage (une valeur hors d'atteinte
        avec ce matériel pouvait sinon déclencher un appel par essai, près de
        200 pour un seul tirage) — échec "impossible" normal au-delà, comme
        si max_essais était atteint.

    Retourne {"fen", "camp_alain", "trait_depart", "resultat", "source",
    "essais", "degrade", "degrade_raison", "mat_pas_avant_ignore",
    "premier_coup_force_uci", "fen_avant_premier_coup_force"} (issue #512,
    point 9 : les deux derniers champs sont None sauf si le trait de départ
    revenait à l'adversaire, voir le commentaire "trait_pref" ci-dessus) en
    cas de succès, ou {"erreur": <code>, "message": <texte>, ...} sinon."""
    if max_essais is None:
        max_essais = config.FINALE_TABLEBASE_MAX_ESSAIS

    ok, message = valider_materiel(materiel)
    if not ok:
        return {"erreur": "materiel_invalide", "message": message}
    if materiel_insuffisant(materiel):
        return {
            "erreur": "materiel_insuffisant",
            "message": "Ce matériel ne permet jamais de mater (roi seul, ou roi + une seule pièce légère, contre roi seul).",
        }

    pieces = _pieces_liste(materiel)
    total_pieces = len(pieces) + 2
    petit_materiel = total_pieces <= syzygy_tables.MAX_PIECES
    debut = time.monotonic()
    timeout_global = config.FINALE_TABLEBASE_TIRAGE_TIMEOUT_S
    panne = False  # échec/refus réseau déjà rencontré PENDANT ce tirage
    # Issue #513, point 9 : appels en ligne déjà faits pour vérifier "Mat
    # pas avant N coups" PENDANT ce tirage — une valeur hors d'atteinte avec
    # le matériel choisi (ex. 12 coups avec une dame seule) sonderait sinon
    # le service une fois par essai (près de 200 appels mesurés pour un seul
    # tirage).
    appels_mat_pas_avant = 0

    def _interroger_essai(fen: str, board: chess.Board) -> dict | None:
        """Juge UN essai — tables locales d'abord si `petit_materiel`.
        Issue #513, point 8 : quand elles manquent (dossier absent/vide,
        cas normal sous Windows — `syzygy_tables.probe_dtz` renvoie alors
        toujours None), repli sur le service en ligne pour CES positions
        aussi, avec les MÊMES règles que >5 pièces (un appel à la fois,
        arrêt au premier refus pour le RESTE de ce tirage, `panne`
        ci-dessus — jamais un second appel en ligne par essai)."""
        nonlocal panne
        if petit_materiel:
            info = _info_depuis_syzygy(board)
            if info is not None:
                return info
        if panne:
            return None
        data = _requete_lichess("/standard", fen)
        if data is None:
            panne = True
            return None
        return _info_depuis_lichess_json(data)

    for essai in range(1, max_essais + 1):
        if time.monotonic() - debut > timeout_global:
            return {
                "erreur": "temps_depasse",
                "message": "Délai maximal de tirage dépassé — essayez des réglages moins stricts.",
                "essais": essai - 1,
            }
        if should_continue is not None and not should_continue():
            return {"erreur": "annule", "message": "Tirage annulé.", "essais": essai - 1}

        camp_alain_color = _choisir_camp(camp_alain_pref, rng)
        trait_color = camp_alain_color if trait_pref == "camp" else _choisir_camp(trait_pref, rng)
        board = _tirer_position(pieces, trait_color, rng)
        if board is None or not board.is_valid() or board.is_game_over():
            continue

        fen = board.fen()
        info = _interroger_essai(fen, board)
        if info is None:
            if not petit_materiel:
                return {
                    "erreur": "hors_connexion_trop_de_pieces",
                    "message": (
                        "Service en ligne injoignable, et ce matériel dépasse "
                        f"{syzygy_tables.MAX_PIECES} pièces (rois compris), limite du repli local."
                    ),
                }
            return {
                "erreur": "service_indisponible",
                "message": "Tables Syzygy locales indisponibles.",
            }

        resultat_mover = info["resultat"]
        if resultat_mover == "incertain":
            continue
        resultat_alain = resultat_mover if trait_color == camp_alain_color else _RESULTAT_OPPOSE[resultat_mover]
        if resultat_alain == "perdant":
            continue
        if resultat_voulu != "hasard" and resultat_alain != resultat_voulu:
            continue

        info_pour_filtres = info
        premier_coup_force_uci = None
        fen_avant_premier_coup_force = None
        if trait_color != camp_alain_color:
            # Le trait de départ revient à l'adversaire : il joue
            # immédiatement (coup déjà classé "le meilleur" par le service/
            # le repli local, voir _meilleur_coup_local) pour qu'Alain
            # hérite d'une position où c'est à LUI de jouer — jamais de
            # second appel réseau ici, même matériel/même source que
            # ci-dessus (point 8 : un seul jugement par essai). Issue #512,
            # point 9 : ce coup est conservé ici (`premier_coup_force_uci`/
            # `fen_avant_premier_coup_force`) pour que l'appelant puisse le
            # rejouer dans l'historique affiché (PartieFinale.depuis_demo)
            # plutôt que de le laisser invisible, intégré directement dans
            # la FEN retournée — "fen"/les filtres ci-dessous restent sur
            # la position obtenue APRÈS ce coup, inchangés.
            coup = info.get("meilleur_coup_uci")
            if not coup:
                continue
            try:
                mv = chess.Move.from_uci(coup)
            except Exception:
                continue
            if mv not in board.legal_moves:
                continue
            fen_avant_premier_coup_force = fen
            premier_coup_force_uci = coup
            board.push(mv)
            if board.is_game_over():
                continue
            fen = board.fen()
            info_pour_filtres = _interroger_essai(fen, board)
            if info_pour_filtres is None:
                if not petit_materiel:
                    return {
                        "erreur": "hors_connexion_trop_de_pieces",
                        "message": (
                            "Service en ligne injoignable, et ce matériel dépasse "
                            f"{syzygy_tables.MAX_PIECES} pièces (rois compris), limite du repli local."
                        ),
                    }
                return {
                    "erreur": "service_indisponible",
                    "message": "Tables Syzygy locales indisponibles.",
                }

        if un_seul_coup and nb_coups_preservant(info_pour_filtres) != 1:
            continue

        mat_pas_avant_ignore = False
        dtm_online_source = None
        if resultat_alain == "gagnant" and mat_pas_avant_coups:
            if petit_materiel:
                if panne:
                    mat_pas_avant_ignore = True
                elif appels_mat_pas_avant >= config.FINALE_TABLEBASE_MAT_PAS_AVANT_MAX_APPELS:
                    # Issue #513, point 9 : budget d'appels épuisé (service
                    # joignable mais valeur toujours hors d'atteinte) —
                    # échoue normalement, message habituel qui nomme « Mat
                    # pas avant » (voir finale_tablebase.reglages_tables_
                    # actifs), plutôt que de continuer à sonder le service
                    # essai après essai jusqu'à max_essais.
                    return {
                        "erreur": "impossible",
                        "message": "Impossible de générer une position valable avec ce matériel et ces réglages.",
                        "essais": essai,
                    }
                else:
                    appels_mat_pas_avant += 1
                    data_dtm = _requete_lichess("/standard", fen)
                    if data_dtm is None:
                        panne = True
                        mat_pas_avant_ignore = True
                    else:
                        dtm = data_dtm.get("dtm")
                        if dtm is None or dtm < 2 * mat_pas_avant_coups - 1:
                            continue
                        dtm_online_source = True
            else:
                dtm = info_pour_filtres.get("dtm_demi_coups")
                if dtm is None or dtm < 2 * mat_pas_avant_coups - 1:
                    continue

        return {
            "fen": fen,
            "camp_alain": "blancs" if camp_alain_color == chess.WHITE else "noirs",
            "trait_depart": "blancs" if trait_color == chess.WHITE else "noirs",
            "resultat": resultat_alain,
            "source": "local" if petit_materiel else "online",
            "essais": essai,
            "degrade": panne and petit_materiel,
            "degrade_raison": "lichess_injoignable" if (panne and petit_materiel) else None,
            "mat_pas_avant_ignore": mat_pas_avant_ignore,
            "dtm_verifie_en_ligne": bool(dtm_online_source),
            # Issue #512, point 9 : None sauf si le trait de départ revenait
            # à l'adversaire (voir ci-dessus) — l'appelant rejoue alors ce
            # coup dans l'historique affiché plutôt que de ne garder que la
            # FEN obtenue.
            "premier_coup_force_uci": premier_coup_force_uci,
            "fen_avant_premier_coup_force": fen_avant_premier_coup_force,
        }

    return {
        "erreur": "impossible",
        "message": "Impossible de générer une position valable avec ce matériel et ces réglages.",
        "essais": max_essais,
    }


# Pause après un échec/refus réseau (point 12, adversaire d'une partie tirée
# avec les tables) — état de PROCESS, même principe que _dtm_panne_jusqua,
# jamais remis à zéro par coup/partie (pour ne pas réessayer le service à
# CHAQUE coup d'une partie jouée hors connexion).
_adversaire_panne_jusqua = 0.0


def meilleur_coup_pour_adversaire(fen: str) -> str | None:
    """Coup de l'adversaire d'une partie issue d'un tirage « avec les
    tables » (issue #508, point 12) : le service Lichess répond ses coups
    du meilleur au moins bon (vérifié dans son code source) — prendre le
    premier (`meilleur_coup_uci`) est donc correct, sans second tri. Repli
    sur les tables Syzygy locales si le service est indisponible, puis
    `None` (l'appelant se replie alors sur l'adversaire normal à pleine
    force, voir core/game_manager_modes/finales.py) — jamais d'exception.

    Délai PAR COUP réduit à `config.FINALE_TABLEBASE_DTM_TIMEOUT_S` (jamais
    le délai complet `FINALE_TABLEBASE_TIMEOUT_S`) : "ne pas attendre le
    délai complet du service à chaque coup" (point 12) quand il est hors
    connexion — après un échec, plus aucun appel n'est retenté avant
    `config.FINALE_TABLEBASE_DTM_PANNE_S` secondes (~1 minute)."""
    global _adversaire_panne_jusqua
    try:
        board = chess.Board(fen)
    except ValueError:
        return None
    total_pieces = chess.popcount(board.occupied)
    now = time.monotonic()
    if total_pieces <= MAX_PIECES_TOTAL and now >= _adversaire_panne_jusqua:
        data = _requete_lichess("/standard", fen, timeout=config.FINALE_TABLEBASE_DTM_TIMEOUT_S)
        if data is not None:
            return _info_depuis_lichess_json(data).get("meilleur_coup_uci")
        _adversaire_panne_jusqua = now + config.FINALE_TABLEBASE_DTM_PANNE_S
    if total_pieces <= syzygy_tables.MAX_PIECES:
        info = _info_depuis_syzygy(board)
        if info is not None:
            return info.get("meilleur_coup_uci")
    return None
