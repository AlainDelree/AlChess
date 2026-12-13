# Changelog — Issue #413

## Lichess : indicateur de connexion — version affichée corrigée, échelle de qualité en plusieurs niveaux, adéquation à la cadence de jeu

### Avant

Alain a testé l'indicateur de connexion Lichess (#412) le 13/12/2026 à 22:49, avec une connexion réellement dégradée (20145 ms de temps de réponse). Deux défauts sont apparus :

1. La fenêtre de détails affichait « Version AlChess : 0.0.0 », valeur fausse (la dernière version publiée, v1.3.2, est toujours strictement supérieure) — recopiée telle quelle dans le résumé copié.
2. Un temps de réponse de plus de 20 secondes restait classé « Connexion lente », message bien en dessous de la gravité réelle (connexion à peine utilisable pour jouer).

Aucune indication n'existait par ailleurs sur l'adéquation de la connexion courante à la cadence de jeu choisie (une connexion « limite » peut être sans conséquence en partie longue et rédhibitoire en bullet).

### Cause du « 0.0.0 »

Quatre endroits du code (`modes/lichess/client.py`, `puzzle_client.py`, `transport.py::_user_agent`, `core/game_manager_modes/lichess.py::_alchess_version`) retombaient chacun sur `"0.0.0"` en cas d'échec de `importlib.metadata.version("alchess")`. Cet appel échoue systématiquement (`PackageNotFoundError`) dans une copie de développement du dépôt (clonée, jamais installée par `pip install`) — confirmé en reproduisant l'appel dans ce worktree. `pyproject.toml` déclare `version="1.3.0"` (non mis à jour depuis), distinct lui aussi de la dernière version publiée (`v1.3.2`, tag git) : aucune des deux sources seule n'aurait suffi à afficher une valeur exacte sans un mécanisme de publication qui n'existe pas aujourd'hui dans ce projet.

### Correctif version

- **Source unique** : `nicsoft/utils/app_version.py::get_app_version()` — `importlib.metadata.version("alchess")` si le paquet est installé ; sinon `"<version pyproject.toml>+dev<hash court git>"` (ou `+dev` seul si git est indisponible), jamais `"0.0.0"`. Hash lu via `git rev-parse --short HEAD` (commande fixe, `# noqa`/`# nosec` justifiés, même motif que `platform_utils.py`).
- Les 4 appelants retombant auparavant sur `"0.0.0"` appellent désormais tous `get_app_version()` — aucun autre repli de version fausse trouvé ailleurs dans le code (garde par test : aucun `return "0.0.0"` ne doit plus traîner dans `nicsoft/`).

### Échelle de qualité (remplace bon/lent/instable/hors_ligne de #412)

