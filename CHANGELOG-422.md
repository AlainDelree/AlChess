# Changelog — Issue #422

## Ignorer no-update.txt dans git pour qu'il ne bloque plus les fusions

### Contexte

`no-update.txt` (`NO_UPDATE_FILE`, `nicsoft/web/server.py`) est créé à la racine du dépôt quand l'utilisateur décoche « Mises à jour automatiques » — un réglage local, pas du code. N'étant pas ignoré par git, il apparaissait comme fichier non suivi dans `~/NicLink` et faisait refuser la fusion/suppression de worktree par le bridge.

### Correctif

`no-update.txt` ajouté au `.gitignore` racine. Vérification de tous les autres fichiers écrits par l'application en dehors de `data/`/`games/`/`logs/` (déjà ignorés) : aucun autre marqueur/réglage local à la racine du dépôt n'a été trouvé — `secret_key.txt`, `server_instance.json`, `config.json`, `players.json`, `mes_lignes.json`, `retranscription_en_cours.json`, `eco_hierarchy.json`, le manifeste de la bibliothèque PGN sont tous sous `data/`, déjà couvert par l'entrée `data/` du `.gitignore`.

### Fichiers modifiés

- `.gitignore` : entrée `no-update.txt` (marqueur local NO_UPDATE_FILE).
- `nicsoft/tests/test_issue422_gitignore_no_update.py` (nouveau) : vérifie la présence de l'entrée dans `.gitignore` et que `git check-ignore` reconnaît bien `no-update.txt`.

### Non-régression

Suite complète `pytest -m "not hardware"` verte deux fois de suite (2647 passed, 90 skipped, 1 deselected, ~220s).
