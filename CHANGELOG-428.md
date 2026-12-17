# Changelog — Issue #428

## Retranscription : cadence, cotes et temps restants (coups notés seulement)

### Champs facultatifs de la partie

Formulaire "Partie" de l'écran de retranscription (`#retrans-form-partie`) :
trois nouveaux champs facultatifs — Cadence, Cote Blancs, Cote Noirs.

- **Cadence** (`parse_cadence()`, `nicsoft/modes/retranscription/retranscription.py`) :
  accepte le format PGN direct ("1800+0"), une durée en minutes ("30 min",
  "30m") ou un raccourci "minutes+incrément en secondes" ("30+0", "90+30").
  La base est interprétée comme des minutes en dessous de 180 (aucune
  cadence de club n'a une base de quelques secondes), comme des secondes
  déjà au-dessus. Saisie illisible : en-tête `TimeControl` simplement omis,
  avertissement toast côté client (`retranscription_init.cadence_error`) —
  jamais bloquant.
- **Cotes** (`_parse_elo()`) : nombre entier positif, sinon ignoré
  silencieusement. Alimentent `WhiteElo`/`BlackElo`.

### Temps restants par coup

Solution retenue (la plus simple à l'usage, suggérée par l'issue) : sur
l'écran de retranscription, chaque coup de la liste `#retrans-history` porte
une icône ⏱ discrète (pastille affichant la valeur si un temps est déjà
connu). Un clic ouvre un petit champ texte à la place — Entrée valide,
Échap annule, perdre le focus (clic ailleurs) valide aussi. Formats
acceptés : "H:MM:SS", "MM:SS", "MM.SS" (`parse_clock_time()`). Champ vide =
effacement (temps inconnu, rien n'est écrit) ; aucune interpolation ni
valeur devinée nulle part — seul un coup explicitement saisi porte
`[%clk H:MM:SS]` dans le commentaire du coup correspondant (déjà pris en
charge par `_build_pgn()`/`export_partie()`, provision de l'issue #424,
simplement alimentée pour la première fois ici par `move_clocks`).

Un temps annulé (bouton "Annuler coup") est retiré — un coup différent qui
reprend ensuite le même index ne doit jamais hériter du temps de l'ancien.
Temps/cadence/cotes sont conservés à l'identique par la reprise de session
(`retranscription_en_cours.json`) et par "Nouvelle retranscription" depuis
l'écran de fin (`_retransPendingCarryOver`, côté cadence/cotes — pas les
temps, propres à une partie donnée).

### Bug corrigé en cours de route

`socket.on("retranscription_clock_set", ...)` ne doit JAMAIS repasser par
`_retransRenderHistory()` pour afficher une erreur sur le champ encore
ouvert : cette fonction reconstruit tout `#retrans-history` via
`innerHTML`, ce qui détruit le `<input>` actif — sa suppression du DOM
déclenche un `focusout` synthétique sur l'ancien nœud, capté par la
délégation globale, qui relance `_retransClkCommit()` une seconde fois
avec la même valeur. Symptôme observé : une action dupliquée restait
parfois dans la file globale `action_queue`/`menu_queue` (partagée par
tout le process serveur) et était consommée par la session suivante.
Corrigé par une mise à jour ciblée du seul message d'erreur (le champ
texte reste le même élément DOM).

### Fichiers modifiés

- `nicsoft/modes/retranscription/retranscription.py` — `parse_cadence()`,
  `_parse_elo()`, `parse_clock_time()`, en-têtes `TimeControl`/`WhiteElo`/
  `BlackElo` dans `export_partie()`, gestion de `move_clocks` dans
  `run_retranscription()` (saisie, effacement, annulation, reprise,
  export).
- `nicsoft/web/templates/index.html` — champs Cadence/Cote Blancs/Cote
  Noirs, indice d'usage au-dessus de `#retrans-history`.
- `nicsoft/web/static/css/main.css` — classes `.retrans-cotes-row`,
  `.retrans-clk-*`, `.retrans-game-history-hint`.
- `nicsoft/web/static/app.js` — rendu des coups avec contrôle du temps
  restant, délégation clavier/focus dédiée, carry-over cadence/cotes,
  reset des champs facultatifs à l'entrée d'une session fraîche.
- `nicsoft/web/static/i18n/{fr,en,de}.json` — nouvelles clés `retrans.
  label.cadence`, `retrans.label.cote_blancs/cote_noirs`, `retrans.
  placeholder.cadence`, `retrans.clk.*`, `retrans.cadence.err_illisible`.
- `nicsoft/tests/test_issue303_html_escaping.py` — liste blanche pour
  `_retransMoveClkCell(...)`/`idx` (fragment HTML déjà échappé en amont,
  index entier jamais du texte externe).
- `docs/contexte/interface.md` — 2 lignes (règle "jamais de temps deviné",
  piège focusout/innerHTML).
- Tests : `nicsoft/tests/test_issue428_retrans_cadence_clocks.py` (47 cas,
  sans aucun socket réel) et `nicsoft/tests/e2e/
  test_issue428_retrans_cadence_clocks_e2e.py` (5 cas, serveur réel).
