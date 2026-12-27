# Changelog — Issue #526

## Finales : ajouter et supprimer des recettes depuis la liste des finales (#526)

1. **Bouton 📖 « Recettes »** — présent sur toute entrée des listes
   « Finales » et « Mats » (y compris les positions fournies avec AlChess),
   avec le nombre de recettes valides pour cette position (0 compris). Un
   clic ouvre le panneau « Recettes » à la place des deux listes, sans
   jamais lancer la finale (`stopPropagation`, même principe que ✏️/🗑
   depuis #518). Le compte est calculé par une seule lecture de
   `config.FINALE_DEMOS_DIR` pour toute la liste
   (`finale_demos.compter_recettes_valides_par_position`), pas une lecture
   par finale : la liste s'affiche sans délai perceptible même avec de
   nombreuses recettes, et un fichier illisible ne bloque jamais le reste.
2. **Panneau « Recettes »** — titre de la finale, retour vers les listes,
   et pour chaque recette : titre, nombre de coups, premiers coups (pour la
   reconnaître) ; une ligne invalide affiche un message générique traduit
   (« ligne invalide, non utilisée »), jamais la raison technique brute.
   Liste vide : message dédié. Un rechargement de page revient simplement
   aux listes (aucune mémorisation côté serveur de ce panneau).
3. **Ajouter une recette** — fichier `.pgn` choisi ou texte collé, lu côté
   navigateur comme pour « Nouvelle position » (1 Mo, 200 parties ; la
   constante `FINALE_DEMO_AJOUT_MAX_OCTETS`, devenue inutilisée, a été
   retirée de `config.py`). Toutes les parties du texte qui démarrent
   EXACTEMENT de la position de la finale (pièces + trait) et sont légales
   sont ajoutées d'un coup, commentaires PGN conservés. Une partie refusée
   (illisible, position différente, aucun coup, doublon d'une recette déjà
   présente ou d'une autre partie du même texte) ne bloque jamais les
   autres ; le résultat (nombre ajouté, puis chaque refus avec son titre et
   sa raison traduite) s'affiche dans une zone fixe et défilante du
   panneau, jamais un toast. Le texte collé est vidé seulement si tout a
   été ajouté, conservé sinon. Titre de chaque recette : l'étiquette
   `Event` du PGN si présente et différente de « ? », sinon « Ligne N » (N
   libre) ; en cas de titre déjà utilisé pour cette finale, un suffixe
   « (2) », « (3) »… est ajouté. Le nom de fichier reste toujours construit
   par le programme (jamais depuis un champ texte fourni par le client).
4. **Supprimer une recette** — bouton 🗑 par recette (y compris une ligne
   invalide), même fenêtre de confirmation que pour une position (#518),
   « Annuler » par défaut ; si une autre finale de la bibliothèque partage
   la même position de départ, la confirmation le signale en une phrase.
   Le serveur n'accepte qu'un nom de fichier appartenant déjà à la liste
   des recettes de CETTE finale (jamais un chemin, jamais le fichier d'une
   autre finale) ; le fichier est déplacé dans un sous-dossier
   `supprimees/` du dossier des démonstrations (jamais écrasé s'il existe
   déjà), que le programme ne lit jamais.
5. **Après ajout/suppression** — le panneau et le badge 📖 se mettent à
   jour sans recharger la page, et le panneau reste ouvert ; le
   comportement existant (première recette ajoutée → la finale s'ouvre
   désormais sur « Démonstration » ; dernière recette supprimée → elle
   s'ouvre sur « Partie libre ») n'a pas été modifié, seulement vérifié par
   un test.
6. **Quatre défauts corrigés dans `finale_demo_add.py`** (module écrit pour
   #464 mais jamais branché avant cette issue, donc jamais exercé en
   situation réelle) :
   - Une ligne avec prise en passant (`san_ep()` ajoute le suffixe
     " e.p." affiché) faisait planter l'écriture : `board.parse_san()` ne
     sait pas relire ce suffixe. Nouvelle fonction partagée
     `board_utils.san_sans_ep()`, utilisée avant toute relecture (même
     correctif appliqué à `finale_pgn_import.ecrire_pgn_demo`, touché par
     le même défaut).
   - Toutes les recettes d'une même finale recevaient le même titre
     (« Recette — <nom de la finale> ») : indistinguables dans le menu
     « Ligne ». Un titre est désormais calculé par recette (voir point 3).
   - Une partie sans aucun coup était acceptée par le tri puis faisait
     planter l'écriture (`ecrire_pgn_demo_recette` refusait une liste de
     coups vide, mais seulement à l'écriture). Désormais détectée et
     refusée en amont, avec un message dédié, sans jamais lever
     d'exception.
   - Un guillemet dans un titre produisait une étiquette PGN mal formée
     (python-chess n'échappe jamais les valeurs qu'il écrit). Nouvelle
     fonction partagée `board_utils.pgn_valeur_entete()` (retire
     guillemets et retours à la ligne), utilisée pour toute étiquette PGN
     construite depuis un texte fourni par Alain ou lu dans un PGN importé.
   - Chacun de ces quatre défauts est couvert par un test qui échouait
     avant son correctif (`test_issue464_finale_demo_add.py`).

Tests Python : `test_issue464_finale_demo_add.py` (+4, un par défaut
corrigé ci-dessus), `test_issue526_finale_recettes.py` (35, nouveau —
ajout/suppression/listage, en passant/promotion/roque/commentaires/titre
avec guillemets/fins de ligne Windows/partie sans coup/doublons/deux
finales sur la même position/noms de fichiers hostiles à la suppression,
wiring complet des trois actions serveur). Tests e2e :
`test_issue459_exercices_js_console_e2e.py` (scénario `finale_np`,
fonction `_open_finale_np_onglets`, complétée : bouton 📖 sur une entrée
fournie et sur une entrée d'Alain, ouverture/fermeture du panneau, ajout
par texte collé avec un refus de doublon visible, suppression avec
confirmation, badge et panneau mis à jour sans rechargement).

Mesures manuelles en navigateur réel (1912×958, 2490×1290, 1805×923,
1366×768 ; français et allemand) : liste avec noms/descriptions longs,
panneau vide, panneau avec 9 recettes (dont un titre très long et un
fichier invalide) et zone de résultat avec plusieurs refus — disposition
correcte sur les quatre résolutions dans les deux langues, boutons
compacts de largeur bornée, aucun débordement constaté. Traductions
allemandes et françaises complètes pour les 21 nouvelles clés (voir
rapport de clôture pour le détail).

Détail complet : `docs/contexte/finales.md` (section « Issue #526 »).
