"""
nicsoft/tests/e2e/test_issue419_e2e_isolation_guard.py — AlChess

Issue #419, point 4 : avant ce correctif, `_build_isolated_alchess_dir()`
(conftest.py) reproduisait TOUTES les données réelles non versionnées par
lien symbolique, y compris celles qu'une action de sauvegarde pourrait
modifier (lignes personnelles, bibliothèque PGN, players.json) — TESTS.md
documentait déjà ce risque : « si un futur test e2e sauvegarde quelque
chose, il écrira dans le vrai dossier de données ». Ce test vérifie que ce
risque n'existe plus : ces éléments sont désormais des COPIES indépendantes
dans le dossier isolé, jamais des liens vers les vrais fichiers — seules les
ressources volumineuses en lecture seule (ECO, livres) restent liées.

Ne lance pas le serveur (pas besoin pour vérifier la construction du
dossier isolé, comme test_issue326_e2e_isolation_guard.py) ; ne modifie
jamais les vraies données (uniquement des copies dans tmp_path_factory).
"""
import os

from nicsoft.tests.e2e.conftest import (
    _build_isolated_alchess_dir,
    _REAL_DATA_ITEMS_A_COPIER,
    _REAL_DATA_ITEMS_EN_LIEN,
    REAL_USER_DIR,
)


def test_items_sauvegardables_sont_copies_jamais_lies(tmp_path_factory):
    base = _build_isolated_alchess_dir(tmp_path_factory)
    real_data_dir = os.path.join(REAL_USER_DIR, "data")
    for name in _REAL_DATA_ITEMS_A_COPIER:
        real_path = os.path.join(real_data_dir, name)
        copied_path = base / "data" / name
        if not os.path.exists(real_path):
            continue  # poste sans données réelles (hors machine d'Alain) — rien à vérifier ici
        assert copied_path.exists()
        assert not copied_path.is_symlink(), (
            f"{name} doit être une COPIE indépendante — un lien laisserait une "
            f"future sauvegarde e2e écrire dans le vrai fichier d'Alain"
        )


def test_ecriture_dans_la_copie_ne_touche_jamais_le_vrai_fichier(tmp_path_factory):
    """Preuve concrète (pas seulement « pas un symlink ») : modifier la copie
    isolée ne doit avoir strictement aucun effet sur le vrai fichier."""
    base = _build_isolated_alchess_dir(tmp_path_factory)
    real_data_dir = os.path.join(REAL_USER_DIR, "data")

    cible = None
    for name in _REAL_DATA_ITEMS_A_COPIER:
        real_path = os.path.join(real_data_dir, name)
        copied_path = base / "data" / name
        if os.path.isfile(real_path) and copied_path.is_file():
            cible = (real_path, copied_path)
            break
    if cible is None:
        return  # aucun fichier (par opposition à dossier) disponible sur ce poste

    real_path, copied_path = cible
    empreinte_avant = os.stat(real_path)
    marqueur = "\n# écriture de test issue #419 — jamais dans le vrai fichier\n"
    with open(copied_path, "a", encoding="utf-8") as f:
        f.write(marqueur)
    empreinte_apres = os.stat(real_path)

    assert empreinte_avant.st_size == empreinte_apres.st_size
    assert empreinte_avant.st_mtime_ns == empreinte_apres.st_mtime_ns


def test_ressources_volumineuses_restent_des_liens_en_lecture_seule(tmp_path_factory):
    """ECO/livres d'ouverture : une copie serait trop lourde — restent des
    liens symboliques vers les vrais fichiers, inchangé par ce correctif."""
    base = _build_isolated_alchess_dir(tmp_path_factory)
    real_data_dir = os.path.join(REAL_USER_DIR, "data")
    au_moins_un_lien_verifie = False
    for name in _REAL_DATA_ITEMS_EN_LIEN:
        real_path = os.path.join(real_data_dir, name)
        linked_path = base / "data" / name
        if not os.path.exists(real_path):
            continue
        assert linked_path.is_symlink()
        au_moins_un_lien_verifie = True
    if not au_moins_un_lien_verifie:
        return  # poste sans données réelles (hors machine d'Alain) — rien à vérifier ici
