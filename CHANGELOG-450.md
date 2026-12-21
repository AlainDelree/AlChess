# Changelog — Issue #450

## Drill : reconnaître un « bon coup aussi » avec Stockfish sans le compter comme erreur

### Contexte

En Drill (Exercices > Mes lignes), tout coup différent du coup préparé comptait comme une
erreur — même quand ce coup était tout aussi bon (exemple d'Alain : petit roque au lieu de Db6
dans la Slave 3.cxd5). Décision d'Alain : le Drill continue d'exiger SA préparation (accepter
les alternatives lui ferait perdre la mémorisation), mais il veut savoir qu'un tel coup n'était
pas une faute, sans qu'il gonfle ses statistiques.

### Fonctionnement

- **`EngineAnalysisMixin.evaluate_move_loss_vs(board, joué, préparé, time_limit=0.5)`**
  (`nicsoft/engine/engine_analysis.py`) : perte rapide en pions entre deux coups précis, une
  seule recherche `multipv=2`/`root_moves=[joué, préparé]` limitée en TEMPS (0.5 s, jamais une
  profondeur fixe, pour s'adapter à la machine sans bloquer l'interface) — indépendante de
  `_analyse_active` (l'engine du Drill est créé avec `analyse_active=False`, réglage sans
  rapport avec cette détection). Retourne `None` si le moteur d'évaluation est indisponible, en
  erreur, ou si l'un des deux coups manque des lignes retournées.
- **`BON_COUP_AUSSI_SEUIL_PIONS = 0.3`** (`nicsoft/modes/exercices/exercices.py`) : constante
  nommée, facile à changer. `ExerciceSession._is_bon_coup_aussi()` compare la perte du coup joué
  par rapport au premier coup théorique (`book_moves[0]`, déjà utilisé comme « best_san » dans
  le message existant) ; repli silencieux sur `False` (comportement d'avant l'issue : erreur) si
  le moteur est absent, l'évaluation échoue ou renvoie `None`.
- **Statistiques** (`ExerciceSession`/`stats.py`) : un « bon coup aussi » va dans
  `_cur_good`/`good_uci` au lieu de `_cur_wrong`/`wrong_uci` — jamais un essai raté
  (`passages[].attempts` reste à 1), jamais dans `line_top_errors`, la ligne peut rester
  « réussie sans faute » (`flawless`). `ExerciceStats.record_passage()` reçoit un nouveau
  paramètre optionnel `good_ucis` ; `line_top_good_moves()`/`_line_good_rows()` (symétriques à
  `line_top_errors`/`_line_error_rows`) l'agrègent PAR LIGNE, isolé des erreurs d'une position
  partagée par plusieurs lignes (même principe que #442/#448).
- **Affichage** : « Mes points faibles » (`top_goods`, `_exRenderLigneBilan` dans `app.js`) et
  « Copier le bilan » (`exercices.bilan.ligne_bon_coup_aussi`, `stats.py::_render_clipboard_text`)
  affichent les « bons coups aussi » à part, en italique/atténués, jamais mélangés aux erreurs.
  Le bilan de fin de ligne (`exercice_end_of_line`) a aussi un champ `bilan.goods` — utile en
  particulier sur échiquier physique, où rien ne distingue visuellement l'évènement d'une vraie
  sortie de théorie pendant la ligne elle-même.
- **Front (`app.js`)** : l'évènement `exercice_out_of_book` porte un nouveau champ
  `bon_coup_aussi`. Quand il est vrai : aucun bip (`playBeep()` non appelé), message et couleur
  différents (clés i18n `exercices.bon_coup_aussi`/`exercices.bon_coup_aussi_status`) — le coup
  préparé reste exigé pour continuer, exactement comme avant.
- **Périmètre** : uniquement `_stats_enabled` (lignes personnelles + Drill, `ouverture.get("source")`
  truthy) — jamais le catalogue Polyglot, qui n'a pas de notion de coup préparé unique. Mêmes
  règles en mode virtuel et sur échiquier physique (aucun changement de LED/bip d'erreur pour
  une vraie erreur).
- **i18n** : nouvelles clés ajoutées simultanément dans `fr.json`/`en.json`/`de.json` —
  `exercices.bon_coup_aussi(_status)`, `exercices.bilan.ligne_bon_coup_aussi`,
  `exercices.bilan.coup_fois`, `exercices.ligne.bon_coup_aussi`, `exercices.bilan_ligne.bon_coup_aussi`.

### Tests

`nicsoft/tests/test_issue450_bon_coup_aussi.py` (17 tests, aucun vrai moteur Stockfish lancé —
faux `_engine_eval.analyse()`/faux `session._engine`) :
- `evaluate_move_loss_vs` : calcul numérique correct, coup joué meilleur que la référence
  (perte négative), moteur indisponible, exception moteur, coup manquant des lignes retournées.
- `_is_bon_coup_aussi` : sous le seuil, au-dessus, exactement au seuil (erreur, `<` strict),
  moteur absent, évaluation `None`, exception moteur — tous répliquent sur « erreur ».
- Intégration (session réelle `VirtualBoard`, `ExerciceSession` et `DrillSession`) : sous le
  seuil → pas d'erreur, poids (`line_recent_miss_score`) inchangé, ligne « réussie sans faute » ;
  au-dessus du seuil → comportement actuel inchangé ; moteur indisponible → repli sans blocage.
- Bilan : `build_report` sépare `top_goods`/`top_errors`, isolation par ligne pour une position
  partagée (même principe que #442/#448).

Suite complète `pytest nicsoft/tests -m "not hardware"` lancée deux fois à priorité basse
(`nice -n 15`) : **3088 passed, 91 skipped, 1 deselected** les deux fois, aucune régression.
