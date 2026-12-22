# Changelog — Issue #473

## Découpage d'app.js, étape 8 : sortie de l'analyse de partie et de la bibliothèque PGN dans app_review.js

### Contexte

Suite du découpage d'`app.js` en un fichier par écran (#459, #462, #463, #465, #468, #469,
#472). Vérification préalable faite : la branche contenait déjà `app_labo.js`. Cette étape
sort l'écran « Analyse de partie » (panel-gameover, panneau IA compris), dont le code était
dispersé en une douzaine de morceaux au milieu de code partagé avec la partie en cours et la
pause.

### Correctif

- `static/app_review.js` (nouveau, 1504 lignes) : treize morceaux déplacés tels quels, dans
  l'ordre d'origine, derrière un court en-tête de commentaire :
  1. les variables `_pgnLib…` de la section « Bibliothèque PGN personnelle » ;
  2. la section « Analyse complète automatique de l'écran d'analyse », jusqu'à
     `_reviewSetDeepenProgress` incluse (`renderBoard`/`uciToCoords`/`uciToAlgebraic`, qui
     suivent, restent dans `app.js`) ;
  3. la première section « Flèches d'analyse post-partie » (dessin SVG) ;
  4. `_updateActionButtons` et `_viderAnalyse` ;
  5. les fonctions d'annotation/lecture/écriture PGN de l'analyse, de
     `_REVIEW_PASS2_SEUIL_CP` à `sauvegarderNicLink` incluse ;
  6. la seconde section « Flèches d'analyse post-partie » (`_reviewArrowsEnabled`, barre
     d'évaluation, `review_lines_result`), jusqu'à `reviewNext` incluse ;
  7. la section « Autoplay » (`_setAutoPlayIcon`), puis plus bas `_stopAutoPlay` et
     `toggleAutoPlay` (non contiguës : `_setNavControls`, entre les deux, reste dans
     `app.js`, appelée au premier niveau au chargement) ;
  8. la section « Symbole qualité sur l'échiquier », jusqu'à `_updateReviewBestMoveBtn`
     incluse, puis `renderReview` (non contiguës : `renderHistory`, entre les deux, reste
     dans `app.js`, utilisée aussi pendant la partie/la pause) ;
  9. les sections « Analyse — panneau IA », « Import PGN » et « Bibliothèque PGN
     personnelle » ;
  10. la section « Init » (gestionnaires `analyse_coup`/`analyse_terminee`/
      `analyse_approfondissement_…`) puis la section « Séquence review ».
- `static/app.js` (7295 lignes, -1500) : les treize morceaux retirés, rien d'autre — diff ne
  contenant que des suppressions. Restent en place, partagés par toute l'application :
  `_setNavControls` (appelée au premier niveau au chargement) ; les variables `reviewFens`/
  `reviewMoves`/`reviewIdx`/`_isAnalysed`/`_autoPlayTimer`/`_gameSource`/
  `_reviewPgnHeaders`/`_analyseEmpty` ; `renderHistory`/`reviewGoTo`/`_renderHistory`/
  `qualiteColor`/`qualiteSymbole` (utilisées aussi pendant la partie/la pause) ;
  `updateMaterial`/`_reviewSetTopBottomNames`/`_reviewWhiteBlackFromTopBottom`/
  `_knownUserNames`/`_reviewRegisterKnownName`/`_reviewNameMatchesUser`/`flipBoard` ; tout le
  code de pause Péda/HH et les gestionnaires partagés `app_state`/`game_over`/`move`/
  `qualite`/`init`/`init_hh`/`resume`/`position_initiale`/`config_data` ; le dispatcher
  data-action, `basketLoadToAnalyse`/`_buildPgnForBasket`/`_refreshDynamicLabels` ;
  `buildBoardReview`/`addToHistory` (fonctions probablement mortes, ni déplacées ni
  supprimées — traitement au nettoyage, hors périmètre de cette étape).
- Preuve du pur déplacement : réinsertion des treize morceaux d'`app_review.js` à leur place
  d'origine dans `app.js` → fichier identique octet pour octet à l'ancien `app.js` (script
  Python de vérification, non versionné).
- `templates/index.html` : balise `<script src="/static/app_review.js?v=...">` ajoutée juste
  après `app_labo.js` (dernier fichier chargé désormais).
- `server.py::index()` : `app_review_js_version=_static_file_version("app_review.js")`.
- Aucun test existant ne lisait `static/app.js` directement en texte (tout passe déjà par
  `nicsoft.tests.js_source.app_scripts_text()`, dérivé dynamiquement de `index.html`) — aucune
  modification nécessaire, y compris `test_issue431_annotations_coherentes.py` (cherche
  `_REVIEW_PASS2_SEUIL_CP`, déplacée) et `test_issue457_js_loading_guard.py`/
  `test_issue430_marques_coherentes.py`.
- `nicsoft/tests/e2e/test_issue459_exercices_js_console_e2e.py` : ajout du scénario
  `review` (menu « Analyse de partie » → coller PGN et charger, reculer/avancer d'un coup,
  cliquer un coup dans l'historique, lancer puis arrêter la lecture automatique, retourner
  l'échiquier puis le remettre dans le bon sens, ouvrir/fermer le panneau IA sans rien
  envoyer, afficher l'onglet Bibliothèque puis revenir, enlever la partie et revenir au
  menu) — aucune écriture dans la bibliothèque PGN (copie isolée des données réelles d'Alain,
  voir `conftest.py::_build_isolated_alchess_dir`), aucun appel réseau réel, analyse
  automatique sans effet (`ALCHESS_SKIP_AUTO_ANALYSE=1`).
- `docs/contexte/architecture.md` : chaîne de chargement JS mise à jour (#473, étape 8 ;
  `app_review.js` devient le dernier fichier chargé) et liste étendue des symboles partagés
  restés dans `app.js`.
- `docs/contexte/analyse_post_partie.md` : références `app.js::parsePgn()`/
  `qualiteAnnotation()`/`_extractArbiterNoteText()` corrigées en `app_review.js` (ces
  fonctions ont déménagé) ; `_reviewSetTopBottomNames()`/`_reviewWhiteBlackFromTopBottom()`
  restent correctement citées comme `app.js` (elles n'ont pas bougé).

### Tests

- `pytest -q` (suite complète) lancé deux fois à priorité basse (`nice`/`ionice`) :
  3448 passed, 102 skipped (deux fois, aucun échec, donc aucun relancement des tests
  instables connus — test_issue366, test_issue412,
  test_les_quatre_lanceurs_restent_tous_daemon,
  test_labo_loading_affiche_le_spinner_en_mode_physique).
