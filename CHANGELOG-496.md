# Changelog — Issue #496

## Finales, étape 4a : panneau en deux colonnes, choix de l'étape et démonstration

### Contexte

Le mode Finales (portage ChessCoach) n'avait jusqu'ici qu'une seule étape jouable : la partie
libre contre Stockfish (étapes 2/3 du plan de portage). Cette issue ajoute la deuxième étape du
plan — la **démonstration** d'une finale, rejouant une recette PGN si l'une existe pour la
position de départ, sinon Stockfish pleine force des deux camps — et le sélecteur qui permet à
Alain de choisir entre les deux à tout moment, sans quitter l'écran de la partie. Le panneau de
l'écran passe en deux colonnes (jeu / réglages) pour faire de la place à ce nouveau réglage.

### Fonctionnalité

**Étape d'entraînement** : radios « Démonstration »/« Partie libre » entre « Camps inversés » et
« Aides » (`#finale-etape-demonstration`/`#finale-etape-partie-libre`), chacune avec une courte
explication grisée. Au lancement d'une finale : « Démonstration » si au moins une recette PGN
valide existe pour sa position de départ, sinon « Partie libre » directement — jamais mémorisé.
Changer d'étape (ou « Recommencer l'étape », nouveau bouton) relance TOUJOURS depuis la position
de départ de la finale, jamais depuis la position atteinte. Si une partie libre en cours n'est
pas terminée et qu'Alain y a déjà joué au moins un coup, une confirmation est demandée avant de
l'abandonner (entièrement côté client) ; un refus laisse la partie intacte et le bouton radio
revient à son état précédent.

**Démonstration** : coups rejoués un demi-coup à la fois, avec trois boutons de navigation
(« ⏮ Début », « ← Reculer », « Avancer → ») et un bouton « ▶ Jouer à partir d'ici ». Une recette
PGN affiche son commentaire d'introduction puis celui de chaque coup dans la zone de messages
réservée de l'écran (défilement interne si trop long) ; sans recette valide, Stockfish joue les
deux camps sans aucun commentaire inventé. Reculer puis avancer rejoue exactement la même suite
de coups sans jamais la recalculer. La démonstration suit son propre historique côté serveur
(triple répétition comprise) et s'arrête au mat/pat/matériel insuffisant/triple répétition/75
coups ou à la fin de la ligne PGN sans conclusion (jamais à une promotion, règle propre à la
partie libre, #492) ; l'écran reste utilisable pendant un calcul Stockfish (on peut quitter).
L'échiquier ne répond à aucun clic pendant une démonstration. Plusieurs recettes valides pour une
même position de départ : menu « Ligne » sous les radios (affiché seulement à partir de 2 lignes
valides) — le serveur n'accepte qu'un nom présent dans sa propre liste, une ligne invalide
demandée est ignorée et journalisée sans bloquer les autres.

**« Jouer à partir d'ici »** : reprend en partie libre depuis la position affichée par la
démonstration, en gardant les coups déjà montrés (ceux abandonnés par un retour en arrière ne
sont jamais repris) — inactif si cette position est déjà terminée. « Reprendre mon coup » ne peut
jamais remonter avant ce point de reprise, ni « Camps inversés » être réactivé si au moins un coup
hérité existe.

**Réglages pendant une démonstration** : Indice, « coup que j'aurais dû jouer », Défenses variées
et Camps inversés sont grisés (valeurs conservées, sans effet) — Hachures continue de fonctionner
normalement. La démonstration est toujours regardée du côté normal d'Alain, même si « Camps
inversés » est coché ; ce réglage reprend effet seulement au lancement explicite d'une partie
libre (relu frais depuis `config.json`, jamais mémorisé depuis le lancement initial de la
session). Un rafraîchissement de page en pleine démonstration ou partie redonne la même étape,
position, commentaire et ligne choisie, sans plomberie supplémentaire côté serveur.

**Panneau en deux colonnes** : colonne « jeu » (titre, messages, boutons, coups) et colonne
« réglages » (camps inversés, étape d'entraînement, aides) — repliées en une seule colonne (même
ordre) en dessous de 1920px de large ; l'échiquier garde une taille strictement identique à
1920×1080 par rapport à avant cette issue (budget `--bd-vw-offset` dédié, vérifié par calcul).
Rien dans la colonne « jeu » ne se déplace plus quand un message apparaît, change ou disparaît.

**Correctif** : après la fin de partie sur le coup d'Alain, un clic sur « Reprendre mon coup »
pendant le jugement de ce coup (moins d'1 seconde) pouvait brièvement réafficher un état déjà
périmé par-dessus celui de la reprise — le calcul du jugement et son envoi se font désormais dans
le même verrou, un `reprendre_mon_coup` concurrent ne peut plus s'intercaler entre les deux.

### Fichiers principaux

- `nicsoft/modes/finales/finale_demo_session.py` (nouveau) : `SessionDemo`, logique pure de la
  démonstration (navigation, historique jamais tronqué, commentaires).
- `nicsoft/modes/finales/finale_partie.py` : `PartieFinale.depuis_demo()` (reprise en partie
  libre depuis une démonstration, coups hérités).
- `nicsoft/core/game_manager_modes/finales.py` : étape active de la session, orchestration des
  nouvelles actions (`finale_etape_choisir`/`_recommencer`/`finale_demo_*`), correctif de la
  course « Reprendre mon coup ».
- `nicsoft/web/templates/index.html`, `nicsoft/web/static/app_finales.js`,
  `nicsoft/web/static/css/main.css` : panneau en deux colonnes, radios d'étape, navigation de
  démonstration, menu « Ligne ».
- `nicsoft/web/static/i18n/{fr,en,de}.json` : nouvelles clés (étape, boutons de navigation,
  confirmation, fin de ligne).

### Tests

Trois nouveaux fichiers (`test_issue496_finale_demo_session.py`,
`test_issue496_finale_partie_depuis_demo.py`, `test_issue496_finales_etapes.py`), recettes PGN et
faux moteur fabriqués en `tmp_path` — jamais les recettes réelles d'Alain (nouvelle garde globale
dans `conftest.py`, `_isolate_finale_demos_dir`). Suite complète `nicsoft/tests` (hors e2e) et
suite e2e exécutées sans régression.
