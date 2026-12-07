"""
nicsoft/tests/e2e/test_issue408_retrans_no_random_rename_copy_e2e.py — AlChess

Issue #408 : plus de noms/événement tirés au hasard à l'ouverture de la
retranscription (champs neutres, modifiables) ; écran de fin (#406) enrichi
d'un champ "Nom du fichier" (renommage, jamais d'écrasement, collision ->
suffixe numérique) et d'un bouton "Copier le PGN" (avec repli si le
presse-papiers échoue).

Round-trip serveur réel, comme test_issue406_retrans_end_screen_e2e.py.
Partage la page/session socket.io avec les autres fichiers e2e : l'état de
base (écran menu, pas d'échiquier, source "initiale", aucun écran de fin
affiché) est restauré en fin de chaque test.
"""
import pytest

pytestmark = pytest.mark.slow


def _aller_au_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _ouvrir_retranscription(page):
    page.evaluate("() => sendAction({type: 'mode', value: 'retranscription'})")
    page.wait_for_selector("#screen-retranscription", state="visible", timeout=5000)


def _jouer_coup(page, uci, n_attendu):
    page.evaluate("(uci) => socket.emit('virtual_move', {uci})", uci)
    page.wait_for_function("(n) => _retransMoves.length === n", arg=n_attendu, timeout=5000)


@pytest.fixture
def retrans_state(at_menu):
    page = at_menu
    _ouvrir_retranscription(page)
    yield page
    page.evaluate("""() => {
        if (document.getElementById('modal-overlay').classList.contains('open')) fermerModal();
        if (document.getElementById('screen-retrans-end').style.display !== 'none') {
            sendAction({type: 'back_menu'});
        } else if (document.getElementById('screen-retrans-game').style.display !== 'none') {
            sendAction({type: 'retrans_quit_no_save'});
        }
        retransSetPosSource('initial');
    }""")
    _aller_au_menu(page)


def _terminer_partie(page, result="1-0"):
    page.click("[data-action='start_retranscription']")
    page.wait_for_selector("#screen-retrans-game", state="visible", timeout=5000)
    _jouer_coup(page, "e2e4", 1)
    page.click(f"[data-action='retrans_end'][data-result='{result}']")
    page.wait_for_selector("#modal-overlay.open", timeout=5000)
    page.click("#modal-confirm")
    page.wait_for_selector("#screen-retrans-end", state="visible", timeout=5000)


# ── Plus de noms/événement aléatoires au lancement ─────────────────────────

def test_aucun_nom_ni_evenement_aleatoire_au_demarrage(retrans_state):
    page = retrans_state
    white = page.evaluate("() => document.getElementById('retrans-white').value")
    black = page.evaluate("() => document.getElementById('retrans-black').value")
    event = page.evaluate("() => document.getElementById('retrans-event').value")
    date  = page.evaluate("() => document.getElementById('retrans-date').value")

    assert white == page.evaluate("() => t('config.blancs')")
    assert black == page.evaluate("() => t('config.noirs')")
    assert event == ""
    # Date du jour (format YYYY-MM-DD, celui de l'input type=date).
    import datetime
    assert date == datetime.date.today().isoformat()


def test_reouverture_apres_retour_menu_repart_sur_des_valeurs_neutres(retrans_state):
    """Un nom tapé puis abandonné (retour au menu sans jouer) ne doit pas
    traîner lors de la prochaine ouverture de l'écran — seule "Nouvelle
    retranscription" depuis l'écran de fin conserve les valeurs saisies."""
    page = retrans_state
    page.fill("#retrans-white", "Un nom quelconque")
    _aller_au_menu(page)
    _ouvrir_retranscription(page)
    white = page.evaluate("() => document.getElementById('retrans-white').value")
    assert white == page.evaluate("() => t('config.blancs')")


# ── Renommage depuis l'écran de fin ─────────────────────────────────────────

def test_renommage_reussi_met_a_jour_nom_et_dossier_affiches(retrans_state):
    page = retrans_state
    page.fill("#retrans-white", "Elia")
    page.fill("#retrans-black", "Farid")
    _terminer_partie(page)

    nouveau_nom = "Finale tour et pions à étudier"
    page.fill("#retrans-end-filename", nouveau_nom)
    page.click("[data-action='retrans_end_rename']")
    page.wait_for_function(
        "(n) => document.getElementById('retrans-end-file-name').textContent.includes(n)",
        arg=nouveau_nom,
        timeout=5000,
    )
    fname = page.evaluate("() => _retransEndData.fname")
    assert fname == f"{nouveau_nom}.pgn"
    path = page.evaluate("() => _retransEndData.path")
    assert path.endswith(fname)

    import pathlib
    assert pathlib.Path(path).exists()


