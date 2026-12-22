# Changelog — Issue #480

## Lichess : une réponse tardive de la fenêtre « État de la connexion » ne la rouvre plus après sa fermeture

### Contexte

`test_issue412_lichess_net_indicator_e2e.py::test_echap_ferme_la_fenetre` échouait par intermittence
(2e passe de #479, pré-push de master c40e775) : le test attendait en vain que la fenêtre se
ferme après Échap.

### Cause confirmée

Reproduite à coup sûr (sans dépendre de la charge machine) en ouvrant réellement la fenêtre
(clic), en la fermant réellement (`lichessNetIndicatorClose()`), puis en simulant directement
l'arrivée d'une réponse `lichess_network_indicator_snapshot` — elle rouvrait la fenêtre. Deux
causes combinées :

1. **`app_lichess.js`** : le rafraîchissement en direct de #416 redemande les détails à chaque
   `lichess_network_status` reçu pendant que la fenêtre est ouverte
   (`if (_lichessNetModalOpen) socket.emit("lichess_network_indicator_details", {})`). Le
   gestionnaire de la réponse (`socket.on("lichess_network_indicator_snapshot", ...)`) rouvrait
   inconditionnellement la fenêtre, sans revérifier `_lichessNetModalOpen` — une réponse arrivée
   après une fermeture entre-temps la rouvrait donc toute seule.
2. **Tests** (`test_issue412_lichess_net_indicator_e2e.py`, `test_issue413_lichess_cadence_fit_e2e.py`,
   `test_issue414_lichess_cadence_style_e2e.py`) : `_fermer_modal_si_ouverte()` ne retirait que la
   classe CSS `"open"`, sans jamais remettre `_lichessNetModalOpen` à faux. Après les tests
   d'ouverture au clavier de #412 (Entrée/Espace), la page croyait donc la fenêtre toujours
   ouverte ; les `lichess_network_status` simulés des tests suivants déclenchaient alors un vrai
   aller-retour réseau vers le serveur de test, dont la réponse tardive pouvait rouvrir la
   fenêtre pendant un test sans rapport (course dépendant de l'ordre des tests et de la charge
   machine — cause réelle de l'instabilité).

### Correctif

- **`app_lichess.js`** (seul fichier applicatif modifié) : le gestionnaire de
  `"lichess_network_indicator_snapshot"` ignore désormais toute réponse reçue alors que
  `_lichessNetModalOpen` est faux (`if (!_lichessNetModalOpen) return;`, premier geste du
  handler) — une réponse tardive après fermeture ne touche plus ni l'affichage ni
  `_lichessNetModalSnapshot`. Inchangés : ouverture au clic/clavier (`lichessNetIndicatorOpen()`),
  rafraîchissement en direct fenêtre ouverte, focus donné seulement à la première ouverture,
  fair-play (aucun seuil/texte/fréquence touché).
- **Tests** : `_fermer_modal_si_ouverte()` appelle désormais la vraie fonction de fermeture
  (`lichessNetIndicatorClose()`, comme le bouton Fermer/Échap/clic extérieur) dans les trois
  fichiers concernés (#412, #413, #414) — état `_lichessNetModalOpen` toujours propre entre deux
  tests. `test_issue416_lichess_net_live_e2e.py::test_bouton_copier_reflete_toujours_la_derniere_mesure_a_l_instant_du_clic`
  pose désormais explicitement `_lichessNetModalOpen = true` avant son deuxième évènement
  simulé (fenêtre ouverte par manipulation directe du DOM, pas par un vrai clic) — sans quoi le
  nouveau garde-fou de l'application l'ignorerait à tort.
- **Nouveau test** : `test_issue412_lichess_net_indicator_e2e.py::test_reponse_tardive_apres_fermeture_ne_rouvre_pas_la_fenetre`
  — ouverture réelle, fermeture réelle, puis réponse tardive simulée ; échoue sans le correctif
  ci-dessus (vérifié : échec confirmé avec le garde-fou retiré, succès restauré).

### Vérification

- `test_issue412_lichess_net_indicator_e2e.py` lancé seul 10 fois de suite (aucun échec), puis en
  combinaison avec #413/#414/#416 dans plusieurs ordres (fichiers et tests individuels
  réordonnés manuellement, `pytest-randomly` absent de cet environnement) : aucun échec.
- Passe complète : `python -m pytest nicsoft/tests -m "not hardware"` → **3498 passed, 102
  skipped, 1 deselected** (3497 + le nouveau test de #480, repère après #479 inchangé sinon).
- `test_issue412_lichess_net_indicator_e2e.py::test_echap_ferme_la_fenetre` peut être retiré de
  la liste des tests instables connus : la cause était bien une course applicative réelle,
  désormais éliminée (pas seulement masquée par un délai allongé ou une relance).
