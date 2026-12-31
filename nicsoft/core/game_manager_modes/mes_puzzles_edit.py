"""
nicsoft/core/game_manager_modes/mes_puzzles_edit.py — AlChess (issue #550)

Formulaire d'ajout/modification d'UN puzzle personnel. Choix de la position
en réutilisant TEL QUEL ce que fait l'écran « Nouvelle position » des
Finales (nicsoft.modes.finales.finale_pgn_import — module déjà générique,
écrit précisément pour qu'un futur écran « Mes puzzles » le réutilise sans
en hériter, voir sa docstring et celle de finale_np.py) : « Placer les
pièces » (éditeur partagé, app_position_editor.js) ou « Importer un PGN »
et naviguer jusqu'au coup voulu. Contrairement à l'écran « Nouvelle
position », aucun réglage « Je joue »/« Trait » séparé : la couleur au
trait de la position choisie EST celle qu'Alain joue (règle explicite de
l'issue) — `camp_alain` se déduit donc toujours de la FEN courante, jamais
mémorisé à part.

Solution entrée en jouant les coups sur l'échiquier (même principe que le
panneau « Recettes » des Finales, « Jouer les coups » — voir docs/contexte/
finales.md, issue #527/#528) : le navigateur enregistre les coups
localement (chess.js) et envoie la liste UCI finale en un seul message
(mes_puzzles_edit_solution_valider), revalidée ICI coup par coup depuis la
position choisie — jamais de confiance dans un SAN calculé côté client.
Changer de position (placer/importer/naviguer) efface toujours la solution
déjà saisie (ne pourrait sinon plus correspondre à la nouvelle position).

Aucun moteur, aucun réseau : écran utilisable hors ligne, sans échiquier
physique — demandé explicitement par l'issue.

État de la session d'édition en cours conservé en MÉMOIRE PROCESS (`_mp`,
même principe que `_np` de finale_np.py) — jamais persisté, jamais partagé
entre connexions (serveur mono-utilisateur).

Issue #557 : écran d'ajout désormais point d'entrée UNIQUE pour la position
ET l'import en lot — « Importer des puzzles » (liste, #550) a disparu, tout
ce qu'il faisait se fait depuis « Ajouter un puzzle ». Une seule zone de
texte/fichier PGN pour les deux usages, reconnus automatiquement CÔTÉ
NAVIGATEUR (présence d'un en-tête `[FEN "..."]`, jamais ici) : un lot de
puzzles préparés appelle `mes_puzzles_edit_importer_lot` ci-dessous (même
logique d'import que l'ancienne `mes_puzzles.mes_puzzles_import_texte`,
relocalisée) ; une partie normale appelle toujours
`mes_puzzles_edit_import_texte` (choix de la position, inchangé). En
modification d'un puzzle existant (`edit_id` déjà connu), le navigateur ne
montre jamais le chemin d'import en lot — revérifié ici en défense en
profondeur (`mes_puzzles_edit_importer_lot` refuse si `edit_id`).

Issue #559 : un lot TRAITÉ (≥1 puzzle ajouté) ramène désormais seul à la
liste (voir `mes_puzzles_edit_importer_lot` et `mes_puzzles.
launch_mes_puzzles`), compte rendu affiché là-bas en message fixe. Un lot
refusé EN BLOC (rien ajouté) reste sur cet écran, inchangé."""

import logging
import re
import threading

import chess

from nicsoft.core.ihm_port import send_event, set_app_state
from nicsoft.engine.board_utils import san_ep
from nicsoft.modes.finales import finale_pgn_import
from nicsoft.modes.puzzles_perso import mes_puzzles_data, puzzles_import

logger = logging.getLogger("MesPuzzlesEdit")

_SEPARATEURS_NOMS = re.compile(r"[,;\n]+")


