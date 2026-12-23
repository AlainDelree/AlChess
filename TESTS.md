# AlChess — Checklist de régression

---

## 🚀 Smoke test (5 min — après chaque modification)

Les vérifications minimales avant de continuer à travailler.

```
□ Programme démarre → menu visible, pas de spinner bloqué
□ Échiquier détecté → boutons dégrisés (ou bouton Reconnecter visible)
□ Mode Pédagogique → démarrer → 1 coup joué → pas d'erreur
□ Retour menu → menu visible et propre
```

---

## 🔁 Régression complète (20 min — avant chaque distribution ou grosse modification)

### Démarrage
```
□ Démarrer avec échiquier branché → spinner → menu
□ Démarrer sans échiquier → message "non détecté" → bouton Reconnecter visible
□ Brancher échiquier après → cliquer Reconnecter → boutons dégrisés
□ Redémarrer programme après une partie non terminée → état propre
```

### Mode Pédagogique
```
□ Configurer → démarrer → spinner connecting → écran de jeu (BUG-003)
□ Démarrer avec pièces mal placées → écran position initiale avec cases rouges (BUG-001)
□ Jouer 3 coups → signal de tour en < 2s (BUG-007)
□ Cliquer Abandonner → modal de confirmation (pas d'URL dans le titre) (BUG-004)
□ Fin de partie → écran game_over → tous les boutons répondent (BUG-002)
□ Retour menu depuis game_over → menu propre
□ Retour menu EN COURS de partie → menu propre (pas de partie en arrière-plan)
```

### Mode Humain vs Humain
```
□ Cliquer HH → panneau config s'affiche (BUG-009)
□ Remplir noms → Démarrer → partie commence
□ Jouer 2 coups → retour menu → menu propre
□ HH en mode virtuel → bouton HH absent ou désactivé (TODO)
```

### Analyse de partie
```
□ Menu → Analyse → écran vierge (pas de résidu de partie précédente) (BUG-005)
□ Importer PGN → navigation coup par coup → boutons prev/next fonctionnent
□ Lancer analyse Stockfish → symboles qualité s'affichent
□ Sauvegarder PGN → toast de confirmation s'affiche
□ Retour menu → menu propre
□ Partie pédagogique → retour menu → cliquer Analyse → écran vierge (BUG-005)
```

### Exercices
```
□ Menu → Exercices → liste s'affiche
□ Chigorine ligne 1 → compléter la ligne → retour menu
□ Retourner dans Exercices → re-cliquer Chigorine ligne 1 → réaction (BUG récent)
□ Exercice drill → compléter → retour → même drill → réaction
□ Mes lignes → replier un groupe (clic en-tête/flèche) → cartes masquées, case du groupe fonctionne toujours
□ Mes lignes → replier un groupe → changer d'onglet puis revenir → reste replié
□ Mes lignes → replier un groupe → retour menu → rouvrir Exercices → reste replié
□ Mes lignes → jouer une ligne perso avec une erreur → fin de ligne → bilan "erreurs/essais" affiché dans le cadre de fin
□ Mes lignes → carte d'une ligne déjà jouée → indication "jouée N fois — M sans faute — durée"
□ Mes lignes → "📊 Mes statistiques" → écran s'ouvre, une entrée par ligne jouée (réussites/essais + top 5 erreurs), triées de la plus ratée à la moins ratée
□ Mes statistiques → déplier une erreur d'une ligne → mini échiquier apparaît, replier → disparaît
□ Mes statistiques → "📋 Copier le bilan" → message de confirmation (ou zone de texte de secours)
□ Mes statistiques → 📋 d'un seul groupe → texte copié ne contient que ce groupe
□ Mes statistiques → "🗑 Tout remettre à zéro" → confirmation → statistiques à 0, date de remise à zéro affichée ; texte des 3 boutons de remise à zéro bien lisible (pas de texte noir sur fond brun)
□ Drill → terminer une ligne → grand V translucide visible sur l'échiquier, disparaît seul ou à la ligne suivante
□ Drill → quitter une ligne avant sa fin (retour menu) → aucune trace dans Mes statistiques (ni essai, ni erreur)
□ Mes lignes → cocher 2-3 lignes dans un groupe → lancer un Drill → terminer une ligne → "← Menu" → chiffres de la carte ET du groupe à jour, cases encore cochées, compteur "N / M" correct
□ Mes lignes → cocher des lignes → lancer un Drill → abandonner (retour menu en cours de ligne) → chiffres inchangés (pas de passage compté), cases encore cochées
□ Mes statistiques → "🗑 Tout remettre à zéro" → fermer l'écran ("← Retour") → liste "Mes lignes" à jour (groupes et lignes à 0, 🔥 disparu), sans repasser par le menu
□ Mes statistiques → remettre un seul groupe ou une seule ligne à zéro → fermer l'écran → seuls les chiffres de ce groupe/cette ligne sont retombés à 0 dans la liste
```

