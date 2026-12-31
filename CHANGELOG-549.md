# Changelog — Issue #549

## Puzzles — solution présentée comme une feuille de partie

**VERDICT : succès.**

Avant de commencer, vérifié que `master` contient bien la #548 (`f4f08bb Puzzles — solution et résultats de la séance à gauche de l'échiquier (#548)`, suivi du merge CHANGELOG automatique) — confirmé, travail entamé normalement.

1. **Carte "Solution"** (`#lichess-puzzle-solution-nav`, `index.html`) : devient une `.card` à part entière (même style que "Résultats de la séance" — fond, bordure, titre `h2.card-title-lg`), avec les boutons de navigation et la liste à l'intérieur.
2. **Liste en feuille de partie** (`.lichess-puzzle-solution-nav-list`, `main.css` + `_lichessPuzzleBuildSolutionNavList`, `app_lichess_puzzles.js`) : remplace le flux d'une seule ligne (#547) par une grille CSS à 3 colonnes (numéro / Blancs / Noirs), un numéro de coup par ligne. Quand la solution commence par les Noirs, la case Blancs de la 1ère ligne affiche "…" (`.lichess-puzzle-solution-blank`, jamais cliquable). Texte agrandi (`1rem` contre `0.85rem`) et padding par cellule doublé ("plus aéré"). La mise en évidence du coup courant cible désormais une cellule (`.lichess-puzzle-solution-move.selected`), jamais une ligne entière.
3. **Position à l'affichage de la solution, selon l'issue du problème** (`puzzle_game.py::_announce_solution_known` + `app_lichess_puzzles.js::socket.on("lichess_puzzle_solution_list")`) :
   - Le serveur transmet désormais `win` (`self.outcome == "solved"`, figé au moment de l'appel — jamais recalculé après) dans le payload `lichess_puzzle_solution_list`.
   - Problème **résolu** (du premier coup, jamais raté) : la navigation s'ouvre sur le **dernier coup** de la solution, mis en évidence dans la liste ; Début/Reculer restent actifs pour remonter jusqu'au début.
   - Problème **raté** (y compris après "Voir la solution", ou résolu ensuite à l'entraînement — `self.outcome` reste "failed" pour toujours dans ce cas) : la navigation s'ouvre sur la **position de départ**, comme avant cette issue (#547), pour parcourir toute la solution.
   - **Choix retenu face à un doute** : pour un problème résolu via un mat alternatif (hors solution officielle, voir #354/#546), "dernier coup du problème" désigne le dernier coup de la liste officielle transmise (elle ne contient jamais le mat alternatif réellement joué, limitation déjà documentée par #546) — pas un index recalculé depuis `solved_index`, qui aurait pu pointer vers un coup officiel différent de celui réellement joué. Le plus simple, cohérent avec le reste du mécanisme de navigation ("ne fait que montrer").
4. **Position stable si la solution est reçue 2 fois pour le même problème** : le client compare les coups UCI de la liste reçue à ceux déjà chargés (`socket.on("lichess_puzzle_solution_list")`) — si identiques, `_puzzleSolutionNavIdx` n'est jamais réinitialisé, même si Alain est déjà en train de naviguer. Défensif : le serveur ne transmet cette liste qu'une seule fois par problème (`_solution_known_sent`, inchangé), mais rien ne doit en dépendre côté navigateur.
5. **Inchangé** (vérifié par les tests existants adaptés, voir plus bas) : navigation (Début/Reculer/Avancer/Fin + flèches clavier), clic sur un coup, notation des coups (SAN officiel), moment d'affichage (fair-play, jamais avant la fin du problème).

**Taille de liste** : `max-height` portée de `7.5rem` (#547) à `14.25rem` — nécessaire pour qu'une solution de 12 demi-coups (6 lignes) tienne entièrement sans défiler à 1298×620/1366×768 avec le texte agrandi ; mesuré empiriquement (Playwright, voir mesures ci-dessous), les résolutions plus hautes en ayant besoin de moins.

**Mesures d'écran réelles** (Playwright, serveur isolé `ALCHESS_SKIP_BOARD=1`/`ALCHESS_NO_BROWSER=1`, PID exact, page/session socket.io unique par test) aux 5 résolutions demandées (1298×620, 1366×768, 1805×923, 1912×958, 2490×1290) × fr/de, puzzle en cours (`test_issue547_puzzle_solution_lisible_e2e.py`) et puzzle terminé avec 15 thèmes (`test_issue548_puzzle_left_column_e2e.py`), captures dans `/tmp/alchess_issue547_mesure_<L>x<H>_<langue>.png` et `/tmp/alchess_issue548_mesure_<L>x<H>_<langue>.png` :
- Solution de 12 demi-coups (6 lignes) entièrement visible sans défiler aux 10 combinaisons, carte "Résultats de la séance" visible en dessous, sans défilement de la page ni du panneau de droite.
- Aucun débordement horizontal aux 10 combinaisons, en fr et en de (captures regardées pour les deux langues — libellés allemands plus longs, notamment "Lösung" et les thèmes du problème, sans débordement).
- Capture manuelle supplémentaire (non committée, supprimée après vérification) d'un problème **résolu** à 1298×620 : dernier coup "Bb5" mis en évidence en rouge dans la liste, Début/Reculer actifs, Avancer/Fin grisés — conforme à la demande.

**Tests** :
- `nicsoft/tests/e2e/test_issue547_puzzle_solution_lisible_e2e.py` : numérotation adaptée à la nouvelle structure (cellules `.lichess-puzzle-solution-num`/`.lichess-puzzle-solution-move`/`.lichess-puzzle-solution-blank` plutôt que des `<li>` à texte concaténé) ; `test_navigation_ouvre_au_debut_aussi_apres_un_probleme_resolu` renommé et réécrit en `test_navigation_ouvre_sur_le_dernier_coup_quand_le_probleme_est_resolu` (nouveau comportement) ; nouveau test `test_reception_repetee_de_la_meme_solution_ne_fait_pas_sauter_la_position` (point 4 ci-dessus) ; le cas raté (`test_navigation_ouvre_au_debut_quand_le_probleme_est_rate`, renommé) reste vert sans changement de comportement.
- `nicsoft/tests/e2e/test_issue546_puzzle_continue_after_fail_e2e.py` et `nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py` (scénario `lichess_puzzle_solution_nav`) : sélecteurs `li`/`li.selected` remplacés par les nouvelles classes de cellule. Aucun nouvel état d'écran introduit par cette issue (restylage d'un bloc déjà existant) — `SCENARIOS` de `test_issue459` inchangé.
- `nicsoft/tests/e2e/test_issue548_puzzle_left_column_e2e.py` : deux sélecteurs `.lichess-puzzle-col-left .card h2` rendus ambigus par la nouvelle carte Solution (2 `h2` dans la colonne) — précisés en `.lichess-puzzle-col-left .card:has(#lichess-puzzle-series-strip) h2` pour cibler sans équivoque la carte "Résultats".
- `nicsoft/tests/test_issue546_puzzle_continue_after_fail.py` : assertions ajoutées sur le nouveau champ `win` de `lichess_puzzle_solution_list` (résolu du premier coup -> `True`, raté/mat alternatif/"Voir la solution" -> `False`).
- `docs/contexte/lichess.md` : paragraphe #547 corrigé (l'ouverture "toujours au début" n'est plus vraie, remplacée par le comportement #549) ; nouveau paragraphe #549 (état réel : carte, grille 3 colonnes, `win`, non-réinitialisation sur réception répétée). Entrée ajoutée à l'index existant (le domaine `lichess.md` était déjà référencé dans `CONTEXTE.md`, pas de nouvelle ligne d'index nécessaire).
- `docs/contexte/interface.md` : nouvelle puce décrivant la grille CSS et la hauteur de liste recalculée.
- `CONTEXTE.md` : non touché (déjà à sa limite de 3700 caractères, et explicitement exclu par la tâche).

**Suite complète** (hors matériel, priorité basse, `~/NicLink/venv/bin/python`), lancée deux fois :
- Groupe 1 — `nicsoft/tests` sans e2e, `-n 8 --dist loadfile` : **3604 passed, 100 skipped** les deux fois (identique).
- Groupe 2 — `nicsoft/tests/e2e` seul, sans parallélisme : **916 passed, 1 skipped** les deux fois (identique).
- Aucun échec dans ces 4 exécutions.

**Point annexe découvert en cours de travail, non lié à cette issue** : `test_issue459_exercices_js_console_e2e.py::test_ecran_sans_erreur_js_console[lichess_puzzle_summary]` échoue de façon déterministe si on le lance SEUL (`NotAllowedError: Failed to execute 'writeText' on 'Clipboard': Write permission denied.`, sur `page.evaluate("() => navigator.clipboard.writeText('')")`, ligne `_open_lichess_puzzle_summary_onglets`) mais passe normalement dans la suite complète (l'autorisation presse-papiers posée par un test antérieur du même fichier, sur le contexte navigateur partagé, profite apparemment aux suivants). Confirmé reproductible à l'identique sur l'arbre AVANT les modifications de cette issue (`git stash` temporaire, jamais poussé) — comportement préexistant, sans rapport avec #549, non corrigé ici (hors périmètre).

**py_compile** : `nicsoft/modes/lichess/puzzle_game.py` — OK. JS vérifié par `node --check nicsoft/web/static/app_lichess_puzzles.js` (Node système déjà présent, v18.19.1, rien installé) — OK.

Push : aucun (comme toujours en session CCL).
