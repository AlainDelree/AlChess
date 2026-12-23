"""Chemins centralisés pour AlChess.

Toujours importer depuis ici plutôt que de construire les chemins à la main.
La variable d'environnement ALCHESS_DIR permet de forcer le répertoire.
Par défaut, on remonte depuis la position de ce fichier (nicsoft/config.py →
parent = projet), ce qui fonctionne quelle que soit la lettre de lecteur ou
le dossier d'installation (Linux, Windows, clé USB…).
"""

import os
import pathlib

# nicsoft/config.py → parent = nicsoft/ → parent.parent = racine projet
_pkg_root = pathlib.Path(__file__).parent.parent

if os.environ.get("ALCHESS_DIR"):
    APP_DIR = pathlib.Path(os.environ["ALCHESS_DIR"])
elif (_pkg_root / "nicsoft").exists():
    APP_DIR = _pkg_root
else:
    APP_DIR = pathlib.Path.home() / "NicLink"

DATA_DIR    = APP_DIR / "data"
GAMES_DIR   = APP_DIR / "games"
LOGS_DIR    = APP_DIR / "logs"
ENGINES_DIR = APP_DIR / "engines"

# Mode Finales (issue #458, socle A — portage ChessCoach) : tables Syzygy
# 3-4-5 pièces, déposées manuellement par Alain (292 fichiers, jamais dans
# le dépôt). Réglable (ex. tests, autre machine) ; absent ou vide sur
# Windows notamment — nicsoft/modes/finales/syzygy_tables.py se replie alors
# silencieusement (aucune exception), avec repli sur le service en ligne
# puis Stockfish seul (voir docs/contexte/finales.md).
SYZYGY_PATH = DATA_DIR / "syzygy"

# Mêmes noms et valeurs que ChessCoach (dossier conceptuel de l'issue #458) —
# seuls les modules de nicsoft/modes/finales/ les lisent.

# Case "Adversaire varié" : écart maximal en DEMI-COUPS (périmètre Syzygy)
# ou en CENTIPAWNS (repli moteur) à la meilleure distance/évaluation pour
# qu'un coup reste candidat au tirage.
FINALE_ADVERSAIRE_VARIE_MARGE_DEMI_COUPS = 4
FINALE_ADVERSAIRE_VARIE_MARGE_CP = 30

# Bouton "Position au hasard" : nombre maximal de tirages avant un échec
# clair, et distance DTZ minimale (demi-coups) exigée pour un verdict
# gagnant déterminé par les tables.
FINALE_HASARD_MAX_ESSAIS = 200
FINALE_HASARD_DISTANCE_MIN_DEMI_COUPS = 10

# Mode "Finales aléatoires (tables)" : service gratuit de tables de Lichess
# (aucune clé ni jeton), jusqu'à 7 pièces rois compris. Délai maximal par
# requête avant repli sur les tables Syzygy locales, plafond de tirages, et
# valeur de départ du champ "mat pas avant N coups" (coups complets).
FINALE_TABLEBASE_URL = "https://tablebase.lichess.ovh"
FINALE_TABLEBASE_TIMEOUT_S = 6
FINALE_TABLEBASE_MAX_ESSAIS = 300
FINALE_TABLEBASE_MAT_PAS_AVANT_DEFAUT = 4

# Mode "Finales aléatoires (Stockfish)" : matériel quelconque, verdict
# ESTIMÉ (probabilités WDL /1000) — plafond d'essais/temps de recherche par
# essai, seuils de catégorie gagnant/perdant/écrasant, marge exigée pour
# qu'un coup compte comme une erreur.
FINALE_STOCKFISH_MAX_ESSAIS = 40
FINALE_STOCKFISH_GENERATION_TEMPS_S = 0.15
FINALE_STOCKFISH_SEUIL_GAGNANT = 600
FINALE_STOCKFISH_SEUIL_PERDANT = 600
FINALE_STOCKFISH_SEUIL_ECRASANT = 950
FINALE_STOCKFISH_MARGE_ERREUR = 150

# Mode Finales (issue #464, socle B bis — portage ChessCoach) : bibliothèque
# JSON de positions-types (finales.py) et dossier des recettes PGN
# (finale_demos.py) — mêmes formats que ChessCoach pour que les données
# existantes d'Alain se chargent sans conversion, mais emplacements propres
# à AlChess (sous-dossier "finales" de DATA_DIR) plutôt que ceux de
# ChessCoach (voir docs/contexte/finales.md).
FINALES_PATH = DATA_DIR / "finales" / "finales.json"
FINALE_DEMOS_DIR = DATA_DIR / "finales" / "demos"

# Bouton "Ajouter une recette PGN" : taille maximale acceptée pour le texte
# PGN fourni (fichier choisi ou texte collé), en octets UTF-8 — même valeur
# que ChessCoach.
FINALE_DEMO_AJOUT_MAX_OCTETS = 200_000

# Import PGN du mode "Travail de finales" : en dehors du périmètre des
# tables Syzygy, en-dessous de ce seuil (centipawns, valeur absolue, du
# point de vue du camp d'Alain), la position est considérée comme une
# estimation de nulle plutôt que gagnante/perdante — même valeur que
# ChessCoach.
FINALE_IMPORT_SEUIL_NULLE_CP = 30

# "Répétition guidée" : hors du périmètre des tables Syzygy, un coup hors
# recette est jugé "aussi valable" si l'évaluation Stockfish de la position
# qui en résulte ne perd pas plus de cette marge (centipawns) par rapport à
# celle du coup de la recette — même valeur que ChessCoach (délibérément
# distincte de FINALE_ADVERSAIRE_VARIE_MARGE_CP, deux décisions différentes).
FINALE_REPETITION_MARGE_CP = 30

# Case "Montrer le coup que j'aurais dû jouer" (issue #489) : verdict
# "gagnant mais inutile" (tables Syzygy, coup qui garde le gain mais dont la
# distance corrigée — ou, pour un coup de pion/une prise, la distance de la
# phase suivante, voir syzygy_tables.distance_corrigee — dépasse celle du
# meilleur coup de plus que ce seuil, en DEMI-COUPS). Même nom/valeur que
# ChessCoach (FINALE_SEUIL_GAGNANT_INUTILE_DEMI_COUPS).
FINALE_SEUIL_GAGNANT_INUTILE_DEMI_COUPS = 6
