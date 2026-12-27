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
    / "non_accessible_ecriture" / "dossier_demos", traduit CÔTÉ ÉCRAN (jamais
    de texte français brut renvoyé au navigateur, règle i18n)."""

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
    point 8) : "~" accepté, chemin vide -> dossier par défaut (toujours
    valide, créé à la demande). Crée le dossier s'il n'existe pas et vérifie
    qu'il est accessible en écriture ; refuse le dossier des démonstrations
    et son sous-dossier "supprimees" (sinon les parties enregistrées
    deviendraient des recettes de démonstration). Lève `DossierRefuse` en
    cas de refus — jamais d'exception non gérée, jamais d'écriture
    partielle avant d'avoir validé."""
    brut = (chemin_brut or "").strip()
    chemin = dossier_par_defaut() if not brut else Path(os.path.expanduser(brut))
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


def prochain_numero_libre(dossier: Path) -> int:
    """Premier N (à partir de 1) tel que `partie_N.pgn` n'existe pas déjà
    dans `dossier` (issue #528, point 12) — un TROU en milieu de série
    (ex. partie_2.pgn supprimée par Alain, partie_1.pgn et partie_3.pgn
    toujours présents) est comblé, jamais sauté : N=2 repris, pas N=4.
    Dossier absent/illisible (ex. supprimé en pleine partie) : repli sur 1,
    jamais une exception (l'écriture elle-même échouera proprement
    ensuite)."""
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


class EnregistrementPartie:
    """Un fichier `partie_N.pgn` par partie de finale enregistrable (issue
    #528, partie B) — une instance par PARTIE EN COURS (pas par session :
    une nouvelle partie, voir `nouvelle_partie()`, en prend une autre).

    `ecrire_en_arriere_plan()` calcule un numéro de version à CHAQUE appel
    (ordre d'appel = ordre chronologique réel, un seul fil appelant) : une
    écriture dont la version est dépassée au moment de s'exécuter (une
    écriture plus récente déjà en vol/terminée) ne touche jamais le disque
    — jamais besoin que les fils d'écriture se terminent dans leur ordre de
    lancement. Le VERROU protège uniquement l'accès disque lui-même/l'état
    interne (`_chemin`) : le PGN est construit par l'appelant, SYNCHRONE,
    avant l'appel (point 16 : jamais retardé par l'écriture)."""

    def __init__(self, dossier: Path):
        self.dossier = dossier
        self._lock = threading.Lock()
        self._chemin: Path | None = None
        self._version = 0
        self.erreur = False
        self.dernier_nom: str | None = None
        self._partie_id = None

    def partie_a_changee(self, partie_ref) -> bool:
        """True si `partie_ref` n'est pas l'objet PartieFinale suivi par
        cette instance (nouvelle partie — recommencer, autre position,
        autre étape puis retour, autre finale, voir point 11) — à appeler
        AVANT `ecrire_en_arriere_plan()` ; si vrai, appeler
        `nouvelle_partie()` d'abord."""
        return self._partie_id != id(partie_ref)

    def nouvelle_partie(self, partie_ref=None) -> None:
        """Abandonne le fichier suivi jusqu'ici (sans le supprimer — il
        représente une partie RÉELLEMENT terminée/abandonnée, pas une
        erreur) : le prochain appel à `ecrire_en_arriere_plan()` choisira
        un nouveau numéro libre."""
        with self._lock:
            self._chemin = None
            self.dernier_nom = None
            self._partie_id = id(partie_ref)

    def retirer(self) -> None:
        """Issue #528, point 11 : « Reprendre mon coup » ne laisse plus
        aucun coup d'Alain — le fichier de CETTE partie est supprimé
        (jamais un autre fichier, le chemin suivi par cette instance
        précise)."""
        with self._lock:
            if self._chemin is not None:
                try:
                    self._chemin.unlink()
                except OSError:
                    pass
            self._chemin = None
            self.dernier_nom = None

    def _nouveau_chemin_locked(self) -> Path:
        n = prochain_numero_libre(self.dossier)
        chemin = self.dossier / f"partie_{n}.pgn"
        self._chemin = chemin
        self.dernier_nom = chemin.name
        return chemin

    def ecrire_en_arriere_plan(self, pgn: str, fin_de_partie: bool = False, on_succes=None, on_echec=None) -> None:
        """Lance l'écriture réelle sur un fil démon séparé (point 16 :
        jamais de ralentissement de l'affichage d'un coup/de l'échiquier).
        `on_succes(nom_fichier)` : appelé seulement si `fin_de_partie` et
        que l'écriture réussit (message « Partie enregistrée », une fois
        par fin de partie). `on_echec()` : appelé uniquement à la
        TRANSITION succès/échec->échec (jamais à chaque coup raté si le
        dossier reste indisponible — une seule fois par session, voir
        l'appelant)."""
        self._version += 1
        version = self._version
        threading.Thread(
            target=self._ecrire, args=(pgn, version, fin_de_partie, on_succes, on_echec),
            daemon=True, name="finale_enregistrement_ecriture",
        ).start()

    def _ecrire(self, pgn: str, version: int, fin_de_partie: bool, on_succes, on_echec) -> None:
        with self._lock:
            if version < self._version:
                return  # écriture périmée — une plus récente a déjà été lancée
            try:
                chemin = self._chemin
                if chemin is None or not chemin.exists():
                    # Point 12 : fichier déplacé/supprimé par Alain entre-temps,
                    # ou toute première écriture de cette partie — numéro libre.
                    chemin = self._nouveau_chemin_locked()
                _ecrire_atomique(chemin, pgn)
            except OSError:
                logger.warning("[FINALES] Échec d'écriture de %s", self._chemin, exc_info=True)
                etait_ok = not self.erreur
                self.erreur = True
                if etait_ok and on_echec:
                    on_echec()
                return
            self.erreur = False
            if fin_de_partie and on_succes:
                on_succes(self.dernier_nom)
