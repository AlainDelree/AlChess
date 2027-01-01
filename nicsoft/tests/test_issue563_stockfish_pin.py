"""
nicsoft/tests/test_issue563_stockfish_pin.py — AlChess

Issue #563 (SEC-022) : install_alchess.ps1 et installer-exe/alchess_setup.nsi
téléchargeaient Stockfish et le runtime Visual C++ depuis "releases/latest"
(une adresse qui change sans prévenir) puis les exécutaient sans la moindre
vérification. Les deux installeurs figent désormais la même version de
Stockfish, avec la même empreinte SHA-256, vérifiée avant toute extraction.

Ce test, dans le même esprit que les autres gardes du dépôt (ex.
test_issue357_contexte_guard.py), ne lit que des fichiers du dépôt lui-même
— jamais le réseau, jamais un binaire téléchargé — et échoue si :
  1. l'un des deux fichiers ne déclare pas les quatre constantes attendues
     (version, nom d'asset, URL, empreinte SHA-256) ;
  2. la version, le nom d'asset ou l'empreinte SHA-256 diffèrent entre les
     deux installeurs ;
  3. l'empreinte déclarée n'a pas la forme d'un SHA-256 (64 caractères
     hexadécimaux) ;
  4. l'URL déclarée ne pointe pas sur un tag figé (releases/download/<tag>/,
     jamais releases/latest/download/, qui change sans prévenir — exactement
     le problème d'origine de cette issue).
"""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PS1_PATH = REPO_ROOT / "install_alchess.ps1"
NSI_PATH = REPO_ROOT / "installer-exe" / "alchess_setup.nsi"

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _lire(path: Path) -> str:
    assert path.exists(), f"Fichier introuvable : {path}"
    return path.read_text(encoding="utf-8")


def _constantes_ps1(src: str) -> dict:
    motifs = {
        "version": r'\$STOCKFISH_VERSION\s*=\s*"([^"]+)"',
        "asset": r'\$STOCKFISH_ASSET\s*=\s*"([^"]+)"',
        "url": r'\$STOCKFISH_URL\s*=\s*"([^"]+)"',
        "sha256": r'\$STOCKFISH_SHA256\s*=\s*"([^"]+)"',
    }
    resultat = {}
    for cle, motif in motifs.items():
        m = re.search(motif, src)
        assert m, f"install_alchess.ps1 : constante introuvable pour {cle!r} (motif {motif!r})"
        resultat[cle] = m.group(1)
    return resultat


def _constantes_nsi(src: str) -> dict:
    motifs = {
        "version": r'!define\s+SF_VERSION\s+"([^"]+)"',
        "asset": r'!define\s+SF_ASSET\s+"([^"]+)"',
        "url": r'!define\s+SF_URL\s+"([^"]+)"',
        "sha256": r'!define\s+SF_SHA256\s+"([^"]+)"',
    }
    resultat = {}
    for cle, motif in motifs.items():
        m = re.search(motif, src)
        assert m, f"alchess_setup.nsi : constante introuvable pour {cle!r} (motif {motif!r})"
        resultat[cle] = m.group(1)
    return resultat


def test_meme_version_stockfish_dans_les_deux_installeurs():
    ps1 = _constantes_ps1(_lire(PS1_PATH))
    nsi = _constantes_nsi(_lire(NSI_PATH))

    assert ps1["version"] == nsi["version"], (
        f"Version Stockfish différente entre les deux installeurs : "
        f"install_alchess.ps1={ps1['version']!r} vs alchess_setup.nsi={nsi['version']!r}"
    )
    assert ps1["asset"] == nsi["asset"], (
        f"Nom d'asset Stockfish différent entre les deux installeurs : "
        f"install_alchess.ps1={ps1['asset']!r} vs alchess_setup.nsi={nsi['asset']!r}"
    )


def test_meme_empreinte_sha256_dans_les_deux_installeurs():
    ps1 = _constantes_ps1(_lire(PS1_PATH))
    nsi = _constantes_nsi(_lire(NSI_PATH))

    assert ps1["sha256"].lower() == nsi["sha256"].lower(), (
        f"Empreinte SHA-256 Stockfish différente entre les deux installeurs : "
        f"install_alchess.ps1={ps1['sha256']!r} vs alchess_setup.nsi={nsi['sha256']!r}"
    )


def test_empreinte_sha256_a_la_forme_attendue():
    for path, constantes in (
        (PS1_PATH, _constantes_ps1(_lire(PS1_PATH))),
        (NSI_PATH, _constantes_nsi(_lire(NSI_PATH))),
    ):
        sha256 = constantes["sha256"]
        assert _SHA256_RE.match(sha256.lower()), (
            f"{path.name} : l'empreinte déclarée {sha256!r} n'a pas la forme "
            f"d'un SHA-256 (64 caractères hexadécimaux)"
        )


def test_url_stockfish_pointe_sur_un_tag_fige_pas_sur_latest():
    # "releases/latest/download/..." change de contenu sans prévenir et sans
    # changer d'adresse : une empreinte SHA-256 fixe y est impossible à
    # maintenir (c'est exactement le problème d'origine de l'issue #563).
    # "releases/download/<tag>/..." est figé : le contenu ne change plus une
    # fois le tag publié. Les URL sont lues telles quelles dans le code
    # source (interpolation $variable / ${define} non résolue ici, lecture
    # de fichier texte sans exécuter PowerShell ni le préprocesseur NSIS) :
    # on vérifie donc la présence littérale du nom de la constante de
    # version dans le segment /releases/download/<...>/.
    ps1_url = _constantes_ps1(_lire(PS1_PATH))["url"]
    assert "/releases/latest/" not in ps1_url, (
        f"install_alchess.ps1 : l'URL Stockfish pointe sur releases/latest "
        f"({ps1_url!r}), jamais figeable par empreinte SHA-256"
    )
    assert "/releases/download/$STOCKFISH_VERSION/" in ps1_url, (
        f"install_alchess.ps1 : l'URL Stockfish ({ps1_url!r}) ne pointe pas "
        f"sur le tag figé via /releases/download/$STOCKFISH_VERSION/"
    )

    nsi_url = _constantes_nsi(_lire(NSI_PATH))["url"]
    assert "/releases/latest/" not in nsi_url, (
        f"alchess_setup.nsi : l'URL Stockfish pointe sur releases/latest "
        f"({nsi_url!r}), jamais figeable par empreinte SHA-256"
    )
    assert "/releases/download/${SF_VERSION}/" in nsi_url, (
        f"alchess_setup.nsi : l'URL Stockfish ({nsi_url!r}) ne pointe pas "
        f"sur le tag figé via /releases/download/${{SF_VERSION}}/"
    )
