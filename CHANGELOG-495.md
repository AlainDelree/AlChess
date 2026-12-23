# Changelog — Issue #495

## Main, Drill : une ligne non comptée ne redevient plus comptée après plusieurs clics sur « Recommencer cette ligne »

### Contexte

Suite de #493. Avant tout coup du passage qui suit un clic sur « Recommencer cette ligne (non
comptée) » (`exercice_retry_same`), un second clic (ou plus) faisait perdre le statut « non
compté » déjà acquis : chaque appel décidait seul avec `ExerciceSession._line_pass_started()`
(toujours faux avant un coup), qui écrasait `_uncounted_pass` à `False`. La demande de #493 était
que la ligne GARDE son statut quel que soit le nombre de clics ; « Recommencer l'exercice » reste
inchangé (nouvelle ligne tirée, qui compte).

### Correction

`nicsoft/modes/exercices/exercices.py` :

- Nouvelle méthode `ExerciceSession._restart_same_line()` — point commun unique pour les 8
  endroits qui traitaient le bouton « Recommencer cette ligne (non comptée) » (tous appelaient
  jusqu'ici `self._restart(keep_line=True, uncounted=self._line_pass_started())` séparément).
  Elle calcule désormais `uncounted=self._line_pass_started() or self._uncounted_pass` : le
  statut déjà acquis (`_uncounted_pass`) est conservé tant qu'aucun coup n'a été joué dans CE
  passage, au lieu d'être remis à `False` à chaque clic.
- Tous les appels `self._restart(keep_line=True, uncounted=self._line_pass_started())` sont
  remplacés par `self._restart_same_line()`. Les appels au bouton normal
  (`self._restart(keep_line=False, uncounted=False)`, « Recommencer l'exercice ») ne changent pas.

### Tests

`nicsoft/tests/test_issue495_drill_retry_double_clic.py` (nouveau, même pattern que
`test_issue493_drill_retry_non_compte.py`) :

- deux puis trois clics d'affilée, avant tout coup, gardent `_uncounted_pass` à `True` ; la ligne
  rejouée jusqu'au bout n'écrit rien dans les statistiques et son bilan reste marqué non compté ;
- une ligne normale (jamais rendue non comptée), cliquée plusieurs fois avant tout coup, reste
  comptée ;
- « Recommencer l'exercice » après plusieurs clics sur l'autre bouton tire bien une nouvelle
  ligne, qui compte de nouveau.

### Fichiers modifiés

- `nicsoft/modes/exercices/exercices.py`
- `nicsoft/tests/test_issue495_drill_retry_double_clic.py` (nouveau)
- `docs/contexte/exercices.md`
