# Changelog — Issue #446

## Drill sans échiquier : SystemExit non intercepté (Drill/Exercice, Labo, bouton "Connecter")

### Cause exacte

`NicLinkManager.__init__` (`nicsoft/niclink/driver.py`) lève `SystemExit("board
connection error.")` — pas une `Exception` normale, `SystemExit` hérite de
`BaseException` — quand la connexion physique échoue. C'est un signal de contrôle de
flux délibéré (voir `docs/contexte/architecture.md`), déjà intercepté par un
`except SystemExit` dédié dans `pedagogique.py`, `humain.py`, `lichess.py`,
`alchess.py` et `explorer.py` (ce dernier retombant même automatiquement en virtuel,
issue #400).

Trois endroits ne l'interceptaient qu'avec un `except Exception` générique, qui
**n'attrape pas** `SystemExit` :

- `core/game_manager_modes/exercices.py::_run_exercice`/`_run_drill` — chemin direct
  du bug signalé (Drill **et** exercice sur une ligne seule/catalogue, même fonction,
  même `except`). Quand `get_virtual_mode()` renvoie `False` au moment où le lanceur
  construit l'échiquier (ex. plateau débranché après l'entrée dans Exercices, ou
  fenêtre de course entre le bandeau « Sans échiquier » côté page et le drapeau
  serveur), `create_board(virtual=False, ...)` lève ce `SystemExit`, qui traverse le
  `except Exception` sans être attrapé : le fil daemon meurt en silence (le `finally`
  s'exécute bien, mais sans aucun `send_event` — d'où "rien ne se passe dans la page").
  **#442 et #443 n'ont rien changé à ce chemin** (statistiques et tirage pondéré
  seulement, vérifié par relecture des deux diffs) — le défaut est antérieur,
  présent depuis l'extraction de ce lanceur (#278).
- `core/game_manager_modes/labo.py::_poll_board_fen_labo` (poll FEN physique du
  laboratoire).
- `web/server.py::_reconnect_board` (bouton "Connecter").

Note : l'audit #445 (inventaire des retours menu silencieux) avait classé
`_run_exercice`/`_run_drill` comme "Expliqué (message pas toujours exact)" — imprécis :
le message existant (`board_error`, "Échiquier non détecté.") n'est en réalité **jamais
affiché** pour ce cas précis (`SystemExit`), puisqu'il ne traverse pas le `except
Exception` qui l'envoie.

### Correctifs

- `exercices.py` (`_run_exercice`, `_run_drill`) : même garde que
  `explorer.py::explorer_load()` (#400) — `create_board(virtual=virtual_mode, ...)`
  est tenté, et sur `(Exception, SystemExit)` retombe automatiquement et
  silencieusement sur `create_board(virtual=True, ...)`. Le Drill/exercice démarre
  alors normalement en virtuel, que `virtual_mode` ait été correctement positionné ou
  non — jamais plus de `SystemExit` qui s'échappe du fil.
- `labo.py::_poll_board_fen_labo` : `except SystemExit` ajouté (même journalisation
  que la branche `except Exception` existante) — pas de repli virtuel ici (fonction
  appelée uniquement quand le physique est explicitement demandé) ; `nl` reste `None`,
  ce qui laisse `labo_session.py::_run_labo_session()` détecter l'absence après son
  délai d'attente et afficher lui-même `board_error` + retour menu (mécanisme déjà en
  place, non modifié).
- `server.py::_reconnect_board` : `except SystemExit` ajouté, même comportement que la
  branche `except Exception` existante (`send_event("board_error", ...)`).

### Non modifié (vérifié conforme)

- `lichess.py` (`_open_board_with_retry` et ses appelants) : déjà correct.
- `alchess.py` (`_check_board_at_startup`, `_read_physical_fen_once`) : déjà correct.
- "Recommencer"/"Continuer avec Stockfish"/ligne suivante d'un Drill : aucun nouvel
  appel à `create_board` (réutilisent le `nl_inst` déjà connecté de la session en
  cours) — non concernés par ce défaut.

### Tests

`nicsoft/tests/test_issue446_board_connection_survie.py` — aucun accès USB réel,
`create_board` toujours remplacé par un double qui simule l'échec par `SystemExit` :
Drill et exercice ligne seule/catalogue sans échiquier (bascule virtuelle, pas de
toast d'erreur, session menée à son terme) ; poll Labo et bouton "Connecter" (aucune
exception ne s'échappe, message affiché le cas échéant).