### Retranscription
```
□ Menu → Retranscrire → formulaire s'affiche
□ Saisir coups → sauvegarder
□ Redémarrer programme → proposer de reprendre → accepter → coups retrouvés
□ Redémarrer programme → refuser reprise → formulaire vierge
```

### Labo
```
□ Menu → Laboratoire → échiquier labo s'affiche
□ Demander meilleur coup → Stockfish répond
□ Copier position → "Reproduisez cette position" s'affiche SEUL (BUG-008)
□ Synchroniser → "Synchronisé" s'affiche SEUL (BUG-008)
```

### Transitions critiques (patterns de bugs récurrents)
```
□ Pédagogique → retour menu → HH → démarrer (pas de résidu d'état)
□ HH → retour menu → Pédagogique → démarrer (pas de résidu d'état)
□ Exercices → retour menu → Analyse → écran vierge
□ Labo → retour menu → Pédagogique → démarrer
```

---


---

## 🔌 Test driver échiquier — après remplacement hidapi

À effectuer manuellement avec le Chessnut Air branché, après l'étape 1 de réarchitecture.

```
□ Détection USB → lsusb montre 2d80:8003
□ get_fen() réactif — position reconnue en < 500ms après déplacement d'une pièce
□ LEDs s'allument aux bonnes cases après coup moteur
□ turn_off_all_leds() éteint tout
□ Beep audible au début du tour
□ Signal de tour (LEDs + beep) en < 2s
□ Déconnecter/rebrancher échiquier → reconnexion automatique
□ 10 coups consécutifs sans décrochage USB
```

> ℹ️ Ces tests ne peuvent pas être automatisés — ils nécessitent un humain avec l'échiquier physique.
> Durée estimée : 5 minutes.

## 🧪 Suite automatisée (pytest)

Les tests vivent dans `nicsoft/tests/` (pas de dossier `tests/` à la racine). Deux marqueurs sont déclarés dans `pytest.ini` :

- `hardware` : nécessite un échiquier Chessnut Air physiquement connecté (jamais exécuté en CI).
- `slow` : test lent (de l'ordre de plusieurs secondes), typiquement les tests e2e qui démarrent un vrai serveur AlChess + un navigateur Playwright. Tout `nicsoft/tests/e2e/` est marqué `slow` : ces fichiers paient le coût d'un lancement serveur + navigateur (~5-6 s) alors que le reste de la suite s'exécute en moins d'une seconde.

**Aucun test non marqué `hardware` ne doit toucher l'échiquier USB réel** (issue #372) : `nicsoft/tests/conftest.py` neutralise `hid.device()`/`hid.enumerate()` pour la durée de chaque test (une tentative échoue bruyamment, même depuis un fil d'arrière-plan — `pytest.ini::filterwarnings` transforme tout `PytestUnhandledThreadExceptionWarning` en échec). Un test qui lance réellement un mode doit utiliser `VirtualBoard` ou un faux plateau, jamais `create_board(virtual=False)` non mocké.

**Aucun test ne doit non plus toucher aux vraies données ni à la vraie instance d'Alain** (issue #326, étendu structurellement par #419, rendu tolérant à une vraie instance en cours par #420) — voir « Isolation des données et de l'instance réelles » ci-dessous.

```bash
# Suite rapide (itération courante) — ignore slow et hardware
python -m pytest nicsoft/tests -m "not slow and not hardware"

# Seulement les tests lents (e2e)
python -m pytest nicsoft/tests -m slow

# Suite complète hors tests hardware (ce qui tourne en CI, et avant chaque push — crochet pre-push)
python -m pytest nicsoft/tests -m "not hardware"
```

Le crochet `pre-push` lance cette dernière commande (`-m "not hardware"`) : les tests e2e (`slow`) y sont donc bien inclus, pas seulement la suite rapide.

### Lecture du JS applicatif comme du texte (issue #457)

