# Changelog — Issue #558

## Finales — indiquer qui gagne dans la position actuelle

**VERDICT : succès.**

### Contexte

Sur une position tirée/posée/importée, le titre affiche le verdict calculé une seule fois au lancement, pour la position de DÉPART (« Montrer le résultat », #518) — mais ne le disait pas clairement, et restait affiché tel quel toute la partie, confondu avec la situation réellement sur l'échiquier.

### 1. Le titre dit clairement que c'est celui du départ

Texte seul, aucun code changé : `finales.resultat.suffixe` et `finales.playing.tirage_titre_tables`/`tirage_titre_stockfish` (fr/en/de) passent de « {titre} — {résultat} » à « {titre} — au départ : {résultat} » (ou équivalent en anglais/allemand).

### 2. Nouvelle ligne « Maintenant : … »

Sous le titre (`#finale-resultat-actuel`, place réservée en CSS comme `.finale-reflexion` — jamais de saut de mise en page à l'apparition/au changement), pour une position placée/importée/tirée seulement (`aides_resultat_dispo`), **en partie libre seulement** (ou répétition sans filet après un écart — même garde que les 3 autres aides de cette catégorie) :

- Verdict **nommé par camp** : « les Blancs gagnent », « les Noirs gagnent », « nulle » (sûr, tables) — jamais « pour Alain » comme le titre.
- Estimation (hors tables) annoncée comme telle : « … (estimation) », « équilibré (estimation) ».
- Verdict inconnu (moteur indisponible) : rien.
- Réutilise **telle quelle** `finale_verdict_estime.verdict_estime_pour_alain` (même fonction que la position de départ et l'écran « Nouvelle position ») — la conversion « résultat pour Alain » → « camp qui gagne » est faite côté écran (`_finaleResultatActuelLabel`, `app_finales.js`), aucune nouvelle logique de verdict côté serveur.

### 3. Le verdict suit la partie

Nouveau `_ResultatActuelCoordinator` (`core/game_manager_modes/finales.py`, même principe de jeton de génération que `_IndiceCoordinator`/`_ErreurCoordinator`) : calcule en arrière-plan, jamais dans le fil appelant. Branché après chaque coup d'Alain, chaque réponse de l'ordinateur, « Reprendre mon coup », « Accepter la nulle », « Autre position » (tirage), « Jouer à partir d'ici », et chaque changement d'étape vers/depuis la partie libre — un calcul pour une position dépassée n'est jamais affiché (jeton revérifié avant l'envoi). Nouvel évènement `finale_resultat_actuel`, mémorisé par `send_event()`/`on_connect()` exactement comme `finale_resultat_depart` : un rechargement de page le redonne sans jamais le relancer.

Case « Montrer le résultat » décochée : **aucun calcul**, ni pour la position de départ ni pour la position actuelle — `config.json::finales_montrer_resultat` relu FRAIS à chaque appel (jamais mémorisé). Nouvelle action `finale_montrer_resultat_toggle`, envoyée par la case à chaque changement : décochée, invalide tout de suite un calcul encore en vol (même principe que `finale_signaler_erreurs_toggle`, #522) — jamais affiché après coup. Par cohérence, le calcul de la position de DÉPART (one-shot, au lancement de la session) a reçu la même garde : décochée dès le départ, il n'est même plus lancé (avant cette issue, il tournait toujours, seul l'affichage était masqué côté écran).

Jamais pour une finale de la bibliothèque (le verdict n'a aucun sens pédagogique) — le coordinateur no-op immédiatement dans ce cas, sans toucher à `config.json` ni lancer le moindre fil.

### Choix pris (doute sur le comportement, cas le plus simple retenu)

- « En partie libre » restreint aux étapes qui se jouent effectivement comme une partie libre (`ETAPES_PARTIE_PURE` + répétition sans filet après écart) — jamais pendant une démonstration/répétition encore sur sa recette, où aucun verdict n'a de sens pédagogique immédiat. En pratique, « Position au hasard » ne peut jamais coexister avec cette aide (elle n'existe que pour une finale de BIBLIOTHÈQUE, qui elle-même n'a jamais l'aide « Montrer le résultat »).
- « Camps inversés » n'a volontairement reçu AUCUN branchement : cette case n'existe que pour une finale de bibliothèque (`"id" in entree`), et l'aide « Montrer le résultat » n'existe, elle, que pour une position SANS id — les deux sont strictement mutuellement exclusives dans l'état actuel du code ; brancher quand même aurait été du code mort.
- Après une fin de partie (mat/pat/etc.) sur le coup d'Alain ou de l'ordinateur, le verdict « Maintenant » est recalculé comme n'importe quel autre coup (pas de cas spécial) : il arrive à afficher la même conclusion que le panneau « Partie terminée », ce qui est redondant mais pas faux, et évite un code à part uniquement pour ce cas.

### Fichiers touchés

`nicsoft/core/game_manager_modes/finales.py` (nouveau `_ResultatActuelCoordinator`, câblage dans `_run_finale`/`_handle_finale_action`/`_traiter_coup_repetition`/`_lancer_tirage_autre`, garde ajoutée à `_calculer_resultat_depart`), `nicsoft/web/server.py` (évènement `finale_resultat_actuel` mémorisé/rejoué/effacé comme `finale_resultat_depart`), `nicsoft/web/static/app_finales.js` (rendu de la nouvelle ligne, conversion camp, câblage du toggle), `nicsoft/web/templates/index.html` (`#finale-resultat-actuel`), `nicsoft/web/static/css/main.css` (`.finale-resultat-actuel`), `nicsoft/web/static/i18n/{fr,en,de}.json` (nouvelles clés `finales.resultat_actuel.*`, textes du titre/de l'aide mis à jour), `nicsoft/tests/conftest.py` (`finale_resultat_actuel_worker` ajouté à la liste des fils de fond connus).

### Tests

Aucun nouveau fichier de test dédié — la fonctionnalité est exercée par les scénarios e2e EXISTANTS qui lancent déjà une session de finale sans `id` (posée/importée) et y jouent un coup réel (`finale_np`/`finale_np_tirage` de `test_issue459_exercices_js_console_e2e.py`, voir leur toggle de « Montrer le résultat » et le coup joué juste après) : aucun nouvel état d'écran n'étant introduit (même `#screen-finale-playing`, contenu augmenté), aucune entrée SCENARIOS supplémentaire n'était nécessaire. Voir le rapport de clôture de l'issue pour le détail des exécutions de la suite complète (deux passages, Python hors e2e + e2e) et les mesures en navigateur réel aux 5 résolutions, en français et en allemand.