`compute_network_indicator_state()` (pur, `game_manager_modes/lichess.py`) retourne désormais 7 niveaux, du meilleur au pire : **excellente** (≤150 ms), **bonne** (≤400 ms), **correcte** (≤1000 ms — seuil `_SEEK_SLOW_CONNECTION_THRESHOLD_MS` de #410, réutilisé tel quel, jamais dupliqué : c'est la borne exacte entre « Correcte » et « Lente »), **lente** (≤3000 ms), **tres_lente** (≤8000 ms), **execrable** (au-delà, ou dernier échec isolé) ; **pas_de_connexion** reprend sans aucun changement la règle « hors ligne » de #412 (3 échecs consécutifs, toujours prioritaire) ; **checking** si aucune mesure encore.

Calibration des seuils : aucun vrai appel réseau à Lichess n'a été fait pendant le développement (règle du projet — le réseau ne sert qu'à lire la documentation publique). Les valeurs ci-dessus s'appuient sur le seuil déjà validé par #410 (1000 ms), sur la mesure réelle d'Alain (20145 ms, qui doit tomber dans « Très lente »/« Exécrable », jamais « Lente » — vérifié par test dédié) et sur les valeurs utilisées pour représenter une connexion saine dans les tests simulés de cette issue (de l'ordre de 60 à 250 ms, cohérent avec une requête HTTPS complète — connexion + TLS + aller-retour — vers un service web bien connecté).

Stabilité (`_is_unstable`) : proportion d'échecs (≥2 sur les 10 dernières mesures) OU écart maximum/médiane ≥3,0 parmi les mesures réussies de cette même fenêtre — dans les deux cas, le niveau est plafonné à « Lente » au pire, jamais « Excellente »/« Bonne »/« Correcte » malgré une toute dernière mesure rapide (exemple explicite de l'issue : une connexion rapide mais instable n'est jamais classée « Excellente »).

### Adéquation à la cadence

- Table unique `_CADENCE_FIT_TABLE` (niveau × famille de cadence — longue/classique, rapide, blitz, bullet) → verdict `convient`/`deconseille`/`a_eviter`, purement INDICATIVE (ne bloque jamais le lancement, ne change rien à la logique de jeu ni à l'équité). Le bullet exige un niveau nettement meilleur que la longue (vérifié : le verdict bullet n'est jamais meilleur que celui de la longue, à niveau égal) ; une partie longue reste « convient » en « Lente » mais passe à « déconseillé » dès « Très lente ».
- Famille déduite du préréglage choisi (`cadence_family_for_preset()`, réutilise `speed_key_for_clock()`/`CLOCK_PRESETS` — jamais une seconde règle de seuils). Les 5 préréglages actuels de l'écran (10+0/15+10/30+0/60+0/90+30) ne couvrent que « rapide »/« longue » (cohérent avec `_HUMAN_SEEK_ALLOWED_SPEEDS` de #327, qui exclut déjà blitz/bullet de la recherche humaine) ; `app.js` précalcule cette correspondance (`_LICHESS_CADENCE_KEY_FAMILY`, garde anti-dérive comparée à `cadence_family_for_preset()` à chaque test).
- `cadence_fit_for_state()` est ajouté au payload `lichess_network_status` (vérification périodique ET pendant la recherche d'adversaire) et au snapshot de détails — jamais un appel réseau supplémentaire.
- **Mention près du bouton de lancement** (`#lichess-cadence-fit-note`, juste au-dessus de `.cfg-hh-footer`) : affichée uniquement si le verdict de la cadence sélectionnée n'est pas « convient » (amber pour « déconseillé », rouge pour « à éviter », réutilise `.lichess-info-banner`) ; se met à jour au changement de cadence et de langue, jamais via `disabled` sur le bouton — s'ajoute SANS remplacer la vérification bloquante de #410.
- **Fenêtre de détails** : nouvelle section listant le verdict des 4 familles, avec la phrase indicative obligatoire (« une connexion instable peut faire perdre du temps ou la partie même en cadence lente »). **Résumé copié** : reprend le niveau et la table complète.

### i18n

Anciennes clés `lichess.net.etat.bon/lent/instable/hors_ligne` et `lichess.net.explication.*` correspondantes retirées (remplacement, pas ajout — vérifié par test qu'elles n'existent plus dans aucune locale) ; nouvelles clés `lichess.net.etat.*`/`lichess.net.explication.*` (7 niveaux) et `lichess.net.cadence.*` (titre, note indicative, 4 familles, 3 verdicts, 2 messages de mention, résumé) ajoutées simultanément dans `fr.json`/`en.json`/`de.json`.

### Contraste

7 nouvelles pastilles (dégradé vert → rouge, jamais la couleur seule) + 2 variantes de bandeau (`.lichess-banner-warning` nouvelle, `.lichess-banner-danger` déjà existante réutilisée) — chacune ≥4,5:1 calculé (WCAG), vérifié par test dédié sur les couleurs CSS réelles.

### Fichiers modifiés

- `nicsoft/utils/app_version.py` (nouveau) — source unique de version.
- `nicsoft/modes/lichess/client.py`, `puzzle_client.py`, `transport.py` — `_user_agent()` utilise `get_app_version()`.
- `nicsoft/core/game_manager_modes/lichess.py` — échelle de qualité, table d'adéquation, `cadence_family_for_preset()`, `_alchess_version()`.
- `nicsoft/web/static/app.js`, `templates/index.html`, `static/css/main.css` — mention de cadence, table dans la fenêtre de détails, pastilles.
- `nicsoft/web/static/i18n/{fr,en,de}.json` — clés remplacées/ajoutées.
- `docs/contexte/lichess.md` — échelle, seuils, table d'adéquation, source de version.
- Tests : `test_issue412_lichess_net_indicator.py`/`test_issue412_lichess_net_indicator_e2e.py` (mis à jour pour la nouvelle échelle), `test_issue368_lichess_network.py` (helper partagé mis à jour) ; nouveaux `test_issue413_lichess_net_quality_scale.py` et `e2e/test_issue413_lichess_cadence_fit_e2e.py`.

### Non-régression

- #368/#375 : `check_lichess_network_status()` garde exactement la même sémantique pour `available` ; `state`/`cadence_fit` restent des champs additifs.
- #410 : `_lichess_quick_network_check`/`_seek_network_watchdog` inchangés dans leur déclenchement et leur cadence ; `lichess_seek_network` toujours gaté au changement réel uniquement.
- #411 : contraste des écrans de chargement non touché.
- #412 : mécanisme de fenêtre glissante, handler socketio, bouton Copier, repli presse-papiers, visibilité par écran — tous inchangés ; seuls les NOMS des états et les textes associés changent (remplacement demandé par cette issue).
- Aucune modification de la logique de jeu, des LED, de `driver.py`, de l'échiquier, ni des vérifications de fair-play/équité Lichess.
