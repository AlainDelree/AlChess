# Changelog — Issue #486

## Mes lignes : Ctrl+clic sur une carte pour l'ouvrir dans l'import Lichess

### Contexte

Dans l'écran Exercices, onglet « ★ Mes lignes », Alain voulait pouvoir ouvrir une ligne sur
Lichess, dans la page « Importer une partie » (`lichess.org/paste`), sans copier le PGN à la main.

### Comportement

- Ctrl+clic sur la carte d'une ligne (`app_exercices.js::exRenderMesLignes`) ouvre un nouvel onglet
  sur `https://lichess.org/paste?pgn=<PGN encodé>`, même procédé que le bouton existant « Analyser
  sur Lichess » des problèmes (adresse fixe en https, contenu encodé, `noopener,noreferrer`). Rien
  n'est importé tant qu'Alain ne clique pas lui-même sur le bouton d'import, dans son propre
  navigateur, avec son propre compte — aucun jeton nécessaire côté AlChess.
- PGN construit via chess.js (`_exBuildLignePgn`) : coups UCI de `o.line` (tous les coups depuis la
  position initiale, départ inclus) si présent, sinon repli sur `o.init` seul (lignes legacy) —
  jamais une concaténation des deux, `o.init` n'étant qu'un sous-ensemble déjà compté dans
  `o.line`. Résultat `*`, en-tête `Event` (nom du groupe, suffixé « — Ligne N » quand le groupe a
  plusieurs lignes, comme sur la carte) et `ECO` s'il est connu. `Event`/`ECO` échappés
  (`_exPgnEscapeHeaderValue` : backslash, guillemets, retours à la ligne) avant d'être passés à
  chess.js, qui ne le fait pas lui-même.
- Ligne vide ou coup illégal : `_exBuildLignePgn` renvoie `null`, `exOuvrirLigneSurLichess` affiche
  un toast d'erreur (`exercices.carte.lichess_import_echec`) et n'ouvre aucun onglet.
- Ctrl+clic exclu sur la case à cocher (et son libellé, qui ne se coche plus au Ctrl+clic — seul un
  clic simple la coche désormais via le comportement natif du `<label>`) ; les boutons « Jouer »
  restent hors d'atteinte via leur propre `event.stopPropagation()`, déjà en place. Infobulle sur la
  carte (`exercices.carte.lichess_ctrl_clic`, fr/en/de).

### Divers

- `test_issue445_erreur_inattendue.py` : commentaire corrigé (annonçait encore un délai de
  déconnexion de 5 s, passé à 30 s depuis #483 — `server.py::_DISCONNECT_TIMEOUT`).
