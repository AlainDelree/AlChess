"""
nicsoft/tests/e2e/test_issue441_drill_titre_bravo_e2e.py — AlChess

Issue #441, écran Exercices/Drill, deux défauts côté client (app.js) :

1. Titre (#ex-run-nom) : toujours construit comme "{o.eco} — {o.nom}", même
   quand o.eco est absent (ouverture synthétique d'un Drill, construite côté
   serveur sans champ "eco" du tout → JS affiche littéralement "undefined")
   ou vide (ligne personnelle importée d'un PGN sans en-tête [ECO] → tiret
   seul en tête). Fixé par `_exTitre()` (app.js) : le préfixe ECO n'est
   ajouté que s'il existe vraiment, et un Drill (champ `drill_lignes` côté
   serveur) utilise un titre dédié — avec le nom du groupe/ouverture si
   `drill_groupe` est renseigné (toutes les lignes sélectionnées en
   viennent), sinon le titre générique "Drill (N lignes)". Le câblage
   serveur (`drill_groupe_unique`, `_run_drill`) est testé séparément,
   sans navigateur, dans test_issue441_drill_titre.py.

2. Message de fin de ligne ("🎉 Bravo !...", clé
   exercices.instructions_fin_titre) : affiché dans #ex-run-instructions par
   le handler socket exercice_end_of_line, mais jamais effacé par
   exercice_wait_position (émis quand une nouvelle ligne démarre : Drill
   suivant après "Recommencer", "Continuer"...) — le message restait donc
   affiché pendant toute la ligne suivante. Fixé en réinitialisant
   #ex-run-instructions (et le panneau #ex-run-book-moves, même défaut) dans
   le handler exercice_wait_position.

Partage la page/session socket.io avec les autres fichiers e2e (voir
conftest.py) : simule les évènements serveur via
`socket.listeners(event).forEach(h => h(data))`, même procédé que
test_issue401_position_editor_e2e.py et consorts, plutôt que de lancer un
vrai Drill — qui nécessiterait un fichier mes_lignes.json de test, exclu
par la consigne de ne jamais toucher aux vraies lignes personnelles de
l'utilisateur. État de base (écran menu, _virtualMode désactivé) restauré
en fin de test.
"""
import pytest

pytestmark = pytest.mark.slow


def _declencher_evenement_socket_client(page, event, data):
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, data],
    )


def _montrer_exercice_running(page):
    # Mode non-virtuel déterministe : exercice_wait_position ne doit pas
    # déclencher d'auto-synchro (sendAction réel vers le serveur), qui
    # n'aurait aucune session d'exercice pour la consommer côté serveur.
    page.evaluate("() => { _virtualMode = false; }")
    _declencher_evenement_socket_client(page, "app_state", {"state": "exercice_running"})
    page.wait_for_selector("#screen-exercice-running", state="visible", timeout=5000)


def _retour_menu(page):
    page.evaluate("() => sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
    page.evaluate("() => { _virtualMode = false; }")


@pytest.fixture
def ex_state(at_menu):
    page = at_menu
    _montrer_exercice_running(page)
    yield page
    _retour_menu(page)


# ── Titre : ECO absent (Drill synthétique) / vide (ligne perso) ────────────

def test_titre_drill_groupe_unique_affiche_le_nom_du_groupe(ex_state):
    """Drill sur un seul groupe (toutes les lignes sélectionnées viennent
    de la même ouverture) : titre = "{groupe} — Drill ({n} lignes)",
    jamais "undefined" (payload sans champ "eco", comme le vrai serveur)."""
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {
            "id": "drill_multi", "nom": "Drill (7 lignes)",
            "camp_suggere": "black",
            "drill_lignes": 7, "drill_groupe": "Slave prépa 4.e3",
        },
        "human_color": "black", "variete": 7,
    })
    attendu = page.evaluate(
        "() => t('exercices.drill_titre_groupe', {groupe: 'Slave prépa 4.e3', n: 7})"
    )
    texte = page.locator("#ex-run-nom").text_content()
    assert texte == attendu
    assert "undefined" not in texte
    assert not texte.startswith("—")


def test_titre_drill_deux_groupes_affiche_titre_generique(ex_state):
    """Drill sur deux groupes (ouvertures différentes) : titre générique
    "Drill (N lignes)" (drill_groupe=None), jamais "undefined" ni de tiret
    orphelin en tête."""
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {
            "id": "drill_multi", "nom": "Drill (5 lignes)",
            "camp_suggere": "black",
            "drill_lignes": 5, "drill_groupe": None,
        },
        "human_color": "black", "variete": 5,
    })
    attendu = page.evaluate("() => t('exercices.drill_titre', {n: 5})")
    texte = page.locator("#ex-run-nom").text_content()
    assert texte == attendu
    assert "undefined" not in texte
    assert not texte.startswith("—")


