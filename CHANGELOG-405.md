# Changelog — Issue #405

## Tests : stabilisation du test e2e de débordement des écrans (#398), instable sous charge

### Constat initial

`test_issue398_board_uniform_size_e2e.py::test_aucun_debordement_horizontal_ni_vertical` (paramétré par écran) échouait de façon intermittente dans la suite e2e complète, jamais en isolation — signalé sur des écrans différents selon le run (#screen-pos-init via #402 puis un hook de push du 06/12/2026, #screen-opening-explorer-play via #404).

### Reproduction

- Fichier seul, 3 exécutions : 13 passed à chaque fois (9,8–10,0 s) — jamais de reproduction en isolation, conforme au signalement.
- Suite complète (`-m "not hardware"`) sans charge, 1 exécution : 2268 passed, 89 skipped, 1 deselected (181,6 s) — pas de reproduction.
- Suite complète sous charge CPU ajoutée (4 processus `yes` sur 8 cœurs, load average ≈1,8–4,3, sans arrêter de process étranger) : 4 exécutions, dont 1 échec reproduit exactement le symptôme signalé — `test_aucun_debordement_horizontal_ni_vertical[_montrer_position_initiale-#screen-pos-init]` (sur le même run, un test e2e indépendant et déjà connu pour sa propre instabilité sous charge a aussi échoué : `test_issue309_lichess_l2a.py::test_partie_complete_jusqu_au_mat_sans_aucun_moteur`, non modifié ici — hors périmètre de #405, aucun lien avec le mécanisme établi ci-dessous).

### Cause établie (test, pas un défaut applicatif)

La page/session socket.io Playwright est **partagée par toute la suite e2e** (`conftest.py::page`, portée session). Ces tests affichent un écran en appelant directement les callbacks JS enregistrés sur `socket.listeners("app_state")` (`_declencher_evenement_socket_client`), sans passer par le VRAI serveur. Le handler réel d'`app_state` (`app.js`) masque INCONDITIONNELLEMENT tous les écrans sauf celui demandé par `data.state` — par construction, un second `app_state` reçu après coup écrase donc l'affichage simulé.

Or un test de jeu RÉEL antérieur (Lichess, exercices, labo...) peut laisser, à sa fin, un nettoyage asynchrone encore en cours côté serveur : `on_action` (`server.py`) traite `back_menu` immédiatement pour l'affichage (`set_app_state("menu")` synchrone), mais si l'état précédent était un état de partie actif (`_ACTIVE_GAME_STATES`), il met AUSSI l'action en file dans `action_queue` — le thread du mode actif (pédagogique, humain, labo, Lichess...) ne la traite que lorsqu'il ressort d'un calcul moteur ou d'une attente bloquante, et émet alors un second `app_state("menu")` réel, parfois bien après la fin de ce test antérieur. Sous charge CPU, ce délai s'allonge (contention GIL/scheduler), augmentant la probabilité que ce second évènement arrive pendant la vérification d'un écran simulé par un test e2e sans rapport (ici #398/#397), qui le masque alors juste avant/pendant `wait_for_selector` — d'où le délai de 5 s dépassé malgré un écran « trouvé » (présent dans le DOM, mais cache par ce second évènement).

Aucun défaut applicatif : le handler `app_state` se comporte exactement comme prévu (source de vérité unique de l'écran affiché) — c'est la simulation côté test qui est vulnérable à un second évènement réel sur le même canal.

### Correctif (tests et utilitaires uniquement)

`test_issue398_board_uniform_size_e2e.py` et `test_issue397_responsive_scaling_e2e.py` (structurellement identiques — #398 est une retouche directe de #397, mêmes écrans, même motif script-puis-attente-de-visibilité, même page/session partagée) :

- `_geler_app_state_reseau(page)` / `_degeler_app_state_reseau(page)` (nouveaux, idempotents) : gèlent/dégèlent la réception des VRAIS évènements `app_state` réseau en remplaçant temporairement les listeners `socket.on("app_state", ...)` par un filtre qui n'accepte que les évènements marqués `__test_synthetic` (voir ci-dessous) — un évènement réseau réel reçu pendant le gel est ignoré plutôt que de changer d'écran pendant la vérification.
- `_declencher_evenement_socket_client` : pour l'évènement `"app_state"` (seul canal qui bascule l'écran affiché), gèle d'abord via `_geler_app_state_reseau`, puis marque la charge utile `__test_synthetic: true` pour qu'elle passe malgré le gel.
- `_retour_menu` : dégèle d'abord (`_degeler_app_state_reseau`) avant d'envoyer le VRAI `back_menu` et d'attendre sa confirmation réseau — restaure l'état de base avant chaque nouvel écran, sans jamais avaler la propre confirmation du test.
- Fixture `_viewport_restaure` : filet de sécurité — dégèle systématiquement à la finalisation (même si le corps du test a levé avant son `_retour_menu()` final), pour ne jamais laisser le gel actif pour le test suivant (page/session partagée).

Aucun délai fixe ajouté ni allongé : le correctif attend l'état attendu (gel/dégel autour de la fenêtre de vérification) plutôt que d'ajouter du temps.

Autres fichiers e2e utilisant le même procédé de simulation (`_declencher_evenement_socket_client`/`socket.listeners(event)`, ~35 fichiers, essentiellement Lichess/puzzle) non modifiés : ils ne montrent pas le même motif (écran affiché par script puis vérifié après une boucle multi-résolutions sans resynchronisation réelle intermédiaire) et ne sont pas à l'origine du signalement — correctif volontairement limité à #397/#398 pour éviter une réécriture large.

### Tests (avant/après)

- Avant : voir reproduction ci-dessus (1 échec sur 4 exécutions de la suite complète sous charge).
- Après correctif, sous la même charge CPU (4 processus `yes`, load average ≈1,3–4,2) :
  - `test_issue397_responsive_scaling_e2e.py` + `test_issue398_board_uniform_size_e2e.py` seuls, 3 exécutions : 20 passed à chaque fois (18–23 s).
  - Suite complète (`-m "not hardware"`) sous charge, **3 exécutions consécutives vertes** : 2268 passed, 89 skipped, 1 deselected à chaque fois (280–290 s) — même décompte qu'avant ce correctif.
- Processus de charge (`yes`, PID relevés au lancement) arrêtés individuellement par leur PID exact en fin de tâche ; aucun processus pytest ni serveur AlChess restant.

`docs/contexte/interface.md` non modifié : aucune règle de dimensionnement/disposition n'en ressort (le fichier est scopé aux règles CSS rem/vw/vh/`--bd-size`, pas à l'infrastructure de test) ; la règle réutilisable (gel/dégel d'`app_state` simulé sur page/session e2e partagée) est documentée ci-dessus et dans les docstrings des deux fichiers de test modifiés.
