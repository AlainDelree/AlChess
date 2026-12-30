# AlChess — Statistiques Exercices/Drill (`stats.py`)

Lire avant toute tâche touchant `nicsoft/modes/exercices/stats.py`, l'instrumentation
de `ExerciceSession`/`DrillSession` (essais/erreurs) ou l'écran « Mes statistiques ».

- **Code front** : l'écran Exercices/Drill/Mes lignes/Mes statistiques (JS) vit dans
  `nicsoft/web/static/app_exercices.js`, extrait d'`app.js` à l'issue #459 (étape 1 du
  découpage par écran) — jamais dans `app.js` lui-même désormais.
- **Périmètre** : uniquement les lignes personnelles et les Drills (`ouverture.get("source")`
  truthy — nom de fichier PGN pour une ligne seule, `"drill"` pour un Drill). Le catalogue
  Polyglot n'a pas de `source` : jamais de statistiques pour lui.
- **Persistance** : `data/mes_lignes_stats.json`, à côté de `mes_lignes.json` — hors dépôt.
  `load_stats()`/`save_stats()` ne lèvent jamais : fichier absent ou abîmé → structure vide
  + un log `WARNING`, jamais une exception qui empêcherait de jouer.
- **Clé de position** (`position_key()`) = `board_fen + "_" + "w"/"b"` — indépendante de la
  ligne qui y mène : une position partagée par plusieurs lignes (même prefixe ou
  transposition) accumule ses essais/erreurs dans une seule entrée, attribuée à TOUTES les
  lignes encore possibles au moment du passage (`_stats_possible_lines()` dans `exercices.py`).