def _etat_initial() -> dict:
    return {
        "edit_id": None,
        "source": None,        # None / "placee" / "importee"
        "fen": None,
        "dernier_coup_uci": None,  # coup qui a mené à "fen" (issue #556) — mémorisé
                                    # seulement en provenance d'un PGN importé naviguée
                                    # ply par ply, jamais pour "Placer les pièces"
        "pgn_texte": None,
        "parties": [],          # résumés (PartieImportee.resume())
        "partie_index": None,
        "ply": 0,
        "tronque": False,
        "solution_sans": [],
        "solution_uci": [],
        "nom": "",
        "adversaire": "",
        "type": "fautes",
        "contexte": "",
        "indice": "",
        "explication": "",
        "lien": "",
    }


# État de PROCESS (voir docstring de module) — un seul verrou simple, cet
# écran n'étant jamais actif pour plus d'une connexion à la fois (serveur
# mono-utilisateur, comme finale_np.py).
_mp: dict = _etat_initial()
_mp_lock = threading.Lock()


def _partie_courante_locked():
    """PartieImportee courante (relue depuis le texte PGN mémorisé, jamais
    mise en cache — même principe que finale_np._partie_courante_locked)."""
    texte = _mp.get("pgn_texte")
    index = _mp.get("partie_index")
    if texte is None or index is None:
        return None
    return finale_pgn_import.charger_partie(texte, index)


def etat_ecran() -> dict:
    with _mp_lock:
        snapshot = dict(_mp)
        partie = _partie_courante_locked()

    fen = snapshot["fen"]
    trait = None
    if fen:
        try:
            trait = "blancs" if chess.Board(fen).turn else "noirs"
        except ValueError:
            trait = None

    nb_ply, sans_partie = 0, []
    if partie is not None and partie.valide:
        nb_ply = len(partie.ucis)
        sans_partie = list(partie.sans)

    return {
        "edit_id":        snapshot["edit_id"],
        "source":         snapshot["source"],
        "fen":            fen,
        "trait":          trait,            # = camp_alain, voir docstring de module
        "camp_alain":     trait,
        "dernier_coup_uci": snapshot["dernier_coup_uci"],
        "parties":        snapshot["parties"],
        "partie_index":   snapshot["partie_index"],
        "ply":            snapshot["ply"],
        "nb_ply":         nb_ply,
        "sans":           sans_partie,
        "tronque":        snapshot["tronque"],
        "solution_sans":  snapshot["solution_sans"],
        "solution_uci":   snapshot["solution_uci"],
        "nom":            snapshot["nom"],
        "adversaire":     snapshot["adversaire"],
        "type":           snapshot["type"],
        "contexte":       snapshot["contexte"],
        "indice":         snapshot["indice"],
        "explication":    snapshot["explication"],
        "lien":           snapshot["lien"],
        "adversaires_connus": mes_puzzles_data.lister_adversaires(),
    }


def _apres_changement_position() -> None:
    """Toute position nouvelle (placée/importée/navigation) efface la
    solution déjà saisie — voir docstring de module."""
    with _mp_lock:
        _mp["solution_sans"] = []
        _mp["solution_uci"] = []
    set_app_state("mes_puzzles_edit", etat_ecran())


def mes_puzzles_editer(action: dict) -> None:
    """Ouvre le formulaire — vide pour un nouveau puzzle (`id` absent),
    pré-rempli pour une modification (`id` connu, sinon refusé avec un
    message clair)."""
    puzzle_id = (action or {}).get("id")
    if puzzle_id:
        entree = mes_puzzles_data.get_by_id(puzzle_id)
        if entree is None:
            send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.puzzle_inconnu"})
            return
        with _mp_lock:
            _mp.clear()
            _mp.update(_etat_initial())
            _mp["edit_id"]    = entree["id"]
            _mp["source"]     = "placee"
            _mp["fen"]        = entree["fen"]
            _mp["dernier_coup_uci"] = entree.get("dernier_coup_uci")
            _mp["solution_sans"] = list(entree.get("solution_sans", []))
            _mp["solution_uci"]  = list(entree.get("solution_uci", []))
            _mp["nom"]         = entree.get("nom", "")
            _mp["adversaire"]  = entree.get("adversaire", "")
            _mp["type"]        = entree.get("type", "fautes")
            _mp["contexte"]    = entree.get("contexte", "")
            _mp["indice"]      = entree.get("indice", "")
            _mp["explication"] = entree.get("explication", "")
            _mp["lien"]        = entree.get("lien", "")
    else:
        with _mp_lock:
            _mp.clear()
            _mp.update(_etat_initial())
    set_app_state("mes_puzzles_edit", etat_ecran())


