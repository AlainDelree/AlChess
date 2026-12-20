# Changelog — Issue #444

## CONTEXTE.md : indexation de exercices.md sans dépasser le plafond

### Contexte

L'issue #442 avait créé `docs/contexte/exercices.md` sans l'indexer dans `CONTEXTE.md`, faute
de place sous le plafond de 3700 caractères — le fichier de domaine restait orphelin et le
test de garde `test_chaque_fichier_de_docs_contexte_est_cite_dans_l_index` échouait.

### Changement

- `CONTEXTE.md` resserré (intro, phrase de plafond, description du projet, une ligne
  d'index, liste des fichiers de référence) pour libérer de la place, sans perte d'information.
- Ligne d'index ajoutée pour `exercices.md`.
- Le détail sur les DLL Visual C++ 2013 à retirer de `rodent-iv-win/` est déplacé de
  `CONTEXTE.md` vers `docs/contexte/moteurs.md` (seul un pointeur reste dans `CONTEXTE.md`).
- Longueur finale : 3656 caractères (plafond 3700, marge 44).
