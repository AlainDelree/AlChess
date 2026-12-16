# Changelog — Issue #425

## Tests : ne plus dépendre d'un dépôt git dans la copie propre du crochet de push

### Contexte

Le crochet de push exécute la suite sur une copie propre du dépôt, sans dossier `.git`. `test_no_update_file_is_git_ignored` (#422) y lançait `git check-ignore -q no-update.txt`, qui répond 128 (« not a git repository ») dans cette copie — le test échouait au lieu d'être ignoré, ce qui a fait refuser un push le 16/12/2026.

### Correctif

`nicsoft/tests/test_issue422_gitignore_no_update.py::test_no_update_file_is_git_ignored` : `pytest.skip` si `.git` est absent du dépôt, et skip également si `git check-ignore` renvoie 128 (dépôt présent mais non exploitable). `test_gitignore_contains_no_update_entry` (lecture seule de `.gitignore`) reste actif partout, sans changement.

### Vérification des autres tests git de la suite

Quatre fichiers de tests lancent des commandes git en `subprocess` ; les trois autres étaient déjà tolérants à une copie sans `.git` :
- `test_issue422_gitignore_no_update.py` — corrigé ci-dessus.
- `test_issue413_lichess_net_quality_scale.py::test_git_short_hash_coherent_avec_git_rev_parse` — déjà tolérant (#413/#414) : `git rev-parse` renvoie une chaîne vide (code 128) et `_git_short_hash()` renvoie `None`, les deux sont traités comme équivalents.
- `test_third_party_notices.py` — `git ls-files` avec `check=True` ; `CalledProcessError`/`FileNotFoundError` déjà interceptés, repli sur un listage direct du dossier.
- `test_no_orphan_gitmodules.py` — déjà tolérant : `@pytest.mark.skipif(shutil.which("git") is None, ...)`, skip si `.gitmodules` absent (cas réel de ce dépôt) et skip si `git ls-files --stage` échoue.

### Vérification

Suite complète copiée (rsync, hors `.git`/`venv`/`__pycache__`) dans `/tmp/alchess425_clean_test` : les 4 tests git ciblés passent ou sont ignorés (`test_no_update_file_is_git_ignored` et `test_gitmodules_paths_sont_des_sous_modules_suivis` skip, les 2 autres passent) ; suite complète `-m "not hardware"` dans cette copie : 2684 passés, 91 ignorés (un de plus qu'en présence de `.git`), 1 désélectionné.

Suite complète relancée deux fois dans le vrai worktree (avec `.git`) : `test_issue309_lichess_l2a.py::test_partie_complete_jusqu_au_mat_sans_aucun_moteur` échoue identiquement aux deux passages (« le jeu n'a jamais appliqué le coup IA 'b8c6' », timing) — échec préexistant, sans rapport avec git ni avec cette modification (fichier non touché), signalé tel quel sans tentative de correction (hors périmètre #425).
