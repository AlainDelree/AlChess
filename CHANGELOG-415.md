# Changelog — Issue #415

## Lichess : une fin de partie « unknownFinish » n'est plus prise à tort pour une annulation, et toute fin inattendue est désormais signalée

### Avant

Le 14/12/2026 vers 18:02, Alain jouait une partie classée sur Lichess avec l'échiquier physique, avec une excellente connexion (aucune erreur réseau ce jour-là). Après le coup 8, AlChess a affiché la fenêtre « Partie annulée — Partie annulée par Lichess. » alors que la partie était toujours en cours sur Lichess (l'adversaire Talat9090, 29 minutes restantes, a terminé la partie normalement sur le site ; le bandeau « Une partie Lichess est en cours » est réapparu derrière la fenêtre). Second défaut : Alain n'a perçu aucun signal (ni son, ni LED) lors de cette fin inattendue.

### Cause

Le log `niclink.log` montre, juste après l'état reçu « coups=8, statut=started » à 18:02:12, une fermeture SILENCIEUSE du flux de partie à 18:02:35 (aucune exception, aucun statut de fin reçu de Lichess). `LichessGame._handle_stream_closed()` (`nicsoft/modes/lichess/game.py`) traitait alors systématiquement un tel flux fermé — alors que `self._status` valait encore `"created"`/`"started"` (ce qui est TOUJOURS le cas pendant une partie active, `_check_finished()` ne faisant transiter `self._status` que sur un statut déjà terminal) — en posant arbitrairement `self._status = "unknownFinish"` et en terminant la partie SANS AUCUNE VÉRIFICATION. `unknownFinish` était ensuite affiché via l'écran dédié `lichess_aborted` (overlay HTML au titre figé « Partie annulée », `lichess.annulee_titre`) avec, faute de clé dédiée, le message par défaut `lichess.annulee_cause_inconnue` (« Partie annulée par Lichess. ») — alors qu'aucune annulation n'avait jamais eu lieu. Par ailleurs, le signal bip/LED de fin de partie (`_finalize()`) n'était déclenché QUE pour `opponent_caused_end` (fin provoquée par l'adversaire) — jamais pour une fin inattendue (`unexpected`), qui tombait toujours dans la branche `else: turn_off_all_leds()` silencieuse.

### Correctif

**1. Vérification avant toute conclusion** (`LichessGame._handle_stream_closed`/`_resolve_unclear_stream_closure`, nouveau) : un flux fermé alors que `self._status` est encore `"created"`/`"started"` ne conclut plus jamais seul — une lecture directe en lecture seule (`GameClient.peek_game_full`, fair-play inchangé, déjà utilisée pour la resynchronisation #392 via `_resync_from_lichess`, qui applique l'état reçu par le chemin normal des coups reçus `_apply_game_state`) tranche :
   - partie confirmée **toujours en cours** → suivi repris sans aucun message d'annulation : coups/pendules manqués rattrapés, puis le flux de partie est rouvert (`_restart_stream_reader`, nouveau — le fil précédent est bien mort, contrairement à la resynchronisation d'un coup ambigu où le flux reste ouvert) ; toast informatif `lichess.reprise_apres_coupure` ;
   - partie confirmée **réellement terminée** → statut/résultat RÉELS appliqués via `_check_finished` (jamais `"unknownFinish"` deviné par défaut) ;
   - vérification elle-même **impossible** (réseau) → toast persistant dédié `lichess.fin_verification_impossible` (jamais une annulation affirmée à tort), puis réessai en arrière-plan à délais croissants (`_start_unclear_end_retry_loop`, nouveau, `RECONNECT_DELAYS_S`) qui rouvre lui aussi le flux dès que la vérification réussit et que la partie est toujours en cours.

