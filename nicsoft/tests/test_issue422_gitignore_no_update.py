"""
nicsoft/tests/test_issue422_gitignore_no_update.py — AlChess

Issue #422 : no-update.txt (marqueur NO_UPDATE_FILE, nicsoft/web/server.py)
est un réglage local de l'utilisateur, pas du code — tant qu'il n'était pas
ignoré par git, il apparaissait comme fichier non suivi et bloquait la
fusion/suppression des worktrees du bridge. Garde contre une régression du
.gitignore (ne lit que le dépôt lui-même, n'écrit ni ne crée aucun fichier
réel).
Depuis #425 : "git check-ignore" renvoie 128 ("not a git repository") dans
la copie propre sans .git du crochet de push — ce cas est maintenant ignoré
(skip) plutôt que traité comme un échec.
"""
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_gitignore_contains_no_update_entry():
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "no-update.txt" in gitignore


def test_no_update_file_is_git_ignored():
    if not (REPO_ROOT / ".git").exists():
        pytest.skip("pas un dépôt git ici (copie propre du crochet de push)")

    result = subprocess.run(
        ["git", "check-ignore", "-q", "no-update.txt"],
        cwd=REPO_ROOT,
        capture_output=True,
    )
    if result.returncode == 128:
        pytest.skip("pas un dépôt git exploitable ici")
    assert result.returncode == 0, (
        "no-update.txt devrait être ignoré par git (voir .gitignore)"
    )
