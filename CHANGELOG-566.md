# Changelog — Issue #566

## Échappement HTML — couvrir la concaténation et la variable relue plus loin

**VERDICT : succès.**

### Contexte

Audit du commit 3dbeceb (#303) : `nicsoft/tests/test_issue303_html_escaping.py` ne regardait que les interpolations `${...}` d'un gabarit à backticks. Deux trous : (1) du HTML construit par concaténation avec des guillemets simples/doubles (`"<div>" + x + "</div>"`, sans aucun backtick) et (2) une variable (ou un appel de fonction) réaffectée telle quelle à `.innerHTML`/`insertAdjacentHTML` sans passer par aucun gabarit au point d'affectation (`el.innerHTML = html;`). Aucune des deux formes n'était vue par le garde-fou existant.

### Extension du garde-fou

Nouvelle fonction `_extract_sink_exprs()` : repère directement tout puits `.innerHTML =`, `.innerHTML +=` et `insertAdjacentHTML(pos, ...)`, quelle que soit la forme de l'expression affectée (gabarit à backticks, concaténation par guillemets, identifiant nu, appel de fonction) — via un nouveau `_find_expr_end()` qui retrouve la fin naturelle de l'expression (`;` de premier niveau, ou parenthèse fermante pour un argument sans point-virgule propre) en respectant commentaires/chaînes/regex/gabarits à backticks. `_is_safe()` (déjà capable de découper une concaténation `"+"` de premier niveau et de redescendre dans un gabarit imbriqué) tranche pour chaque expression trouvée ; seule une nouvelle liste blanche dédiée, `SAFE_INNERHTML_EXPRS`, a dû être ajoutée pour les identifiants/appels nus (ex. `html`, `svg`, `msg`, `s.html`, `PIECES[p] || p`, `t(el.dataset.i18nHtml)`, `_exBilanPeriodeHtml(data.reset_at)`), chacun revu un par un avec sa raison (même principe que `SAFE_IDENTIFIERS`/`SAFE_T_CALLS` existants).

Nouveau test `test_toute_affectation_innerhtml_est_echappee_ou_whitelistee()`, complémentaire du test existant (limité aux `${...}`). Choix (en cas de doute, le plus simple) : liste blanche exacte revue au cas par cas plutôt qu'un traçage de flux de données entre fonctions, et scan ciblé sur les puits `.innerHTML`/`insertAdjacentHTML` plutôt qu'un scan général de toute concaténation du fichier — cohérent avec la rigueur déjà acceptée par `SAFE_IDENTIFIERS`.

### Défaut trouvé et corrigé (pas une faille de sécurité — un défaut du garde-fou lui-même)

`_STRING_LITERAL_RE = re.compile(r'^(".*"|\'.*\')$', re.S)` (préexistant, #303) matchait à tort une concaténation ENTIÈRE du moment qu'elle commence et finit par un guillemet — `"<div>" + nom + "</div>"` était reconnu comme "un seul littéral sûr", `nom` inclus, jamais vérifié. Découvert par les nouveaux tests synthétiques ci-dessous, qui l'ont fait échouer immédiatement. Remplacé par `_is_single_string_literal()`, qui vérifie qu'aucun caractère ne suit le guillemet fermant non échappé du tout premier littéral.

### Tests (synthétiques, pas le vrai app.js — montrent que le garde-fou attrape l'oubli et laisse passer l'équivalent correct)

`nicsoft/tests/test_issue303_html_escaping.py` :
- `test_concatenation_non_echappee_est_detectee` / `test_concatenation_echappee_est_acceptee` : `"<div>" + nom + "</div>"` détecté non sûr, `"<div>" + esc(nom) + "</div>"` accepté.
- `test_variable_non_whitelistee_reaffectee_a_innerhtml_est_detectee` / `test_variable_whitelistee_reaffectee_a_innerhtml_est_acceptee` : `el.innerHTML = rawHtml;` (construit par concaténation non revue) détecté non sûr ; `el.innerHTML = html;` (construit par gabarit esc()-échappé, whitelisté) accepté.
- `test_insert_adjacent_html_non_echappe_est_detecte` : même défaut via `insertAdjacentHTML(pos, ...)`.
- `test_toute_affectation_innerhtml_est_echappee_ou_whitelistee` : garde de bout en bout sur le vrai `app_scripts_text()` — aucune faille trouvée dans le code réel, toutes les 14+ occurrences passées en revue (`PIECES[piece] || esc(piece)`, `topHtml/botHtml`, `t(el.dataset.i18nHtml)`, `lignes.join("<br>")`, etc.) étaient déjà sûres, simplement jamais vérifiées jusqu'ici.