def mes_puzzles_edit_retour(action: dict | None = None) -> None:
    """« Annuler »/« Retour » — abandonne le formulaire sans enregistrer,
    revient à la liste."""
    from nicsoft.core.game_manager_modes.mes_puzzles import launch_mes_puzzles
    launch_mes_puzzles()


def mes_puzzles_edit_poser_fen(action: dict) -> None:
    """« Placer les pièces » : FEN déjà revalidée côté serveur par la route
    "validate_position" (même callback peOpen -> pe_apply que finale_np),
    revalidée une seconde fois ici."""
    fen = (action.get("fen") or "").strip()
    try:
        chess.Board(fen)
    except ValueError:
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.position_invalide"})
        return
    with _mp_lock:
        _mp["source"]       = "placee"
        _mp["fen"]          = fen
        _mp["dernier_coup_uci"] = None  # aucun contexte PGN ici (issue #556)
        _mp["pgn_texte"]    = None
        _mp["parties"]      = []
        _mp["partie_index"] = None
        _mp["ply"]          = 0
        _mp["tronque"]      = False
    _apres_changement_position()


def mes_puzzles_edit_import_texte(action: dict) -> None:
    """« Importer un PGN » (texte lu côté navigateur, jamais un chemin) —
    même module/mêmes limites que l'écran « Nouvelle position »
    (finale_pgn_import.MAX_TAILLE_OCTETS/MAX_PARTIES)."""
    texte = action.get("texte") or ""
    if len(texte.encode("utf-8")) > finale_pgn_import.MAX_TAILLE_OCTETS:
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.pgn_trop_grand"})
        return
    parties, tronque = finale_pgn_import.lister_parties(texte)
    if not parties:
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.pgn_aucune_partie"})
        return
    with _mp_lock:
        _mp["source"]       = None
        _mp["fen"]          = None
        _mp["dernier_coup_uci"] = None
        _mp["pgn_texte"]    = texte
        _mp["parties"]      = [p.resume() for p in parties]
        _mp["partie_index"] = None
        _mp["ply"]          = 0
        _mp["tronque"]      = tronque
    set_app_state("mes_puzzles_edit", etat_ecran())
    if tronque:
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.pgn_tronque"})


def mes_puzzles_edit_importer_lot(action: dict) -> None:
    """« Importer » un lot de puzzles déjà préparés (issue #557) — le
    navigateur l'a reconnu automatiquement (au moins une partie avec un
    en-tête `FEN`) et ne propose ce bouton que pour un NOUVEAU puzzle,
    jamais en modification (`edit_id` déjà connu) : revérifié ici en
    défense en profondeur, sans message d'erreur (le client ne doit
    structurellement jamais atteindre ce chemin dans ce cas).

    Même logique d'import que l'ancienne `mes_puzzles.
    mes_puzzles_import_texte` (#550, relocalisée ici) : ajoute directement
    les puzzles à la bibliothèque. Issue #559 : lot TRAITÉ (≥1 puzzle
    ajouté) → retour automatique seul à la liste (mes_puzzles.
    launch_mes_puzzles), avec le compte rendu complet (ajoutés/ignorés/
    refusés) affiché là-bas en message fixe. Lot refusé EN BLOC (aucun
    ajout — choix le plus simple retenu pour « rien n'a pu être traité » :
    `ajoutes` vide, qu'il soit dû à des refus ou à des doublons) → reste sur
    CET écran avec le message et le texte saisi, comme avant #559."""
    with _mp_lock:
        edit_id = _mp.get("edit_id")
    if edit_id:
        return
    texte = action.get("texte") or ""
    if len(texte.encode("utf-8")) > puzzles_import.MAX_TAILLE_OCTETS:
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.erreur.pgn_trop_grand"})
        return
    adversaire = (action.get("adversaire") or "").strip()
    if not adversaire:
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.erreur.adversaire_requis"})
        return
    noms_bruts = action.get("noms_adversaire") or ""
    noms = [n.strip() for n in _SEPARATEURS_NOMS.split(noms_bruts) if n.strip()]

    resultat = puzzles_import.importer_puzzles(texte, adversaire, noms)
    logger.info(
        "[MES-PUZZLES] Import (écran d'ajout) : %d ajouté(s), %d ignoré(s), %d refusé(s).",
        len(resultat["ajoutes"]), len(resultat["ignores"]), len(resultat["refuses"]),
    )
    if resultat["ajoutes"]:
        from nicsoft.core.game_manager_modes.mes_puzzles import launch_mes_puzzles
        launch_mes_puzzles(resultat)
    else:
        send_event("mes_puzzles_edit_import_lot_resultat", resultat)