Un test qui doit analyser le JavaScript de l'application comme du texte
(recherche de motif, extraction d'une fonction, vérification d'ordre —
ex. `test_issue359_event_handler_guard.py`, `test_issue303_html_escaping.py`)
doit TOUJOURS passer par `nicsoft.tests.js_source.app_scripts_text()`, jamais
lire `nicsoft/web/static/app.js` directement (`(...).read_text(...)`). Cette
fonction renvoie le texte de tous les fichiers JS propres à l'application
(tiers exclus), concaténés dans l'ordre exact de leurs balises
`<script src="...">` dans `templates/index.html` — aujourd'hui `i18n.js` +
`app.js`. Le jour où une fonction sera déplacée dans un nouveau fichier JS
d'écran (découpe d'`app.js`, #455/#457), ces tests continueront de la
trouver automatiquement, sans modification. Garde-fou correspondant :
`test_issue457_js_loading_guard.py` (chaque script local existe sur disque,
porte un numéro de version anti-cache, et tout `socket.on` de premier niveau
est chargé après `const socket = io();`).

### Isolation des données et de l'instance réelles (issues #326, #419, #420)

Aucun test automatisé ne doit lire en écriture ni modifier les vraies données d'Alain (`~/NicLink/data/config.json`, l'historique local des problèmes Lichess) ni interagir avec sa vraie instance AlChess en cours d'exécution (single-instance, `nicsoft/web/single_instance.py`). Ces garanties sont désormais **centralisées** dans `nicsoft/tests/conftest.py`, pas laissées à la discipline de chaque test :

