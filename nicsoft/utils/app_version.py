"""
nicsoft/utils/app_version.py — AlChess

Source UNIQUE de la version affichée à l'utilisateur (fenêtre de détails
de l'indicateur réseau Lichess #412, résumé copié, en-tête User-Agent des
appels Lichess) — issue #413.

Avant cette issue, chaque appelant retombait sur `"0.0.0"` quand
`importlib.metadata.version("alchess")` échouait (`PackageNotFoundError`),
ce qui arrive systématiquement en copie de développement (dépôt cloné,
jamais installé par `pip install`) : cette valeur est FAUSSE (la dernière
version publiée est toujours strictement supérieure, voir CONTEXTE.md) et
ne doit plus jamais être affichée telle quelle. Ce module centralise le
repli : version déclarée dans `pyproject.toml` (toujours présente, même en
copie de développement) + identifiant court du commit git courant s'il est
disponible, jamais une fausse version numérique.
"""

from __future__ import annotations

# Import du module standard seulement, aucune entrée utilisateur ici.
import subprocess  # nosec B404
import tomllib
from pathlib import Path

_PYPROJECT_PATH = Path(__file__).resolve().parent.parent / "pyproject.toml"
_FALLBACK_VERSION = "dev"


def get_app_version() -> str:
    """Version installée (`importlib.metadata`) si disponible ; sinon
    `"<version pyproject>+dev<hash court>"` (ou `+dev` seul si git est
    indisponible) — jamais `"0.0.0"`."""
    try:
        from importlib.metadata import version
        return version("alchess")
    except Exception:
        pass
    base = _pyproject_version() or _FALLBACK_VERSION
    commit = _git_short_hash()
    return f"{base}+dev{commit}" if commit else f"{base}+dev"


def _pyproject_version() -> str | None:
    try:
        with open(_PYPROJECT_PATH, "rb") as f:
            data = tomllib.load(f)
        return data.get("project", {}).get("version") or None
    except Exception:
        return None


def _git_short_hash() -> str | None:
    try:
        # Commande fixe, sans entrée utilisateur ni réseau (lecture locale
        # du dépôt seulement) — même motif que platform_utils.py.
        result = subprocess.run(  # noqa: S603 S607  # nosec B603 B607
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            timeout=2,
        )
        if result.returncode == 0:
            return result.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        pass
    return None
