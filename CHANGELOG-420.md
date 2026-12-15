# Changelog — Issue #420

## Tests : fenêtre réseau Lichess en direct réparée (#416) + garde d'isolation (#419) tolérante à une vraie partie en cours

### Contexte

Deux problèmes laissés par #416 et #419 :
1. `test_issue416_lichess_net_live_e2e.py::test_fenetre_ouverte_se_rafraichit_sans_se_refermer_ni_voler_le_focus` échouait sur master (déjà signalé par #418/#419).
2. Le garde final d'isolation (#419) comparait l'empreinte de `~/NicLink/logs/niclink.log` en plus de `config.json`/l'historique des problèmes — or `niclink.log` est écrit en continu par une vraie instance AlChess en cours de partie, ce qui fait échouer le garde à tort dès qu'Alain joue pendant l'exécution de la suite (or le but est justement de pouvoir jouer pendant qu'une issue/un push tourne).

### Correctif

**Point 1 — cause réelle de l'échec #416 : le TEST, pas l'application.** Reproduit de façon déterministe (échec systématique, pas intermittent). `app.js` (#416, point 0) redemande un instantané frais au serveur (`socket.emit("lichess_network_indicator_details", {})`) à chaque réception de `lichess_network_status` TANT QUE la fenêtre de détails est ouverte (`_lichessNetModalOpen`) — comportement voulu en production. Le test simule un second `lichess_network_status` alors que la fenêtre est déjà ouverte (via le listener réel détaché/rappelé à la main, même mécanisme que #412/#413) : cela déclenche donc un VRAI second aller-retour réseau vers le serveur de test, dont la réponse réelle (asynchrone, non déterministe) arrive parfois APRÈS l'injection manuelle du instantané simulé que le test veut vérifier — elle l'écrase alors silencieusement (observé : "—" au lieu de "345 ms", le serveur de test réel n'ayant pas encore de mesure à cet instant). Aucun défaut applicatif : la fenêtre se rafraîchit bien en direct, ne se referme jamais, ne vole jamais le focus — seule la mise en scène du test créait une course. Corrigé en neutralisant temporairement `_lichessNetModalOpen` (remis à faux juste avant de simuler l'évènement `lichess_network_status`, remis à vrai juste après) : supprime l'émission réseau parasite SANS toucher au code applicatif ni à l'échelle/aux seuils/textes de l'indicateur (#412/#413/#416 inchangés). Validé stable sur 5 exécutions isolées + suite complète (voir Non-régression).

**Point 2 — garde d'isolation tolérant à une vraie instance.** `logs/niclink.log` retiré de `_REAL_FILES_TO_GUARD` (`nicsoft/tests/conftest.py`) : plus surveillé du tout. Pour `data/config.json`/`data/lichess_puzzle_history.jsonl` (toujours surveillés) : nouvelle fonction `single_instance.is_real_instance_running(data_dir=None)` (`nicsoft/web/single_instance.py`) — lecture seule du marqueur d'instance unique (PID + ligne de commande, même mécanisme que `resolve_startup()`), sans jamais interroger `/instance_status` ni arrêter/perturber le process détecté ; `data_dir` par défaut = le vrai `~/NicLink/data` (pas `nicsoft.config.DATA_DIR`, qui pointe vers CE worktree quand les tests tournent depuis un clone de développement), paramétrable pour les tests. `pytest_sessionfinish` journalise un simple avertissement (`_isolation_guard_message`, logique pure extraite pour rester testable sans vraie 2e session pytest) au lieu d'échouer si un changement est détecté ET qu'une vraie instance tourne ; sans instance réelle détectée, la garde reste strictement celle de #419 (échec).

**Point 3 — commentaire du crochet pre-push.** Hors périmètre du worktree (`~/NicLink/.git/hooks/pre-push`) : ni lu ni modifié — voir rapport de clôture s'il reste obsolète.

### Fichiers modifiés

- `nicsoft/tests/e2e/test_issue416_lichess_net_live_e2e.py` : neutralisation temporaire de `_lichessNetModalOpen` autour de la simulation de `lichess_network_status` dans le test qui échouait (cause réelle : course réseau créée par la mise en scène du test, pas un défaut d'app.js).
- `nicsoft/web/single_instance.py` : nouvelle fonction `is_real_instance_running(data_dir=None)`, lecture seule.
- `nicsoft/tests/conftest.py` : `logs/niclink.log` retiré de `_REAL_FILES_TO_GUARD` ; `_isolation_guard_message()` (logique pure) + `pytest_sessionfinish` tolérant à une vraie instance via `single_instance.is_real_instance_running()`.
- `nicsoft/tests/test_issue419_real_data_isolation_guard.py` : assertion `test_fichiers_reels_surveilles_sont_les_bons` mise à jour (2 fichiers surveillés, plus 3).
- `nicsoft/tests/test_issue420_isolation_guard_live_instance.py` (nouveau) : tests de `is_real_instance_running` (marqueur absent/illisible/processus mort/étranger/vivant, jamais d'écriture ni de perturbation du process détecté — fichiers/process temporaires simulés, jamais les vrais) et de la logique de décision du garde final (`_isolation_guard_message`, câblage `pytest_sessionfinish`).
- `TESTS.md`, `docs/contexte/architecture.md` : documentation à jour (garde tolérant à une vraie instance, `niclink.log` plus surveillé).

### Non-régression

- `test_issue416_lichess_net_live_e2e.py::test_fenetre_ouverte_se_rafraichit_sans_se_refermer_ni_voler_le_focus` : 5 exécutions isolées consécutives, toutes vertes (contre un échec systématique avant correctif).
- Suite complète `pytest nicsoft/tests -m "not hardware"` : exécutée deux fois de suite après correctif, identique les deux fois — **2617 passed, 90 skipped, 1 deselected, 0 failed** (2603 + le test réparé + 13 tests ajoutés par cette issue).
