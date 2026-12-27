"""
nicsoft/tests/test_issue528_finale_enregistrement.py — AlChess (issue #528, partie B)

Tests du module PUR `nicsoft.modes.finales.finale_enregistrement` (ARC-001 :
n'importe jamais `nicsoft.web`) — validation du dossier, numérotation,
écriture atomique, détection de nouvelle partie, retrait, tolérance aux
écritures périmées/concurrentes. Tout se passe dans des dossiers temporaires
(`tmp_path`) — jamais le dossier de parties réel d'Alain ni son vrai
dossier de démonstrations (voir dossier_demos ci-dessous, qui monkeypatch
`config.FINALE_DEMOS_DIR`/`config.GAMES_DIR`).
"""

import gc
import os
import stat
import threading
import time

import pytest

from nicsoft.modes.finales import finale_enregistrement as fe


# ── dossier_par_defaut / valider_dossier ────────────────────────────────

@pytest.fixture
def dossiers(tmp_path, monkeypatch, _isolate_games_dir):
    # nicsoft/tests/conftest.py isole déjà GAMES_DIR (`_isolate_games_dir`,
    # autouse) et FINALE_DEMOS_DIR (`_isolate_finale_demos_dir`, autouse,
    # mais vers un dossier qui n'existe jamais) pour TOUS les tests —
    # réutilisé ici tel quel (jamais un second `tmp_path / "games"`, qui
    # entrerait en conflit avec le `mkdir()` déjà fait par cette fixture
    # globale) ; seul FINALE_DEMOS_DIR est redirigé une seconde fois, vers
    # un dossier réellement présent sur disque (dernière écriture gagnante,
    # même `monkeypatch`, sans aucun conflit — voir sa docstring).
    games_dir = _isolate_games_dir
    demos_dir = tmp_path / "demos"
    demos_dir.mkdir()
    (demos_dir / "supprimees").mkdir()
    monkeypatch.setattr(fe.config, "FINALE_DEMOS_DIR", demos_dir)
    return {"games": games_dir, "demos": demos_dir}


def test_dossier_par_defaut_est_games_dir_finales(dossiers):
    assert fe.dossier_par_defaut() == dossiers["games"] / "Finales"


def test_chemin_vide_donne_le_dossier_par_defaut_et_le_cree(dossiers):
    chemin = fe.valider_dossier("")
    assert chemin == dossiers["games"] / "Finales"
    assert chemin.is_dir()


def test_chemin_avec_espaces_seulement_donne_aussi_le_defaut(dossiers):
    chemin = fe.valider_dossier("   ")
    assert chemin == dossiers["games"] / "Finales"


def test_tilde_est_developpe(dossiers, monkeypatch):
    faux_home = dossiers["games"].parent / "faux_home"
    faux_home.mkdir()
    monkeypatch.setenv("HOME", str(faux_home))
    chemin = fe.valider_dossier("~/mes_parties")
    assert chemin == (faux_home / "mes_parties").resolve()
    assert chemin.is_dir()


def test_chemin_relatif_refuse(dossiers):
    # Issue #530, point 5 : "Parties" serait créé dans le dossier d'où
    # AlChess a été lancé — seuls un chemin complet ou un chemin "~" sont
    # acceptés.
    with pytest.raises(fe.DossierRefuse) as exc:
        fe.valider_dossier("Parties")
    assert exc.value.code == "chemin_relatif"


def test_chemin_relatif_avec_sous_dossier_refuse(dossiers):
    with pytest.raises(fe.DossierRefuse) as exc:
        fe.valider_dossier("mes/parties")
    assert exc.value.code == "chemin_relatif"


def test_dossier_demos_exact_refuse(dossiers):
    with pytest.raises(fe.DossierRefuse) as exc:
        fe.valider_dossier(str(dossiers["demos"]))
    assert exc.value.code == "dossier_demos"


def test_dossier_demos_supprimees_refuse(dossiers):
    with pytest.raises(fe.DossierRefuse) as exc:
        fe.valider_dossier(str(dossiers["demos"] / "supprimees"))
    assert exc.value.code == "dossier_demos"


def test_dossier_parent_des_demos_reste_autorise(dossiers):
    # Choix CCL documenté dans finale_enregistrement.py : seuls les deux
    # chemins EXACTS sont refusés, jamais une famille plus large (le
    # parent du dossier des démos n'est jamais confondu avec les recettes).
    chemin = fe.valider_dossier(str(dossiers["demos"].parent))
    assert chemin == dossiers["demos"].parent.resolve()


