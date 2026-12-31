# Changelog — Issue #552

## Mes puzzles — jouer les puzzles et compter les réussites et les ratés

**VERDICT : succès.**

Avant de commencer, vérifié que `master` contient bien la #551 (`52183c5`) — confirmé (`git merge-base --is-ancestor`).

### 1. Séance de jeu (`mes_puzzles_jouer.py`, `app_mes_puzzles_jouer.js`)

Nouveau module `core/game_manager_modes/mes_puzzles_jouer.py`, entièrement synchrone (aucun thread, aucun réseau, aucun moteur — même principe que le reste de « Mes puzzles »), jamais d'import de `nicsoft.web` (ARC-001). Bouton « ▶ Jouer » sur l'écran liste, avec les mêmes filtres adversaire/type/couleur que la liste. File de puzzles ordonnée par groupe (jamais joués, puis derniers ratés, puis le reste), mélangée À L'INTÉRIEUR de chaque groupe seulement (`_grouper_et_melanger`).

Un coup qui mate immédiatement est accepté comme réussite même hors de la ligne officielle de solution (`is_checkmate()` avant comparaison UCI). Un coup faux est repris (position inchangée) : Alain peut continuer à chercher. Le résultat (réussi/raté) est déterminé une seule fois par passage — au premier coup faux ou à la réussite — et figé ensuite (`outcome`) : continuer à chercher, ou « Recommencer », ne recompte jamais. « Indice » n'enregistre rien. « Voir la solution » n'enregistre un raté que si rien n'était encore enregistré. Avant la fin du puzzle, l'écran ne montre jamais solution/explication. Plateau réutilise `_VIRT_BOARDS` (nouvelle entrée `mp_play`), jamais de logique de clic dupliquée. Panneau de solution navigable copié du même motif que celui des puzzles Lichess.

