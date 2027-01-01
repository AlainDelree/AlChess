# Changelog — Issue #565

## Installation — la règle sudoers est contrôlée avant d'être écrite

**VERDICT : succès.**

### Contexte

Audit du commit 3dbeceb : `install.sh` écrivait directement `/etc/sudoers.d/niclink` via `sudo tee`, sans contrôler sa syntaxe — une règle mal formée aurait pu bloquer `sudo` pour tout le système. Seule cette écriture existe dans les scripts du dépôt (recherche `grep -rl sudoers` sur les `.sh`/`.py` du projet) ; les commandes équivalentes dans `INSTALLATION_ALCHESS.md` sont des instructions manuelles destinées à être tapées par l'utilisateur, pas un script automatique, donc hors du périmètre de cette tâche.

### Traitement

`install.sh`, section « 6. Sudoers ModemManager » : la règle est maintenant écrite dans un fichier temporaire (`mktemp`), contrôlée par `visudo -c -f`, puis installée avec `sudo install -m 440` seulement si le contrôle réussit. Si `visudo` est absent du système, ou si le contrôle échoue, rien n'est écrit dans `/etc` et le script l'indique explicitement (`err`) au lieu d'écrire une règle non vérifiée.

### Tests

Logique testée hors dépôt (`/tmp`, faux `sudo`/`visudo` en tête de `PATH`, sans écriture réelle dans `/etc`, sans exécuter `install.sh` en entier) : bloc exact du script extrait et rejoué dans un harnais isolé pour les 3 cas — `visudo` présent et règle valide (fichier installé, mode 440, contenu correct), `visudo` présent et règle invalide (rien écrit), `visudo` absent du `PATH` (rien écrit). Les trois se comportent comme attendu.

Suite `nicsoft/tests` (hors `e2e`, `-n 8 --dist loadfile`, deux passages) : 1er passage 3838 passed / 106 skipped / 0 failed ; 2e passage 3837 passed / 106 skipped / 1 failed — `test_issue528_finale_enregistrement_wiring.py::test_reprendre_un_coup_parmi_d_autres_reecrit_un_fichier_raccourci`, un test déjà instable sur fond de temporisation (`_attendre`) dans ce même fichier (un autre test du même fichier avait similairement échoué, puis réussi, lors d'un essai précédent incluant `e2e`) — sans rapport avec `install.sh`, non traité ici (hors périmètre de la tâche).