def test_dossier_absent_est_cree(dossiers):
    cible = dossiers["games"] / "NouveauDossier" / "SousDossier"
    assert not cible.exists()
    chemin = fe.valider_dossier(str(cible))
    assert chemin.is_dir()


def test_creation_impossible_quand_un_parent_est_un_fichier(dossiers):
    fichier = dossiers["games"] / "pas_un_dossier.txt"
    fichier.write_text("x")
    with pytest.raises(fe.DossierRefuse) as exc:
        fe.valider_dossier(str(fichier / "sous_dossier"))
    assert exc.value.code == "creation_impossible"


@pytest.mark.skipif(os.geteuid() == 0, reason="root outrepasse les permissions")
def test_non_accessible_en_ecriture_refuse(dossiers):
    cible = dossiers["games"] / "lecture_seule"
    cible.mkdir()
    cible.chmod(stat.S_IRUSR | stat.S_IXUSR)  # lecture/traversée seules
    try:
        with pytest.raises(fe.DossierRefuse) as exc:
            fe.valider_dossier(str(cible))
        assert exc.value.code == "non_accessible_ecriture"
    finally:
        cible.chmod(stat.S_IRWXU)  # pour que tmp_path puisse être nettoyé


# ── prochain_numero_libre ────────────────────────────────────────────────

def test_dossier_vide_donne_1(tmp_path):
    assert fe.prochain_numero_libre(tmp_path) == 1


def test_numeros_consecutifs_donnent_le_suivant(tmp_path):
    (tmp_path / "partie_1.pgn").write_text("x")
    (tmp_path / "partie_2.pgn").write_text("x")
    assert fe.prochain_numero_libre(tmp_path) == 3


def test_trou_en_milieu_de_serie_est_comble(tmp_path):
    # Issue #528 : "numéro libre en milieu de série" — partie_2.pgn
    # supprimée par Alain, partie_1.pgn/partie_3.pgn encore présents ->
    # le prochain fichier reprend 2, jamais 4.
    (tmp_path / "partie_1.pgn").write_text("x")
    (tmp_path / "partie_3.pgn").write_text("x")
    assert fe.prochain_numero_libre(tmp_path) == 2


def test_fichiers_non_conformes_ignores(tmp_path):
    (tmp_path / "partie_1.pgn").write_text("x")
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / "partie_abc.pgn").write_text("x")
    (tmp_path / "partie_2.pgn.bak").write_text("x")
    assert fe.prochain_numero_libre(tmp_path) == 2


def test_dossier_absent_retombe_sur_1(tmp_path):
    assert fe.prochain_numero_libre(tmp_path / "n_existe_pas") == 1


# ── EnregistrementPartie — cycle de vie d'une partie ────────────────────

class _PartieFictive:
    """Simple objet distinct par instance — seule son IDENTITÉ compte
    pour partie_a_changee/nouvelle_partie (voir leurs docstrings)."""


def test_ecriture_cree_partie_1_pgn(tmp_path):
    enr = fe.EnregistrementPartie(tmp_path)
    enr.nouvelle_partie(_PartieFictive())
    enr.ecrire_en_arriere_plan("PGN-1")
    _attendre(lambda: (tmp_path / "partie_1.pgn").exists())
    assert (tmp_path / "partie_1.pgn").read_text() == "PGN-1"
    assert enr.dernier_nom == "partie_1.pgn"


def test_reecriture_met_a_jour_le_meme_fichier(tmp_path):
    enr = fe.EnregistrementPartie(tmp_path)
    enr.nouvelle_partie(_PartieFictive())
    enr.ecrire_en_arriere_plan("PGN-1")
    _attendre(lambda: (tmp_path / "partie_1.pgn").exists())
    enr.ecrire_en_arriere_plan("PGN-2")
    _attendre(lambda: (tmp_path / "partie_1.pgn").read_text() == "PGN-2")
    assert list(tmp_path.glob("partie_*.pgn")) == [tmp_path / "partie_1.pgn"]


def test_partie_a_changee_detecte_une_nouvelle_partie(tmp_path):
    enr = fe.EnregistrementPartie(tmp_path)
    partie1 = _PartieFictive()
    assert enr.partie_a_changee(partie1) is True
    enr.nouvelle_partie(partie1)
    assert enr.partie_a_changee(partie1) is False
    partie2 = _PartieFictive()
    assert enr.partie_a_changee(partie2) is True


