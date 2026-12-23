# Changelog — Issue #492

## Finales : terminer la partie quand le pion fait dame et que le gain est assuré

### Contexte

Dans « Roi et pion contre roi (colonne e) », le but est d'amener le pion à dame — mais la partie
continuait après `e8=Q` jusqu'au mat, un autre exercice (« Roi et dame contre roi »). Alain veut
que la partie s'arrête dès que la dame (ou toute autre pièce) est créée, à condition que le gain
soit déjà assuré à cet instant — une dame aussitôt reprise ou un pat ne doivent jamais compter
comme une réussite.

### Fonctionnalité

Nouvelle fin de partie, décidée par le serveur seul comme les autres (mat/pat/matériel
insuffisant/triple répétition/75 coups, `finale_partie.py::etat_fin_partie`) : juste après une
promotion (Alain OU l'ordinateur, camps inversés compris), si aucune fin "dure" ne la précède
déjà sur ce même coup (mat/pat restent prioritaires), les tables Syzygy **locales** (jamais le
service en ligne, jamais un appel moteur) sont sondées sur la position obtenue
(`finale_partie.py::_fin_promotion_confirmee`, `syzygy_tables.probe_dtz`) :

- gain confirmé pour le camp qui vient de promouvoir → fin immédiate, **sans** la réponse de
  l'ordinateur ;
- gain non confirmé (nulle, perte, ou tables absentes/position hors périmètre à plus de 5
  pièces) → repli silencieux, la partie continue exactement comme avant cette issue.

S'applique uniquement aux finales de catégorie **"finale"** (`PartieFinale._categorie`, lu depuis
`entree_finale["categorie"]` par `nouvelle_partie()`) — jamais aux **"Mats"**, dont le but est le
mat lui-même. Valable pour une promotion en dame, tour, fou ou cavalier : seul le gain confirmé
compte, jamais "dame" en dur dans le code ni dans le texte affiché (`piece_promue`).

Affichage dans le cadre de fin existant (`#finale-fin-panel`, aucun nouvel élément d'écran) :
« Le pion est promu : *pièce* — la finale est gagnée ! » (ou « perdue » si c'est l'ordinateur qui
promeut, camps inversés compris — comparaison `fin.gagnant` / `camp_alain`,
`app_finales.js::finaleRenderFin`). « Reprendre mon coup » reste possible après cette fin, comme
après les autres (comportement générique, déjà couvert par `PartieFinale.reprendre_mon_coup`,
aucune modification nécessaire).

### Fichiers modifiés

- `nicsoft/modes/finales/finale_partie.py` : import de `syzygy_tables` (sondage local, comme
  `finale_indice.py`/`finale_coup_du.py` — jamais de réseau ni de moteur), constante
  `RAISON_PROMOTION`, fonction `_fin_promotion_confirmee`, paramètre `categorie` sur
  `PartieFinale.__init__`/`nouvelle_partie`, branchement dans `_pousser_coup`.
- `nicsoft/web/static/app_finales.js` : `finaleRenderFin` reçoit `camp_alain` en plus de `fin`,
  texte dédié pour la raison `"promotion"` (`_finaleTexteFinPromotion`, `t()` avec variable
  `{piece}`, jamais `innerHTML`).
- `nicsoft/web/static/i18n/{fr,en,de}.json` : clés `finales.fin.raison.promotion_gagnee`/
  `promotion_perdue` et `finales.fin.piece.{dame,tour,fou,cavalier}`.
- `docs/contexte/finales.md` : entrée "État du portage" dédiée, ligne de la table des modules
  mise à jour.
- `nicsoft/tests/test_issue492_finale_promotion.py` (nouveau) : promotion gagnante d'Alain, de
  l'ordinateur (perdue pour Alain), nom de pièce autre que dame, dame aussitôt reprise (pas de
  fin), tables absentes (partie continue), mat/pat sur le coup de promotion restent prioritaires
  (tables jamais sondées dans ce cas), catégorie "mat" jamais concernée (y compris via
  `nouvelle_partie`), "Reprendre mon coup" après cette fin.

### Tests

Aucun appel réseau réel, aucun vrai moteur, aucune vraie table Syzygy sur disque — tables
simulées via `unittest.mock.patch.object(syzygy_tables, "probe_dtz", ...)`, même principe que
`test_issue487_finales_aides.py`. Positions de mat/pat réelles, vérifiées avec python-chess seul
(jamais simulées). `python -m pytest nicsoft/tests -m "not hardware"`, lancée deux fois à
priorité basse — mêmes nombres exacts (passed/skipped/deselected) aux deux passages, voir rapport
de clôture de l'issue.
