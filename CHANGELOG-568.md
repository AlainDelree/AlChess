# Changelog — Issue #568

## Tests — fiabiliser les tests instables sous charge (`-n 8`)

**VERDICT : succès.**

### Contexte

Plusieurs tests échouaient au hasard sous `-n 8` puis passaient seuls, sans lien apparent entre eux. Quatre causes distinctes identifiées.

### Causes et correctifs

1. **`test_tirage_echec_stockfish_sans_reglages_actifs` / `test_titre_suit_aussi_nulle_vers_gagnante`** (`test_issue508_finale_tirage.py`) — sans `ALCHESS_FINALES_FAKE_ENGINE=1`, `_build_tirage_engine()` lançait un VRAI Stockfish (présent sur ce poste) avant même d'atteindre le `generer_position` monkeypatché, lent et instable sous charge et contraire à la consigne « aucun vrai moteur dans les tests ». Garde ajoutée, comme les tests stockfish voisins.

2. **`test_autre_position_coup_joue_pendant_le_dernier_essai_partie_preservee`** (et son jumeau `test_autre_position_annulee_par_un_coup_reste_silencieuse`) — **vrai défaut du programme** : quand un coup joué pendant la recherche de « Autre position » la rend périmée (`coup_joue_pendant_recherche`), `_lancer_tirage_autre` (finales.py) remettait `tirage_en_cours` à `False` mais n'envoyait plus aucun `finale_etat` — l'écran restait donc figé sur « Tirage en cours… » indéfiniment côté Alain. Le test compensait avec un délai fixe (`time.sleep(0.3)`) pour laisser le calcul tardif finir, trop court sous charge. Correctif : un `finale_etat` est désormais envoyé avec `tirage_en_cours: False` dans ce cas (silencieux, aucun message d'erreur) ; le test attend ce fait observable au lieu du délai fixe.

3. **`test_reprendre_le_seul_coup_joue_supprime_le_fichier` / `test_reprendre_un_coup_parmi_d_autres_reecrit_un_fichier_raccourci`** (`test_issue528_finale_enregistrement_wiring.py`) — `finale_reprendre_coup` est ignoré EN SILENCE tant que `en_reflexion` est posé (comportement voulu, #482) ; les tests envoyaient cette action sans attendre la fin de la réflexion de l'adversaire, perdue sans retour possible si la fenêtre de réflexion débordait sous charge. Corrigé en attendant `reflexion == False` avant d'envoyer l'action (comme le test le faisait déjà pour le coup précédent).

   Cause plus profonde trouvée en creusant : même une fois cette course gagnée, le fil `finale_actions_watcher` d'une session terminée pouvait continuer à lire la file d'actions GLOBALE au-delà de la fenêtre de grâce existante (1 s + 4 s, issue #540) sous forte charge CPU — confirmé avec l'outil de diagnostic déjà présent (`ALCHESS_TRACE_BACKEND`), qui a montré des fils `finale_actions_watcher`/`finale_session` survivant après la fin du test qui les avait lancés, y compris sous simple `-n 8` sans charge artificielle. `_run_finale` abandonnait alors silencieusement (juste un avertissement journalisé) sans jamais attendre la fin réelle — l'ancien fil pouvait voler une action destinée à la session SUIVANTE (lignée #534/#537/#538/#540). Correctif : au-delà de la fenêtre de grâce, `_run_finale` attend désormais la fin RÉELLE de `finale_actions_watcher` (`watcher.join()` sans borne) plutôt que d'abandonner — ce fil ne bloque jamais (sa seule attente interne est un `get_action(timeout=0.3)`, et `back_requested` est déjà posé), donc cette attente se résorbe toujours.

4. **`test_timeout_deconnexion_envoie_sigterm_pas_os_exit`** (`test_issue337_disconnect_shutdown_signal.py`) — reproduit de façon déterministe (sans charge) : `test_issue507_finale_part_a.py` appelle le vrai `server.on_connect()` sans jamais décrémenter `_connected_pages`, et la fixture de ce fichier ne remettait l'état à zéro qu'APRÈS chaque test, jamais avant. Si ce fichier tournait juste avant dans le même worker pytest-xdist, `_connected_pages` restait positif : `on_disconnect()` rendait la main avant de créer un nouveau minuteur, resté `None` au moment même où le test le lisait (`AttributeError`). Correctif : la fixture remet l'état à zéro aussi AVANT chaque test (même principe que `test_issue483_disconnect_close_timer.py`).

### Vérification

Les 4 fichiers visés, relancés en boucle sous charge CPU artificielle (4 processus bornés dans le temps, pinnés sur la moitié des cœurs) : échecs systématiques avant (4 à 6 échecs sur 6 itérations, selon exactement les tests cités dans l'issue) ; 0 échec après, sur plusieurs boucles. Suite complète hors e2e (`nicsoft/tests -m "not slow and not hardware" -n 8 --dist loadfile`) : 2 passages propres (aucun échec dans les fichiers visés ; deux échecs préexistants et sans rapport dans `test_rodent.py`/`test_issue309_lichess_l2a.py`, hors périmètre de cette issue).

### Limite connue, hors périmètre de cette issue

En creusant davantage que demandé (fichiers `*finale*.py` au complet, en boucle), quelques échecs isolés supplémentaires sont apparus ailleurs dans la même lignée #534/#537/#538/#540 (fils d'arrière-plan d'autres écrans de Finales, hors des 4 tests nommés) — le correctif du point 3 réduit nettement leur fréquence sans les éliminer totalement sous charge extrême. Un futur ticket dédié pourrait généraliser l'attente bornée-puis-sans-limite à tous les fils d'arrière-plan de `finales.py`, ou sortir le backend/la file d'actions du global partagé entre tests.
