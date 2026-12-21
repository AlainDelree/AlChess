# Changelog — Issue #454

## Paramètres : « Mes noms de joueur » enregistrés, pour orienter l'analyse dès le démarrage

### Contexte

#451 oriente l'échiquier d'analyse Noirs en bas quand l'utilisateur est le joueur Noir du
PGN, mais les identités reconnues (`_knownUserNames`) ne vivaient qu'en mémoire de la page
(nom tapé dans le formulaire Pédagogique, jamais enregistré ; pseudo Lichess, connu seulement
après une partie Lichess ou « Tester la connexion ») — tout perdu au redémarrage et au
rechargement de la page. Démarrer AlChess, aller directement dans Analyse et charger une
partie où l'utilisateur a les Noirs affichait donc Blancs en bas.

### Correctif

- `nicsoft/core/config_manager.py` : nouveau champ `player_names` (liste, `[]` par défaut,
  `data/config.json`) + `normalize_player_names()` (trim, dédoublonnage insensible à la casse
  et aux espaces), `parse_player_names_input()` (champ texte « a, b, a » → liste normalisée),
  `add_player_name()` (ajout sans doublon, enregistré immédiatement — utilisé par l'ajout
  automatique du pseudo Lichess ci-dessous).
- `nicsoft/web/server.py::on_config_save` : le champ `player_names` reçu (chaîne brute du
  champ Paramètres) est normalisé avant écriture, même mécanisme que les autres champs de
  configuration ; `on_config_get` le renvoie tel quel (pas une donnée secrète).
- `nicsoft/web/server.py::on_lichess_test_connection` : pseudo confirmé (`status="ok"`)
  ajouté sans doublon via `add_player_name()`, liste à jour renvoyée dans le résultat
  (`lichess_test_result.player_names`) pour que l'écran Paramètres la reflète tout de suite.
- `nicsoft/modes/lichess/game.py::LichessGame._apply_game_full` : pseudo réel (#431) persisté
  de la même façon dès qu'il est connu (partie réelle, reprise/reconnexion incluse — jamais de
  doublon sur une resynchronisation).
- `nicsoft/web/static/app.js` : `socket.on("config_data")` fusionne `data.player_names` dans
  `_knownUserNames` (en plus des identités apprises en session, #451) et remplit le nouveau
  champ Paramètres ; `parametresSave()` envoie son contenu brut ; `socket.on("lichess_test_result")`
  fait de même avec la liste à jour reçue du serveur. Aucun appel réseau à Lichess n'est
  jamais déclenché pour cela : seule la liste déjà enregistrée est utilisée au démarrage.
- `nicsoft/web/templates/index.html` + i18n (`fr`/`en`/`de`) : nouveau champ « Mes noms de
  joueur » (`#param-player-names`) sur l'écran Paramètres, avec texte d'aide.
- `docs/contexte/analyse_post_partie.md` : note sur cette troisième source, persistante, de
  `_knownUserNames`.

### Tests

- `nicsoft/tests/test_issue454_player_names.py` (nouveau) : fonctions pures de
  `config_manager` (défaut, normalisation, dédoublonnage), `on_config_save`/`on_config_get`,
  `on_lichess_test_connection` (ajout automatique sans doublon, aucun ajout si le jeton est
  invalide), `LichessGame._apply_game_full` (persistance du pseudo réel, pas de doublon à une
  reconnexion). Entièrement sans réseau ni matériel, `config.json` redirigé vers un fichier
  temporaire.
- `nicsoft/tests/e2e/test_issue454_player_names_e2e.py` (nouveau) : enregistrement puis
  rechargement de la liste après un « redémarrage » simulé (round-trip réel sur le
  `config.json` isolé du serveur de test, `_knownUserNames` vidé avant pour prouver que
  l'orientation vient bien de la liste rechargée) ; orientation Noirs en bas d'un PGN chargé
  directement depuis le menu, sans passer par Lichess ni le formulaire Pédagogique ; ajout
  automatique du pseudo Lichess sans doublon (callback `lichess_test_result` rejouée
  directement, aucun jeton ni appel réseau réel, même procédé que test_issue451). Une seule
  page Playwright / une seule session socket.io ; état de base (liste de noms, écran menu)
  restauré en fin de fichier.
- Suite complète `pytest nicsoft/tests -m "not hardware"` lancée deux fois à priorité basse :
  3130 passés, 91 sautés, 1 désélectionné aux deux lancements (aucune régression).
