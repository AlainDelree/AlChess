# Changelog — Issue #567

## Dépendances — mise à jour une par une de requirements.txt

**VERDICT : succès partiel (6 mises à jour acceptées, 1 abandonnée).**

### Contexte

Audit du commit 3dbeceb (EXP-001) : 7 dépendances de `requirements.txt` en retard, sans vulnérabilité connue. Mise à jour une par une, tests après chacune, dans un environnement temporaire (jamais `~/NicLink/venv`).

### Mises à jour acceptées

| Paquet | Avant | Après |
|---|---|---|
| setuptools | 84.1.0 | 84.2.1 |
| numpy | 2.5.4 | 2.6.0 |
| chess | 1.10.0 | 1.11.2 |
| wheel | 0.46.2 | 0.48.0 |
| hidapi | 0.15.0 | 0.16.0 |
| Flask-SocketIO | 5.6.1 | 5.7.3 |
| python-socketio | 5.16.2 | 5.20.0 |

`Flask` (3.1.3) et `Werkzeug` (3.1.9) étaient déjà à la dernière version stable — inchangés.

Chaque mise à jour a été testée seule (suite complète hors e2e, `-n 8 --dist loadfile`) avant de passer à la suivante ; toutes les versions retenues existent en wheel Windows (vérifié sur PyPI, cp312-win_amd64 ou équivalent) ou sont pur Python (chess, setuptools, wheel, Flask-SocketIO, python-socketio) donc compatibles sans compilation.

### Mise à jour abandonnée : `chess` 2.x

La dernière version stable de `chess` (python-chess) est 2.1.0, mais passer de 1.10.0 à 2.0.0/2.1.0 casse `GameNode.comment` (devenu `GameNode.comments`, une liste) — utilisé en lecture/écriture dans au moins 9 fichiers (`finale_demos.py`, `finale_pgn_import.py`, `finale_demo_add.py`, `retranscription.py`, `pedagogique.py`, `puzzles_import.py`, `human.py`, `import_lignes.py`, `pgn_manager.py`) — et change le comportement de `.clock()`. Essai réel : 156 tests en échec + 23 erreurs sur la suite hors e2e. Adapter ces 9 fichiers dépasse le cadre d'une mise à jour de dépendance.

Choix retenu : `chess==1.11.2`, dernière version *dans la ligne 1.x* (entre 1.10.0 et 2.0.0 se trouvent aussi 1.11.0 et 1.11.1) — aucune rupture constatée (suite complète verte, y compris un sous-ensemble e2e PGN/finales/retranscription ciblé), tout en bénéficiant des correctifs accumulés depuis 1.10.0 (2023). Garder 1.10.0 tel quel aurait été plus prudent mais moins conforme à l'esprit de la tâche ("dernière version stable") ; 1.11.2 est le compromis le plus simple entre les deux.

### Tests

Environnement temporaire : `HOME` redirigé vers un dossier temporaire contenant son propre `NicLink/venv` (les tests e2e lancent `~/NicLink/venv/bin/python`, résolu via ce `HOME` temporaire — jamais le vrai `~/NicLink/venv`). Navigateurs Playwright réutilisés en lecture seule depuis le cache réel (`PLAYWRIGHT_BROWSERS_PATH`), sans téléchargement ni écriture dedans.

Après la dernière mise à jour, suite complète hors matériel lancée deux fois en deux groupes :
- Hors e2e (`-n 8 --dist loadfile`) : **3837 passed, 106 skipped** — deux fois, identique.
- e2e seul : **996 passed, 4 skipped, 3 failed** — deux fois, identiques. Les 3 échecs (`test_outils_exercices_e2e.py::test_eco_search_c65_renvoie_resultats`, `test_eco_search_plage_renvoie_resultats`, `test_eco_tout_selectionner`) sont préexistants et environnementaux : ils cherchent des fichiers `data/eco_*.tsv` qui sont de vraies données d'Alain, gitignorées, absentes de ce worktree — sans rapport avec les dépendances mises à jour (confirmé : mêmes 3 échecs dans une mesure de référence faite avant toute modification, avec les anciennes versions).

4 tests supplémentaires (`test_issue508_finale_tirage.py::test_tirage_echec_stockfish_sans_reglages_actifs`, `test_titre_suit_aussi_nulle_vers_gagnante`, `test_issue528_finale_enregistrement_wiring.py::test_reprendre_un_coup_parmi_d_autres_reecrit_un_fichier_raccourci`, `test_issue558_finale_resultat_actuel.py::test_reprendre_mon_coup_redeclenche_le_verdict`) sont apparus de façon intermittente lors des runs intermédiaires uniquement sous `-n 8`, jamais dans les deux runs finaux rapportés ci-dessus ni en isolation — flakiness préexistante liée à la charge parallèle (tests basés sur un polling avec délai), sans rapport avec les dépendances.

### Commande pour mettre à jour l'environnement réel (~/NicLink/venv)

```bash
cd ~/NicLink && source venv/bin/activate && pip install -r requirements.txt
```
