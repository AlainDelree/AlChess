# Changelog — Issue #564

## Lichess — le jeton ne suit plus les redirections vers un autre serveur

**VERDICT : succès.**

### Contexte

Audit du commit 3dbeceb, confirmé par relecture et essai avec un faux jeton : urllib suit seul une redirection HTTP (GET : 301/302/303/307/308 ; POST : 301/302/303 transformé en GET, en-têtes dont Authorization conservés) et renvoie l'en-tête Authorization (jeton Lichess) au nouveau serveur, même un autre site ou en http — `ensure_https` ne contrôle que la toute première adresse.

### Règle commune

`nicsoft/utils/net_safety.py::urlopen_no_redirect(req, timeout)` : `urllib.request.build_opener(_NoRedirectHandler())`, où `_NoRedirectHandler.redirect_request()` retourne systématiquement `None` — urllib transforme alors la redirection en `HTTPError` portant le code d'origine (301/302/303/307/308) au lieu d'ouvrir une seconde connexion. Aucun second appel réseau n'est donc jamais fait : le jeton ne part jamais vers l'adresse de redirection, quel que soit le code ou la méthode (vérifié par essai réel avec deux serveurs HTTP locaux).

Les 8 appels Lichess authentifiés concernés passent tous désormais par cette fonction unique, plus jamais par `urllib.request.urlopen` direct : `transport.py::UrllibTransport.request/stream_lines/open_stream` (3), `client.py::test_token/get_ongoing_games` (2 — `test_token` inclus par choix de simplicité, bien que son jeton voyage dans le corps et non l'en-tête), `puzzle_client.py::get_next_puzzle/submit_puzzle_result/get_puzzle_dashboard` (3). Garde statique (AST) dans le test ci-dessous.

### Traitement de l'erreur

La redirection refusée devient une `TransportHTTPError`/un statut `"network_error"`/`"lichess_error"` — exactement le chemin déjà existant pour toute autre erreur HTTP inattendue de Lichess : aucun nouveau message, aucun plantage. Le journal (`transport.py::_log_http_error`, déjà en place depuis #329) ne porte que méthode + chemin (sans requête) + code + corps tronqué — jamais le jeton ni l'adresse de redirection.

### Tests (sans réseau réel — deux serveurs HTTP locaux 127.0.0.1, faux jeton)

`nicsoft/tests/test_issue564_lichess_no_redirect.py` :
- Règle commune (`urlopen_no_redirect`) : les 5 codes de redirection × GET/POST — le second serveur ne reçoit jamais rien.
- Les 8 appels concernés (transport/client/puzzle_client) : même vérification de bout en bout, via leur fonction publique réelle, pour les 5 codes.
- `open_stream()`/`StreamHandle` : chemin normal (sans redirection) inchangé — flux réel lu ligne à ligne, annulation depuis un autre fil toujours immédiate (non régressée par le changement d'appel urlopen sous-jacent).
- Garde statique (AST) : aucun appel `urlopen` direct ne doit réapparaître dans `transport.py`/`client.py`/`puzzle_client.py`.

Mise à jour des tests existants qui remplaçaient `urllib.request.urlopen` par un faux pour ces 3 modules (`test_issue306_lichess.py`, `test_issue307_lichess_l1.py`, `test_issue323_lichess_resume.py`, `test_issue329_lichess_http_errors.py`, `test_issue351_lichess_puzzles.py`, `test_issue388_lichess_puzzle_theme_client.py`) : le faux remplace désormais `urlopen_no_redirect` (module où il est importé), plus `urllib.request.urlopen` — sinon, après ce changement, ces tests auraient tenté une vraie connexion réseau en silence (avertissement explicite de l'issue) ; le garde-fou `conftest.py::_guard_no_real_lichess_network` aurait alors fait échouer bruyamment tout test vers un hôte contenant « lichess », ce qui n'a pas été observé en pratique : chaque remplacement a été vérifié un par un.

### Choix pris

`test_token` (client.py) inclus dans la règle commune malgré son exposition plus faible (jeton dans le corps, pas l'en-tête — POST 301/302/303 droppe le corps ; seul un 307/308 l'aurait réellement exposé), comme demandé explicitement par la tâche pour garder une règle UNIQUE et simple, reprise naturellement par tout futur appel Lichess.

`download_eco_wiki.py`, `finale_tablebase.py`, `single_instance.py`, `launcher.py`, `server.py` (téléchargement Rodent) : non touchés — hors périmètre (pas des appels Lichess authentifiés), et `server.py` en particulier peut dépendre de vraies redirections (SourceForge/GitHub) pour ses téléchargements.
