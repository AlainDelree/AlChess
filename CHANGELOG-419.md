# Changelog — Issue #419

## Tests : isolation structurelle (vis-à-vis des données et de l'instance réelles) centralisée dans conftest.py

### Contexte

L'audit #417 (lecture seule) a listé trois protections reposant sur de la discipline manuelle plutôt que sur une garantie structurelle — un incident réel du même type s'était déjà produit (#326 : jeton Lichess réel utilisé en e2e, voir aussi `test_issue326_e2e_isolation_guard.py`) :
1. le verrou d'instance unique : les 4 points qui lancent un vrai `python -m nicsoft.web` posent chacun `ALCHESS_SKIP_SINGLE_INSTANCE=1`/isolent `ALCHESS_DIR`, mais rien ne l'imposait structurellement ;
2. `config.json`/l'historique local des problèmes Lichess : protégés par une fixture locale `isolated_config` recopiée à la main dans une dizaine de fichiers, sans garde global (contrairement à `GAMES_DIR`) ;
3. le dossier isolé de l'e2e (`_build_isolated_alchess_dir`) ne protégeait que `config.json`/`logs/` par un fichier/dossier neuf : les autres données (lignes personnelles, bibliothèque PGN, `players.json`) restaient des LIENS symboliques vers les vrais fichiers d'Alain, qu'une future sauvegarde e2e aurait écrasés.

### Correctif

**Point 1 — filet sous-processus serveur.** `_popen_with_skip_board` (`nicsoft/tests/conftest.py`) détecte désormais (`_is_alchess_server_launch`) tout sous-processus `python -m nicsoft.web`/équivalent lancé pendant un test non `hardware` ; s'il ne fixe pas lui-même `ALCHESS_DIR`, il reçoit par défaut un dossier temporaire tout neuf (`_fresh_isolated_alchess_dir`) ET `ALCHESS_SKIP_SINGLE_INSTANCE=1`, même si le test l'a oublié. Un test qui a déjà isolé `ALCHESS_DIR` lui-même (ex. `test_issue320_single_instance.py`, qui teste volontairement le vrai comportement single-instance SANS le skip) n'est pas affecté — sinon ce filet neutraliserait exactement ce qu'il vérifie.

**Point 2 — garde global config/historique.** Nouvelle fixture autouse `_isolate_config_and_puzzle_history` (`nicsoft/tests/conftest.py`) : redirige `config_manager.CONFIG_FILE` (et ses alias locaux dans `human.py`/`pedagogique.py`) et `puzzle_history.PUZZLE_HISTORY_FILE` vers un dossier temporaire, pour toute la suite en process, même sans fixture locale dédiée — même principe que `_isolate_games_dir` déjà en place pour `GAMES_DIR`. Les fixtures locales `isolated_config` existantes (test_issue304/306/307/331/334/340/344/395/416) continuent de fonctionner sans modification : posées après celle-ci, elles redirigent une seconde fois sans conflit.

**Point 3 — garde final (empreinte avant/après la suite).** Hooks `pytest_sessionstart`/`pytest_sessionfinish` (`nicsoft/tests/conftest.py`) : comparent une empreinte (taille + date de modification, jamais le contenu) des vrais `~/NicLink/data/config.json`, `~/NicLink/logs/niclink.log` et `~/NicLink/data/lichess_puzzle_history.jsonl` avant et après l'exécution complète de la suite ; ne font rien s'ils sont absents (ex. copie propre du crochet pre-push). En cas de changement, l'exit code de pytest passe à 1 avec un message explicite. Limite documentée : un faux positif est possible si Alain joue réellement pendant l'exécution de la suite (son vrai journal/config changeraient alors pour une raison indépendante des tests).

**Point 4 — copies au lieu de liens pour les données sauvegardables.** `_build_isolated_alchess_dir` (`nicsoft/tests/e2e/conftest.py`) sépare désormais `_REAL_DATA_ITEMS_EN_LIEN` (ECO, livres — volumineux, lecture seule, restent des liens symboliques) de `_REAL_DATA_ITEMS_A_COPIER` (`mes_lignes`, `mes_lignes.json`, `pgn_library`, `players.json` — copiés avec `shutil.copytree`/`copy2`, jamais liés). Un futur test e2e qui sauvegarderait n'écrit donc plus jamais dans les vrais fichiers d'Alain. Les ressources en lecture seule restantes (ECO/livres) ne sont PAS passées en lecture seule par `chmod` : `os.chmod` suit les liens symboliques sous Linux et modifierait les permissions du VRAI fichier cible, ce qui est exactement ce qu'il faut éviter — elles restent de simples liens, protection déjà suffisante tant qu'aucun code de sauvegarde ne les touche (vérifié).

**Point 5 — documentation.** `TESTS.md` : section « Isolation des données et de l'instance réelles » ajoutée, paragraphe `ALCHESS_DIR=~/NicLink` (obsolète depuis #326/#419, affirmait encore qu'une sauvegarde e2e écrirait dans les vrais fichiers) corrigé, précision que le crochet pre-push exécute bien `-m "not hardware"` (e2e inclus). `docs/contexte/architecture.md` : 2 lignes ajoutées (règle + pointeur). Le commentaire du crochet pre-push lui-même n'a pas été modifié : son fichier (`~/NicLink/.git/hooks/pre-push`, hors `core.hooksPath`) est hors du périmètre de ce worktree — ni lu ni modifié, voir rapport de clôture.

