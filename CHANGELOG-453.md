# Changelog — Issue #453

## « Mes points faibles » : bouton de remise à zéro par ligne compact, texte en paragraphe

### Contexte

Dans « Mes points faibles » (bilan condensé #448, bouton de remise à zéro par ligne #449),
chaque entrée de ligne héritait de `.btn` (`main.css`, `display:block; width:100%`) sans
override de largeur — même défaut que #447, mais sur le bouton de remise à zéro PAR LIGNE cette
fois. Dans la rangée flex de l'entête de ligne, le bouton s'étirait sur presque toute la
largeur, écrasant le texte de la ligne (coups + « réussie X fois sur Y essai(s) ») dans une
colonne étroite à gauche, un mot par ligne (capture d'Alain, ~1800px). Le bouton « ← Retour » de
l'écran (`#screen-ex-weakpoints`) avait le même défaut, repéré en vérifiant le reste de l'écran.

### Correctif

- `_exRenderLigneBilan()` (`app.js`) : le bouton de remise à zéro devient une petite icône 🗑
  compacte (`flex:0 0 auto; width:auto` en style inline, même motif que le bouton 📋 d'en-tête de
  groupe), infobulle i18n (`title`/`data-i18n-title`) portant le texte complet
  `exercices.points_faibles.reset_ligne`. Le texte de la ligne (span `headTxt`) reçoit
  `flex:1 1 auto; min-width:0` pour occuper l'espace restant et passer à la ligne normalement,
  comme un paragraphe ; `head` passe en `align-items:flex-start` pour garder le bouton aligné en
  haut quand le texte s'étend sur plusieurs lignes.
- `index.html` : le bouton « ← Retour » de l'en-tête de l'écran reçoit le même override
  (`flex:0 0 auto; width:auto`).
- Les erreurs dépliables (▸/▾) et les « bons coups aussi » (#450) restent inchangés, toujours
  sous le texte de la ligne.
- `docs/contexte/interface.md` : nouvelle règle — un bouton `.btn` dans une rangée flex doit
  toujours recevoir un override explicite de largeur, sinon il peut s'étirer sur toute la place
  disponible (même un bouton qui « marche par accident » dans un `<span>` flex sans largeur
  propre doit recevoir l'override s'il est réutilisé ailleurs).

### Tests

- `nicsoft/tests/e2e/test_issue453_points_faibles_bouton_ligne_e2e.py` (nouveau) : bouton de
  ligne borné + infobulle correcte, texte de ligne en paragraphe (largeur normale et palier
  res-small), erreur dépliable toujours sous le texte, clic déclenche bien
  `exResetLineConfirm`, bouton « ← Retour » borné.
- `nicsoft/tests/e2e/test_issue449_drill_priorite_neuves_e2e.py` : 2 tests adaptés au nouveau
  bouton icône (sélection par `title` au lieu du texte visible, devenu une icône).
- Suite complète `pytest nicsoft/tests -m "not hardware"` lancée deux fois : 3105 passed / 91
  skipped / 1 deselected (1 failed, `test_issue309_lichess_l2a.py` — sans rapport avec ce
  correctif, Lichess) puis 3106 passed / 91 skipped / 1 deselected (0 failed) — flake
  pré-existant, non reproduit à la 2e passe.
