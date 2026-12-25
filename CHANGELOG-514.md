# Changelog — Issue #514

## Finales, tirage au hasard : « Annuler » arrête la recherche et réglages de départ utilisables avec Stockfish

### Contexte

« Annuler » (ou fermer le panneau en ouvrant l'éditeur/l'import) ne faisait
que masquer le panneau côté écran — la recherche en arrière-plan continuait,
pouvant lancer une partie après coup malgré l'annulation, ou laisser un
message d'échec apparaître au mauvais moment. Le matériel de départ Stockfish
(une tour blanche seule, repris du réglage « tables ») échouait
systématiquement (toujours estimé écrasant). Les boutons du panneau gauche de
l'écran de partie étaient coupés en bas à 1912×958.

### Point 1 — « Annuler » arrête réellement la recherche

- Nouvelle action `finale_np_tirage_annuler`, envoyée au serveur par
  « Annuler » et par l'ouverture de l'éditeur de position ou du panneau
  d'import — réutilise le mécanisme d'annulation par jeton de #513
  (`_tirage_annuler_locked`). Un calcul déjà en vol constate, à son retour,
  un jeton périmé et n'affiche ni n'applique jamais son résultat (ni
  message, ni partie lancée) ; les réglages ne sont jamais touchés et
  « Tirer au hasard » redevient utilisable tout de suite.
- L'envoi est inconditionnel côté client (jamais soumis à l'état local
  `_npData.tirage.en_cours`, qui peut être périmé d'un aller-retour serveur
  pas encore reçu) — un clic réel « Lancer » suivi immédiatement de « Placer
  les pièces » aurait sinon pu manquer l'annulation.

### Point 2 — Matériel de départ Stockfish

- Matériel par défaut et de « Remettre à zéro » différencié par méthode :
  une tour blanche seule (inchangé) pour les tables, tour + pion blancs
  contre tour noire pour Stockfish (une tour seule y est toujours estimée
  écrasante).
- Nouveau message dédié quand un tirage Stockfish échoue parce que toutes les
  positions rencontrées étaient écrasantes ou perdantes pour Alain :
  invite à ajouter des pièces au camp le plus faible ou à utiliser la
  méthode avec les tables. Les autres échecs gardent l'ancien message.

### Point 3 — Boutons coupés à 1912×958

- Le panneau gauche de l'écran de partie empilait un espacement flex
  (`gap`) ET des marges sur ses boutons, qui ne se fusionnent jamais en
  disposition flex (contrairement au flux bloc normal) — l'espacement réel
  était doublé. Marges retirées, espacement resserré : à 1912×958, plus
  aucun défilement nécessaire en français ; en allemand, 5 px seulement de
  marge interne invisible subsistent sous « Enregistrer », le bouton restant
  entièrement visible. À 1366×768, un défilement interne reste nécessaire
  dans les deux langues (repli déjà existant, non visé par cette issue).

### Tests

- `test_issue508_finale_tirage.py` : 4 nouveaux tests (annulation par les 3
  moyens sans partie lancée ni message, réouverture et second tirage avant la
  fin d'un premier resté bloqué).
- `test_issue458_finale_stockfish_hasard.py` : 2 tests mis à jour + 2
  nouveaux (nouveau code d'échec, distinction avec l'ancien).
- `test_issue459_exercices_js_console_e2e.py` : scénario `finale_np_tirage`
  complété par de vrais clics Lancer → Annuler.
