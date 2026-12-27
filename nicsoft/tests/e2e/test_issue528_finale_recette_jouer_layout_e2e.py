"""
nicsoft/tests/e2e/test_issue528_finale_recette_jouer_layout_e2e.py — AlChess

Issue #528, partie A, défauts 3 et 4 (panneau « Jouer les coups » du panneau
« Recettes », `#finale-recette-jouer-panel`, issue #527) :

- Défaut 3 : le bloc était centré dans `.finale-np-position-panel` (flex,
  `justify-content:center`) et le panneau de droite (`.finale-np-save-panel`,
  coups/boutons/nom/erreur) n'avait AUCUNE largeur propre — sa largeur
  suivait son contenu (ligne de coups longue, message de refus), faisant
  varier la largeur totale du groupe centré et donc la position de
  l'échiquier. Corrigé par une largeur fixe (`18.75rem`, comme
  `.pos-init-panel`, `main.css`) — l'échiquier doit rester EXACTEMENT à la
  même position horizontale avec 0 coup, 120 coups, ou un message de refus
  affiché.
- Défaut 4 : les lettres a-h/chiffres 1-8 manquaient autour de ce mini-
  échiquier (`#finale-recette-board`, taille FIXE 20rem, hors du groupe
  `--bd-size`) — ajoutées (`.coord-rank`/`.coord-file`, `_setCoordLabels`,
  app.js), dans le bon sens quand Alain a les Noirs, avec une marge sous
  l'indication du trait (jusque-là collée au bord de l'échiquier).

Finale dédiée, enregistrée par ce test (position de départ standard, pour
permettre un long échange de coups sans risque d'illégalité ni de fin de
partie détectée — cet écran n'a d'ailleurs aucune détection de fin de
partie, `chess.js` pur) — indépendante de toute donnée créée par un autre
fichier e2e (page/serveur `session`-scoped partagés par tout le dossier,
voir conftest.py — jamais de dépendance à l'ordre d'exécution entre
fichiers).

Un `confirm()` NATIF peut apparaître à l'enregistrement de cette position
dans la bibliothèque — verdict défavorable estimé par le moteur
(`finale_verdict_estime`, jamais le moteur factice des parties de Finales,
qui ne couvre QUE la réflexion de l'adversaire en partie, voir
`ALCHESS_FINALES_FAKE_ENGINE`) ou doublon de position (sans rapport avec
le camp/la catégorie). Playwright AUTO-REJETTE tout `confirm()` non
intercepté : un `page.on("dialog", ...)` qui accepte systématiquement est
posé pour toute la durée du test (jamais besoin de distinguer les deux
cas — accepter force l'enregistrement, voir `finale_np_doublon`/
`_npConfirmer`, app_finale_np.js).

État de base restauré en fin de test (retour au menu, fixture `at_menu`).

Nombre de recettes vérifié en RELATIF (avant/après), jamais en absolu
(`=== 1`) : une recette est partagée par POSITION DE DÉPART entre TOUTES
les finales qui l'utilisent (champ `autres_finales` du payload
`finale_recettes_etat`), pas la propriété d'une seule finale. La position
de départ standard choisie ici (la plus commode pour un long échange de
coups toujours légal, sans risque d'illégalité ni de fin de partie
détectée par ce `chess.js` pur) porte déjà des recettes posées par
d'autres fichiers e2e (ex. issue #505) une fois la suite complète lancée —
un essai isolé de ce seul fichier ne les voit pas, d'où un `=== 1` qui n'y
échoue jamais mais échoue (en timeout) dans la suite complète. Repéré par
capture des évènements `finale_recette_resultat`/`finale_recettes_etat`
reçus côté page pendant une reproduction minimale (deux fichiers e2e
seulement, pas besoin des 830 tests) avant d'être corrigé ici.
"""
import re


def test_echiquier_jouer_les_coups_largeur_fixe_et_coordonnees(at_menu, tmp_path):
    page = at_menu
    # Accepte systématiquement tout confirm() natif pour toute la durée du
    # test (verdict défavorable à l'enregistrement, doublon de position —
    # voir docstring du module) : retiré explicitement en toute fin (bloc
    # try/finally ci-dessous), car `page` est partagée (session-scoped)
    # avec tout le reste du dossier e2e — jamais un listener qui
    # survivrait à ce test.
    _accepter_dialogue = lambda d: d.accept()
    page.on("dialog", _accepter_dialogue)
    try:
        _corps_du_test(page, tmp_path)
    finally:
        page.remove_listener("dialog", _accepter_dialogue)


