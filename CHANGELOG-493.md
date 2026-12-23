# Changelog — Issue #493

## Main, Drill : bouton pour recommencer la ligne en cours sans la compter dans les statistiques

### Contexte

Pendant un Drill, Alain voulait pouvoir rejouer tout de suite la ligne en cours, pour s'exercer,
sans que ce passage entre dans ses résultats ni dans le tirage des lignes suivantes. Le bouton
existant « Recommencer l'exercice » (`exercice_retry`) tire volontairement une AUTRE ligne en
Drill (`DrillSession._reset_stats_passage_state`) — il fallait un second bouton, qui garde la
même ligne et n'écrit rien dans les statistiques.

### Fonctionnalité

Nouveau bouton « Recommencer cette ligne (non comptée) » (`#ex-btn-retry-same`, action
`exercice_retry_same`), affiché dans la carte ACTIONS de l'écran d'exercice, juste après
« Recommencer l'exercice » — visible en Drill seulement (`_exIsDrill`), jamais pour une ligne
jouée seule ni pour le catalogue d'ouvertures.

Côté serveur (`nicsoft/modes/exercices/exercices.py`) :

- `ExerciceSession._restart(keep_line=False, uncounted=False)` remplace l'ancien `_restart()`
  sans paramètre. `keep_line=True` passe `redraw=False` à `_reset_stats_passage_state` —
  `DrillSession` saute alors son tirage (`_current_line_ligne` inchangé) ; sans effet sur
  `ExerciceSession` (pas de tirage). `uncounted=True` pose `self._uncounted_pass`, lu par
  `_finalize_line_stats()` : le bilan de fin de ligne est calculé et affiché comme d'habitude
  (avec `bilan["uncounted"] = True`), mais ni `record_passage` ni `record_line` ne sont appelés —
  aucun essai, aucune réussite, aucune erreur, aucun « bon coup aussi », aucune durée écrits.
  Recommencer plusieurs fois de suite en « non comptée » reste non comptée (le flag ne retombe
  que sur un `exercice_retry` normal, qui tire toujours une nouvelle ligne de Drill).
- `ExerciceSession._line_pass_started()` (coups déjà joués dans le passage en cours, hors coups
  d'init) décide si un clic sur le nouveau bouton doit vraiment marquer le passage non compté —
  cliqué sur l'écran d'attente, avant tout coup, d'une ligne qui n'a pas commencé : no-op, la
  ligne garde son statut normal (elle n'avait de toute façon encore rien à perdre).
- `run()` est scindé en un préambule (une fois par session) et `_play_line_loop()` (la boucle des
  coups, réutilisable) : un recommencement demandé pendant « Continuer avec Stockfish »
  (`_run_free`) rappelle directement `_play_line_loop()`, jamais `run()` en entier — sinon le
  second `_reset_stats_passage_state()` du préambule aurait retiré une 2e ligne à la suite de
  celle déjà retirée par `_restart()`, perdant au passage l'indicateur « même ligne, non comptée »
  (défaut explicitement anticipé dans l'énoncé de l'issue).
- `_wait_placement_adv` et `_wait_action_end` renvoient désormais aussi `"RETRY_SAME"` en plus de
  `"RETRY"` ; `_wait_human_move` idem via un nouveau `self._retry_same_requested`.
- **Correction d'un défaut préexistant** (point 9 de l'issue) : `exercice_retry` cliqué pendant
  `_wait_placement_adv` (attente de la pose du coup adverse — ou, en mode virtuel, pendant la
  seconde de « réflexion ») mettait `self._running` à False et renvoyait Alain à la liste des
  exercices au lieu de recommencer. `_wait_placement_adv` retourne maintenant `"RETRY"` sans
  toucher `self._running`, exactement comme `_wait_human_move` le faisait déjà — l'appelant décide
  du recommencement. Le nouveau bouton aurait eu le même défaut s'il avait suivi ce chemin ; les
  deux sont corrigés ensemble. Même correction appliquée à l'appel équivalent dans `_run_free`
  (tour du moteur), et au bilan de fin de partie libre (`exercice_free_gameover`), où le résultat
  de `_wait_action_end()` était jusqu'ici ignoré (aucun recommencement possible à cet écran,
  pour aucun des deux boutons).

