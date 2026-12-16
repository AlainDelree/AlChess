# Changelog — Issue #427

## Tests : stabiliser test_issue309 (partie jusqu'au mat) sous charge

### Cause réelle

`test_issue309_lichess_l2a.py::test_partie_complete_jusqu_au_mat_sans_aucun_moteur`
utilise déjà une attente par condition à budget borné (`_attendre()`, posée par
#373) pour chaque étape de la simulation physique — jamais un `time.sleep(N)`
suivi d'une vérification. Reproduit en isolation sous charge CPU artificielle
(8 processus de calcul saturant les 8 cœurs + `nice -n 19` sur pytest) : le
test a échoué 1 fois sur 10 à la même ligne que l'issue (646, « le jeu n'a
jamais appliqué le coup IA 'b8c6' »), avec une durée mesurée de 17.55s contre
~2.0-2.5s en temps normal — la condition attendue était correcte et aurait
fini par devenir vraie (aucun blocage réel), seulement retardée par
l'ordonnancement des fils sous charge machine. Ce n'est donc ni une condition
de course dans le test, ni un comportement réel défaillant du code Lichess :
seul le budget d'abandon (5.0s par étape, 15.0s au total) était trop juste
pour la charge visée par l'issue (exécution à priorité CPU basse).

Défaut distinct, réel, trouvé en relisant le test : dans le scénario de
victoire (mat), aucune ligne `None` n'est jamais poussée dans `stream_queue`
— le fil `_stream_reader_loop` (démarré par `LichessGame.start()`/`run()`)
reste donc bloqué indéfiniment sur `stream_queue.get()` après chaque
exécution réussie du test, au lieu de se terminer. Bloqué (jamais en boucle
active), il ne consomme pas le GIL, mais c'est un thread daemon qui fuit —
contraire à la convention déjà documentée du projet (« un thread survivant
fausse le lancement suivant », `docs/contexte/architecture.md`). Vérifié par
mesure directe (`threading.active_count()` avant/après le test).

### Correctif

`nicsoft/tests/test_issue309_lichess_l2a.py` :
- `_attendre()` : budget par étape relevé 5.0 → 10.0s (raisonnable au vu de
  l'écart mesuré 17.55s/2.0s, message d'échec inchangé — toujours le nom
  exact du coup/de l'état manquant, aucun masquage d'un vrai blocage).
- Budget total du thread de jeu relevé 15.0 → 25.0s, budget de récupération
  (sortie forcée) 5.0 → 8.0s.
- `stream_queue.put(None)` ajouté en fin de test (même geste que
  `test_issue323_lichess_resume.py`) pour que le fil `_stream_reader_loop` se
  termine réellement au lieu de rester bloqué.

### Mesures (test_issue309, sous charge : 8 cœurs saturés + `nice -n 19`)

| | avant | après |
|---|---|---|
| 10 exécutions | 1 échec / 10 (17.55s) | 0 échec / 10 |
| 10 exécutions (2e série) | — | 0 échec / 10 |

### test_issue366_regrisage_echiquier_e2e.py / test_issue412_lichess_net_indicator_e2e.py

Relecture : aucun `time.sleep`/délai fixe dans ces deux fichiers — toutes les
attentes y sont déjà par condition (`page.wait_for_selector`/
`wait_for_function`, ou invocation JS synchrone suivie d'une lecture directe
du DOM, sans aller-retour réseau). 10 exécutions de chacun sous la même
charge artificielle : 0 échec / 10 dans les deux cas. Les instabilités
ponctuelles historiques (#415, #419) n'ont pas été reproduites ; elles sont
plus probablement dues à un aléa d'infrastructure (navigateur/serveur réel
sous contention bien plus lourde que la charge CPU synthétique utilisée ici,
ex. tout le reste de la suite + Playwright) qu'à un défaut de ces deux
fichiers de test — aucune ligne à corriger, aucun test désélectionné.

### Autres attentes à délai fixe relevées (non corrigées, hors des 3 tests ci-dessus)

- `test_issue328_lichess_seek_recovery.py:125` — `time.sleep(0.2)` pour
  laisser un autre fil « se rebloquer sur la ligne suivante » avant
  `close()` : la plus fragile, aucune marge de charge.
- `test_issue349_lichess_rating_cadence.py:261,270,303` — `time.sleep(0.3)`/
  `0.2)` sans justification de marge.
- `test_issue307_lichess_l1.py:715,719` et `test_issue344_lichess_rated.py:343`
  et `test_issue390_puzzle_player_rating.py:149` — délais fixes courts
  (0.05-0.3s) du même type.
- Non retenus (déjà documentés comme marge volontaire ou course bénigne par
  leurs propres commentaires) : `test_issue392_point1`/`test_issue395_point1`/
  `test_issue416_lichess_net_live_and_beep.py` (délai ≫ borne connue testée),
  `test_issue387_lichess_puzzle_session.py`/`test_issue409_puzzle_chain.py`
  (« course bénigne », déjà signalée).

### Vérification

Suite `-m "not hardware"` (toute la suite, e2e inclus) : verte deux fois de
suite, 2743 passés / 90 ignorés / 1 désélectionné à chaque fois (~4m45s),
sans charge artificielle.

### Documentation

`docs/contexte/architecture.md` : règle ajoutée (section tests) — jamais de
`time.sleep(N)` fixe suivi d'une vérification pour un état produit par un
autre fil, toujours une boucle de condition à budget borné. `CONTEXTE.md`
non modifié (déjà à 3684/3700 caractères).

py_compile OK sur `nicsoft/tests/test_issue309_lichess_l2a.py` (seul fichier
Python modifié).