**2. Message exact** (`_UNEXPECTED_END_MESSAGE_KEYS`/`_UNEXPECTED_END_TITLE_KEYS`, remplacent `_ABORT_CAUSE_KEYS`/`_ABORT_CAUSE_DEFAULT_KEY`) : « annulée » (`lichess.annulee_titre`/`lichess.annulee_avant_debut`) n'est plus affiché que pour une VRAIE annulation confirmée (`aborted`/`noStart`). `unknownFinish` confirmé obtient désormais son propre texte ET titre neutres (`lichess.fin_cause_inconnue` = « Partie terminée pour une raison inconnue. », `lichess.fin_inconnue_titre` = « Partie terminée ») — l'overlay HTML (`#lichess-aborted-title`, `index.html`) et son gestionnaire (`app.js::socket.on("lichess_aborted")`) affichent désormais le titre ET le message reçus du serveur au lieu d'un titre HTML figé.

**3. Signal bip + LED** (`LichessGame._signal_unexpected_end`, nouveau, appelé par `_finalize()` pour toute fin `unexpected`) : bip double (fil dédié `_hardware_beep`, comme les autres alertes « importantes ») + pattern LED transitoire dédié (`signal_lights(6)`, ~1,5 s auto-éteint — jamais le pattern persistant d'`opponent_caused_end`, et jamais de `turn_off_all_leds()` juste après, qui viderait la file LED et annulerait le signal avant même son affichage). Toute fin de partie Lichess inattendue est désormais signalée — jamais avant cette issue. Un abandon/une annulation demandés par l'utilisateur lui-même, ou un retour au menu explicite, ne déclenchent jamais ce signal (il sait déjà qu'il a mis fin à la partie).

**4. Journalisation** (`_resolve_unclear_stream_closure`) : le statut/résultat/gagnant/nombre de coups du dernier message reçu avant la fermeture, puis le résultat de la vérification (toujours en cours / réellement terminée / impossible), sont désormais journalisés dans `niclink.log` (logger `niclink.lichess`).

### Fichiers modifiés

- `nicsoft/modes/lichess/game.py` : `_handle_stream_closed`, nouvelles méthodes `_resolve_unclear_stream_closure`/`_restart_stream_reader`/`_start_unclear_end_retry_loop`/`_signal_unexpected_end`, `_finalize` (branche `elif unexpected`), `_is_unexpected_end`/`_notify_unexpected_end`, nouvelles constantes `_UNEXPECTED_END_MESSAGE_KEYS`/`_UNEXPECTED_END_TITLE_KEYS`/`_UNEXPECTED_END_SIG_NUM` (remplacent `_ABORT_CAUSE_KEYS`/`_ABORT_CAUSE_DEFAULT_KEY`).
- `nicsoft/web/static/app.js` : `socket.on("lichess_aborted", ...)` lit désormais `title_key` en plus de `message_key`.
- `nicsoft/web/templates/index.html` : titre de l'overlay d'annulation (`#lichess-aborted-title`) identifié par id pour être piloté dynamiquement.
- `nicsoft/web/static/i18n/{fr,en,de}.json` : nouvelles clés `lichess.fin_inconnue_titre`, `lichess.fin_cause_inconnue`, `lichess.fin_verification_impossible`, `lichess.reprise_apres_coupure` ; clé `lichess.annulee_cause_inconnue` retirée (plus jamais utilisée — remplacée par `lichess.fin_cause_inconnue`).
- `docs/contexte/lichess.md` : règle documentée (jamais conclure sur un statut inconnu sans vérifier ; nouveau signal de fin inattendue).
- Tests : `nicsoft/tests/test_issue415_lichess_unclear_end.py` (nouveau, 10 tests — couverture complète des 3 issues de la vérification, du texte neutre vs annulation, et du signal) ; `test_issue311_lichess_sequencing.py` (clé/titre mis à jour pour `unknownFinish`, assertions de signal ajoutées) ; `test_issue368_lichess_game_network_loss.py` (le test qui figeait l'ancien comportement buggy est réécrit pour vérifier le nouveau) ; `test_issue309_lichess_l2a.py`/`test_issue310_lichess_e2e.py` (nouvelles clés i18n) ; `test_issue323_lichess_resume.py` (double de transport de ce test adapté : la fermeture de flux de fin de test fournit désormais un statut terminal pour la vérification, sans quoi elle restait bloquée sur la file partagée de ce double simplifié).

### Non-régression

Suites #309, #325, #331, #334, #347, #392 (resynchronisation + balayage des parties orphelines) rejouées sans modification de leur logique — toutes vertes.
