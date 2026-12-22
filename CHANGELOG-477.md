# Changelog — Issue #477

## Nettoyage après découpage d'app.js (2) : rafraîchissement des libellés au chargement et texte orphelin

### Contexte

Suite de #476 (code mort et commentaires dépassés). Deux corrections sur `_refreshDynamicLabels()`
(`app.js`), repérées après le découpage d'`app.js` en un fichier par écran (#457 à #475). Aucun
changement visible attendu pour l'utilisateur.

### Correctif

1. **Appel trop tôt pendant le chargement de la page.** `i18n.js` appelle
   `window._refreshDynamicLabels()` dès la fin du fetch de la locale ; plusieurs gestionnaires
   socket d'`app.js` l'appellent aussi directement. Cela peut arriver avant que les derniers
   `<script>` de `index.html` (ex. `app_lichess.js`, `app_labo.js`) ne soient chargés ET exécutés,
   alors que `_refreshDynamicLabels()` utilise leurs fonctions (ex.
   `_lichessUpdateCadenceFavoriteUI`) — `ReferenceError` garantie si l'appel vient de `i18n.js`,
   attrapée par son `try/catch` et affichée à tort comme un échec de chargement de la langue.
   Corrigé par un retour anticipé en tête de `_refreshDynamicLabels()` (`app.js`) :
   `if (document.readyState === "loading") return;` — un seul point de garde, aucun appelant
   modifié. Le passage complet prévu à `DOMContentLoaded` (`_applyLocaleReadyLabels()`) reste
   inchangé et continue d'avoir lieu dans tous les cas, y compris si le fichier de langue ne se
   charge pas (`i18n.js::load()` ne rejette jamais sa promesse, même en cas d'échec du fetch).
2. **Test de visibilité faux avant le premier `app_state`.** Pour le Laboratoire
   (`#screen-labo`), la Retranscription (`#screen-retrans-game`) et la liste Exercices
   (`#screen-exercices`), `_refreshDynamicLabels()` testait `style.display !== "none"`. Au
   chargement, ces trois écrans sont masqués par `main.css` (`display: none`) et leur
   `style.display` INLINE est encore vide — une chaîne vide est différente de `"none"`, donc pris
   à tort pour un écran visible, avant même le premier `app_state`. Corrigé en remplaçant le test
   par `getComputedStyle(...).display !== "none"` pour ces trois cas seulement. Le même test
   existe ailleurs dans la fonction (ex. titre `panel-playing`, historique) et dans d'autres
   gestionnaires (`move`, `position_ok`, `position_error`, etc.) — jamais exposés avant le premier
   `app_state`, donc inchangés.

### Texte de traduction orphelin

- Clé `modal.quitter_hh` (laissée en place par #476, hors périmètre de cette issue-là) : recherche
  dans tout le dépôt confirmant qu'elle n'est plus utilisée nulle part (ne servait qu'à
  `ouvrirModalBackMenu`, retirée par #476) — supprimée de `fr.json`/`en.json`/`de.json`.
  `modal.quitter_moteur` (toujours utilisée) non touchée.

### Tests

- `nicsoft/tests/test_issue477_refresh_dynamic_labels_guard.py` (nouveau, statique, lit le JS via
  `nicsoft.tests.js_source.app_scripts_text()`) : verrouille que `_refreshDynamicLabels()`
  commence bien par le retour anticipé sur `document.readyState`.
- `nicsoft/tests/e2e/test_issue477_refresh_dynamic_labels_e2e.py` (nouveau, 3 tests) :
  - un appel pendant le chargement (`readyState` forcé à `"loading"`) n'a aucun effet, et un appel
    une fois le document chargé retraduit de nouveau normalement ;
  - avant tout `app_state` (écrans remis à `style.display = ""`), les fonctions propres au
    Laboratoire/Retranscription/Exercices ne sont pas appelées ;
  - non-régression : changer de langue sur l'écran Exercices RÉELLEMENT affiché continue de
    retraduire son contenu dynamique (compte d'ouvertures par famille).
- Les trois premiers tests ci-dessus échouent sans la correction (vérifié par un essai avec
  `app.js` restauré à son état d'avant cette issue — `git stash`) ; seul le test de non-régression
  reste vert dans les deux cas.
- `python -m pytest nicsoft/tests -m "not hardware"` : voir rapport de clôture pour les chiffres.