- **Attribution d'une ligne terminée** : à la fin naturelle d'une ligne (jamais sur abandon),
  `_finalize_line_stats()` compare `board.move_stack` (UCI) à `ligne["line"]` de chaque entrée
  de `self._lignes_for_stats` — égalité exacte requise. Pour un Drill, `_lignes_for_stats` =
  la liste réelle des lignes sélectionnées (pas l'ouverture synthétique `drill_multi`).
- **Aucune trace sur abandon** (issue #448) : `_record_stats_success()` ne fait que buffériser
  chaque passage de position réussi (`self._this_line_passages`) — jamais écrit dans
  `self.data["positions"]` avant `_finalize_line_stats()`. Un abandon (`_reset_stats_passage_state()`,
  retour menu, `exercice_retry` avant la fin) jette ce tampon : ni essai de ligne, ni passage de
  position, même pour une position déjà réussie avant l'abandon — décision d'Alain, issue #448.
- **Bilan condensé PAR LIGNE** (`build_report`, issue #448 — remplace l'ancien bilan par
  position de l'issue #442) : pour chaque ligne jouée au moins une fois jusqu'au bout,
  `ExerciceStats.line_top_errors()` agrège ses 5 erreurs les plus fréquentes (numéro de coup,
  coup attendu, mauvais coup, nombre de fois), triées par ligne de la plus ratée à la moins
  ratée (nombre total d'erreurs) au sein de chaque groupe. `réussites`/`essais` viennent
  directement de `line_summary()` (`played`/`flawless`), inchangés depuis #442 — aucune
  reconstruction nécessaire pour les données déjà enregistrées. `on_exercice_bilan_get`
  (`server.py`) filtre désormais vraiment `mes_lignes` sur `data["groupe"]` quand ce champ est
  fourni (bouton 📋 d'un seul groupe) — avant #448 il était ignoré, le bouton par groupe copiait
  le bilan global comme le bouton général.
- **Temps moyen par ligne** : moyenne des durées, pauses/imprévus exclus par seuil statistique
  (`_average_duration()` — 3× la médiane, plancher 60 s), PAS par soustraction d'un temps de
  pause instrumenté (aucun évènement pause/reprise n'existe côté Exercices). L'historique brut
  n'est jamais tronqué, seule la moyenne affichée filtre les valeurs aberrantes.
- **Remise à zéro** : totale (`reset(None)`) met à jour `reset_at` (date de période). Partielle
  (`reset(line_keys)`, par groupe) ne touche jamais `reset_at` global ; une position n'est
  retirée que si TOUTES les lignes de son passage appartiennent au groupe remis à zéro.
- **i18n du bilan copiable** : construit côté Python (`build_report`/`_render_clipboard_text`)
  via les clés `exercices.bilan.*`, lues directement dans
  `nicsoft/web/static/i18n/<locale>.json` (jamais de texte dupliqué en dur) — c'est le seul
  texte applicatif produit côté serveur plutôt que par `t()` JS, car il doit être un texte brut
  complet (presse-papiers), pas un fragment DOM.
- **Tirage du Drill PAR LIGNE ENTIÈRE, jamais par embranchement** (`DrillSession._pick_drill_line`,
  appelée une fois par passage dans `_reset_stats_passage_state`, issue #456 — remplace l'ancien
  livre virtuel fusionné indexé par position) : une ligne tirée parmi `_lignes_for_stats` dicte
  tous les coups (adversaire ET joueur) jusqu'à SA fin (`_get_book_moves` indexe le N-ième coup de
  la ligne tirée, jamais une position) ; `_stats_possible_lines` renvoie alors toujours cette seule
  ligne. Corrige 2 bugs : tirage déséquilibré (un choix par embranchement favorisait les groupes se
  ramifiant tôt) et lignes courtes qui ne se terminaient jamais (position finale partagée par
  transposition avec une ligne plus longue → elle en empruntait les coups). Anciennes statistiques
  à `line_keys` multiples (plusieurs lignes possibles à la fois) : ambiguës, ignorées par
  `line_top_errors`/`line_top_good_moves`/`line_recent_miss_score` (comparaison stricte
  `line_keys == [line_key]`) plutôt que dupliquées sous chaque ligne — jamais migrées.
- **Tirage pondéré « lignes ratées en priorité » du Drill** (`DrillSession._line_weight`,
  `ExerciceStats.line_recent_miss_score`, issue #443, appliqué PAR LIGNE depuis #456) : coché via
  `#ex-drill-priorite` — poids 1.0..`_DRILL_PRIORITY_CAP` par moyenne mobile (`_ema_miss_rate`,
  décroît vers 1.0 après des réussites) sur les passages de la ligne ; jamais appliqué si décoché
  ou hors Drill.
- **Case indépendante « lignes jamais jouées »** (`#ex-drill-priorite-neuves`,
  `DrillSession._prioritize_new`, `ExerciceStats.line_ever_played`, issue #449) : poids
  `_DRILL_PRIORITY_CAP` net (pas de moyenne mobile) tant que la ligne tirée n'a jamais été
  terminée une seule fois ; retombe à 1.0 dès sa 1ère fin de ligne (abandon exclu, même notion
  que `_finalize_line_stats`). Combinable avec la case « lignes ratées » : `_line_weight` retient
  le MAX des deux scores, jamais leur somme. Aide « ? » commune aux deux cases : modal i18n
  `exercices.drill.aide_*`, même pattern que `ouvrirAidePanier()`.
- **Mémorisation des 2 cases de priorité du Drill, CÔTÉ SERVEUR** (`drill_prioritize_missed`/
  `drill_prioritize_new`, `data/config.json` via `config_manager.py`, issue #478 — remplace
  l'ancien `localStorage`, lié à l'adresse complète de la page/port, qui changeait d'un
  lancement d'AlChess à l'autre) : écrites via l'évènement `config_save` existant
  (`exDrillSavePrioritizePref`/`exDrillSavePrioritizeNewPref`, `app_exercices.js`), lues et
  jointes à `_exercices_menu_payload()` (`game_manager_modes/exercices.py`) à chaque
  (ré)affichage de l'écran Exercices ; décochées par défaut tant qu'aucun choix n'a été fait.
  `exLancerDrill()` lit l'état réel des 2 cases dans le DOM au moment du lancement, jamais une
  valeur en cache qui pourrait être désynchronisée.
- **Remise à zéro par ligne** (`exercice_stats_reset` avec `scope: "line", source: <clé>`,
  bouton par ligne dans « Mes statistiques », issue #449) : réutilise `ExerciceStats.reset`
  avec un ensemble à une seule clé — mêmes garanties que la remise à zéro par groupe (positions
  partagées conservées si une autre ligne les rend encore possibles), `reset_at` global jamais
  modifié. Une ligne remise à zéro (seule ou via son groupe) redevient aussitôt « jamais jouée »
  pour la case ci-dessus. La date « Depuis le … » affichée par l'écran reste celle du dernier
  `reset(None)` TOTAL — une remise à zéro partielle (ligne ou groupe) ne l'avance jamais.
- **Grand V de fin de ligne** (`#ex-line-done-check`, issue #448) : overlay translucide
  superposé à `#ex-board` (dans `#ex-board-box`, jamais vidé par `exBuildBoard()`), affiché par
  `exShowLineDoneCheck()` sur `exercice_end_of_line`, retiré par `exHideLineDoneCheck()` au début
  de la ligne suivante (`exercice_wait_position`/`exercice_init`) ou après ~1.8 s — toujours
  `pointer-events: none`, ne bloque jamais de clic. Rien de physique (LEDs inchangées).
- **« Bon coup aussi » (issue #450)** : un coup hors théorie dont la perte vs le coup préparé
  (`book_moves[0]`) est `< BON_COUP_AUSSI_SEUIL_PIONS` (0.3 pion, exercices.py) selon une
  évaluation Stockfish rapide (`EngineManager.evaluate_move_loss_vs`, limite de TEMPS
  `_BON_COUP_AUSSI_TIME_LIMIT` = 0.5 s, `multipv=2`/`root_moves=[joué, préparé]`) va dans
  `_cur_good`/`good_uci` au lieu de `_cur_wrong`/`wrong_uci` : jamais un essai raté (`attempts`
  reste à 1), jamais dans `line_top_errors`, la ligne reste « réussie sans faute ». Affiché à
  part (`top_goods`/`line_top_good_moves`, clé i18n `exercices.bilan.ligne_bon_coup_aussi`),
  jamais mélangé aux erreurs. Le coup préparé reste exigé pour continuer (comportement
  inchangé) ; moteur absent/erreur/lent → repli silencieux sur « erreur » (comportement d'avant
  l'issue). Portée : `_stats_enabled` uniquement (lignes perso + Drill), comme le reste de ce
  fichier — jamais le catalogue Polyglot.
- **Ctrl+clic sur une carte « ★ Mes lignes » → import Lichess** (`exOuvrirLigneSurLichess`/
  `_exBuildLignePgn`, issue #486) : ouvre `lichess.org/paste?pgn=...` (PGN construit via chess.js,
  coups = `o.line` sinon repli `o.init` — jamais concaténés, `line` contient déjà les coups de
  départ). Exclu sur la case à cocher (toggle normal) ; sur les boutons Jouer, déjà hors d'atteinte
  via leur propre `stopPropagation()`.
- **Nom de la ligne de Drill révélé en fin de ligne, jamais avant** (issue #491) :
  `DrillSession._drill_line_source()` (None sur `ExerciceSession`) joint la clé `"source"` de
  `_current_line_ligne` sous `drill_line_source` aux DEUX `end_payload` de `exercice_end_of_line`
  dans `run()` (fin après un coup d'Alain ou de l'adversaire — les deux passent en pratique par le
  même bloc, `_is_in_book` revérifié en tête de boucle quel que soit le joueur qui vient de jouer).
  Côté client, `_exLigneLabel(o)` (`app_exercices.js`) calcule « groupe — Ligne N » (numéro =
  position dans `_exMesLignes` filtré par `nom`, groupe seul si une ligne) — UNIQUE calcul,
  réutilisé par la carte « Mes lignes » ET par ce nom de fin de ligne, jamais recopié. Affiché
  dans `#ex-run-info` (vide pendant un Drill) seulement si `_exIsDrill` (posé par
  `exercice_init`), effacé par `exercice_wait_position` — jamais par `exercice_free_mode`
  (« Continuer avec Stockfish » ne doit pas l'effacer).
- **Recommencer la même ligne, non comptée, en Drill** (bouton `#ex-btn-retry-same`,
  action `exercice_retry_same`, issue #493) : `ExerciceSession._restart(keep_line,
  uncounted)` — `keep_line` saute le tirage (`DrillSession._reset_stats_passage_state
  (redraw=False)` garde `_current_line_ligne`) ; `uncounted` fait sauter l'écriture dans
  `_finalize_line_stats` (bilan quand même calculé/affiché, avec `bilan["uncounted"]`).
  `_restart_same_line()` (point commun unique, issue #495 — tous les appels au bouton
  passent par là, plus jamais recopiés) calcule `uncounted=_line_pass_started() or
  _uncounted_pass` : avant tout coup de CE passage (écran d'attente ou à son tour), le
  clic est un no-op qui GARDE le statut déjà acquis (compté ou non), quel que soit le
  nombre de clics d'affilée — un 2e clic ne fait plus regagner son statut compté à une
  ligne déjà non comptée, défaut de la version #493. `run()` scindé en préambule +
  `_play_line_loop()` pour qu'un recommencement pendant `_run_free` (« Continuer avec
  Stockfish ») rappelle seulement la boucle, jamais le préambule (qui retirerait une
  2e ligne et perdrait l'indicateur). Corrige au passage un défaut préexistant :
  `exercice_retry` pendant `_wait_placement_adv` (attente du coup adverse) arrêtait la
  session au lieu de recommencer.
- **Rafraîchissement de la liste « ★ Mes lignes » au retour d'un exercice/Drill et après
  une remise à zéro** (issue #497) : les DEUX points d'entrée qui ramènent l'état à
  "exercices" — `server.py::on_action` ("exercice_back" en `exercice_running`) et
  `alchess.py::_handle_menu_action` (même atype, routé par `menu_queue`) —
  renvoient désormais `_exercices_menu_payload()` (SEULE fonction qui construit les
  données de la liste) au lieu d'un état nu ; `on_exercice_stats_reset` fait de même
  après chaque remise à zéro (totale/groupe/ligne), en plus du bilan
  `exercice_bilan_data` habituel. Fiable sans attendre l'arrêt du thread exercice : au
  moment où "exercice_back" est traité, les stats de la ligne qui vient de s'arrêter
  sont déjà sur disque (fin naturelle : `_finalize_line_stats` tourne avant l'écran de
  fin ; abandon : aucune écriture, #448) et `_exercices_menu_payload()` relit toujours
  le fichier. Côté client, `exRenderMesLignes` (app_exercices.js) vide et reconstruit
  tout le DOM à chaque appel mais conserve désormais les cases cochées/l'état
  "partiellement coché" des groupes (capturées juste avant, restaurées juste après) et
  le défilement de la PAGE — capturé en continu par un listener `scroll` tant que
  `#screen-exercices` est visible (`_exSavedScrollY`), jamais au moment de la
  reconstruction elle-même : un aller-retour par un Drill cache cet écran
  (`display:none`) le temps de la session, ce qui fait déjà redescendre
  `window.scrollY` bien avant le retour.
- **Le camp du Drill suit la ligne tirée, pas la session** (issue #499) : un Drill
  mélangeant des lignes Blancs/Noirs jouait tout avec le camp de la 1re ligne cochée
  avant cette issue. `DrillSession._apply_current_camp()` repose désormais
  `self.human_color` d'après `ligne["camp_suggere"]` à CHAQUE tirage
  (`_reset_stats_passage_state`) — défaut (ligne sans `camp_suggere`) = camp transmis
  au lancement, inchangé. `prime_first_line()` tire la 1re ligne et pose son camp AVANT
  que `_run_drill` n'envoie "exercice_init" (sinon flash de l'ancien sens de
  l'échiquier, corrigé une fraction de seconde plus tard) ; `run()` réutilise ce tirage
  via `self._primed`, jamais un 2e. `exercice_wait_position` porte aussi `human_color`
  (`ExerciceSession.human_color_str`) à chaque nouvelle ligne — "Recommencer cette
  ligne (non comptée)" ne le change jamais. Client : `_exApplyHumanColor()`
  (app_exercices.js), seul point posant `_exHumanColor`/`_exBoardFlipped`/le nom
  "Vous (Blancs/Noirs)", appelé par "exercice_init" ET "exercice_wait_position" avant
  tout rendu d'échiquier — aucun calcul de camp recopié côté navigateur.
- **Sous-groupes « Mes lignes »** (issue #517) : un seul niveau, facultatif, à
  l'intérieur d'un groupe — persisté dans `data/mes_lignes_sousgroupes.json`
  (`nicsoft/modes/exercices/sousgroupes.py`), indexé par `source` comme les
  statistiques ci-dessus, car `mes_lignes.json` est réécrit en entier à chaque
  import PGN. `get_mes_lignes()` y pose le champ `sousgroupe` de chaque ligne
  (None si non rangée ou si le groupe mémorisé diffère du groupe actuel de la
  ligne). Rangement/retrait/renommage : évènement socket
  `exercice_sousgroupe_set` (`server.py`) → `sousgroupes.set_sousgroupe()`,
  qui exige toutes les lignes du même groupe (comme le bouton 📁 Ranger côté
  client). Titre du Drill : `drill_sousgroupe_unique()` ajoute le nom du
  sous-groupe après celui du groupe si toutes les lignes en viennent.
  `apply_sousgroupes()` ignore (avec un avertissement journalisé) une
  entrée abîmée de `mes_lignes_sousgroupes.json` — texte/liste au lieu
  d'un objet, ou `"sousgroupe"` qui n'est pas un texte — plutôt que de
  planter tout le chargement de « Mes lignes » (issue #518, point 8) ;
  la ligne correspondante retombe simplement sur « non rangée ».
- **Nom d'une ligne** (champ facultatif `titre`, issue #517) : lu depuis
  l'en-tête PGN `[Variation "..."]` par `_parse_pgn_content` (import_lignes.py,
  web ET CLI) — absent/vide/"?" => pas de champ. Affiché par `_exLigneLabel()`
  (app_exercices.js, calcul unique carte + fin de Drill) à la place de
  "Ligne N" ; `_line_label()` (stats.py, bilan/copie/remise à zéro d'une
  ligne) le préfixe devant la description/les coups existants.
- **Compteurs du Drill EN COURS** (« Lignes jouées »/« Lignes vues au moins
  une fois », issue #519) : propres à la session (`DrillSession
  ._drill_lines_played/_drill_lines_seen/_drill_total_lines`), jamais lus
  depuis l'historique persisté. `_on_line_completed`/`_drill_progress` sont
  des hooks no-op sur `ExerciceSession` (même pattern que
  `_drill_line_source`) : `_on_line_completed` n'est appelé que par
  `_finalize_line_stats`, au même point que `ExerciceStats.record_line`
  (jamais sur abandon/passage « non compté », jamais deux fois — les 2
  points d'appel de `_play_line_loop` partagent ce code). Joint à
  "exercice_init" (à zéro) et "exercice_end_of_line" sous `drill_progress` ;
  le pourcentage (arrondi vers le bas) est calculé côté client
  (`_exUpdateDrillProgress`, app_exercices.js), jamais ici.
  `_on_line_completed(keys: list[str])` (issue #521) prend la LISTE des
  clés "source" correspondant à `played_ucis` (plusieurs si des lignes
  sélectionnées sont des doublons exacts), appelée UNE SEULE fois par
  `_finalize_line_stats` : « Lignes jouées » n'avance que de 1 (une seule
  vraie fin de ligne), « Lignes vues » reçoit TOUTES les clés — chaque
  doublon compte comme vu séparément. `ExerciceStats.record_line` reste
  appelé pour CHAQUE clé correspondante (inchangé) : les statistiques
  persistées par ligne ne sont pas affectées par ce correctif.
- **1er tour du Drill : toutes les lignes avant d'en répéter** (toujours
  actif, pas de case ni réglage, issue #529) : `DrillSession
  ._drill_round_remaining` (indices de `_lignes_for_stats` pas encore vus
  UNE fois dans CE Drill) restreint le pool de `_pick_drill_line` tant qu'il
  n'est pas vide — même formule de poids (`_line_weight`), donc les 2 cases
  de priorité gardent leur effet sur L'ORDRE de ce 1er tour ; une fois vide,
  jamais réinitialisé (pas de 2e tour), le tirage redevient pour toujours
  celui d'avant cette issue. `_on_real_line_end(played_ucis)` (hook no-op
  sur `ExerciceSession`, appelé par `_finalize_line_stats` au même point que
  `_on_line_completed` mais SANS filtrer sur une clé "source" ni sur un
  match de contenu) retire du tour la ligne réellement tirée par IDENTITÉ
  (`_current_line_index`, posé par `_pick_drill_line`/`prime_first_line` —
  couvre une ligne sans "source" ou dont la fin n'est reconnue par aucune
  entrée de `_lignes_for_stats`) ET toute ligne au contenu identique
  (doublons "vus ensemble", même matching que la boucle `completed_keys`).
  Jamais sur abandon ni passage « non compté » (même garde que
  `_on_line_completed`, dans le même bloc `if not uncounted:`). Le compteur
  « Lignes vues » ci-dessus n'est pas concerné.
- **Courbe des erreurs de la séance de Drill** (bouton « 📈 Courbe des
  erreurs », écran Drill en cours ET « Mes statistiques », issue #541) :
  UNIQUEMENT en mémoire, jamais écrite sur disque — `DrillSession
  ._on_drill_line_result(flawless, total_moves, wrong_moves)` (même garde
  `if not uncounted:` que `_on_real_line_end` ci-dessus, donc jamais pour
  un abandon/passage non compté/la ligne en cours) appelle le callback
  `on_curve_point` optionnel, posé par `_run_drill`
  (`nicsoft/core/game_manager_modes/exercices.py`) sur le module-global
  `_drill_curve` — remis à `[]` à CHAQUE lancement de Drill, jamais avant,
  donc consultable jusqu'au Drill suivant ou à la fermeture d'AlChess.
  `server.py::on_exercice_drill_curve_get` le relit tel quel
  (`get_drill_curve()`), sans toucher aux statistiques persistées
  (`stats.py`). Rendu en SVG pur côté client (`_exRenderCourbeErreurs`,
  app_exercices.js) : part de coups ratés par ligne + tendance lissée
  (moyenne mobile).
- **Détail par ligne de la même séance** (sous la courbe ci-dessus, issue
  #542) : callback distinct `on_line_point`/`_drill_line_points`
  (`{"key", "flawless"}`, même gate et même remise à zéro que la courbe,
  jamais fusionné dans son point) — `get_drill_line_points()`. Rendu
  client (`_exRenderCourbeDetailLignes`) regroupe par clé, résout le nom
  via `_exMesLignes`/`_exLigneLabel` (repli sur la clé brute si la ligne a
  été supprimée depuis). Texte copiable (« Copier le bilan ») :
  `stats._drill_session_lines()` + section `exercices.bilan.section_drill`
  dans `_render_clipboard_text` — résolution du nom via `_line_label()`,
  filtrée par le même `mes_lignes` (donc le même groupe) que le reste du
  bilan, absente si aucune ligne du filtre n'a de point dans la séance.