def mes_puzzles_edit_choisir_partie(action: dict) -> None:
    """Choix d'une partie dans la liste du dernier import — position de
    départ au DÉBUT si le PGN porte sa propre position de départ (étiquette
    SetUp/FEN propre), à la FIN sinon (même règle que finale_np, issue
    #507) ; navigation ensuite libre dans les deux cas."""
    try:
        index = int(action.get("index"))
    except (TypeError, ValueError):
        return
    with _mp_lock:
        texte = _mp.get("pgn_texte")
    if texte is None:
        return
    partie = finale_pgn_import.charger_partie(texte, index)
    if partie is None or not partie.valide:
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.partie_invalide"})
        return
    depart_propre = partie.fen_depart != chess.STARTING_FEN
    with _mp_lock:
        _mp["partie_index"] = index
        _mp["source"]       = "importee"
        _mp["ply"]          = 0 if depart_propre else len(partie.ucis)
        _mp["fen"]          = partie.fens[_mp["ply"]]
        # Issue #556 : le coup qui précède la position choisie, mémorisé ici
        # (coup par coup déjà connu, aucune revalidation nécessaire) — None
        # au tout début de la partie (aucun coup avant).
        _mp["dernier_coup_uci"] = partie.ucis[_mp["ply"] - 1] if _mp["ply"] > 0 else None
    _apres_changement_position()


def mes_puzzles_edit_naviguer(action: dict) -> None:
    """Navigation dans la partie importée choisie : "debut"/"reculer"/
    "avancer"/"fin", ou `ply` explicite (clic sur un coup de la liste)."""
    with _mp_lock:
        texte, index = _mp.get("pgn_texte"), _mp.get("partie_index")
    if texte is None or index is None:
        return
    partie = finale_pgn_import.charger_partie(texte, index)
    if partie is None or not partie.valide:
        return
    nb = len(partie.ucis)

    cible = action.get("ply")
    cmd = action.get("cmd")
    with _mp_lock:
        ply = _mp.get("ply", 0)
        if cible is not None:
            try:
                ply = int(cible)
            except (TypeError, ValueError):
                return
        elif cmd == "debut":
            ply = 0
        elif cmd == "fin":
            ply = nb
        elif cmd == "reculer":
            ply = max(0, ply - 1)
        elif cmd == "avancer":
            ply = min(nb, ply + 1)
        else:
            return
        ply = max(0, min(nb, ply))
        _mp["ply"] = ply
        _mp["fen"] = partie.fens[ply]
        _mp["dernier_coup_uci"] = partie.ucis[ply - 1] if ply > 0 else None
    _apres_changement_position()