def test_deux_parties_de_suite_prennent_des_fichiers_differents(tmp_path):
    enr = fe.EnregistrementPartie(tmp_path)
    enr.nouvelle_partie(_PartieFictive())
    enr.ecrire_en_arriere_plan("Partie A")
    _attendre(lambda: (tmp_path / "partie_1.pgn").exists())

    enr.nouvelle_partie(_PartieFictive())  # recommencer / autre position / autre finale
    enr.ecrire_en_arriere_plan("Partie B")
    _attendre(lambda: (tmp_path / "partie_2.pgn").exists())

    assert (tmp_path / "partie_1.pgn").read_text() == "Partie A"
    assert (tmp_path / "partie_2.pgn").read_text() == "Partie B"


def test_retirer_supprime_le_fichier_de_cette_partie_seulement(tmp_path):
    autre = tmp_path / "partie_1.pgn"
    autre.write_text("une AUTRE partie, jamais touchée")
    enr = fe.EnregistrementPartie(tmp_path)
    enr.nouvelle_partie(_PartieFictive())
    enr.ecrire_en_arriere_plan("Ma partie")
    _attendre(lambda: (tmp_path / "partie_2.pgn").exists())
    enr.retirer()
    assert not (tmp_path / "partie_2.pgn").exists()
    assert autre.read_text() == "une AUTRE partie, jamais touchée"
    assert enr.dernier_nom is None


def test_fichier_deplace_par_alain_reprend_un_nouveau_numero(tmp_path):
    # Issue #528, point 12 : seul le fichier créé par la partie EN COURS
    # peut être réécrit — si Alain l'a déplacé/supprimé, un nouveau numéro
    # libre est repris, jamais la réécriture d'un autre fichier.
    enr = fe.EnregistrementPartie(tmp_path)
    enr.nouvelle_partie(_PartieFictive())
    enr.ecrire_en_arriere_plan("Coup 1")
    _attendre(lambda: (tmp_path / "partie_1.pgn").exists())
    (tmp_path / "partie_1.pgn").rename(tmp_path / "partie_1_garde.pgn")

    # "partie_1_garde.pgn" ne correspond plus au motif "partie_N.pgn" :
    # le numéro 1 est donc de nouveau libre, repris tel quel (jamais
    # partie_2.pgn, qui supposerait à tort que l'ancien fichier compte
    # encore pour la numérotation sous son ancien nom).
    enr.ecrire_en_arriere_plan("Coup 2")
    _attendre(lambda: (tmp_path / "partie_1.pgn").exists() and (tmp_path / "partie_1.pgn").read_text() == "Coup 2")
    assert (tmp_path / "partie_1_garde.pgn").read_text() == "Coup 1"


def test_dossier_supprime_en_pleine_partie_appelle_on_echec(tmp_path):
    cible = tmp_path / "dossier_partie"
    cible.mkdir()
    enr = fe.EnregistrementPartie(cible)
    enr.nouvelle_partie(_PartieFictive())
    enr.ecrire_en_arriere_plan("Coup 1")
    _attendre(lambda: (cible / "partie_1.pgn").exists())

    import shutil
    shutil.rmtree(cible)

    echecs = []
    enr.ecrire_en_arriere_plan("Coup 2", on_echec=lambda: echecs.append(True))
    _attendre(lambda: len(echecs) == 1)
    assert enr.erreur is True


def test_on_echec_appele_une_seule_fois_tant_que_ca_echoue(tmp_path):
    cible = tmp_path / "dossier_absent"  # jamais créé
    enr = fe.EnregistrementPartie(cible)
    enr.nouvelle_partie(_PartieFictive())
    echecs = []
    enr.ecrire_en_arriere_plan("Coup 1", on_echec=lambda: echecs.append(True))
    _attendre(lambda: len(echecs) == 1)
    # Deuxième échec consécutif : on_echec n'est PAS rappelé (seule la
    # transition succès/échec -> échec déclenche l'avertissement, voir
    # docstring de ecrire_en_arriere_plan).
    enr.ecrire_en_arriere_plan("Coup 2", on_echec=lambda: echecs.append(True))
    time.sleep(0.2)
    assert len(echecs) == 1


