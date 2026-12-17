# Changelog — Issue #432

## Lichess : pièce de remplacement acceptée quand la réserve physique manque (3e dame, 3e tour...)

Dans le jeu d'Alain, il n'y a qu'une seule dame de réserve et aucune tour/fou/cavalier supplémentaire. Quand une promotion (la sienne ou celle de l'adversaire) produit une pièce dont il n'a plus d'exemplaire physique, il pose sur la case une autre pièce (ex. une tour retournée, ou un pion) pour la représenter. Avant cette issue, `nicsoft/modes/lichess/game.py` comparait la lecture physique à la position attendue type de pièce compris : une telle « pièce de remplacement » faisait que la position lue ne correspondait jamais, bloquant indéfiniment l'attente de réplication du coup adverse ou le recalage après un coup refusé/une reconnexion.

S'appuie sur la reconnaissance de la pièce posée lors d'une promotion déjà livrée par #429 (confirmation 3s, choix à l'écran) — non modifiée ici.

### Principe retenu

- `LichessGame._substitutes` : dict `square (python-chess) -> (couleur, type_virtuel, type_physique)`. Un remplaçant apparaît quand la promotion choisie (clic ou pièce reconnue, propre partie — `_submit_promotion`/`_maybe_register_promotion_substitute`) ou une promotion ADVERSE répliquée physiquement (`_start_opponent_replication_wait`/`_maybe_register_replication_substitute`, stabilité `MOVE_STABLE_DELAY_S`, aucun choix à faire ici) ne correspond pas, sur l'échiquier physique, au type attendu.
- Le choix fait à l'écran (ou reconnu) reste celui envoyé à Lichess — un remplaçant ne change jamais un coup, il ne sert qu'à interpréter la lecture physique.
- Suivi mis à jour à chaque coup réellement appliqué à `self.board` (`_update_substitutes_for_move`, point unique : `_apply_new_moves`, propre coup ou coup adverse) : la case suit la pièce qui bouge (déplacement du remplaçant lui-même) ; une case d'arrivée déjà suivie pour l'AUTRE camp est une vraie capture (oubliée) ; pour le MÊME camp, c'est la confirmation de la promotion qui vient d'enregistrer ce remplaçant juste avant l'envoi du coup (jamais effacée à tort).
- Seule la case suivie compte — jamais une recherche du type physique n'importe où sur l'échiquier (qui confondrait à tort un remplaçant avec une autre pièce du même type physique, ex. un vrai pion).
- Une pièce physique suivie qui change de type de façon incohérente (ni le type physique enregistré, ni une capture réelle) n'est jamais devinée : la correction habituelle (cases à corriger / attente de position) s'affiche, comme avant cette issue.

### Normalisation de la lecture

Deux fonctions pures (`nicsoft/modes/lichess/game.py`), toutes deux couvertes par des tests directs :

- `normalize_hardware_board_fen(hardware_board_fen, substitutes)` : remplace, dans une lecture physique, le type physique de chaque case suivie par son type virtuel — utilisée pour toute comparaison à une cible FIXE (`_check_replication`/`_check_piece_reset`/`_check_resync_reset`/`_tick_resume_setup`/`_check_promotion_progress`/le début de `_check_user_move`, via la nouvelle méthode d'instance `_normalize_hardware_fen`).
- `legal_move_for_hardware(board, hardware_board_fen, substitutes=None)` (signature étendue, rétrocompatible) : pour la recherche du coup du joueur en cours, où la case d'arrivée d'un remplaçant en transit n'est pas encore connue — compare chaque candidat en "dénormalisant" sa position virtuelle résultante (`_project_substitutes_after_move` + `denormalize_virtual_board_fen`, nouvelles fonctions pures) plutôt que la lecture physique brute.

### Affichage à l'écran

Bandeau discret et persistant tant qu'au moins un remplaçant est suivi (`lichess_substitutes`, nouvel évènement envoyé à chaque changement) : « Pièce de remplacement en {case} : {pièce physique} pour {pièce virtuelle}. » — fr/en/de à parité (`lichess.piece_remplacement`, `lichess.piece.pion`, i18n/{fr,en,de}.json). Markup dans `#lichess-status-card` (`index.html`, `#lichess-substitutes-banner`/`#lichess-substitutes-list`), ajouté à `LICHESS_STATUS_BANNER_IDS` (app.js) et réinitialisé par `_lichessHideStatusBanners()`.

### Reprise de partie

Le suivi (`self._substitutes`) vit uniquement en mémoire sur l'instance `LichessGame` — conservé pendant toute la durée d'une partie (reconnexion USB/réseau comprises, même instance), mais PERDU si AlChess redémarre ou si la partie est reprise depuis le menu (nouvelle instance). Choix délibéré (pas de persistance disque) : l'écran de mise en place d'une reprise (`_tick_resume_setup`) redemande alors clairement la VRAIE pièce virtuelle à cette case (bandeau/LED « cases à corriger » déjà existant, jamais un blocage silencieux) — limite documentée dans `docs/contexte/lichess.md`, pas de choix à l'écran dédié à la reprise (jugé hors scope, la demande de pièce réelle restant déjà explicite).

### Modes non concernés

Mode problèmes Lichess (`puzzle_game.py`) : non modifié par cette issue (même mécanisme de promotion que #429 à l'origine, mais les problèmes n'impliquent jamais une 3e dame côté joueur — un remplaçant y resterait possible côté pièces déjà sur l'échiquier de départ d'un problème). Signalé, non traité. Modes pédagogique/humain/exercices/retranscription/labo : aucune notion de promotion contrainte par une réserve physique limitée (jamais de comparaison stricte de ce type), non concernés.

### Tests

`nicsoft/tests/test_issue432_lichess_promotion_substitute.py` (aucun réseau réel, aucun matériel réel — mêmes doubles que test_issue309/test_issue429) : fonctions pures (normalisation, dénormalisation, recherche de coup avec remplaçant en transit) ; 3e dame représentée par une tour ou par un pion (clic) ; promotion adverse répliquée sans réserve (tour) ; déplacement du remplaçant par le joueur (coup de dame diagonal, impossible pour une vraie tour) ; capture du remplaçant (oublié) ; deux remplaçants de couleurs différentes (tour blanche + cavalier noir) suivis indépendamment ; un vrai pion voisin jamais confondu avec un remplaçant-pion ; coup illégal toujours refusé malgré un remplaçant actif ; position incohérente sur la case du remplaçant toujours signalée ; reprise de partie (nouvelle instance, jamais de blocage silencieux). Tests existants de promotion (#429) et de réplication (#309 et dérivés) non affaiblis — vérifiés verts.
