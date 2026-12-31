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

# Issue #508, étape 5b (2/2) : « Tirer au hasard » (écran « Nouvelle
# position ») — durée maximale (secondes) pour TOUT le tirage avec les
# tables (tous essais confondus), au-delà de laquelle generer_position()
# s'arrête avec un message clair plutôt que de continuer jusqu'à
# FINALE_TABLEBASE_MAX_ESSAIS (jusqu'à 300 essais, sans cette limite).
FINALE_TABLEBASE_TIRAGE_TIMEOUT_S = 15

# Issue #513, point 9 : nombre maximal d'appels au service en ligne dédiés à
# la vérification de « Mat pas avant N coups » (tirage par matériel, tables)
# pour UN SEUL tirage — une valeur hors d'atteinte avec le matériel choisi
# (ex. 12 coups avec une dame seule) pouvait sinon déclencher un appel par
# essai (près de 200 pour un seul tirage, mesuré). Au-delà, le tirage échoue
# normalement (comme si FINALE_TABLEBASE_MAX_ESSAIS était atteint).
FINALE_TABLEBASE_MAT_PAS_AVANT_MAX_APPELS = 30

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

# Mode "Mes puzzles" (issue #550) : bibliothèque JSON des puzzles personnels
# d'Alain (distincte des puzzles Lichess, jamais mélangées) — hors Git,
# comme le reste de DATA_DIR.
MES_PUZZLES_PATH = DATA_DIR / "mes_puzzles" / "mes_puzzles.json"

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
# ChessCoach (FINALE_SEUIL_GAGNANT_INUTILE_DEMI_COUPS). Seuil de REPLI
# UNIQUEMENT depuis l'issue #490 (voir les trois réglages suivants) : la DTZ
# locale n'est plus la source principale pour ce verdict dès que le service
# Lichess répond avec une vraie distance au mat.
FINALE_SEUIL_GAGNANT_INUTILE_DEMI_COUPS = 6

# Case "Montrer le coup que j'aurais dû jouer", verdict "gagnant mais
# inutile" AVEC LA VRAIE DISTANCE AU MAT (issue #490) : la DTZ locale
# (ci-dessus) mesure la distance jusqu'au prochain coup de pion/la prochaine
# prise, pas jusqu'au mat — quasiment toujours petite dans une finale de
# pions, ce qui laisse passer des coups qui perdent 2 coups entiers ou plus
# (voir docs/contexte/finales.md). Quand le coup d'Alain garde le gain, dans
# une position couverte par les tables Syzygy LOCALES (<=5 pièces, seule
# condition d'entrée dans cette branche — voir finale_coup_du.py), le
# service de tables Lichess est interrogé pour la VRAIE distance au mat
# (DTM) de chaque coup candidat ; signalé si elle dépasse celle du meilleur
# coup d'AU MOINS ce seuil (demi-coups, "au moins" — pas "dépasse
# strictement" comme le seuil DTZ ci-dessus). Délai max par cette requête
# PRÉCISE (secondes) et durée de la pause après un échec (secondes, ~1
# minute — pour ne pas ralentir chaque coup d'une partie hors connexion) :
# voir nicsoft/modes/finales/finale_tablebase.py::distances_dtm_coups.
# Service absent/lent/sans DTM exploitable : repli silencieux sur le seuil
# DTZ local ci-dessus, jamais de message d'erreur.
FINALE_SEUIL_GAGNANT_INUTILE_DTM_DEMI_COUPS = 4
FINALE_TABLEBASE_DTM_TIMEOUT_S = 1.0
FINALE_TABLEBASE_DTM_PANNE_S = 60

# « Répétition guidée »/« Répétition sans filet » (issue #500, étape 4b) :
# courte pause (secondes) avant d'afficher un coup de la recette joué tout
# seul par l'adversaire (y compris le tout premier, si la position de
# départ lui donne le trait) — pour que ce coup se voie, même s'il n'exige
# aucun calcul (simple lecture dans le PGN, contrairement à la réflexion du
# moteur en partie libre). Propre à AlChess (absent de ChessCoach, qui
# n'anime jamais ce délai côté serveur) : voir docs/contexte/finales.md.
FINALE_REPETITION_PAUSE_S = 0.6