def test_on_succes_appele_seulement_a_la_fin_de_partie(tmp_path):
    enr = fe.EnregistrementPartie(tmp_path)
    enr.nouvelle_partie(_PartieFictive())
    succes = []
    enr.ecrire_en_arriere_plan("Coup 1", fin_de_partie=False, on_succes=lambda nom: succes.append(nom))
    _attendre(lambda: (tmp_path / "partie_1.pgn").exists())
    time.sleep(0.1)
    assert succes == []
    enr.ecrire_en_arriere_plan("Fin", fin_de_partie=True, on_succes=lambda nom: succes.append(nom))
    _attendre(lambda: succes == ["partie_1.pgn"])


def test_ecriture_jamais_a_moitie_visible(tmp_path):
    # Écriture atomique (point 10) : un lecteur concurrent ne voit jamais
    # un contenu tronqué — soit l'ancien contenu complet, soit le nouveau.
    enr = fe.EnregistrementPartie(tmp_path)
    enr.nouvelle_partie(_PartieFictive())
    contenu_long = "X" * 200_000
    enr.ecrire_en_arriere_plan(contenu_long)
    _attendre(lambda: (tmp_path / "partie_1.pgn").exists())
    assert (tmp_path / "partie_1.pgn").read_text() == contenu_long
    # Aucun fichier temporaire (".partie_*.tmp") oublié dans le dossier —
    # seuls d'éventuels dossiers créés par les fixtures autouse globales
    # de conftest.py (GAMES_DIR/config_guard, sans rapport avec ce test,
    # qui utilise tmp_path directement comme dossier d'enregistrement)
    # peuvent cohabiter ici.
    fichiers_temp = [p.name for p in tmp_path.iterdir() if p.is_file() and p.name.startswith(".partie_")]
    assert fichiers_temp == []


def test_ecritures_hors_ordre_jamais_ecrasees_par_une_plus_ancienne(tmp_path):
    # Simule deux écritures lancées très vite l'une après l'autre : seule
    # la plus récente doit survivre, même si leurs fils se terminaient
    # dans un ordre différent de leur lancement (voir _version).
    enr = fe.EnregistrementPartie(tmp_path)
    enr.nouvelle_partie(_PartieFictive())
    original_ecrire = fe._ecrire_atomique

    def _ecrire_lente(chemin, contenu):
        if contenu == "Ancienne":
            time.sleep(0.3)
        original_ecrire(chemin, contenu)

    fe._ecrire_atomique = _ecrire_lente
    try:
        enr.ecrire_en_arriere_plan("Ancienne")
        time.sleep(0.05)
        enr.ecrire_en_arriere_plan("Récente")
        _attendre(lambda: (tmp_path / "partie_1.pgn").exists() and (tmp_path / "partie_1.pgn").read_text() == "Récente")
        time.sleep(0.4)  # laisse le temps à l'écriture "Ancienne" de se terminer si elle n'était pas bien écartée
        assert (tmp_path / "partie_1.pgn").read_text() == "Récente"
    finally:
        fe._ecrire_atomique = original_ecrire


# ── Issue #530, point 1 : identité d'OBJET, jamais id() seul ──────────────
# `id()` est l'adresse mémoire de l'objet — une fois la partie précédente
# libérée (plus aucune référence, ex. passage par une démonstration),
# Python peut réattribuer le MÊME id() à la partie SUIVANTE, qui serait
# alors prise à tort pour la même partie et verrait son fichier écrasé.
# Reproduit par l'issue : 30 parties jouées l'une après l'autre, chacune
# après avoir libéré la précédente, ne laissaient que 6 fichiers.

def test_trente_parties_de_suite_avec_liberation_de_la_precedente(tmp_path):
    enr = fe.EnregistrementPartie(tmp_path)
    for i in range(30):
        partie = _PartieFictive()
        if enr.partie_a_changee(partie):
            enr.nouvelle_partie(partie)
        enr.ecrire_en_arriere_plan(f"Partie {i}")
        _attendre(lambda i=i: enr.dernier_nom is not None and (tmp_path / enr.dernier_nom).exists()
                  and (tmp_path / enr.dernier_nom).read_text() == f"Partie {i}")
        del partie  # libération explicite, comme session["partie"] = None côté serveur
        gc.collect()  # favorise la réattribution du même id() par CPython
    assert len(list(tmp_path.glob("partie_*.pgn"))) == 30


# ── Issue #530, point 3 : écritures en vol autour d'un changement de partie
#
# Contrôle l'ORDRE réel des écritures (jamais une attente fixe, qui ne
# garantirait rien de l'ordonnancement des fils) : `EnregistrementPartie._ecrire`
# est remplacée pour TOUTE la classe par une version qui bloque sur une
# `threading.Event()` DÉDIÉE dès son entrée — AVANT même de toucher au
# verrou/au chemin — seulement pour l'appel dont le PGN correspond ; l'appel
# bloqué ne peut donc jamais avoir choisi de chemin ni touché le disque au
# moment où le test déclenche l'action concurrente, qui est ainsi GARANTIE
# antérieure, jamais une coïncidence de minutage.

