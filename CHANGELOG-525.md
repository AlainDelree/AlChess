# Changelog — Issue #525

## Finales : la liste des coups récupère sa place, vide au-dessus de « Partie terminée », « Signaler mes erreurs » toujours annulée (#525)

1. **Panneau « Aides » : explications derrière un « ? »** — les courtes
   descriptions sous chaque case (Hachures/Indice/« Montrer le coup que
   j'aurais dû jouer »/Défenses variées/« Montrer le résultat »/« Signaler
   mes erreurs ») sont retirées de l'écran ; un icône `?` à côté du titre
   « Aides » ouvre une fenêtre modale (même pattern que l'aide des
   priorités du Drill) qui les reprend toutes, mais seulement pour les
   cases réellement affichées à cet instant (4 ou 6 selon la position en
   cours). La phrase disant pourquoi « Signaler mes erreurs » est grisée
   reste, elle, visible sous sa case.
2. **La liste des coups profite de la place gagnée** — aucune formule CSS
   n'a été recalculée : en libérant la carte « Aides » de ses descriptions,
   son contenu réel devient bien plus petit que l'ancien plafond calculé
   pour elles, qui cesse d'être contraignant à toutes les résolutions/
   langues mesurées. La liste montre désormais 6 à 17 lignes pleines de
   coups selon la résolution (contre 2 à 4 lignes avant), sans jamais
   déborder de son cadre ni déplacer les boutons/l'échiquier.
3. **Vide au-dessus de « Partie terminée »** — les 3 indicateurs discrets
   (« L'ordinateur réfléchit… », deux « Tirage en cours… », ne s'affichant
   jamais ensemble) partagent désormais une seule case, qui ne réserve plus
   de ligne quand elle est inactive. Le message du moment (ex. « Partie
   terminée » et sa raison) s'affiche donc directement sous le titre, sans
   vide au-dessus, pour les 8 raisons de fin possibles, en français comme
   en allemand.
4. **« Signaler mes erreurs » décochée pendant un calcul** (suite de #522)
   — décocher la case annule désormais TOUJOURS le calcul en cours, qu'un
   message soit déjà affiché ou non ; avant ce correctif, un calcul lancé
   juste après le coup d'Alain pouvait encore afficher son message après
   coup malgré la case décochée.

Tests Python : `test_issue522_finales_erreurs_wiring.py` (+1),
`test_issue487_finales_aides.py` (1 test adapté au nouveau comportement
voulu). Tests e2e : `test_issue498_finale_layout_e2e.py` (+1, échoue avec
la disposition d'avant cette issue), `test_issue459_exercices_js_console_e2e.py`
(scénarios `finales`/`finale_np` complétés par la nouvelle fenêtre d'aide).

Détail complet : `docs/contexte/finales.md` (section « Issue #525 »).
