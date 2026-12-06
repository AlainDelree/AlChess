# Changelog — Issue #406

## Retranscription : écran de fin de partie (résultat, fichier créé, actions) au lieu du retour direct au menu

### Avant

À la fin d'une retranscription (échec et mat, pat, matériel insuffisant, nulle/résultat choisi par un bouton, ou « Terminer et enregistrer » sans résultat), le serveur exportait le PGN puis renvoyait directement à l'écran menu (`_app_state = "menu"`). Le seul signal visible était un toast « ✓ PGN sauvegardé : {fname} » (`toast.pgn_fichier`), affiché un instant avant que l'écran menu ne le recouvre — aucun résultat détaillé, aucun nom complet de fichier ni emplacement lisibles, et reprendre une nouvelle retranscription obligeait à retraverser tout l'écran de choix (onglet, position de départ, noms/événement/date) depuis zéro.

### Après

- Nouvel écran `#screen-retrans-end` (`templates/index.html`, `css/main.css`) : résultat (score + libellé précis — « Les Noirs gagnent par échec et mat », « Pat ! », « Nulle (½-½) », « Partie enregistrée sans résultat »…), noms/événement/date (ou nom de ligne + camp suggéré en mode Exercice), nom du fichier PGN créé et dossier lisible (relatif à `APP_DIR`, ex. `games/Transcription` — chemin absolu complet repris en infobulle et copiable au clic). L'ancien toast est supprimé : son information vit désormais dans cet écran, pas dupliquée.
- Boutons : **Ouvrir dans l'analyse** (charge le PGN exact écrit sur disque dans l'écran "Analyse de partie" — jamais reconstruit côté client), **Ajouter au classeur** (bouton déjà existant ailleurs sur l'écran de jeu, `basket_add_retrans` — réutilisé tel quel, pas dupliqué/automatisé), **Nouvelle retranscription** (retour à l'écran de choix avec onglet/noms/événement/date — ou nom/camp en Exercice — conservés, position de départ remise à "initiale"), **Retour au menu**.
- Serveur (`nicsoft/modes/retranscription/retranscription.py`) : l'évènement `retranscription_saved` porte maintenant, en plus de `path`/`result` (inchangés), `pgn` (contenu exact relu sur le fichier qu'on vient d'écrire), `fname`, `dir_display`, `reason` (si fin auto-détectée), et les champs de session (`mode`, `white`, `black`, `date`, `event`, `nom`, `camp_suggere`). Aucun changement au format/contenu des PGN produits ni à l'emplacement des fichiers (`_build_pgn`/`export_partie`/`export_exercice` intacts) — verrouillé par une comparaison littérale en test.
- Client (`app.js`) : l'écran de fin est affiché directement depuis le handler `retranscription_saved`, en interceptant (une seule fois, via `_retransPendingEndScreen`) l'`app_state:"menu"` automatique qui suit toujours côté serveur — aucun nouvel état serveur introduit, aucune modification de `_ACTIVE_GAME_STATES`/machine d'état. "Ouvrir dans l'analyse" et "Nouvelle retranscription" déclenchent les transitions `mode:"analyse"`/`mode:"retranscription"` déjà existantes, avec injection différée du PGN (`_retransPendingAnalysePgn`) ou des champs à conserver (`_retransPendingCarryOver`) une fois l'écran cible réellement affiché.
- Onglet Exercice : code de fin entièrement partagé avec l'onglet Partie (même `run_retranscription`) — l'écran de fin s'applique donc sans adaptation, vérifié en test (`test_onglet_exercice_affiche_aussi_lecran_de_fin`).
- i18n : nouvelles clés `retrans.end.*` ajoutées en fr/en/de (parité vérifiée, `test_issue380_i18n_global_parity.py`), toutes les valeurs insérées en `textContent` (jamais `innerHTML`).

### Non fait (voir rapport de clôture)

- Pas de nouveau bouton "Ajouter au classeur" créé : réutilisation de celui déjà existant sur l'écran de jeu retranscription (`basket_add_retrans`), accessible sans modification depuis l'écran de fin.

### Tests

- Nouveaux : `nicsoft/tests/test_issue406_retrans_end_screen.py` (serveur, sans socket réel — PGN inchangé verrouillé littéralement, payload `retranscription_saved` enrichi, `_display_dir`) et `nicsoft/tests/e2e/test_issue406_retrans_end_screen_e2e.py` (échec et mat, pat automatique, nulle/`*` choisis par bouton, "Nouvelle retranscription", "Ouvrir dans l'analyse", "Retour au menu", onglet Exercice — round-trip serveur réel, état de base restauré en fin de chaque test).
- Suite complète `-m "not hardware"` : 2285 passed, 89 skipped, 1 deselected — deux exécutions consécutives, identiques.
