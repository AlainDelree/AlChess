# Changelog — Issue #435

## Retranscription : deux défauts relevés en relisant le diff de #434 (suivi)

### 1. Avertissement de pendule impossible : lecture de la cadence cassée dès qu'un bonus est déclaré

`run_retranscription()` transformait `time_control` en forme à étapes (`build_time_control()`, ex. `"40/5400:1800+30"`) **avant** de le relire pour en extraire `initial_seconds`/`increment_seconds` (`time_control.split("+")`). Cette relecture échouait alors silencieusement (`ValueError` attrapé) dès qu'un bonus après coup était déclaré : `initial_seconds` restait `None`, `increment_seconds` valait `0`. Conséquences : avec une cadence à incrément et un bonus déclaré, une pendule qui remonte légitimement de l'incrément pouvait être signalée à tort (plafond amputé de l'incrément), et la première pendule d'un joueur n'était plus jamais comparée au temps initial (aucune base). Le test `test_pendule_implausible_sans_bonus_devient_plausible_avec_bonus_declare` passait à tort pour cette seule raison (plus aucune base de comparaison → plus aucun avertissement, quelle que soit la pendule).

**Correction** : les deux lectures sont désormais faites dans le bon ordre — `initial_seconds`/`increment_seconds` lus sur la cadence simple AVANT l'appel à `build_time_control()`, qui continue ensuite à ne transformer que l'étiquette PGN écrite dans le fichier. Aucun changement au format de `TimeControl` ni au contenu des commentaires PGN.

Ancien test remplacé par quatre cas dans `test_issue434_retrans_bonus_arbiter.py` (vérifiés comme échouant sans le correctif) : cadence à incrément + bonus déclaré ensemble (`test_cadence_avec_increment_et_bonus_declare_reste_la_base`), hausse du seul incrément non signalée (`test_pendule_qui_remonte_du_seul_increment_pas_signalee`), dépassement du plafond incrément+bonus signalé (`test_pendule_au_dela_de_cadence_increment_et_bonus_signalee`), première pendule comparée au temps initial malgré un bonus déclaré (`test_premiere_pendule_comparee_au_temps_initial_malgre_bonus_declare`).

### 2. Annulation d'un coup : la note d'arbitre à l'écran n'était pas effacée

Côté serveur, `retranscription_undo` efface déjà `arbiter_additions[idx]` du coup annulé (`retranscription.py`, inchangé). Côté écran, le handler `socket.on("retranscription_undo", ...)` (`app.js`) n'effaçait que `_retransClockValues`/`_retransClockWarnings` de ce coup, jamais `_retransArbValues` : rejouer un autre coup à la même place faisait réapparaître l'ancien badge `⚖`, alors que le PGN ne la contient plus.

**Correction** : le handler efface aussi `_retransArbValues[idx]` et réinitialise `_retransArbOpenIdx`/`_retransArbError`, exactement comme pour la pendule.

Test ajouté (vérifié comme échouant sans le correctif) : `test_undo_efface_la_note_arbitre_a_l_ecran_issue435` (`test_issue434_retrans_bonus_arbiter_ui_e2e.py`) — note ajoutée sur le dernier coup, coup annulé, autre coup joué à la même place : aucun badge d'arbitre résiduel.

### Tests

5 tests ajoutés : 4 unitaires Python (`test_issue434_retrans_bonus_arbiter.py`, remplaçant le test devenu faux) + 1 e2e Playwright (`test_issue434_retrans_bonus_arbiter_ui_e2e.py`). Suite complète `pytest nicsoft/tests -m "not hardware"` : 2929 passed, 90 skipped, 1 deselected (x2, ~310-350s chacune).
