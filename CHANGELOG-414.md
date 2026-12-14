# Changelog — Issue #414

## Indicateur de connexion Lichess : style de la section « Adéquation à la cadence » harmonisé

### Avant

Alain a testé l'indicateur de connexion (#412/#413) le 14/12/2026 à 17:14 avec une bonne connexion. Dans la fenêtre de détails, le titre de section « Adéquation à la cadence » (`<h3>`) et la phrase d'avertissement qui le suit (`<p>`) apparaissaient en caractères nettement plus grands que les libellés/valeurs au-dessus (« Dernière vérification », « Temps de réponse »…) et que les lignes de cadence en dessous, donnant l'impression d'un bloc importé d'une autre fenêtre.

### Cause

`main.css` ne définissait AUCUNE règle CSS pour `.lichess-net-cadence-title`/`.lichess-net-cadence-note` : ces deux éléments retombaient donc sur la taille par défaut du navigateur pour `<h3>`/`<p>` (en valeur absolue, bien supérieure aux tailles en `rem` utilisées partout ailleurs dans cette fenêtre — `.card h2` à 0.75rem pour le titre principal, `.lichess-net-modal-details`/`#lichess-net-modal-explain` à 0.85rem pour les libellés).

### Correctif (`main.css` uniquement — aucun texte, aucune valeur, aucune famille de cadence changée)

- `.lichess-net-cadence-title` reprend exactement la règle `.card h2` (0.75rem, majuscules, espacement de lettres, couleur `#2a3a4a`, gras) — même taille calculée que le titre principal « État de la connexion Lichess », discret et cohérent avec lui par construction.
- `.lichess-net-cadence-note` reprend la taille/couleur des autres libellés de la fenêtre (0.85rem, `#1a2a3a`, déjà utilisée par `#lichess-net-modal-explain`/`.lichess-net-modal-details`).
- `#lichess-net-modal-overlay .card` gagne `max-height:90vh; overflow-y:auto` (comme `.pe-box` ailleurs dans l'appli) : la fenêtre comptant 7 libellés + 4 familles de cadence, un petit viewport ne doit jamais la couper sans moyen de faire défiler. Les 4 familles (Longue/Rapide/Blitz/Bullet) restent toutes affichées, inchangées — voulues par Alain même si AlChess ne propose pas blitz/bullet.
- Contraste vérifié par calcul (règle #411) : `#2a3a4a`/`#1a2a3a` sur fond `#c2d4e8` ≈ 7,70:1 / 9,66:1, largement au-dessus du minimum 4,5:1.

### Correctif test #413 (`test_git_short_hash_coherent_avec_git_rev_parse`)

Sur une copie sans historique git (ex. crochet de push), `git rev-parse --short HEAD` renvoie une chaîne vide alors que `app_version._git_short_hash()` renvoie `None` — les deux signifient « aucun hash disponible ». Le test comparait les deux valeurs brutes et échouait (`assert None == ''`, refusé deux fois le 14/12/2026). Correctif : le test traite désormais `None` et chaîne vide comme équivalents (`(app_version._git_short_hash() or "") == reel`) — comportement de la fonction elle-même inchangé.

### Tests ajoutés

`nicsoft/tests/e2e/test_issue414_lichess_cadence_style_e2e.py` (10 tests) : tailles de caractères calculées du titre/de la note de section comparées à celles du titre principal et des libellés de la fenêtre ; contraste WCAG ≥4,5:1 du titre et de la note ; absence de débordement horizontal de la fenêtre à 320×600/1024×700/1366×768/2560×1440 avec les 4 familles de cadence toujours présentes ; ordre DOM de la section. Non-régression #412/#413 vérifiée (suites existantes, inchangées, toutes vertes).