### Fichiers modifiés

- `nicsoft/tests/conftest.py` : filet `_popen_with_skip_board` étendu (`_is_alchess_server_launch`, `_fresh_isolated_alchess_dir`) ; nouvelle fixture `_isolate_config_and_puzzle_history` ; hooks `pytest_sessionstart`/`pytest_sessionfinish` + `_real_file_fingerprint_for_guard`/`_REAL_FILES_TO_GUARD`.
- `nicsoft/tests/e2e/conftest.py` : `_REAL_DATA_ITEMS` scindé en `_REAL_DATA_ITEMS_EN_LIEN`/`_REAL_DATA_ITEMS_A_COPIER` ; `_build_isolated_alchess_dir` copie désormais les éléments sauvegardables au lieu de les lier.
- `nicsoft/tests/test_issue419_real_data_isolation_guard.py` (nouveau) : tests du filet sous-processus, de l'isolation config/historique, et de la logique d'empreinte du garde final.
- `nicsoft/tests/e2e/test_issue419_e2e_isolation_guard.py` (nouveau) : tests de la copie (jamais lien) des éléments sauvegardables et du lien en lecture seule des ressources volumineuses.
- `TESTS.md`, `docs/contexte/architecture.md` : documentation à jour (voir point 5).

### Non-régression

Suite complète `pytest nicsoft/tests -m "not hardware"` (18 nouveaux tests ajoutés par cette issue : 15 dans `test_issue419_real_data_isolation_guard.py`, 3 dans `test_issue419_e2e_isolation_guard.py`) : exécutée 5 fois de suite pendant cette tâche, dont les deux dernières identiques — **1 failed, 2603 passed, 90 skipped, 1 deselected** à chaque fois. L'unique échec (`test_issue416_lichess_net_live_e2e.py::test_fenetre_ouverte_se_rafraichit_sans_se_refermer_ni_voler_le_focus`) est **préexistant, sans rapport avec cette issue** : reproduit à l'identique sur le code d'avant cette tâche (vérifié par `git stash`, rejoué isolément sans aucune modification), dans un fichier/une fonctionnalité (fenêtre réseau Lichess en direct) totalement étrangers au périmètre de #419 (qui ne touche que `nicsoft/tests/conftest.py`, `nicsoft/tests/e2e/conftest.py`, `TESTS.md`, `docs/contexte/architecture.md`). Non corrigé ici : hors périmètre (« ne rien changer au code de l'application »). Voir rapport de clôture pour le détail.