- **Sous-processus serveur** (`python -m nicsoft.web` ou équivalent) lancé par un test sans fixer lui-même `ALCHESS_DIR` : reçoit par défaut un dossier temporaire isolé **et** `ALCHESS_SKIP_SINGLE_INSTANCE=1` (`_popen_with_skip_board`/`_is_alchess_server_launch`), même si le test l'oublie — un test qui a déjà isolé `ALCHESS_DIR` lui-même (ex. `test_issue320_single_instance.py`, qui teste volontairement le vrai mécanisme single-instance) n'est pas affecté.
- **config.json / historique des problèmes** : fixture autouse `_isolate_config_and_puzzle_history` — redirige `config_manager.CONFIG_FILE`/`puzzle_history.PUZZLE_HISTORY_FILE` (et leurs alias dans `human.py`/`pedagogique.py`) vers un dossier temporaire pour toute la suite en process, même sans fixture locale `isolated_config` dédiée.
- **Garde final, tolérant à une vraie instance en cours** (`nicsoft/tests/conftest.py`, issue #420) : hooks `pytest_sessionstart`/`pytest_sessionfinish` — comparent une empreinte (taille + date) des vrais `data/config.json` et de l'historique réel des problèmes avant et après l'exécution complète de la suite ; ne font rien s'ils sont absents (ex. copie propre du crochet pre-push). `logs/niclink.log` **n'est plus surveillé** : une vraie instance AlChess y écrit en continu pendant qu'elle tourne (y compris en partie, autorisé pendant une issue/un push — voir CLAUDE.md), ce qui faisait échouer ce garde à tort. Pour `config.json`/l'historique, un changement n'est traité comme une violation que si **aucune vraie instance AlChess ne tourne** (détecté en LECTURE SEULE via `single_instance.is_real_instance_running()` — marqueur d'instance unique, jamais d'arrêt ni de perturbation de cette instance) ; avec une instance réelle détectée, un simple avertissement est journalisé au lieu d'un échec. Sans instance réelle, la garde reste strictement celle de #419. Testés par `nicsoft/tests/test_issue419_real_data_isolation_guard.py` et `nicsoft/tests/test_issue420_isolation_guard_live_instance.py` (toujours avec des fichiers/process temporaires simulés, jamais les vrais).
- **Dossier isolé de l'e2e** (`nicsoft/tests/e2e/conftest.py::_build_isolated_alchess_dir`) : les données réelles qu'une sauvegarde pourrait modifier (lignes personnelles, bibliothèque PGN, `players.json`) sont des **copies**, jamais des liens symboliques — seules les ressources volumineuses en lecture seule (ECO, livres d'ouverture) restent liées (une copie serait trop lourde). Testé par `nicsoft/tests/e2e/test_issue419_e2e_isolation_guard.py`.

Durées mesurées (04/11/2026, poste de dev) :
- Sans `slow` (33 tests + skips) : ~0,5 s.
- `slow` seul (42 tests e2e) : ~20,5 s.
- Suite complète hors `hardware` : ~20,5 s (le temps est dominé par les tests e2e).

### Tests e2e (`nicsoft/tests/e2e/`)

Ces tests démarrent un vrai serveur AlChess en sous-processus et le pilotent via Playwright (navigateur headless, aucun onglet visible). Le dossier de lancement du serveur (`cwd`, donc le code importé) est déduit de l'emplacement de `conftest.py` : c'est la racine du dépôt ou du worktree où tourne pytest, pas un chemin figé — les tests valident donc le code sur lequel ils sont lancés. Le Python reste celui du venv utilisateur (`~/NicLink/venv/bin/python`), seul le code vient du dossier testé.

Trois variables d'environnement sont positionnées par `conftest.py` dans l'environnement du serveur lancé (sans effet sur une exécution normale de l'application, où elles sont absentes) :
- `ALCHESS_SKIP_BOARD=1` — désactive la détection et la connexion à l'échiquier Chessnut Air réel au démarrage (`_check_board_at_startup`, `_board_menu_watcher`) et empêche aussi l'ouverture automatique du navigateur (`_maybe_open_browser`). Sans elle, le serveur de test sollicite l'échiquier USB physique s'il est branché (bips) et ouvre un onglet sur l'écran de l'utilisateur. Les tests restent en mode virtuel, qui ne dépend pas de cette détection. Elle empêche aussi tout arrêt ou relance de ModemManager (`_stop_modem_manager`, `_start_modem_manager`) : un lancement sans échiquier n'a aucune raison de toucher à ce service système (issue #291, suite #289).
- `ALCHESS_NO_BROWSER=1` — empêche uniquement l'ouverture automatique du navigateur (`_maybe_open_browser`), sans désactiver la détection de l'échiquier. Utile pour une vérification manuelle (ex. un agent qui démarre le serveur pour contrôler une page) qui veut garder l'échiquier réel actif mais ne doit jamais ouvrir d'onglet sur le poste de l'utilisateur. `ALCHESS_SKIP_BOARD=1` seul produit déjà cet effet ; cette variable sert quand on veut l'un sans l'autre.
- `ALCHESS_DIR=<dossier isolé construit par `_build_isolated_alchess_dir`>` — **depuis #326** (point 9), ce n'est plus `~/NicLink` directement : `data/` n'étant pas versionné (`.gitignore`), un worktree de test n'a pas les fichiers de référence réels (ECO `eco_a.tsv`…`eco_e.tsv`, `eco_hierarchy.json`, livres d'ouvertures dans `books/`) dont les tests de recherche ECO (`test_outils_exercices_e2e.py`) ont besoin pour avoir des résultats non vides. `_build_isolated_alchess_dir` construit donc un dossier temporaire dédié qui ne reproduit ces données réelles volumineuses que par lien symbolique en lecture seule, avec un `config.json` tout neuf (jamais le vrai jeton Lichess) et un `logs/` vide (jamais le vrai journal). **Depuis #419** (point 4), les données qu'une sauvegarde pourrait modifier (`mes_lignes.json`, `players.json`, `pgn_library/`) sont des **copies** indépendantes, jamais des liens : un futur test e2e qui sauvegarderait n'écrit plus jamais dans les vrais fichiers d'Alain. `ALCHESS_SKIP_SINGLE_INSTANCE=1` est positionnée en plus (#324), par simple précaution (sans effet pratique ici, `ALCHESS_DIR` n'étant plus le vrai dossier).

## 🔬 Tests à automatiser (futur)

Ces séquences sont candidates pour des tests d'état serveur (`pytest`) :

- `_app_state` après `back_menu` depuis chaque mode → doit valoir `"menu"`
- `_app_state` après `start` pédagogique → doit valoir `"connecting"` puis `"playing"`
- `action_queue` vide après retour menu → pas d'actions en attente

---

## 📋 Comment utiliser ce fichier

**Smoke test** : cocher après chaque commit avant de continuer.  
**Régression complète** : cocher avant chaque version "stable" ou distribution.  
**Nouveau bug trouvé** : si le piège est généralisable, ajouter une ligne de règle dans le fichier de domaine concerné (`docs/contexte/<domaine>.md`) ; dans tous les cas, ajouter le test correspondant ici.
