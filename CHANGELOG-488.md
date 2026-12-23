# Changelog — Issue #488

## Finales, correctif des distances de tables : l'indice promène le roi au lieu de faire dame

### Contexte

Défaut trouvé en relecture et reproduit avec le vrai code et de vraies tables (position
`8/3KP3/8/8/8/8/1k6/8 w` : le pion est en e7, e8=Q gagne tout de suite, mais l'indice donnait
Kc6 — le roi s'éloignait coup après coup, le pion ne bougeait jamais, partie nulle par triple
répétition). Cause : `distances_dtz_coups_preservant_resultat`/`distances_dtz_coups_gagnants`
(`syzygy_tables.py`) prenaient pour distance d'un coup la DTZ de la position obtenue — or la
DTZ repart de zéro après un coup de pion ou une prise, qui reçoit alors la distance de la phase
suivante (un coup d'attente paraît plus rapide qu'une promotion qui gagne immédiatement).

### Correction (un seul endroit, réutilisé par trois appelants)

- `syzygy_tables.distance_corrigee(v, zeroing, mat)` : pour le camp GAGNANT, un coup de pion ou
  une prise qui garde le gain, ou un échec et mat immédiat (jamais sondé — convention Syzygy,
  aucune position sans coup légal n'est sondée), compte pour une distance de **1** ; la DTZ
  brute de la position obtenue (`v`) ne sert plus qu'à départager deux tels coups entre eux
  (`distances_phase_suivante`, ex. dame plutôt que tour). Camp perdant/nul : comportement
  INCHANGÉ.
- `distances_dtz_coups_preservant_resultat`/`distances_dtz_coups_gagnants` : distances
  corrigées ; la première ajoute `distances_phase_suivante`/`zeroing`/`mats` (résultat gagnant
  uniquement).
- `coup_le_plus_rapide(distances, coup_moteur_uci=None, distances_phase_suivante=None,
  zeroing=None, mats=None)` : ordre de préférence complet quand les trois nouveaux paramètres
  sont fournis — mat immédiat d'abord, puis distance minimale, puis (coups de pion/prises à
  distance égale) la plus petite distance de la phase suivante, puis `coup_moteur_uci`/ordre
  alphabétique comme avant. Comportement STRICTEMENT inchangé si ces paramètres sont omis.
- `finale_indice.py` (case « Indice ») et `finale_adversaire_varie.py` (case « Adversaire
  varié », coté gagnant uniquement) passent désormais ces informations à `coup_le_plus_rapide`.
  « Adversaire varié » filtre en plus les coups de pion/prises retenus par la marge : seuls ceux
  dont la phase suivante reste proche de la meilleure (même marge) sont tirés au sort, pour ne
  jamais sous-promouvoir au hasard.
- `finale_tablebase._meilleur_coup_local` (repli local, mode « Finales aléatoires (tables) »,
  camp gagnant) : réutilise le même `distance_corrigee`/`coup_le_plus_rapide` — `_info_depuis_
  syzygy` détecte désormais aussi, par coup, s'il est un coup de pion/une prise et s'il met
  échec et mat immédiat (camp perdant/nul : inchangé).
- Service Lichess en ligne (`finale_tablebase._info_depuis_lichess_json`) : tri NON modifié
  (consigne de l'issue) — l'ordre des coups vient tel quel du service, jamais retrié localement.
  Non vérifiable depuis ce dépôt (aucun accès à l'implémentation du service, aucun appel réseau
  réel autorisé en test) : signalé comme non vérifié dans le rapport de clôture, pas comme sûr.

### Tests

- Reproduction exacte de la position du rapport (`syzygy_tables.py`, `finale_indice.py`,
  `finale_tablebase.py`) — un test échoue avant la correction, réussit après.
- Nouveaux tests : `distance_corrigee`, `coup_le_plus_rapide` (mat immédiat, phase suivante,
  comportement inchangé sans les nouveaux paramètres), sous-promotion jamais tirée au hasard
  hors marge (`finale_adversaire_varie.py`), mat immédiat prioritaire dans le repli local
  (`finale_tablebase.py`).
- `test_issue458_finale_tablebase.py::test_repli_local_choisit_le_coup_le_plus_rapide` : position
  changée (l'ancienne, `FEN_KR_VS_K`, contient un vrai mat en 1 parmi les coups "lents" simulés —
  désormais correctement préféré, ce qui aurait changé le résultat attendu de ce test précis,
  sans rapport avec son intention d'origine).
