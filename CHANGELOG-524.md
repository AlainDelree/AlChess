# Changelog — Issue #524

## Sécurité : config.json et secret_key.txt restreints à 0600 (SEC-012, #524)

1. **`config.json` (jeton Lichess, clé LLM)** : `save_config()`
   (`nicsoft/core/config_manager.py`) créait son fichier temporaire par un
   simple `open(..., "w")` (droits soumis à l'umask du système, souvent
   0644/0664), puis `os.replace()` sur `config.json` — jamais de correction
   après coup. Remplacé par `tempfile.mkstemp()` (même dossier que
   `config.json`, pour qu'`os.replace` reste atomique) : ce fichier
   temporaire est créé en 0600 dès l'ouverture, indépendamment de l'umask ;
   `os.replace()` conserve ces droits sur `config.json`, qui finit donc
   toujours en 0600 — y compris un `config.json` préexistant aux droits
   trop larges, corrigé sans perte de réglages dès le prochain
   enregistrement. Une erreur pendant l'écriture laisse `config.json`
   intact et supprime le temporaire (même procédé que `modes/finales/
   finales.py::_save()`).
2. **Ancien temporaire à nom fixe (`config.json.tmp`)** : avec le nom
   aléatoire de `mkstemp()`, un résidu laissé par un plantage avant ce
   correctif ne peut plus ni donner ses droits au nouveau `config.json`, ni
   bloquer l'enregistrement (noms différents). Nettoyé explicitement après
   chaque enregistrement réussi (`save_config()`), puisqu'il peut contenir
   d'anciens secrets.
3. **`secret_key.txt` (clé secrète Flask)** : `_get_or_create_secret_key()`
   (`nicsoft/web/server.py`) l'écrivait aussi par un simple
   `Path.write_text()`. Création désormais en 0600 d'emblée (`os.open(...,
   0o600)`, mode non élargi par l'umask). Un fichier existant trop ouvert
   est ramené à 0600 au démarrage suivant SANS changer la clé
   (`_restrict_secret_key_permissions()`) ; si cette correction échoue,
   AlChess démarre quand même avec la même clé, avec un simple
   avertissement dans le journal.
4. **Windows** : aucune vérification/correction de droits POSIX n'y est
   tentée (`_restrict_secret_key_permissions()` sort immédiatement) ;
   `tempfile.mkstemp()`/`os.replace()` y fonctionnent normalement sans
   changement de comportement.

Confirmé en marge de cette tâche : `save_config()` est l'unique écrivain de
`config.json` (les autres modules — `pedagogique.py`, `human.py`,
`analyse.py` — ne font que le lire via `read_json_with_defaults()`).
Aucun autre fichier contenant un secret trouvé dans `data/` : le jeton
Lichess transite en mémoire / en-têtes HTTP (`modes/lichess/transport.py`),
jamais écrit sur disque ailleurs que `config.json` ; `game_log.py` masque
déjà le jeton dans ses journaux, sans jamais l'écrire en clair.

Tests : `nicsoft/tests/test_issue524_secrets_permissions.py` (10 tests —
droits après un premier enregistrement sous umask permissif, fichier
existant trop ouvert corrigé sans perte de réglages, droits du temporaire
vérifiés avant `os.replace`, ancien temporaire trop ouvert sans fuite de
droits ni blocage, erreur pendant l'écriture, création/correction/échec de
correction de `secret_key.txt`). Valeurs de test toujours fictives
(`fake-token-...`, `fake-secret-key-...`).
