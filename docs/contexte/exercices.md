# AlChess — Statistiques Exercices/Drill (`stats.py`)

Lire avant toute tâche touchant `nicsoft/modes/exercices/stats.py`, l'instrumentation
de `ExerciceSession`/`DrillSession` (essais/erreurs) ou l'écran « Mes points faibles ».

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
- **Tirage pondéré « lignes ratées en priorité » du Drill** (`DrillSession._fork_weight`,
  `ExerciceStats.line_recent_miss_score`, issue #443) : coché via `#ex-drill-priorite`
  (persisté client en `localStorage`, jamais côté serveur) — poids 1.0..`_DRILL_PRIORITY_CAP`
  par moyenne mobile (`_ema_miss_rate`, décroît vers 1.0 après des réussites) sur les passages
  de chaque ligne encore possible à l'embranchement ; jamais appliqué si décoché ou hors Drill.