def test_titre_ligne_sans_eco_affiche_juste_le_nom(ex_state):
    """Ligne personnelle importée d'un PGN sans en-tête [ECO] (eco="",
    comme le fait réellement import_lignes.py) : titre = le nom seul, sans
    tiret orphelin en tête ni "undefined"."""
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {
            "id": "ma_ligne", "nom": "Slave prépa 4.e3 — Ligne 1",
            "eco": "", "camp_suggere": "black",
        },
        "human_color": "black", "variete": 1,
    })
    texte = page.locator("#ex-run-nom").text_content()
    assert texte == "Slave prépa 4.e3 — Ligne 1"
    assert "undefined" not in texte
    assert not texte.startswith("—")


def test_titre_ouverture_normale_avec_eco_inchange(ex_state):
    """Non-régression : une ouverture avec un vrai code ECO garde le
    préfixe "ECO — nom"."""
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_init", {
        "ouverture": {"id": "ruy_lopez", "nom": "Ruy Lopez", "eco": "C65", "camp_suggere": "white"},
        "human_color": "white", "variete": 3,
    })
    assert page.locator("#ex-run-nom").text_content() == "C65 — Ruy Lopez"


# ── Message de fin de ligne ("Bravo") : doit disparaître à la ligne suivante ─

def test_bravo_disparait_a_la_ligne_suivante_du_drill(ex_state):
    """exercice_end_of_line affiche "Bravo" ; exercice_wait_position (ligne
    suivante d'un Drill, après "Recommencer"/"Continuer") doit le faire
    disparaître — jamais de "ligne terminée" affiché pendant une nouvelle
    ligne en cours."""
    page = ex_state
    bravo = page.evaluate("() => t('exercices.instructions_fin_titre')")
    assert bravo  # sanity : la clé existe bien

    _declencher_evenement_socket_client(page, "exercice_end_of_line", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "moves": 7, "nom": "Slave prépa 4.e3", "can_continue": False,
    })
    assert bravo in page.locator("#ex-run-instructions").inner_html()

    _declencher_evenement_socket_client(page, "exercice_wait_position", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "nom": "Slave prépa 4.e3", "move_count": 1,
    })
    instructions = page.locator("#ex-run-instructions").inner_html()
    assert bravo not in instructions
    # Comparaison par texte rendu (pas inner_html) : le navigateur renormalise
    # les guillemets d'attribut (' → ") en relisant le DOM, sans changer le
    # texte affiché à l'écran — seul ce qui compte réellement ici.
    attendu = page.evaluate(
        "() => { const d = document.createElement('div'); "
        "d.innerHTML = t('exercices.instructions_debut'); return d.textContent; }"
    )
    assert page.locator("#ex-run-instructions").text_content() == attendu


def test_coups_du_livre_repartent_a_vide_a_la_ligne_suivante(ex_state):
    """Même défaut, panneau #ex-run-book-moves : une fin de théorie
    ("hors théorie") affichée sur la ligne précédente ne doit pas rester
    visible au début de la ligne suivante."""
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_out_of_book", {
        "san": "d4", "uci": "d7d5", "best_san": "c6", "best_uci": "c7c6",
        "valid_moves": [{"san": "c6", "uci": "c7c6"}],
    })
    assert page.locator("#ex-run-book-moves").inner_html().strip() != ""

    _declencher_evenement_socket_client(page, "exercice_wait_position", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
        "nom": "Slave prépa 4.e3", "move_count": 1,
    })
    assert page.locator("#ex-run-book-moves").inner_html().strip() == ""


def test_compteur_coup_reparti_correctement_a_la_ligne_suivante(ex_state):
    """Vérification demandée par l'issue : le compteur "Coup N" (déjà basé
    sur move_num de l'évènement exercice_position, pas sur un état résiduel
    côté client) repart bien de la nouvelle position à chaque ligne."""
    page = ex_state
    _declencher_evenement_socket_client(page, "exercice_position", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w - - 0 1",
        "from": None, "to": None, "turn": "black", "human_turn": True,
        "book_moves": [], "move_num": 6,
    })
    assert page.evaluate("() => t('common.coup_num', {n: 6})") \
        == page.locator("#ex-run-moves-count").text_content()

    _declencher_evenement_socket_client(page, "exercice_position", {
        "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w - - 0 1",
        "from": None, "to": None, "turn": "black", "human_turn": True,
        "book_moves": [], "move_num": 1,
    })
    assert page.evaluate("() => t('common.coup_num', {n: 1})") \
        == page.locator("#ex-run-moves-count").text_content()
