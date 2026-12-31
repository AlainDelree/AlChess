# Changelog — Issue #557

## Mes puzzles — un seul bouton « Ajouter un puzzle », import PGN direct, plus de message au changement d'onglet

**VERDICT : succès.**

Avant de commencer, vérifié que `master` contient bien la #556 (`a8e0a67`) — confirmé (`git merge-base --is-ancestor`).

### 1. Liste : un seul bouton

« 📥 Importer des puzzles » et son panneau (`#mes-puzzles-import-panel`) ont disparu de l'écran liste (`index.html`). Seul « ➕ Ajouter un puzzle » reste — tout ce que faisait l'ancien panneau passe désormais par l'écran d'ajout. Code mort nettoyé en conséquence : `mes_puzzles_import_texte` (Python, `mes_puzzles.py`), `mesPuzzlesToggleImport`/`mesPuzzlesImporter`/`mesPuzzlesImportTexteChange`/`_mpImportAdversaireAuto`/`_mpProposerAdversaire` (JS, `app_mes_puzzles.js`), la clé i18n `mes_puzzles.liste.btn.importer`, et les deux `case` correspondants de `sendAction` (`app.js`).

### 2. Écran d'ajout : le PGN tout de suite

L'ancien accueil à deux boutons (« Placer les pièces » / « Importer un PGN ») est remplacé par une zone d'import PGN (texte ou fichier) directement visible, avec « ✏️ Placer les pièces » juste à côté. Une seule zone gère les deux PGN :

- **Puzzles préparés** (au moins une partie avec un en-tête `FEN`) : détecté automatiquement **côté navigateur** par une regex sur le texte collé/chargé (`/\[FEN\s+"/`) — jamais un champ serveur dédié. Les champs batch (adversaire proposé automatiquement, orthographes alternatives) apparaissent, le bouton devient « 📥 Importer » (nouvelle action `mes_puzzles_edit_importer_lot`, relocalisée depuis l'ancienne `mes_puzzles_import_texte`), et le résultat (ajoutés/ignorés/refusés) s'affiche **sur ce même écran** — pas de retour automatique à la liste.
- **Partie normale** (aucun en-tête `FEN`) : comportement inchangé, choix de la partie puis navigation coup par coup (`mes_puzzles_edit_import_texte`, intact).
- **En modification d'un puzzle existant** (`edit_id` déjà connu) : le chemin lot n'est jamais proposé par le navigateur, et revérifié côté serveur en défense en profondeur (`mes_puzzles_edit_importer_lot` refuse silencieusement si `edit_id`).

Choix simples assumés (comportement non précisé par l'énoncé) :
- Pas de bouton « Annuler » dédié sur l'accueil fusionné (l'ancien fermait un sous-panneau qui n'existe plus) — « Changer la position » (panneau position) et « ← Retour » (en-tête) couvrent déjà tous les retours en arrière.
- Après un import en lot, pas d'enchaînement automatique vers un nouvel import : le résultat reste affiché, Alain clique « ← Retour » puis « ➕ Ajouter un puzzle » pour en importer un autre — l'ancien panneau de liste permettait d'enchaîner sans fermer le panneau, mais l'énoncé ne demande pas explicitement de conserver cette possibilité.

### 3. Changement d'onglet silencieux

Changer d'onglet Puzzles (Lichess / Mes puzzles) enregistre toujours le choix via un aller-retour réel `config_save`/`config_saved` (inchangé), mais n'affiche plus jamais de toast — un drapeau ponctuel (`_puzzlesTabSilentSave`, `app.js`) fait sauter uniquement le message de CE `config_saved`-là. Le toast « Paramètres enregistrés » reste inchangé pour tous les autres réglages.

### 4. « 1er coup » dans le bilan

Le texte du bilan de séance (`app_mes_puzzles_jouer.js`) écrit désormais « 1er coup sur N » pour le premier coup d'Alain (nouvelle clé i18n `mes_puzzles.jouer.quel_coup_premier`), et garde « 2e coup sur N », « 3e coup sur N », etc. pour les autres (clé existante `mes_puzzles.jouer.quel_coup`, inchangée).

### Tests

- Unitaires (`test_issue550_mes_puzzles_wiring.py`) : façade mise à jour (`mes_puzzles_import_texte` → `mes_puzzles_edit_importer_lot`), 2 tests remplacés par 3 (ajout en lot depuis l'écran d'édition, erreur sans adversaire, refus en modification).
- E2E : `test_issue459_exercices_js_console_e2e.py` (scénarios `mes_puzzles`/`mes_puzzles_jouer` adaptés au nouveau flux, + nouveau scénario `mes_puzzles_ajouter_lot` dédié aux nouveaux états d'écran, SCENARIOS mis à jour), `test_issue552_mes_puzzles_jouer_e2e.py` (`_importer_puzzle` adapté), `test_issue554_puzzles_tabs_voir_e2e.py` (4 blocs d'import adaptés, nouveau test `test_changement_onglet_silencieux_jamais_de_toast` pour la tâche 3).
- Mesures d'écran réelles (Playwright, scratch temporaire supprimé après usage) aux 5 résolutions demandées (1298×620, 1366×768, 1805×923, 1912×958, 2490×1290) en fr ET en de, pour l'accueil fusionné dans ses deux états (zone d'import seule, puis champs batch révélés après détection d'un lot) : aucun débordement horizontal, panneau entièrement visible, boutons atteignables, dans les deux langues à toutes les résolutions.
- Échec pré-existant, sans rapport avec cette issue et déjà présent sur le commit de départ (`3b041a9`, vérifié par un `git stash` temporaire) : `test_ecran_sans_erreur_js_console[lichess_puzzle_summary]` (`test_issue459...py`) échoue quand il est lancé SEUL (permission presse-papiers refusée par le navigateur, faute d'un `grant_permissions` antérieur dans la même session partagée) mais passe normalement dans la suite complète (1002/1002 hors skip, deux fois de suite).
- Suite complète lancée deux fois de suite dans chacun des deux groupes demandés :
  - `nicsoft/tests` (hors e2e, `-n 8 --dist loadfile`) : **3776 passed, 106 skipped** (les deux fois, identique).
  - `nicsoft/tests/e2e` (sans parallélisme) : **1002 passed, 1 skipped** (les deux fois, identique).

### Documentation

`docs/contexte/mes_puzzles.md` mis à jour (écran liste à un seul bouton, accueil fusionné de l'écran d'ajout, détection client-side du lot, défense en profondeur en modification, résultat affiché sur place).
