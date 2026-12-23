# Changelog — Issue #506

## Test instable du défilement de « Mes lignes » : attendre que la position soit mémorisée

### Contexte

`test_defilement_de_la_page_conserve_apres_un_aller_retour_drill`
(`nicsoft/tests/e2e/test_issue497_mes_statistiques_e2e.py`) échouait par
moments (vu dans #502 et #504, reproduit sur master). Cause : l'application
mémorise la position de défilement (`_exSavedScrollY`, `app_exercices.js`)
sur le signal `scroll` du navigateur, un court instant après `scrollTo` —
jamais synchrone. Le test faisait défiler la page puis masquait l'écran
aussitôt ; si ce masquage arrivait avant le signal, rien n'était mémorisé
(« 0 == 150 » sur la dernière assertion). Défaut du test, pas de
l'application.

### Modifications

- `test_defilement_de_la_page_conserve_apres_un_aller_retour_drill` :
  ajout d'une attente explicite sur la condition (`page.wait_for_function`
  sur `_exSavedScrollY === scroll_avant`) entre le défilement et le
  masquage de l'écran, au lieu d'enchaîner aussitôt — jamais de délai fixe.
  Aucune autre assertion ni l'application ne changent.

### Vérification

- Échec reproduit avant correctif : test répété 12 fois juste après
  `test_issue459_exercices_js_console_e2e.py`, dans la même session
  pytest (page/serveur partagés) — 2 échecs sur 12 (« 0 == 150 »),
  comportement décrit par l'issue.
- Après correctif, mêmes conditions : 30 répétitions d'affilée, toutes
  réussies.
- Suite `nicsoft/tests/e2e` complète, une fois, sans parallèle (priorité
  basse) : 711 passed, 1 skipped en 258 s.
