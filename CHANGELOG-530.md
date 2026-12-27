# Changelog — Issue #530

## Finales, corrections de « Enregistrer mes parties » (#528)

Suite de #528 — les essais sur `master` ont montré six défauts dans
l'enregistrement automatique des parties de finales. Corrigés sans
toucher au reste du module.

1. **Une nouvelle partie pouvait écraser la précédente** — `partie_a_changee()`
   reconnaissait une partie par `id()` de l'objet Python, qui peut être
   réattribué à un objet suivant une fois l'ancien libéré (ex. passage par
   une démonstration). Mesuré : 30 parties jouées à la suite, chacune
   après avoir vidé la référence à la précédente, ne laissaient que 3 à 6
   fichiers. Corrigé : reconnaissance par IDENTITÉ de l'objet lui-même
   (référence conservée), jamais par `id()` seul.
2. **Le fichier n'était pas retiré quand l'adversaire avait ouvert la
   partie** — la condition d'écriture regardait s'il existait un coup
   dans l'historique, au lieu d'un coup RÉEL d'Alain : l'ouverture
   automatique de l'adversaire (« Roi et pion contre roi », les Noirs
   jouent d'abord) ou les coups hérités d'une démonstration (« Jouer à
   partir d'ici ») créaient un fichier prématuré qu'un coup aussitôt repris
   ne retirait jamais. Corrigé : condition basée sur le nombre de coups
   RÉELLEMENT joués par Alain.
3. **Une écriture en attente pouvait arriver trop tard** — une écriture
   lancée juste avant « Reprendre mon coup » pouvait recréer le fichier
   après son retrait, et une nouvelle partie démarrée aussitôt après la
   fin de la précédente pouvait faire abandonner la dernière écriture de
   celle-ci ou lui faire prendre un numéro erroné. Corrigé : chaque partie
   a désormais son propre état d'écriture (jamais un seul état partagé
   entre deux parties successives), et un verrou dédié empêche deux
   parties consécutives de se disputer le même numéro de fichier tant que
   celui-ci n'a pas atteint le disque.
4. **Un dossier devenu inaccessible était remplacé en silence** — au
   lancement d'une partie, un dossier refusé faisait basculer
   silencieusement l'enregistrement sur le dossier par défaut, sans
   qu'Alain le sache. Corrigé : rien n'est enregistré nulle part pour
   cette session, Alain est prévenu une fois (même message fixe qu'un
   échec d'écriture en cours de partie).
5. **Un chemin incomplet était accepté** — un dossier comme « Parties »
   était créé dans le dossier d'où AlChess avait été lancé. Corrigé :
   seuls un chemin complet ou un chemin commençant par « ~ » sont
   désormais acceptés, message traduit sinon.
6. **Le dossier par défaut n'était jamais affiché** — case cochée sans
   dossier précisé, le champ restait vide et Alain ne savait pas où
   étaient enregistrées ses parties. Corrigé : le chemin complet
   réellement utilisé est désormais affiché ; vider le champ remet et
   affiche ce même dossier par défaut.

Tests Python : `test_issue528_finale_enregistrement.py` (+6), `test_issue528_finale_enregistrement_wiring.py` (+5) — un test par point, chacun échouant avant son correctif respectif. Tests e2e : `test_issue530_finale_enregistrer_dossier_e2e.py` (24 — chemin par défaut jamais vide, chemin long sans débordement de page, les 4 messages de refus traduits, mesuré à 1912×958 et 1366×768 en français et en allemand).