def mes_puzzles_edit_solution_valider(action: dict) -> None:
    """« Jouer les coups » → « Valider » : revalide coup par coup (UCI,
    jamais de confiance dans le SAN calculé côté client) depuis la position
    courante, et calcule le SAN anglais (san_ep) à stocker. Au moins un
    coup requis."""
    moves = action.get("moves")
    with _mp_lock:
        fen = _mp.get("fen")
    if not fen or not isinstance(moves, list):
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.aucune_position"})
        return
    try:
        board = chess.Board(fen)
    except ValueError:
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.position_invalide"})
        return

    sans: list[str] = []
    ucis: list[str] = []
    for uci in moves:
        try:
            move = chess.Move.from_uci(str(uci))
        except Exception:
            send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.coup_invalide"})
            return
        if move not in board.legal_moves:
            send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.coup_invalide"})
            return
        sans.append(san_ep(board, move))
        ucis.append(move.uci())
        board.push(move)

    if not sans:
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.aucune_solution"})
        return

    with _mp_lock:
        _mp["solution_sans"] = sans
        _mp["solution_uci"]  = ucis
    set_app_state("mes_puzzles_edit", etat_ecran())


def mes_puzzles_edit_solution_effacer(action: dict | None = None) -> None:
    """Efface la solution déjà saisie (pour la rejouer depuis le début),
    sans toucher à la position."""
    with _mp_lock:
        _mp["solution_sans"] = []
        _mp["solution_uci"]  = []
    set_app_state("mes_puzzles_edit", etat_ecran())


def mes_puzzles_edit_enregistrer(action: dict) -> None:
    """« Enregistrer » — nom/adversaire/type/au moins un coup de solution
    obligatoires (contexte/indice/explication/lien facultatifs). Ajoute un
    nouveau puzzle, ou modifie celui en cours d'édition (`edit_id`).
    Sauvegarde/écriture atomique déjà assurées par mes_puzzles_data."""
    with _mp_lock:
        fen = _mp.get("fen")
        solution_sans = list(_mp.get("solution_sans") or [])
        solution_uci  = list(_mp.get("solution_uci") or [])
        edit_id       = _mp.get("edit_id")
        dernier_coup_uci = _mp.get("dernier_coup_uci")

    if not fen:
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.aucune_position"})
        return
    if not solution_sans:
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.aucune_solution"})
        return
    try:
        camp_alain = "blancs" if chess.Board(fen).turn else "noirs"
    except ValueError:
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.position_invalide"})
        return

    nom = (action.get("nom") or "").strip()
    adversaire = (action.get("adversaire") or "").strip()
    # "puzzle_type" (jamais "type") : cette action arrive via le routage
    # générique d'alchess.py avec un champ "type" déjà occupé par le nom de
    # l'action elle-même ("mes_puzzles_edit_enregistrer") — un "type" ici
    # lirait toujours ce nom d'action, jamais "fautes"/"craintes".
    type_ = action.get("puzzle_type")
    if not nom or not adversaire or type_ not in mes_puzzles_data.TYPES:
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.champs_requis"})
        return

    contexte    = (action.get("contexte") or "").strip()
    indice      = (action.get("indice") or "").strip()
    explication = (action.get("explication") or "").strip()
    lien        = (action.get("lien") or "").strip()

    if edit_id:
        entree = mes_puzzles_data.modifier(
            edit_id, nom=nom, adversaire=adversaire, type=type_, fen=fen, camp_alain=camp_alain,
            solution_sans=solution_sans, solution_uci=solution_uci,
            contexte=contexte, indice=indice, explication=explication, lien=lien,
            dernier_coup_uci=dernier_coup_uci,
        )
    else:
        entree = mes_puzzles_data.ajouter(
            nom=nom, adversaire=adversaire, type_=type_, fen=fen, camp_alain=camp_alain,
            solution_sans=solution_sans, solution_uci=solution_uci,
            contexte=contexte, indice=indice, explication=explication, lien=lien,
            dernier_coup_uci=dernier_coup_uci,
        )
    if entree is None:
        send_event("mes_puzzles_edit_erreur", {"message_key": "mes_puzzles.edit.erreur.enregistrement_echec"})
        return

    logger.info("[MES-PUZZLES] Puzzle enregistré : id=%s (edit_id=%s).", entree["id"], edit_id)
    from nicsoft.core.game_manager_modes.mes_puzzles import launch_mes_puzzles
    launch_mes_puzzles()
