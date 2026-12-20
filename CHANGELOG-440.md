# Changelog — Issue #440

## Écran d'analyse : ne plus afficher les informations de la partie précédente après l'import d'un PGN

### Contexte

À la fin d'une partie Lichess classée, l'écran de révision affiche « Partie classée — nouvelle cote : 1667 (+10) ». Si l'utilisateur charge ensuite un autre PGN depuis ce même écran (coller, fichier, bibliothèque personnelle, « Mes parties AlChess » ou classeur), cette ligne restait affichée alors qu'elle ne concernait plus la partie chargée.

### Cause

`parsePgn()` (`nicsoft/web/static/app.js`) est le seul chemin emprunté par tout chargement de PGN depuis l'écran de révision déjà ouvert (tous les appelants : collage, import de fichier, bibliothèque personnelle, « Mes parties AlChess », classeur de session). Seul `socket.on("app_state")` pour `state === "game_over"` réinitialisait `_lichessRatedInfo`/`_gameSource` — un évènement jamais émis par ce chemin, puisque le serveur considère l'écran déjà dans l'état `game_over`. `_lichessRatedInfo` restait donc celui de la dernière partie Lichess réellement terminée.

### Informations résiduelles passées en revue

- **Ligne classée/amicale + nouvelle cote** (`_lichessRatedInfo`/`rv-lichess-rated-info`) : résiduelle, corrigée — réinitialisée à `null` dans `parsePgn()`.
- **`_gameSource`** : résiduel (gardait `"lichess"`), corrigé par la même occasion (`"externe"`), bien que cette variable ne pilote plus aucune branche de code à ce jour (`grep` : aucun `_gameSource ===`) — remis à jour par cohérence avec l'état réellement affiché.
- **Titre de la carte** (`gameover-title`) : déjà correct — `parsePgn()` le remplace toujours par `t("game.revision_pgn")`.
- **Noms des joueurs** (`player-top-name`/`-bottom-name`) : déjà correct — `_reviewSetTopBottomNames()` est toujours appelé avec les en-têtes du nouveau PGN.
- **Résultat/info de partie** (`rv-game-info`, `gameover-result`) : déjà correct — toujours réécrits depuis les en-têtes du PGN chargé.
- **État de l'analyse** (`_isAnalysed`) : déjà correct — toujours recalculé depuis les commentaires du nouveau PGN.
- **Flèches/barre d'évaluation** : déjà correct — tenues à jour par position (FEN), pas par partie mémorisée ; un évènement `lichess_new_rating` tardif de la partie précédente ne réaffiche plus rien (`_lichessRenderRatedInfo()` : `_lichessRatedInfo` null → aucun texte).

### Correction

`parsePgn()` réinitialise `_lichessRatedInfo = null` (+ `_lichessRenderRatedInfo()` pour masquer immédiatement la ligne) et `_gameSource = "externe"` avant de peupler la révision avec le nouveau PGN.

### Non-régression

Une partie Lichess classée qui vient de se terminer continue d'afficher classée/amicale + nouvelle cote comme avant (chemin `socket.on("app_state")` inchangé).

### Tests

`nicsoft/tests/e2e/test_issue440_review_pgn_reset_e2e.py` : fin de partie Lichess classée (cote affichée) puis chargement d'un autre PGN depuis l'écran déjà ouvert → la ligne disparaît (vérifié : le test échoue sans le correctif) ; un évènement `lichess_new_rating` tardif ne la fait pas réapparaître ; titre/noms de la partie précédente absents ; non-régression (fin de partie classée toujours affichée) vérifiée séparément.
