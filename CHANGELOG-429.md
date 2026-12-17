# Changelog — Issue #429

## Lichess : reconnaître la pièce de promotion posée sur l'échiquier

Incident réel du 17/12/2026 (partie o0C24Rra) : une fois une promotion
détectée, `LichessGame` arrêtait toute lecture de l'échiquier physique
jusqu'à un clic à l'écran — jamais signalé par bip ni texte explicite,
d'où 45 secondes sans réaction avant qu'Alain ne termine le coup depuis
le site Lichess.

### Reconnaissance de la pièce posée

`LichessGame._check_promotion_progress()` (nicsoft/modes/lichess/game.py)
continue désormais à lire l'échiquier physique pendant toute la durée
d'une promotion en attente (`_tick_physical_inner` ne fait plus un simple
`return`). Le type de la pièce posée sur la case d'arrivée (dame/tour/
fou/cavalier du camp du joueur) EST lisible dans le FEN physique —
contrairement à ce qu'affirmait l'ancien commentaire de
`pending_promotion_move()`, corrigé par cette issue.

Règles :
- tant que la case d'arrivée porte encore le pion, est vide, ou porte une
  autre pièce (roi) : attente silencieuse, jamais d'envoi ;
- pièce reconnue stable `MOVE_STABLE_DELAY_S` (0.35s, délai déjà utilisé
  pour les coups normaux) : confirmation visible affichée
  (`lichess_promotion_confirm`) ;
- envoi automatique après `PROMOTION_CONFIRM_DELAY_S` (3s) supplémentaires
  de cette même pièce — un coup envoyé à Lichess ne se reprend pas, d'où
  cette double garantie ;
- la pièce posée change pendant la confirmation : le compte à rebours
  repart intégralement (nouvelle stabilité puis nouvelle confirmation) ;
- le pion remis à sa case de départ (position physique entière redevenue
  celle d'avant le coup) annule la promotion en attente
  (`lichess_promotion_resolved`), jamais déclenché par le seul retrait du
  pion ;
- le clic sur le bandeau (`lichess_promotion_choice`, inchangé) reste
  prioritaire à tout moment, y compris pendant une confirmation
  automatique déjà en cours ;
- une prise en promotion (pièce adverse déjà présente sur la case
  d'arrivée) suit exactement la même logique.

Journal de partie : une ligne dédiée à la pièce reconnue (« pièce reconnue
sur l'échiquier = X — décision : confirmation... » puis « décision :
promotion envoyée avec X ») et à l'annulation (« promotion annulée —
pion remis à sa case de départ »).

### Signal sonore et visuel

Dès la détection d'une promotion : bip matériel unique, inconditionnel
(comme les signaux de début/fin de partie, jamais soumis à la case « Bip
quand l'adversaire joue ») + toast persistant expliquant les deux façons
de répondre (poser la pièce choisie sur l'échiquier, ou cliquer à
l'écran) — clé i18n `lichess.promotion_explication` (fr/en/de). Le
bandeau de promotion (`#lichess-promotion-row`) reprend désormais le
style "avertissement" déjà utilisé pour la mention de cadence
déconseillée (`.lichess-info-banner.lichess-banner-warning`), pour rester
visible même sans toast. Nouvelle clé `lichess.promotion_confirmation`
("Promotion en {piece} — envoi dans 3 secondes.") affichée pendant la
confirmation automatique.

### Mode problèmes (puzzle_game.py)

Non modifié par cette issue (même mécanisme `_pending_promotion` que la
partie, mais portée de test/risque jugée trop large pour cette tâche) —
à traiter dans une issue séparée si souhaité.

### Tests

Nouveau fichier `nicsoft/tests/test_issue429_lichess_promotion_piece_recognition.py`
(16 tests, horloge entièrement simulée) : reconnaissance des 4 pièces,
confirmation 3s + changement de pièce qui relance le compte à rebours,
pion encore en place/case vide, pion retiré puis pièce posée, pion remis
à sa case de départ (annulation, y compris pendant une confirmation en
cours), roi ignoré, prise en promotion, clic prioritaire (y compris
pendant une confirmation), bip émis une seule fois, toast explicatif.
Suite complète (`nicsoft/tests -m "not hardware"`) et suite Lichess ciblée
relancées sans régression.

### Documentation

`docs/contexte/lichess.md` : paragraphe « Promotion reconnue sur
l'échiquier (#429) ».