def _corps_du_test(page, tmp_path):
    # ── Préparation : une finale dédiée, position de départ standard ──────
    page.locator('#wrap-finales .menu-card-head[data-mode="finales"]').click()
    page.wait_for_selector("#screen-finales", state="visible", timeout=5000)
    page.locator('[data-action="send_mode"][data-mode="finale_np"]').click()
    page.wait_for_selector("#screen-finale-np", state="visible", timeout=5000)
    # Même précaution que test_issue516 (variables JS globales de PAGE,
    # jamais réinitialisées entre deux fichiers de la même session e2e).
    page.evaluate("() => { _npImportOverride = null; _npTirageOuvert = false; }")

    fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
    placement_attendu = fen.split(" ")[0]
    page.evaluate("(fen) => sendAction({type: 'finale_np_poser_fen', fen: fen})", fen)
    # "Je joue" est un état de PROCESS conservé d'une visite à l'autre de cet
    # écran (voir test_issue516) — on n'attend donc d'abord que le placement
    # des pièces, puis on choisit nous-mêmes le camp avant de vérifier le FEN
    # complet (trait compris).
    page.wait_for_function(
        "(p) => _npData && _npData.fen && _npData.fen.split(' ')[0] === p",
        arg=placement_attendu, timeout=5000,
    )
    page.locator('[data-action="finale_np_camp"][data-camp="blancs"]').click()
    page.wait_for_function(
        "(fen) => _npData && _npData.camp_alain === 'blancs' && _npData.fen === fen",
        arg=fen, timeout=5000,
    )

    nom = "E2E528 Layout Jouer Les Coups"
    page.locator('[data-action="finale_np_ouvrir_enregistrer"]').click()
    page.wait_for_selector("#finale-np-save-panel", state="visible", timeout=5000)
    page.fill("#finale-np-save-nom", nom)
    page.locator('[data-action="finale_np_save_confirmer"]').click()
    page.wait_for_function(
        "(nom) => document.getElementById('toast').classList.contains('show') "
        "&& document.getElementById('toast').textContent.includes(nom)",
        arg=nom, timeout=5000,
    )

    # ── Retour aux Finales, ouverture du panneau « Recettes » de cette
    #    entrée puis de « Jouer les coups » ──────────────────────────────
    page.locator('[data-action="finale_np_retour"]').click()
    page.wait_for_selector("#screen-finales", state="visible", timeout=5000)
    ligne = page.locator("#finales-liste-finales > div").filter(
        has=page.locator("span", has_text=re.compile("^" + re.escape(nom) + "$")),
    )
    ligne.locator("button").first.click()
    page.wait_for_selector("#finale-recettes-panel", state="visible", timeout=5000)
    page.locator('button[onclick="finaleRecetteJouerOuvrir()"]').click()
    page.wait_for_selector("#finale-recette-jouer-panel", state="visible", timeout=5000)

    def _rect_gauche():
        return page.evaluate(
            "() => document.getElementById('finale-recette-board').getBoundingClientRect().left"
        )

    # ── Mesure 1 : 0 coup ───────────────────────────────────────────────
    gauche_0 = _rect_gauche()

    # Lettres a-h / chiffres 1-8 présentes, orientation Blancs en bas
    # (Alain Blancs ici) : a en bas-gauche, 1 en bas.
    files_0 = page.evaluate(
        "() => Array.from(document.getElementById('finale-recette-coord-file').children).map(e => e.textContent)"
    )
    ranks_0 = page.evaluate(
        "() => Array.from(document.getElementById('finale-recette-coord-rank').children).map(e => e.textContent)"
    )
    assert files_0 == list("abcdefgh"), files_0
    assert ranks_0 == ["8", "7", "6", "5", "4", "3", "2", "1"], ranks_0

    # Indication du trait non collée au bord de l'échiquier (défaut 4,
    # marge sous le texte).
    marge_trait = page.evaluate(
        "() => parseFloat(getComputedStyle(document.getElementById('finale-recette-jouer-trait')).marginBottom)"
    )
    assert marge_trait > 0, "l'indication du trait est collée au bord de l'échiquier (aucune marge sous le texte)"

    # ── 120 coups (60 allers-retours Cf3-g1 / Cf6-g8, toujours légaux,
    #    jamais bloqués par chess.js — aucune détection de répétition sur
    #    cet écran) ─────────────────────────────────────────────────────
    def _clic(file_rank):
        page.locator(f"#finale-recette-sq-{file_rank}").click()

    for i in range(60):
        if i % 2 == 0:
            _clic("6-0"); _clic("5-2")   # Ng1-f3
            _clic("6-7"); _clic("5-5")   # Ng8-f6
        else:
            _clic("5-2"); _clic("6-0")   # Nf3-g1
            _clic("5-5"); _clic("6-7")   # Nf6-g8
    page.wait_for_function(
        "() => document.getElementById('finale-recette-jouer-moves').children.length === 120", timeout=10000,
    )

    gauche_120 = _rect_gauche()
    assert gauche_120 == gauche_0, (
        f"l'échiquier s'est déplacé entre 0 et 120 coups (gauche {gauche_0} -> {gauche_120})"
    )

    # ── Message de refus (doublon de la ligne qu'on vient de jouer, une
    #    fois enregistrée une première fois) ─────────────────────────────
    # Nombre de recettes AVANT, pas un compte absolu : les recettes sont
    # partagées par POSITION DE DÉPART entre TOUTES les finales qui
    # l'utilisent (voir "autres_finales" du payload), pas par finale — la
    # position de départ standard, utilisée ici pour pouvoir jouer un long
    # échange de coups toujours légal, peut déjà porter des recettes
    # posées par d'autres fichiers e2e (ex. issue #505) avant que ce test
    # ne tourne dans la suite complète.
    avant = page.evaluate(
        "() => document.querySelectorAll('#finale-recettes-liste .finale-recette-row').length"
    )
    page.locator("#finale-recette-jouer-save").click()
    page.wait_for_selector("#finale-recette-jouer-panel", state="hidden", timeout=5000)
    page.wait_for_function(
        "(avant) => document.querySelectorAll('#finale-recettes-liste .finale-recette-row').length === avant + 1",
        arg=avant, timeout=10000,
    )
    page.locator('button[onclick="finaleRecetteJouerOuvrir()"]').click()
    page.wait_for_selector("#finale-recette-jouer-panel", state="visible", timeout=5000)
    for i in range(60):
        if i % 2 == 0:
            _clic("6-0"); _clic("5-2")
            _clic("6-7"); _clic("5-5")
        else:
            _clic("5-2"); _clic("6-0")
            _clic("5-5"); _clic("6-7")
    page.wait_for_function(
        "() => document.getElementById('finale-recette-jouer-moves').children.length === 120", timeout=10000,
    )
    page.locator("#finale-recette-jouer-save").click()
    page.wait_for_selector("#finale-recette-jouer-erreur", state="visible", timeout=5000)

    gauche_refus = _rect_gauche()
    assert gauche_refus == gauche_0, (
        f"l'échiquier s'est déplacé avec le message de refus affiché (gauche {gauche_0} -> {gauche_refus})"
    )

    print(
        "DEBUG issue528 A.3 — bord gauche de l'échiquier 'Jouer les coups' : "
        f"0 coup={gauche_0}px, 120 coups={gauche_120}px, refus={gauche_refus}px"
    )

    page.screenshot(path=str(tmp_path / "issue528_recette_jouer_layout.png"))

    # Nettoyage : referme sans enregistrer (coups déjà enregistrés une fois
    # plus haut, pas besoin d'un second essai), retour aux listes — le
    # confirm() posé en tête de test accepte déjà celui-ci.
    page.locator('button[onclick="finaleRecetteJouerAnnuler()"]').click()
    page.wait_for_selector("#finale-recette-jouer-panel", state="hidden", timeout=5000)
    page.locator('button[onclick="finaleRecettesRetour()"]').click()
    page.wait_for_selector("#finale-recettes-panel", state="hidden", timeout=5000)
