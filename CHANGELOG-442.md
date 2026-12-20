# Changelog — Issue #442

## Exercices ouverture : statistiques d'erreurs par ligne et par coup (Drill et lignes personnelles)

### Contexte

Aucune trace n'était conservée entre deux séances de Drill : impossible de savoir quelles
lignes personnelles étaient le plus souvent ratées, à quel coup, ni en combien d'essais après
un « Hors théorie ».

### Fonctionnement

- **Nouveau module `nicsoft/modes/exercices/stats.py`** : persiste dans
  `data/mes_lignes_stats.json` (à côté de `mes_lignes.json`, hors dépôt) — par position (nombre
  de passages, essais, mauvais coups) et par ligne personnelle (nombre de fois jouée jusqu'au
  bout, nombre de fois sans faute, date de la dernière séance, temps moyen). Fichier absent ou
  abîmé → on repart de zéro, jamais d'exception. Ne concerne que les lignes personnelles et les
  Drills (jamais le catalogue Polyglot).
- **`ExerciceSession`/`DrillSession` (`exercices.py`)** instrumentées : un coup hors théorie
  complet compte un essai (jamais une pièce simplement soulevée/reposée) ; une position
  partagée par plusieurs lignes attribue l'erreur à toutes les lignes encore possibles à ce
  moment-là ; le temps d'une ligne se mesure du premier coup humain à sa fin réelle — une ligne
  abandonnée en cours n'est jamais comptée (ni « jouée », ni dans le temps).
- **Moyenne de temps** : les passages anormalement longs (pause, fenêtre en arrière-plan,
  attente du plateau) sont exclus de la moyenne affichée par un seuil statistique (3× la
  médiane, plancher 60 s) — jamais retirés de l'historique brut, aucun évènement pause/reprise
  n'existant côté Exercices pour les soustraire précisément.
- **Interface** : indication « jouée N fois — M sans faute — durée moyenne » sur chaque carte
  de ★ Mes lignes (+ repère 🔥 pour les lignes souvent ratées) et sur l'en-tête de chaque
  groupe ; nouvel écran « Mes points faibles » (positions les plus ratées, triées, mini
  échiquier, mauvais coups, répartition 1er/2e/3e+ essai) ; bilan de fin de ligne dans le cadre
  existant ; bouton « 📋 Copier le bilan » (texte brut, presse-papiers ou zone de secours
  sélectionnable) et remise à zéro (totale ou par groupe) avec rappel de copier avant et date de
  la dernière remise à zéro retenue.
- **Nouveaux évènements socketio** : `exercice_bilan_get`/`exercice_bilan_data` (bilan complet
  ou filtré par groupe) et `exercice_stats_reset` (`scope: "all"|"group"`).
- **i18n** : le texte du bilan copiable est construit côté Python (`stats.py::build_report`) en
  lisant directement les clés `exercices.bilan.*` dans
  `nicsoft/web/static/i18n/<locale>.json` — seul texte applicatif généré côté serveur plutôt
  que par `t()` JS, car il doit sortir en texte brut complet, pas en fragment DOM.
- **Documentation** : nouveau fichier de domaine `docs/contexte/exercices.md` (persistance,
  attribution des positions partagées, règle d'exclusion des passages anormaux, remise à zéro).
  `CONTEXTE.md` non modifié (déjà proche de sa limite de 3700 caractères) — son index ne pointe
  donc pas encore vers ce nouveau fichier de domaine.
