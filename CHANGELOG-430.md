# Changelog — Issue #430

## Révision PGN : marques ?/?! incohérentes avec le meilleur coup affiché et avec le PGN d'analyse

Constat d'Alain le 17/12/2026 sur la partie Lichess o0C24Rra (déjà citée par
#429) : sur l'écran « Révision PGN », après rechargement d'un PGN déjà
annoté par AlChess, les marques ?!/?/?? affichées à l'écran et dans
l'historique divergeaient du PGN d'analyse téléchargé pour la même partie
(15...Bxe4/16.Qxe4, premier choix du moteur, marqués "?" à l'écran mais
"✓ 0cp" dans le PGN ; 15.Rad1/17...Nf4/18.d5, réellement fautifs selon le
PGN, non marqués du tout à l'écran).

### Cause réelle

Ni un décalage de profondeur, ni deux analyses moteur différentes : les
marques affichées, enregistrées et exportées proviennent bien d'UNE seule
analyse (`EngineAnalysisMixin.analyser_partie()`, règle #352/#423
inchangée — confirmé par lecture de code et par de nouveaux tests). Le
bug est entièrement côté client, dans `parsePgn()` (nicsoft/web/static/
app.js), déclenché quand un PGN déjà annoté est rechargé (bibliothèque
PGN personnelle, fichier collé) :

1. Le regex d'extraction des commentaires de la ligne principale
   (`/\{([^}]*)\}/g`) parcourait tout le texte PGN brut, y compris les
   commentaires des variantes PGN (RAV) ajoutées par
   `_add_fautif_variations()` (nicsoft/engine/pgn_manager.py, jusqu'à 3
   par coup fautif, chacune avec son propre `[%eval ...]`) — dès le
   premier coup fautif commenté de la partie, chaque commentaire suivant
   se retrouvait décalé par rapport à `history()` (chess.js), qui lui
   ignore correctement les variantes. Un vrai coup fautif héritait alors
   du commentaire d'un coup suivant parfaitement correct (affiché "bon",
   non marqué) et un bon coup héritait du commentaire d'un coup fautif
   (marqué à tort) — exactement les deux symptômes observés par Alain,
   et cohérent avec la concordance observée jusqu'au premier coup fautif
   de la partie (demi-coup 26), puis la divergence ensuite.
2. Le texte de qualité était relu en cherchant les caractères "!"/"!!"
   (convention d'échecs classique) alors qu'AlChess n'écrit jamais que
   "?!"/"?"/"??"/"✓" (voir `qualiteSymbole()`) — aucune gaffe/erreur
   réellement écrite par AlChess n'était donc jamais reconnue par ce
   relu, même sans décalage de commentaires.
3. `_isAnalysed`/`dejaAnalyse` pouvait rester vrai (relance automatique de
   l'analyse jamais déclenchée, #342) même quand ce relu était incomplet
   ou non reconnu pour un coup — affichant indéfiniment des marques non
   fiables plutôt que de les invalider.

Le panneau « meilleur coup »/les flèches (calcul à la demande,
`ReviewMultiPVService`, indépendant de `reviewMoves`) et un export fait
juste après une analyse fraîche restaient corrects dans tous les cas —
d'où l'impression de deux analyses différentes.

### Correction

- `_stripPgnRavVariations()` (app.js) retire tout texte entre parenthèses
  (variantes RAV, imbrication gérée) avant l'extraction des commentaires
  de la ligne principale — `allComments` reste aligné sur `history()`
  même en présence de coups fautifs commentés.
- `_qualiteDeltaFromCommentText()` (app.js) reconnaît les symboles
  réellement écrits par AlChess ("??"/"?!"/"?"/"✓" + perte en centipions),
  plus spécifique en premier (jamais "??" pris pour un simple "?") ; repli
  sur un texte libre ("blunder"/"erreur"/"imprecision") pour un PGN
  d'une autre origine. `_parseEvalTagValue()` relit le "[%eval ...]"
  existant (inverse de `_formatEvalTag`), pour qu'un réexport sans
  relance d'analyse n'écrive pas un PGN amputé de ses évaluations.
- `dejaAnalyse` exige désormais que CHAQUE coup porte un texte de qualité
  reconnu avec sa perte chiffrée (`delta_cp !== null`), pas seulement la
  présence du mot "cp" quelque part dans un commentaire — un seul coup au
  format non reconnu invalide toute la partie et relance l'analyse
  complète plutôt que d'afficher un mélange de marques fiables et non
  vérifiées (issue #430, point 4 : « si périmée, la recalculer ou
  l'invalider plutôt que l'afficher »).

### Tests (faux moteur, aucun Stockfish)

- `nicsoft/tests/test_issue430_marques_coherentes.py` : un coup identique
  au premier choix de la recherche n'est jamais marqué (`evaluate_move`
  et `analyser_partie` complets).
- `nicsoft/tests/e2e/test_issue430_review_marks_sync_e2e.py` : une
  variante RAV sur un coup fautif ne décale plus les marques des coups
  suivants ; les symboles réels ("?!"/"?"/"??"/"✓") sont reconnus (jamais
  "!"/"!!") ; une analyse enregistrée incomplète/au format non reconnu est
  invalidée et relancée plutôt qu'affichée telle quelle ; une partie
  entièrement et correctement annotée n'est toujours pas relancée
  (non-régression #342). Les 3 premiers tests échouent bien sur le code
  d'avant ce correctif (vérifié par stash temporaire d'app.js), confirmant
  qu'ils couvrent le vrai bug.

Suite complète : 2822 passed, 90 skipped (marqueurs hardware/slow non
concernés), 0 échec (`python -m pytest nicsoft/tests -m "not hardware"`).