« Copier pour Claude » (fin de puzzle) et « Copier le bilan » (fin de séance, même forme que le bilan Lichess #520) — presse-papiers, avec repli si la permission est refusée.

### 2. Comptage (`mes_puzzles_data.py`)

`ajouter_essai(puzzle_id, reussi, coup=None)` : ajoute `{date, reussi, coup}` au champ `essais` de l'entrée, écriture directe — **aucune sauvegarde datée à chaque essai** (contrairement à `modifier()`/`supprimer()`), conformément à la consigne. `essais` n'est pas dans `CHAMPS_MODIFIABLES` : modifier un puzzle conserve son historique d'essais. La liste affiche désormais un compteur réussi/raté par puzzle.

### 3. Mise en page, i18n

Deux nouveaux écrans (`#screen-mes-puzzles-jouer`, `#screen-mes-puzzles-jouer-bilan`), même disposition 3 colonnes que l'écran de puzzle Lichess (solution à gauche, échiquier au centre à la même taille que les autres écrans de jeu, reste à droite) — classes CSS dédiées (`.mpj-*`) partageant leurs règles avec les classes `.lichess-puzzle-*` existantes via sélecteur combiné, pour éviter toute collision de sélecteur Playwright en mode strict dans les tests e2e partagés, sans dupliquer le CSS. **Bug trouvé et corrigé** : le nouvel échiquier `#mpj-board` manquait dans la liste de sélecteurs `main.css` qui lui donne sa grille 8×8 et sa taille — sans cette règle, les 64 cases s'empilaient verticalement (~19 200px de haut), poussant tout le panneau hors de l'écran. ~37 nouvelles clés i18n ajoutées simultanément dans `fr.json`/`en.json`/`de.json` (vérifié par un script de parité — aucune clé manquante).

### 4. Tests

- `nicsoft/tests/test_issue552_mes_puzzles_jouer.py` (30 tests, unitaires) : garde-fou de façade (#518), aucune sauvegarde datée par essai, `modifier()` préserve `essais`, ordre de mélange, filtres de lancement, mat accepté hors solution, coup faux repris sans double comptage, indice sans comptage, « voir la solution » avant/après un raté déjà acquis, « recommencer »/« suivant »/« retour », bilan de séance.
- `nicsoft/tests/e2e/test_issue552_mes_puzzles_jouer_e2e.py` (29 tests, un import Playwright/une session Socket.IO dédiés à ce fichier, état de base restauré à la fin) : écran en cours sans solution visible, indice, coup faux repris, mat immédiat accepté, voir la solution puis recommencer, copier pour Claude, bilan + copier le bilan, retour avec/sans essai, et des tests de mesure d'écran (5 résolutions × fr/de) pour le puzzle terminé et le bilan.
- `nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py` : nouveau scénario `mes_puzzles_jouer` ajouté à `SCENARIOS`, comme demandé.
- **Deux bugs trouvés en exécutant la suite e2e COMPLÈTE** (jamais visibles en lançant un seul fichier isolé) :
  1. Le scénario `mes_puzzles` (#550/#551, préexistant) laissait le panneau d'import de l'écran liste ouvert (`_mpImportOuvert`, état JS local qui survit à la navigation entre écrans) sans jamais le refermer — mon nouveau scénario `mes_puzzles_jouer`, premier à réutiliser ce même bouton juste après, cliquait alors pour LE FERMER au lieu de l'ouvrir. Corrigé en refermant ce panneau à la fin du scénario `mes_puzzles` existant (restauration de l'état de base, même convention que le reste du fichier).
  2. Dans mon propre fichier de test #552, `_importer_puzzle` tolère un panneau d'import déjà ouvert (même raison) mais pouvait alors attendre sur un `#mes-puzzles-import-resultat` resté visible d'un import antérieur de la même session partagée, au lieu du vrai aller-retour serveur de l'import en cours — course observée une fois (29 échecs) sur une exécution complète de la suite e2e. Corrigé en réinitialisant explicitement ce panneau avant chaque import.
  3. `lichess_puzzle_summary` (préexistant, #520) échoue si `test_issue459_exercices_js_console_e2e.py` est lancé SEUL (permission presse-papiers jamais accordée avant lui dans ce cas) — confirmé comme une dépendance d'ordre PRÉEXISTANTE, sans lien avec cette issue : ce scénario passe dans la suite e2e complète (où un fichier antérieur accorde déjà la permission), vérifié deux fois.

### Résultats des 4 exécutions demandées

- `nicsoft/tests` hors e2e, `-n 8 --dist loadfile`, deux fois : **3737 passed, 106 skipped** (50,43 s), puis **3737 passed, 106 skipped** (50,95 s).
- `nicsoft/tests/e2e` seul, sans parallélisme, deux fois (après les deux corrections ci-dessus) : **947 passed, 1 skipped** (373,93 s), puis **947 passed, 1 skipped** (382,82 s).

### Mesures d'écran (captures dans `/tmp`, inspectées visuellement)

5 résolutions (1298×620, 1366×768, 1805×923, 1912×958, 2490×1290) × fr/de, pour l'écran « puzzle terminé » (contexte/explication longs) et le bilan de séance. Aux deux plus petites résolutions, le panneau de droite défile VERTICALEMENT EN INTERNE (`.pos-init-panel { overflow-y:auto }`, même motif déjà établi par #548 — jamais la page elle-même, qui ne défile jamais, dans aucune des 10 combinaisons) ; tous les boutons restent atteignables par ce défilement interne (vérifié). Aucun débordement horizontal dans aucune combinaison. Échiquier (`#mpj-board`) toujours intégralement dans la fenêtre. Capturé et vérifié dans les deux langues à chacune des 5 résolutions, pour les deux écrans.

### Simplifications assumées

- Pas de cas de test dédié à une promotion dans « Jouer » (le moteur de validation des coups est partagé avec le reste de l'app, déjà testé ailleurs) — **choix simple assumé**, aucun puzzle de test de cette issue n'en a besoin.
- Pas de nouvelle issue de suivi créée (consigne) — rien d'identifié qui en justifierait une : les deux bugs trouvés ci-dessus sont corrigés dans cette même tâche.