Côté client :

- `nicsoft/web/templates/index.html` : nouveau bouton, caché par défaut (`style="display:none"`),
  affiché par `app_exercices.js` sur `exercice_init` selon `_exIsDrill` — même pattern que
  `_exIsDrill` pour le nom de ligne (issue #491).
- `nicsoft/web/static/app.js` : un seul `case "exercice_retry_same":` ajouté au dispatcher
  `data-action` (branchement indispensable uniquement, comme demandé — toute la logique vit dans
  `app_exercices.js`).
- `nicsoft/web/static/app_exercices.js` : bascule de visibilité du bouton (`exercice_init`), et
  mention « non compté » dans `_exBilanLigneHtml` quand `bilan.uncounted` est vrai (`esc()`/`t()`,
  jamais de texte brut). Le nom de la ligne de Drill (issue #491) n'est jamais révélé par un
  recommencement : aucun changement nécessaire ici, le mécanisme existant (le nom n'est joint qu'à
  l'évènement de VRAIE fin de ligne, effacé par `exercice_wait_position`) couvre déjà les deux
  boutons.
- `nicsoft/web/static/css/main.css` : classe `.exr-btn-retry-same` (police réduite) pour un
  bouton compact malgré un libellé plus long que ses voisins, même largeur qu'eux.
- `nicsoft/web/static/i18n/{fr,en,de}.json` : clés `exercices.btn.retry_same` et
  `exercices.bilan_ligne.non_compte`.

### Fichiers modifiés

- `nicsoft/modes/exercices/exercices.py`
- `nicsoft/web/templates/index.html`
- `nicsoft/web/static/app.js`
- `nicsoft/web/static/app_exercices.js`
- `nicsoft/web/static/css/main.css`
- `nicsoft/web/static/i18n/fr.json`, `en.json`, `de.json`
- `docs/contexte/exercices.md` : entrée dédiée.
- `nicsoft/tests/test_issue493_drill_retry_non_compte.py` (nouveau)
- `nicsoft/tests/e2e/test_issue493_drill_retry_non_compte_e2e.py` (nouveau)

### Tests

Aucun appel réseau réel, aucun moteur réel (faux moteur minimal dans le test d'intégration pour
« Continuer avec Stockfish »), échiquier virtuel uniquement (`VirtualBoard`) — même pattern que
`test_issue491_drill_nom_ligne.py`/`test_exercices_stats.py` (`_RecordingBackend`, fixture
`isole_stats` qui redirige `STATS_JSON` vers un fichier temporaire, jamais
`data/mes_lignes_stats.json`).

Backend (`test_issue493_drill_retry_non_compte.py`) : même ligne relancée sans nouveau tirage ;
un passage recommencé terminé n'écrit rien alors que le premier passage reste compté ; une
nouvelle ligne tirée par « Recommencer l'exercice » après un passage non compté compte de
nouveau ; le bouton cliqué sur l'écran d'attente d'une ligne normale, avant tout coup, est un
no-op (ligne non affectée, reste comptée) ; recommencement pendant l'attente du coup adverse pour
les deux boutons (y compris la non-régression du défaut corrigé) ; recommencement après
« Continuer avec Stockfish ».

E2E (`test_issue493_drill_retry_non_compte_e2e.py`, Playwright, une page/une session socket.io
partagées avec les autres fichiers e2e, état de base restauré) : bouton visible en Drill, absent
hors Drill ; clic → action `exercice_retry_same` (capturée, jamais émise réellement) ; mention
« non compté » affichée/absente selon `bilan.uncounted` ; nom de ligne non révélé après un
recommencement.

`python -m pytest nicsoft/tests -m "not hardware"`, lancée deux fois à priorité basse — mêmes
nombres exacts (passed/skipped/deselected) aux deux passages, voir rapport de clôture de l'issue.