def _bloquer_ecriture_pour(pgn_a_bloquer):
    """Remplace `EnregistrementPartie._ecrire` (classe entière, jamais une
    seule instance) par une version qui bloque, à l'entrée, le fil dont le
    PGN vaut `pgn_a_bloquer` — tout autre appel passe sans attendre.
    Retourne (restaurer, demarre, debloquer)."""
    original = fe.EnregistrementPartie._ecrire
    demarre = threading.Event()
    debloquer = threading.Event()

    def _ecrire_controlee(self, *args, **kwargs):
        pgn = next((a for a in args if isinstance(a, str)), None)
        if pgn == pgn_a_bloquer:
            demarre.set()
            debloquer.wait(timeout=2.0)
        return original(self, *args, **kwargs)

    fe.EnregistrementPartie._ecrire = _ecrire_controlee

    def restaurer():
        fe.EnregistrementPartie._ecrire = original

    return restaurer, demarre, debloquer


def test_ecriture_en_vol_ne_recree_pas_le_fichier_apres_son_retrait(tmp_path):
    restaurer, demarre, debloquer = _bloquer_ecriture_pour("Coup avant reprise")
    try:
        enr = fe.EnregistrementPartie(tmp_path)
        enr.nouvelle_partie(_PartieFictive())
        enr.ecrire_en_arriere_plan("Coup avant reprise")
        assert demarre.wait(timeout=2.0)  # le fil est entré dans _ecrire, bloqué AVANT le verrou/le chemin
        enr.retirer()  # « Reprendre mon coup » : plus aucun coup d'Alain — garanti AVANT l'écriture
        debloquer.set()  # l'écriture, toujours périmée, peut maintenant s'exécuter
        _attendre_stable(lambda: list(tmp_path.glob("partie_*.pgn")), 0.3)
        assert list(tmp_path.glob("partie_*.pgn")) == []
    finally:
        restaurer()


def test_nouvelle_partie_aussitot_chaque_partie_dans_son_propre_fichier(tmp_path):
    # Simule la fin d'une partie (écriture finale encore en vol, garantie
    # bloquée AVANT tout accès disque) suivie IMMÉDIATEMENT d'une nouvelle
    # partie qui écrit elle aussi, AVANT que l'écriture finale de l'ancienne
    # n'ait pu choisir de chemin ou toucher le disque — aucune des deux ne
    # doit être abandonnée, ni perdre son propre contenu au profit de
    # l'autre : chacune doit finir dans un fichier qui lui est propre.
    restaurer, demarre, debloquer = _bloquer_ecriture_pour("Fin de la partie A")
    try:
        enr = fe.EnregistrementPartie(tmp_path)
        enr.nouvelle_partie(_PartieFictive())
        enr.ecrire_en_arriere_plan("Fin de la partie A", fin_de_partie=True)
        assert demarre.wait(timeout=2.0)  # écriture de A bloquée avant tout accès disque
        enr.nouvelle_partie(_PartieFictive())  # partie B démarre tout de suite
        enr.ecrire_en_arriere_plan("Premier coup de la partie B")
        _attendre(lambda: any(p.read_text() == "Premier coup de la partie B" for p in tmp_path.glob("partie_*.pgn")))
        debloquer.set()  # l'écriture de A, encore en vol, peut maintenant s'exécuter
        _attendre_stable(lambda: list(tmp_path.glob("partie_*.pgn")), 0.3)
        contenus = {p.read_text() for p in tmp_path.glob("partie_*.pgn")}
        assert contenus == {"Fin de la partie A", "Premier coup de la partie B"}
    finally:
        restaurer()


def _attendre_stable(valeurs, duree=0.3):
    """Laisse `duree` secondes s'écouler pour qu'un fil encore en vol ait
    le temps de (mal) agir — jamais utilisé pour ATTENDRE un résultat
    attendu (voir `_attendre`), seulement pour laisser sa chance à un bug
    de concurrence de se manifester avant l'assertion finale."""
    time.sleep(duree)


def _attendre(condition, timeout=2.0):
    fin = time.monotonic() + timeout
    while time.monotonic() < fin:
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("condition jamais vraie dans le délai imparti")
