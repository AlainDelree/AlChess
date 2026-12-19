# Changelog — Issue #437

## Lichess : promotion de l'adversaire avec échiquier physique (geste pion puis dame), journalisation du suivi

### Contexte

Partie Lichess classée réelle (Alain joue les Noirs, échiquier physique) : la promotion d'Alain lui-même a fonctionné, y compris posée avant le choix écran (#429). La promotion de l'ADVERSAIRE (h7h8q) n'a PAS fonctionné : le coup a bien été reçu par AlChess (aucune erreur dans le journal général), mais le coup suivant n'est plus jamais passé — Alain a dû terminer la partie directement sur lichess.org. Le geste physique employé : poser le pion adverse sur la case de promotion, prendre une dame, puis remplacer le pion par la dame. Aucune ligne de journal ne documentait la lecture de l'échiquier pendant cette phase.

### Cause établie

`LichessGame._maybe_register_replication_substitute()` (mécanisme des « pièces de remplacement sans réserve physique », #432) traite la réplication physique d'un coup adverse de promotion : si la pièce lue sur la case d'arrivée diffère du type virtuel déjà décidé par Lichess, elle devient un remplaçant permanent après seulement `MOVE_STABLE_DELAY_S` (0.35 s) de lecture stable — sans aucune distinction de type. Un PION posé sur la case de promotion (l'état intermédiaire NORMAL du geste « pion posé puis remplacé par la pièce ») y était accepté exactement comme n'importe quelle autre pièce, alors qu'une main humaine le laisse presque toujours en place plus de 0,35 s (le temps de prendre la dame).

Conséquence réelle : le pion devenait à tort un remplaçant « pion représente la dame », la réplication se terminant IMMÉDIATEMENT (le pion normalisé en dame correspondait déjà à la cible) — AVANT même que la vraie dame ne soit posée. Retirer ensuite le pion pour poser la dame laissait la case momentanément vide ; cette lecture, comparée à la position attendue (qui contenait déjà virtuellement la dame), déclenchait la détection de position illégale (`_check_user_move`/`_activate_illegal_position`), d'où la confusion ayant conduit Alain à terminer la partie sur le site.

Tous les autres gestes testés (pion retiré puis pièce posée, pièce posée directement, avec/sans capture, sous-promotion) fonctionnaient déjà correctement — seul le geste « pion posé en premier » déclenchait ce défaut, précisément celui décrit par Alain comme sa façon naturelle de jouer.

### Correction

`_maybe_register_replication_substitute()` exclut désormais explicitement un PION lu sur la case d'arrivée des candidats de remplacement, quelle que soit sa stabilité — un pion y est toujours l'état intermédiaire du geste naturel, jamais un choix délibéré de remplacement (contrairement à la propre promotion de l'utilisateur via clic, #432, où un clic explicite confirme l'intention et reste inchangé par ce correctif). Un vrai remplaçant sans réserve (tour, fou, cavalier...) reste accepté normalement, comme avant.

### Journalisation ajoutée (niveau journal dédié de partie, `GameLog.board_change`)

`_start_opponent_replication_wait()` et `_check_replication()` journalisent désormais le suivi complet d'une réplication de coup adverse (promotion ou non — même mécanisme partagé), absent avant cette issue :

```
12:03:41.102 [BOARD] coup adverse a7a8q reçu — décision : attente de réplication physique (cible Q6k/8/8/8/8/8/8/7K).
12:03:41.980 [BOARD] réplication coup adverse — position lue P6k/8/8/8/8/8/8/7K — ne correspond pas encore à la cible Q6k/8/8/8/8/8/8/7K — décision : attente.
12:03:47.210 [BOARD] réplication coup adverse — position lue Q6k/8/8/8/8/8/8/7K — position conforme — décision : réplication acceptée.
```

Une ligne par lecture physique CHANGÉE seulement (jamais à chaque tick, ~1 toutes les 50 ms) — satisfait l'exigence de l'issue même pour le cas « attente silencieuse, rien affiché à l'écran ». La demande de correction (position illégale) était déjà journalisée (`_activate_illegal_position`, inchangé) ; non reproductible pendant la réplication elle-même après ce correctif.

### Non-régression

- Promotion de l'utilisateur lui-même (#429, #432) : inchangée, aucun test touché.
- Limites connues de #432 (suivi perdu au redémarrage/à la reprise) : inchangées, non traitées par cette issue.
- Fair-play Lichess : aucun changement de ce côté.

### Tests

7 tests ajoutés (`test_issue437_lichess_opponent_promotion.py`) : les trois gestes listés par l'issue (pion posé puis remplacé, pion retiré puis pièce posée, pièce posée directement) pour une promotion simple en dame, avec capture, et pour une sous-promotion (cavalier) ; non-régression d'un vrai remplaçant sans réserve (tour) toujours accepté ; vérification du contenu réel du journal dédié de partie (séquence attendu → attente → acceptée).

Suite complète (`pytest nicsoft/tests -m "not hardware"`), deux exécutions : **2946 passed, 90 skipped, 1 deselected** à chaque fois — aucun échec.
