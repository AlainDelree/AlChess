# Changelog — Issue #418

## Lichess : le rejeu après annulation garde les réglages (humain, cadence…) + choix de la cadence favorite par défaut

### Avant

Quand l'adversaire d'une partie Lichess classée quittait avant son premier coup, AlChess affichait la fenêtre « Partie annulée » avec deux boutons : « Rejouer avec les mêmes réglages » et « Retour au menu ». Cliquer sur « Rejouer avec les mêmes réglages » après une partie contre un humain lançait une recherche contre l'IA de Lichess — au moins le type d'adversaire n'était pas conservé.

Par ailleurs, la cadence proposée par défaut avant toute partie Lichess (10+0/15+10/30+0/60+0/90+30) était toujours 15+10, sans moyen de la changer.

### Cause

`LichessGame._notify_unexpected_end()` (`nicsoft/modes/lichess/game.py`) construit `replay_settings` (transmis au navigateur via l'évènement `lichess_aborted`) avec `level`/`cadence`/`color`/`player` seulement — ni `opponent_type` ni `rated`. Côté navigateur, `lichessAbortedReplay()` (`app.js`) relayait ces quatre champs dans son `sendAction({type: "start_lichess", ...})` sans jamais y ajouter `opponent_type`/`rated`. Or `launch_lichess()` (`nicsoft/core/game_manager_modes/lichess.py`) lit `config.get("opponent_type") or "ai"` : en l'absence de ce champ, il retombe systématiquement sur `"ai"`, quel qu'ait été l'adversaire réel de la partie annulée.

### Quand la fenêtre « Partie annulée » apparaît réellement

`_UNEXPECTED_END_STATUSES = {"aborted", "noStart", "unknownFinish"}` (déjà en place avant cette issue, #415) — ces trois statuts, et eux seuls, déclenchent `lichess_aborted` :

| Cas | Statut Lichess | Fenêtre affichée | Titre/message | Bouton Rejouer |
|---|---|---|---|---|
| Classée ou amicale, adversaire parti **avant** le premier coup de chacun | `aborted`/`noStart` | Oui | « Partie annulée » (`lichess.annulee_titre`/`lichess.annulee_avant_debut`) | Oui, relance la même sorte de partie |
| Flux coupé sans statut de fin confirmé, cause inconnue (#415) | `unknownFinish` | Oui | Neutre, jamais « annulée » (`lichess.fin_inconnue_titre`/`lichess.fin_cause_inconnue`) | Oui — relancer avec les mêmes réglages reste pertinent (aucune partie conclue) |
| Adversaire parti **après** son premier coup (sur Lichess, une partie ne peut plus être annulée après le premier coup de chaque camp) | mat/nulle/abandon/temps, etc. | Non | Écran d'analyse normal (`game_over`) | Non, sans objet |
| Abandon/annulation demandé par l'utilisateur lui-même, ou retour menu explicite pendant la partie | — | Non | Comportement déjà existant (#311) | Non |

Classée vs amicale n'a aucune incidence sur l'apparition de la fenêtre — seul le moment du départ de l'adversaire (avant/après le premier coup) la détermine, ce que Lichess lui-même impose (`aborted` n'existe, côté API, que pour une partie non commencée). Ce comportement était déjà correct avant cette issue (établi par lecture du code, aucune modification nécessaire sur ce point) — seul le contenu de `replay_settings` était en cause.

### Correctif

**1. Rejeu fidèle (point 1)** — `replay_settings` transmet désormais aussi `opponent_type` (`"ai"` si `self._opponent_is_ai`, sinon `"human"`) et `rated` (`self.rated`, tous deux lus depuis le `gameFull` confirmé par Lichess, jamais devinés) ; `lichessAbortedReplay()` les relaie dans son `sendAction()`. Plus aucune bascule implicite vers l'IA : le rejeu relance exactement le même type de partie, classée/amicale, cadence et couleur.

**2. Cadence favorite par défaut (point 4)** — nouveau réglage `lichess_favorite_cadence` (`config.json`, défaut `""` = aucune favorite), mémorisé via le mécanisme déjà existant (`config_get`/`config_save`, même principe que `lichess_puzzle_session_size`). Écran de configuration Lichess : bouton « ☆ Définir comme cadence par défaut » à côté de `#cfg-lichess-cadence` (`lichessSetFavoriteCadence()`), devenant « ★ Cadence par défaut » (désactivé) une fois que la sélection courante EST la favorite ; note `#lichess-cadence-favorite-note` indiquant toujours la cadence favorite résolue. Appliquée comme sélection initiale à chaque ouverture de l'écran (`_lichessApplyFavoriteCadenceSelection()`, appelée depuis le handler `config_data`). Repli silencieux sur `15+10` (comportement actuel inchangé) si absente ou invalide (validé contre `_LICHESS_CADENCE_KEY_FAMILY`, seule liste de référence des préréglages proposés — jamais une seconde liste). Cette favorite n'influence jamais le rejeu après annulation (qui reprend toujours la cadence de la partie annulée elle-même).

### Fichiers modifiés

- `nicsoft/modes/lichess/game.py` : `_notify_unexpected_end()` ajoute `opponent_type`/`rated` à `replay_settings`.
- `nicsoft/web/static/app.js` : `lichessAbortedReplay()` relaie `opponent_type`/`rated` ; nouveau mécanisme de cadence favorite (`_lichessFavoriteCadence`, `_lichessResolvedFavoriteCadence()`, `_lichessApplyFavoriteCadenceSelection()`, `_lichessUpdateCadenceFavoriteUI()`, `lichessSetFavoriteCadence()`), branché dans le handler `config_data` et `_refreshDynamicLabels()`.
- `nicsoft/web/templates/index.html` : note + bouton favorite à côté de `#cfg-lichess-cadence`.
- `nicsoft/core/config_manager.py` : nouvelle clé par défaut `lichess_favorite_cadence: ""`.
- `nicsoft/web/static/i18n/fr.json`/`en.json`/`de.json` : `lichess.cadence_favorite_actuelle`, `lichess.cadence_definir_favorite`, `lichess.cadence_est_favorite`, `toast.lichess_cadence_favorite_definie`.
- `nicsoft/tests/test_issue418_lichess_replay_settings.py` (nouveau) : `replay_settings` fidèle (humain classée/amicale, IA, cadence différente, jamais de bascule implicite), non-régression #311/#415 (titre/message/signal).
- `nicsoft/tests/e2e/test_issue418_lichess_replay_and_favorite_cadence_e2e.py` (nouveau) : transmission réelle par `lichessAbortedReplay()` (humain classée/amicale/autre cadence, IA reste IA, fenêtre sans réglages, disponible aussi pour `unknownFinish`) ; cadence favorite (résolution, défaut, repli sur invalide, bouton, persistance réelle après "relance" simulée, indépendance vis-à-vis du rejeu).
- `docs/contexte/lichess.md` : règle réutilisable ajoutée (une ligne, cause du bug + mécanisme de la cadence favorite).