def test_renommage_nom_vide_refuse_et_ne_change_rien(retrans_state):
    page = retrans_state
    _terminer_partie(page)
    ancien_fname = page.evaluate("() => _retransEndData.fname")

    page.fill("#retrans-end-filename", "   ")
    page.click("[data-action='retrans_end_rename']")
    page.wait_for_selector("#toast.show", state="visible", timeout=5000)
    assert page.evaluate("() => _retransEndData.fname") == ancien_fname


def test_renommage_nom_deja_existant_recoit_un_suffixe(retrans_state):
    page = retrans_state
    _terminer_partie(page)
    nom = "Doublon de nom"
    page.fill("#retrans-end-filename", nom)
    page.click("[data-action='retrans_end_rename']")
    page.wait_for_function(
        "(n) => _retransEndData.fname === n", arg=f"{nom}.pgn", timeout=5000,
    )

    # Nouvelle partie, même nom demandé -> collision -> suffixe numérique.
    page.click("[data-action='retrans_end_nouvelle']")
    page.wait_for_selector("#screen-retranscription", state="visible", timeout=5000)
    _terminer_partie(page)
    page.fill("#retrans-end-filename", nom)
    page.click("[data-action='retrans_end_rename']")
    page.wait_for_function(
        "(n) => _retransEndData.fname === n", arg=f"{nom}_2.pgn", timeout=5000,
    )


# ── Analyse/classeur utilisent le fichier renommé ───────────────────────────

def test_ouvrir_dans_lanalyse_apres_renommage_charge_le_bon_pgn(retrans_state):
    page = retrans_state
    page.fill("#retrans-white", "Gaspard")
    page.fill("#retrans-black", "Hortense")
    _terminer_partie(page)

    page.fill("#retrans-end-filename", "Apres renommage")
    page.click("[data-action='retrans_end_rename']")
    page.wait_for_function(
        "() => _retransEndData.fname === 'Apres renommage.pgn'", timeout=5000,
    )

    page.click("[data-action='retrans_end_open_analyse']")
    page.wait_for_selector("#panel-gameover", state="visible", timeout=5000)
    info = page.evaluate("() => document.getElementById('rv-game-info').textContent")
    assert "Gaspard" in info and "Hortense" in info

    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def test_classeur_apres_renommage_utilise_les_memes_noms(retrans_state):
    page = retrans_state
    page.fill("#retrans-white", "Iris")
    page.fill("#retrans-black", "Jules")
    _terminer_partie(page)

    page.fill("#retrans-end-filename", "Pour le classeur")
    page.click("[data-action='retrans_end_rename']")
    page.wait_for_function(
        "() => _retransEndData.fname === 'Pour le classeur.pgn'", timeout=5000,
    )
    # Pas de vérification réseau/serveur du classeur ici (hors périmètre de
    # ce test) : on vérifie seulement que les données en mémoire utilisées
    # par basketAddRetrans() restent celles de la partie réellement jouée
    # après le renommage (jamais remises à zéro par celui-ci).
    assert page.evaluate("() => _retransWhite") == "Iris"
    assert page.evaluate("() => _retransBlack") == "Jules"
    assert page.evaluate("() => _retransMoves.length") == 1


# ── Copier le PGN ────────────────────────────────────────────────────────────

def test_copier_le_pgn_place_le_contenu_exact_dans_le_presse_papiers(retrans_state):
    page = retrans_state
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.fill("#retrans-white", "Karim")
    page.fill("#retrans-black", "Lina")
    _terminer_partie(page)

    attendu = page.evaluate("() => _retransEndData.pgn")
    page.click("[data-action='retrans_end_copy_pgn']")
    page.wait_for_function(
        "async (pgn) => (await navigator.clipboard.readText()) === pgn",
        arg=attendu,
        timeout=5000,
    )
    copie = page.evaluate("() => navigator.clipboard.readText()")
    assert copie == attendu


def test_copier_le_pgn_repli_sur_zone_de_texte_si_presse_papiers_echoue(retrans_state):
    page = retrans_state
    _terminer_partie(page)
    # Simule un presse-papiers indisponible/refusé (contexte non sécurisé,
    # permission refusée...) sans dépendre d'un vrai refus du navigateur.
    page.evaluate("""() => {
        window._origClipboardWriteText = navigator.clipboard.writeText;
        navigator.clipboard.writeText = () => Promise.reject(new Error('refusé'));
    }""")
    attendu = page.evaluate("() => _retransEndData.pgn")
    page.click("[data-action='retrans_end_copy_pgn']")
    page.wait_for_selector("#retrans-end-pgn-fallback", state="visible", timeout=5000)
    contenu = page.evaluate("() => document.getElementById('retrans-end-pgn-fallback').value")
    assert contenu == attendu
    page.evaluate("""() => { navigator.clipboard.writeText = window._origClipboardWriteText; }""")
