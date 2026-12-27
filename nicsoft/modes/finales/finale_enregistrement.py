"""
nicsoft/modes/finales/finale_enregistrement.py — AlChess (issue #528, partie B)

Enregistrement automatique des parties de finales d'Alain (« Partie libre »
et « Position au hasard » seulement — jamais une démonstration ni une
répétition, voir docs/contexte/finales.md) dans un dossier de son choix,
un fichier `partie_N.pgn` par partie, tenu à jour PENDANT la partie.

Module pur (ARC-001 : n'importe jamais `nicsoft.web`), sans aucun lien avec
l'écran — seules la validation du dossier, la numérotation et l'écriture
atomique vivent ici. QUAND écrire, avec QUEL contenu (PGN/titre) et sur
QUEL réglage reste décidé par l'appelant
(`core/game_manager_modes/finales.py`).
"""

import logging
import os
import re
import tempfile
import threading
from pathlib import Path

from nicsoft import config

logger = logging.getLogger("FinaleEnregistrement")

_NUMERO_RE = re.compile(r"^partie_(\d+)\.pgn$")


class DossierRefuse(Exception):
    """Levée par `valider_dossier()` — `code` est l'un de "creation_impossible"
    / "non_accessible_ecriture" / "dossier_demos" / "chemin_relatif" (issue
    #530, point 5), traduit CÔTÉ ÉCRAN (jamais de texte français brut
    renvoyé au navigateur, règle i18n)."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def dossier_par_defaut() -> Path:
    """`GAMES_DIR/Finales` (issue #528, point 7) — créé à la demande par
    `valider_dossier()` ci-dessous, jamais ici (pas d'effet de bord à la
    simple lecture de ce nom)."""
    return config.GAMES_DIR / "Finales"


def _dossiers_demos_interdits() -> set[Path]:
    """Le dossier des démonstrations et son sous-dossier "supprimees" —
    exactement les deux chemins cités par l'issue, jamais une famille plus
    large de chemins apparentés (choix CCL, le plus simple en cas de doute) :
    un dossier PARENT du dossier des démos reste autorisé (les parties n'y
    seraient de toute façon jamais confondues avec les recettes, qui vivent
    dans le sous-dossier précis, jamais remonté par finale_demos.py)."""
    demos = Path(config.FINALE_DEMOS_DIR).resolve()
    return {demos, demos / "supprimees"}


def valider_dossier(chemin_brut: str) -> Path:
    """Valide/normalise un chemin de dossier fourni par Alain (issue #528,
    point 8 ; issue #530, point 5) : "~" accepté, chemin vide -> dossier
    par défaut (toujours valide, créé à la demande). Un chemin NI absolu NI
    commençant par "~" (ex. "Parties", créé dans le dossier d'où AlChess a
    été lancé) est refusé (`DossierRefuse("chemin_relatif")`) — seuls un
    chemin complet ou un chemin "~" sont acceptés. Crée le dossier s'il
    n'existe pas et vérifie qu'il est accessible en écriture ; refuse le
    dossier des démonstrations et son sous-dossier "supprimees" (sinon les
    parties enregistrées deviendraient des recettes de démonstration).
    Lève `DossierRefuse` en cas de refus — jamais d'exception non gérée,
    jamais d'écriture partielle avant d'avoir validé."""
    brut = (chemin_brut or "").strip()
    if not brut:
        chemin = dossier_par_defaut()
    else:
        if not (os.path.isabs(brut) or brut.startswith("~")):
            raise DossierRefuse("chemin_relatif")
        chemin = Path(os.path.expanduser(brut))
    try:
        chemin = chemin.resolve()
    except OSError as exc:
        raise DossierRefuse("creation_impossible") from exc

    if chemin in _dossiers_demos_interdits():
        raise DossierRefuse("dossier_demos")

    try:
        chemin.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise DossierRefuse("creation_impossible") from exc

    if not os.access(chemin, os.W_OK):
        raise DossierRefuse("non_accessible_ecriture")

    return chemin


def _numeros_sur_disque(dossier: Path) -> set[int]:
    """Numéros déjà pris par un fichier `partie_N.pgn` RÉELLEMENT présent
    sur disque dans `dossier`. Dossier absent/illisible (ex. supprimé en
    pleine partie) : ensemble vide, jamais une exception."""
    pris = set()
    try:
        for p in dossier.iterdir():
            if not p.is_file():
                continue
            m = _NUMERO_RE.match(p.name)
            if m:
                pris.add(int(m.group(1)))
    except OSError:
        pass
    return pris


def prochain_numero_libre(dossier: Path) -> int:
    """Premier N (à partir de 1) tel que `partie_N.pgn` n'existe pas déjà
    dans `dossier` (issue #528, point 12) — un TROU en milieu de série
    (ex. partie_2.pgn supprimée par Alain, partie_1.pgn et partie_3.pgn
    toujours présents) est comblé, jamais sauté : N=2 repris, pas N=4."""
    pris = _numeros_sur_disque(dossier)
    n = 1
    while n in pris:
        n += 1
    return n


def _ecrire_atomique(chemin: Path, contenu: str) -> None:
    """Écriture atomique (issue #528, point 10 : "l'écriture ne doit jamais
    laisser un fichier à moitié écrit") — fichier temporaire dans le MÊME
    dossier (`os.replace` est atomique seulement sur un même système de
    fichiers), puis renommage. Toute `OSError` (dossier disparu, disque
    plein, droits retirés) remonte telle quelle à l'appelant."""
    fd, tmp_name = tempfile.mkstemp(prefix=".partie_", suffix=".tmp", dir=str(chemin.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(contenu)
        os.replace(tmp_name, chemin)
    except OSError:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


class _PartieSlot:
    """État d'écriture propre à UNE partie (issue #530, point 3) — un
    nouveau slot est créé par `nouvelle_partie()`, jamais réutilisé ni
    modifié après coup par une partie SUIVANTE. Chaque écriture en arrière-
    plan capture le slot courant AU LANCEMENT (jamais relu depuis
    `EnregistrementPartie` une fois le fil démarré) : une transition vers
    une nouvelle partie crée un slot différent sans jamais toucher à
    celui-ci, donc le dernier état de l'ancienne partie finit bien dans SON
    propre fichier, jamais abandonné ni renuméroté par erreur, même si la
    partie suivante démarre aussitôt. `version` grandit à chaque écriture
    lancée OU à chaque retrait (`retirer()`) sur ce même slot — une
    écriture dont la version est dépassée au moment de s'exécuter (une
    écriture/un retrait plus récent déjà en vol/terminé pour CETTE partie)
    ne touche jamais le disque : un fichier retiré ne revient donc jamais
    sous la plume d'une écriture restée en vol depuis avant le retrait."""

    def __init__(self, dossier: Path):
        self.dossier = dossier
        self.lock = threading.Lock()
        self.chemin: Path | None = None
        self.version = 0
        self.dernier_nom: str | None = None


class EnregistrementPartie:
    """Un fichier `partie_N.pgn` par partie de finale enregistrable (issue
    #528, partie B ; issue #530, correctifs 1 et 3) — une instance par
    PARTIE EN COURS (pas par session : une nouvelle partie, voir
    `nouvelle_partie()`, en prend une autre, via un nouveau `_PartieSlot`).

    Issue #530, point 1 : la partie suivie est reconnue par IDENTITÉ de
    l'OBJET lui-même (comparaison `is`, référence conservée), jamais par
    `id(partie_ref)` seul — une fois la partie précédente libérée (ex.
    passage par une démonstration), Python peut réattribuer le MÊME `id()`
    à l'objet suivant, qui serait alors pris à tort pour la même partie et
    verrait son fichier écrasé."""

    def __init__(self, dossier: Path):
        self.dossier = dossier
        self.erreur = False
        self._partie_ref = None
        self._slot = _PartieSlot(dossier)
        # Issue #530, point 3, suite : numéros déjà attribués à un slot de
        # CETTE session (même s'ils n'existent pas encore sur disque, une
        # écriture pouvant être encore en vol) — protège contre deux slots
        # qui choisiraient tous les deux "partie_1.pgn" parce qu'aucun des
        # deux fichiers n'est encore réellement écrit au moment du choix
        # (ex. partie qui vient de se terminer + partie suivante lancée
        # aussitôt). Jamais vidé pour un numéro déjà écrit avec succès —
        # seul `retirer()` libère le numéro du slot COURANT.
        self._numero_lock = threading.Lock()
        self._numeros_reserves: dict[int, "_PartieSlot"] = {}

    @property
    def dernier_nom(self) -> str | None:
        return self._slot.dernier_nom

    def partie_a_changee(self, partie_ref) -> bool:
        """True si `partie_ref` n'est pas l'objet PartieFinale suivi par
        cette instance (nouvelle partie — recommencer, autre position,
        autre étape puis retour, autre finale, voir point 11) — à appeler
        AVANT `ecrire_en_arriere_plan()` ; si vrai, appeler
        `nouvelle_partie()` d'abord. Comparaison par IDENTITÉ d'objet
        (issue #530, point 1), jamais par `id()` seul."""
        return self._partie_ref is not partie_ref

    def nouvelle_partie(self, partie_ref=None) -> None:
        """Abandonne le fichier suivi jusqu'ici (sans le supprimer — il
        représente une partie RÉELLEMENT terminée/abandonnée, pas une
        erreur) : le prochain appel à `ecrire_en_arriere_plan()` choisira
        un nouveau numéro libre, sur un `_PartieSlot` tout neuf (issue
        #530, point 3) — une écriture encore en vol pour l'ANCIEN slot
        n'est jamais affectée par ce changement, elle continue d'écrire
        dans le fichier de l'ancienne partie, jamais dans un nouveau numéro
        ni abandonnée."""
        self._partie_ref = partie_ref
        self._slot = _PartieSlot(self.dossier)

    def retirer(self) -> None:
        """Issue #528, point 11 : « Reprendre mon coup » ne laisse plus
        aucun coup d'Alain — le fichier de CETTE partie est supprimé
        (jamais un autre fichier, le chemin suivi par cette instance
        précise). Issue #530, point 3 : bascule aussi la version du slot
        courant, pour qu'une écriture lancée juste avant (encore en vol)
        ne puisse jamais recréer le fichier qu'on vient de retirer."""
        slot = self._slot
        with slot.lock:
            slot.version += 1
            if slot.chemin is not None:
                try:
                    slot.chemin.unlink()
                except OSError:
                    pass
            slot.chemin = None
            slot.dernier_nom = None
        with self._numero_lock:
            for n, s in list(self._numeros_reserves.items()):
                if s is slot:
                    del self._numeros_reserves[n]

    def _nouveau_chemin_locked(self, slot: "_PartieSlot") -> Path:
        """Choisit un numéro pour `slot` (appelé avec `slot.lock` déjà tenu
        par l'appelant) — exclut, EN PLUS des fichiers réellement sur
        disque (`prochain_numero_libre`), les numéros déjà réservés par un
        AUTRE slot de cette même session dont l'écriture n'est pas encore
        allée jusqu'au disque (issue #530, point 3) : une partie qui
        démarre tout de suite après la précédente ne peut ainsi jamais lui
        voler son numéro, même si le fichier de la précédente n'existe pas
        encore au moment de ce choix."""
        with self._numero_lock:
            for n, s in list(self._numeros_reserves.items()):
                if s is slot:
                    del self._numeros_reserves[n]
            pris_ailleurs = set(self._numeros_reserves.keys())
            n = 1
            sur_disque = _numeros_sur_disque(slot.dossier)
            while n in sur_disque or n in pris_ailleurs:
                n += 1
            self._numeros_reserves[n] = slot
        chemin = slot.dossier / f"partie_{n}.pgn"
        slot.chemin = chemin
        slot.dernier_nom = chemin.name
        return chemin

    def ecrire_en_arriere_plan(self, pgn: str, fin_de_partie: bool = False, on_succes=None, on_echec=None) -> None:
        """Lance l'écriture réelle sur un fil démon séparé (point 16 :
        jamais de ralentissement de l'affichage d'un coup/de l'échiquier).
        `on_succes(nom_fichier)` : appelé seulement si `fin_de_partie` et
        que l'écriture réussit (message « Partie enregistrée », une fois
        par fin de partie). `on_echec()` : appelé uniquement à la
        TRANSITION succès/échec->échec (jamais à chaque coup raté si le
        dossier reste indisponible — une seule fois par session, voir
        l'appelant). Le slot courant est capturé ICI (issue #530, point 3)
        — jamais relu depuis `self` une fois le fil lancé."""
        slot = self._slot
        with slot.lock:
            slot.version += 1
            version = slot.version
        threading.Thread(
            target=self._ecrire, args=(slot, pgn, version, fin_de_partie, on_succes, on_echec),
            daemon=True, name="finale_enregistrement_ecriture",
        ).start()

    def _ecrire(
        self, slot: "_PartieSlot", pgn: str, version: int, fin_de_partie: bool, on_succes, on_echec,
    ) -> None:
        with slot.lock:
            if version < slot.version:
                return  # écriture périmée — une plus récente (ou un retrait) a déjà eu lieu sur ce slot
            try:
                chemin = slot.chemin
                if chemin is None or not chemin.exists():
                    # Point 12 : fichier déplacé/supprimé par Alain entre-temps,
                    # ou toute première écriture de cette partie — numéro libre.
                    chemin = self._nouveau_chemin_locked(slot)
                _ecrire_atomique(chemin, pgn)
            except OSError:
                logger.warning("[FINALES] Échec d'écriture de %s", slot.chemin, exc_info=True)
                etait_ok = not self.erreur
                self.erreur = True
                if etait_ok and on_echec:
                    on_echec()
                return
            self.erreur = False
            if fin_de_partie and on_succes:
                on_succes(slot.dernier_nom)
