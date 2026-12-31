# Changelog — Issue #553

## Tests — serveurs de test sur des ports réservés, loin de celui d'Alain

**VERDICT : succès.**

### Contexte

Un serveur AlChess lancé par les tests cherchait son port par `_find_free_port(5000)` (premier port libre à partir de 5000) — exactement la même plage qu'un AlChess réel. Si rien n'écoutait encore sur 5000 (ex. serveur réel d'Alain fermé entre-temps, onglet resté ouvert), le serveur de test prenait ce port et l'onglet s'y reconnectait tout seul, affichant les écrans parcourus par les tests.

### Correctif

- `nicsoft/web/alchess.py::main()` lit désormais `ALCHESS_TEST_PORT_BASE` (variable d'environnement) pour choisir le `start` passé à `_find_free_port` — absente (lancement normal d'AlChess), `start` reste **5000**, strictement inchangé. `_find_free_port` elle-même est corrigée pour chercher dans une plage de 100 ports **relative à `start`** (la borne haute était fixée à 5100 en dur : avec un `start` élevé, la boucle ne s'exécutait jamais et un port déjà occupé pouvait être renvoyé tel quel).
- Chaque test qui lance un vrai `python -m nicsoft.web` pose explicitement `ALCHESS_TEST_PORT_BASE` (plage réservée `23000+`, constante `TEST_PORT_BASE` dans `nicsoft/tests/e2e/conftest.py`) : `server_url` (fixture e2e, utilisée par toute la suite e2e), `test_issue312_server_startup.py`, `test_issue320_single_instance.py` (les deux sous-processus du scénario #324), `test_issue369_startup_js_guard.py` (fixture `serveur_dedie`), `test_issue494_shutdown_sigterm_e2e.py`.
- Filet de sécurité centralisé, même mécanisme que `ALCHESS_DIR`/`ALCHESS_SKIP_SINGLE_INSTANCE` (#419) : `nicsoft/tests/conftest.py::_popen_with_skip_board` pose par défaut `ALCHESS_TEST_PORT_BASE=23000` pour tout sous-processus qui lance `nicsoft.web`, si le test ne l'a pas déjà posé lui-même — protège un futur test qui l'oublierait, sans jamais pouvoir écraser une valeur déjà choisie explicitement.
- Deux suites en parallèle restent possibles dans cette même plage réservée : `_find_free_port` cherche toujours le premier port encore libre, chaque lancement prend donc un port différent.

### Garde ajoutée

`nicsoft/tests/test_issue553_test_port_range.py` :
- `_find_free_port` : valeur par défaut toujours 5000 (lancement normal inchangé) ; recherche correcte d'un port libre dans une plage haute (régression de la borne 5100 fixe).
- `_popen_with_skip_board` : injecte bien `ALCHESS_TEST_PORT_BASE` (hors plage 5000-5099) pour un lancement serveur sans le poser lui-même, respecte une valeur déjà posée par le test, ignore un sous-processus non-serveur.
- Garde statique : scanne tous les fichiers de `nicsoft/tests/` et échoue si l'un d'eux lance `subprocess.Popen([..., "nicsoft.web"])` sans jamais citer `ALCHESS_TEST_PORT_BASE` — couvre la demande « vérifier qu'aucun autre chemin de test ne démarre un serveur sur 5000 ».

### Fichier de contexte

`docs/contexte/architecture.md` : nouvelle ligne sur le choix du port de démarrage (`ALCHESS_TEST_PORT_BASE`, `_find_free_port`, garde #553).

### Suite complète (hors matériel, priorité basse, `~/NicLink/venv/bin/python`), lancée DEUX fois

| Passage | `nicsoft/tests` (hors e2e), `-n 8 --dist loadfile` | `nicsoft/tests/e2e`, sans parallèle |
|---|---|---|
| 1 | 3707 passed, 105 skipped, **1 failed** (voir ci-dessous, flaky préexistant) — 50,43s | 917 passed, 1 skipped — 352,36s |
| 2 | 3708 passed, 105 skipped, 0 failed — 51,07s | 917 passed, 1 skipped — 352,33s |

**Échec du passage 1 (`nicsoft/tests`), disparu au passage 2 — flaky préexistant, sans rapport avec cette issue** (minuterie de bip sous charge parallèle, aucun port ni aucune isolation de test en jeu) :

```
_________ test_mat_delivre_par_l_utilisateur_lui_meme_triple_bip_aussi _________
[gw7] linux -- Python 3.12.3 /home/alain/NicLink/venv/bin/python

    def test_mat_delivre_par_l_utilisateur_lui_meme_triple_bip_aussi(isolated_config, monkeypatch):
        board = _AlertBoard()
        game, client, events, states, _ = _make_game(monkeypatch, nl_inst=board)
        _started(game, "white")
        game._apply_game_state({"status": "mate", "moves": "e2e4", "winner": "white"})
        game._finalize()
        assert game.opponent_caused_end is False
        assert board.all_leds_calls == []
        _wait_triple_beep()
>       assert board.beep_count == 3
E       assert 2 == 3
E        +  where 2 = <nicsoft.tests.test_issue331_lichess_opponent_alerts._AlertBoard object at 0x771530d139b0>.beep_count

nicsoft/tests/test_issue416_lichess_net_live_and_beep.py:312: AssertionError
1 failed, 3707 passed, 105 skipped in 50.43s
```

Aucun processus serveur AlChess laissé actif après les deux passages (vérifié par `ps aux`).
