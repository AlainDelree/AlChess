"""
nicsoft/tests/e2e/test_issue516_finale_hachures_dernier_coup_e2e.py — AlChess

Issue #516, partie B, point 7 : les hachures (cases interdites, `main.css`,
`.finale-hachure`, fond en rayures diagonales) disparaissaient à tort sur une
case qui était AUSSI la case jaune du « dernier coup » (`.finale-dernier-
coup`) — `background: <couleur> !important` (raccourci CSS) réinitialise
`background-image` à `none`, effaçant les rayures posées par
`.finale-hachure` sur le MÊME élément. Corrigé en `background-color`
(longhand) pour `.finale-dernier-coup`/`.finale-indice`/`.finale-coup-du`.

Position dédiée : Alain (Blancs) joue le camp PERDANT (seul son roi, voir
`determiner_camp_perdant`) contre Noirs (Roi + Tour) — la Tour noire tient
toute la 4e rangée. Le Roi blanc, en échec sur e4, se déplace en e5 : la case
qu'il vient de quitter (e4) est à la fois
  - adjacente à sa NOUVELLE position (e5) — donc candidate aux hachures
    (`cases_hachurees`, camp cible = camp_perdant = Alain ici) ;
  - toujours attaquée par la Tour noire (a4, même rangée) — donc
    effectivement hachurée ;
  - et la case de DÉPART du dernier coup — donc `.finale-dernier-coup`
    (toujours posée sur les deux cases d'un coup, sans condition).
Les deux classes se retrouvent donc ensemble sur #finale-sq-e4, exactement le
cas qui cassait avant le correctif.

Utilise `finale_np_poser_fen`/`finale_np_jouer` (même mécanisme que la
position illégale testée dans test_issue459, dernier point) pour poser cette
position directement, sans passer par l'éditeur de pièces (plus fiable
qu'un enchaînement de clics pour un matériel aussi spécifique). Faux moteur
(ALCHESS_FINALES_FAKE_ENGINE=1, posé par server_url pour toute la session
e2e) : jamais de vrai Stockfish, mais aucun coup de l'adversaire n'est
nécessaire ici (c'est Alain qui est en échec et doit jouer).

Capture d'écran prise sur la position finale (case e4) pour revue humaine —
jamais vérifiée automatiquement (pixels), seule la présence des DEUX classes
CSS et de `background-image` effectivement posé (non "none") sur l'élément
sont vérifiées programmatiquement.

État de base restauré en fin de test (retour au menu, fixture `at_menu`).
"""
def test_hachure_survit_sous_le_dernier_coup(at_menu, tmp_path):
    page = at_menu

    page.locator('#wrap-finales .menu-card-head[data-mode="finales"]').click()
    page.wait_for_selector("#screen-finales", state="visible", timeout=5000)
    page.locator('[data-action="send_mode"][data-mode="finale_np"]').click()
    page.wait_for_selector("#screen-finale-np", state="visible", timeout=5000)
    # `_npImportOverride` est une variable JS globale de PAGE (jamais
    # réinitialisée entre deux fonctions de test partageant la même session,
    # voir CLAUDE.md/conftest.py) — un panneau d'import resté ouvert par un
    # scénario précédent de ce dossier masquerait sinon la position posée
    # ci-dessous. `finale_np_poser_fen` (ci-dessous) repart de toute façon
    # d'aucune partie importée côté serveur (`_npData.parties` vide après),
    # donc ce reset seul suffit, sans dépendre de l'ordre d'exécution.
    page.evaluate("() => { _npImportOverride = null; _npTirageOuvert = false; }")

    # Position de départ : Roi blanc e4 (Alain, SEUL — camp perdant), Roi
    # noir h8, Tour noire a4 (tient toute la 4e rangée : le Roi blanc y est
    # donc déjà en échec, forcé de bouger). e5 : hors d'atteinte de la Tour
    # (ni rangée 4 ni colonne a) et du Roi noir (bien trop loin) — coup légal.
    # Issue #528, défaut A.5 : "Je joue" (camp_alain) est un état de PROCESS
    # volontairement conservé d'une visite à l'autre de l'écran "Nouvelle
    # position" (finale_np.py::launch_finale_np, jamais réinitialisé à
    # l'arrivée) — un scénario précédent de la suite complète peut l'avoir
    # laissé aux Noirs. Puisque `finale_np_poser_fen` force le trait à
    # suivre CE réglage (voir finale_np.py, point 6 de #512), le "w" de ce
    # FEN pourrait être silencieusement remplacé par "b" avant même le clic
    # explicite ci-dessous — la position attendue n'arrive alors jamais,
    # échec reproduit à volonté. On n'attend donc d'abord que le PLACEMENT
    # des pièces (jamais le trait, potentiellement encore faux à ce stade),
    # le test choisissant lui-même son camp ENSUITE, sans dépendre d'aucun
    # réglage laissé par un test précédent.
    fen = "7k/8/8/8/r3K3/8/8/8 w - - 0 1"
    placement_attendu = fen.split(" ")[0]
    page.evaluate(
        "(fen) => sendAction({type: 'finale_np_poser_fen', fen: fen})", fen,
    )
    page.wait_for_function(
        "(p) => _npData && _npData.fen && _npData.fen.split(' ')[0] === p",
        arg=placement_attendu, timeout=5000,
    )
    page.locator('[data-action="finale_np_camp"][data-camp="blancs"]').click()
    page.wait_for_function(
        "(fen) => _npData && _npData.camp_alain === 'blancs' && _npData.fen === fen",
        arg=fen, timeout=5000,
    )
    assert not page.locator("#finale-np-jouer-btn").is_disabled()

    # Camp perdant (Alain seul avec son Roi) : le verdict informatif
    # (#512, faux moteur) finit par juger la position perdante, ce qui
    # déclenche une confirmation native `confirm()` avant de jouer (#512,
    # point 9, voir _npConfirmer/app_finale_np.js) — jamais vérifiée ici
    # (hors sujet de ce test), seulement acceptée, sinon Playwright la
    # rejette par défaut en l'absence de handler et le clic ne fait rien.
    page.wait_for_function(
        "() => { const el = document.getElementById('finale-np-verdict'); "
        "return el.textContent && el.textContent !== t('finales.np.verdict.calcul'); }",
        timeout=5000,
    )

    def _accepter_dialogue(dialog):
        dialog.accept()
    page.on("dialog", _accepter_dialogue)
    try:
        page.locator('[data-action="finale_np_jouer_click"]').click()
        page.wait_for_selector("#screen-finale-playing", state="visible", timeout=10000)
    finally:
        page.remove_listener("dialog", _accepter_dialogue)
    page.wait_for_function(
        "() => document.getElementById('finale-board').children.length > 0", timeout=10000,
    )
    assert page.locator("#finale-playing-hachures").is_checked()

    # Ids internes "finale-sq-{file}-{rank}" (jamais "finale-sq-e4"
    # littéral, voir _algToCoord dans app.js) — mêmes conversions que les
    # autres scénarios de ce dossier (test_issue459).
    coord_e4, coord_e5 = page.evaluate(
        "() => [_algToCoord('e4'), _algToCoord('e5')]"
    )

    # Avant le coup : e4 (case du Roi) hachurée elle-même ? Non — les
    # hachures ciblent les cases ADJACENTES au roi cible, jamais sa propre
    # case (voir cases_hachurees) ; seules des cases comme d4/d5/e5/f5/f4
    # etc. le sont ici potentiellement. Rien à vérifier avant le coup : seul
    # l'état APRÈS importe pour ce test (voir docstring du module).
    page.locator(f"#finale-sq-{coord_e4}").click()
    page.locator(f"#finale-sq-{coord_e5}").click()
    page.wait_for_function(
        "() => document.getElementById('finale-moves-list').children.length === 1", timeout=10000,
    )

    # Après le coup : e4 (quittée) doit porter À LA FOIS le dernier-coup
    # (jaune) et la hachure (rayures) — exactement le cas qui cassait avant
    # le correctif #516 (`background` raccourci sur `.finale-dernier-coup`
    # effaçant `background-image` de `.finale-hachure`).
    classes_e4 = page.evaluate(
        "(c) => Array.from(document.getElementById('finale-sq-' + c).classList)", coord_e4,
    )
    assert "finale-dernier-coup" in classes_e4, classes_e4
    assert "finale-hachure" in classes_e4, classes_e4
    bg_image_e4 = page.evaluate(
        "(c) => getComputedStyle(document.getElementById('finale-sq-' + c)).backgroundImage", coord_e4,
    )
    assert bg_image_e4 != "none", (
        "les rayures (background-image de .finale-hachure) ont disparu sous "
        "le surlignage jaune du dernier coup (.finale-dernier-coup)"
    )

    # Revue humaine : capture de la position complète.
    page.screenshot(path=str(tmp_path / "issue516_hachure_sous_dernier_coup.png"))

    page.locator('#screen-finale-playing button[onclick="finaleChoisirAutre()"]').click()
    page.wait_for_selector("#screen-finales", state="visible", timeout=5000)
