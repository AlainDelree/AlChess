"""
Test e2e (issue #399) — mode Pédagogique : l'échiquier à l'écran restait
toujours affiché Blancs en bas au démarrage ("init"), même quand le joueur
choisissait les Noirs — contrairement aux problèmes et parties Lichess
(`lichess_init`/`lichess_puzzle_init`), déjà orientés selon la couleur du
joueur depuis #315. Comportement ANCIEN (pas une régression de #397/#398,
qui ne touchaient que la taille/disposition) : introduit par #350, qui
faisait suivre les NOMS haut/bas à `_boardFlipped` sans jamais écrire
`_boardFlipped` lui-même depuis "init" — voir
test_issue350_pedagogique_orientation_e2e.py pour la couverture détaillée
de ce point (et ses tests mis à jour en conséquence).

Revue des autres modes où le joueur choisit sa couleur (voir rapport de
clôture #399) :
- Humain contre Humain (écran de config, boutons "Blancs en bas"/"Noirs en
  bas"/"Aléatoire", `selectColorHH`) : même défaut, mais plus flagrant —
  `socket.on("init_hh")` n'utilisait `_hhColor` que pour le libellé des
  champs de saisie des noms, jamais pour orienter l'échiquier. Couvert
  ci-dessous.
- Laboratoire : pas de "couleur du joueur" fixée au démarrage d'une partie —
  le camp ("je joue Blancs/Noirs", `laboSetCamp`) reste un réglage libre,
  modifiable à tout moment pendant l'analyse, pour les deux camps à la
  fois ("laissez le moteur suggérer les meilleurs coups pour les deux
  camps" — menu.desc.labo) ; le plateau y est un simple miroir en lecture
  seule de l'échiquier physique (aucun gestionnaire de clic sur
  `labo-sq-*`), qui ne se retourne pas lui-même. Ni bouton de retournement
  manuel ni orientation automatique n'existent pour cet écran — non
  concerné par cette issue, inchangé.
- Retranscription, Exercices (ouvertures), Explorateur d'ouvertures :
  déjà orientés automatiquement selon la couleur/le camp choisi
  (`retranscription_init` → `_rtFlipped`, `exercice_init` →
  `_exBoardFlipped`, et l'explorateur → `_explFlipped`) — vérifié par
  lecture du code, non modifiés, aucun nouveau test ajouté ici.

Tests simulés par événements socket (`socket.listeners(...).forEach(h =>
h(data))`), sans échiquier physique — même procédé que
test_issue350_pedagogique_orientation_e2e.py /
test_issue348_hh_abandon_orientation_e2e.py.
"""
import pytest

pytestmark = pytest.mark.slow


def _reset_state(page):
    page.evaluate(
        """() => {
            if (_boardFlipped) { flipBoard(); }
            _gameMode = '';
            currentPlayerColor = 'white';
            _hhColor = 'white';
        }"""
    )


def _init_hh(page, white="Alice", black="Bob"):
    page.evaluate("() => { _gameMode = ''; }")
    page.evaluate(
        """(data) => { socket.listeners('init_hh').forEach(h => h(data)); }""",
        {
            "white": white,
            "black": black,
            "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        },
    )


def _top_bottom_names(page):
    return page.evaluate(
        """() => ({
            top: document.getElementById('player-top-name').textContent,
            bottom: document.getElementById('player-bottom-name').textContent,
        })"""
    )


# ── Humain contre Humain : l'écran de config pilote désormais l'orientation
# de l'échiquier à l'écran, pas seulement le libellé des champs de noms ────

def test_init_hh_defaut_blancs_en_bas_non_retourne(at_menu):
    page = at_menu
    page.evaluate("() => { selectColorHH('white'); }")
    _init_hh(page)
    assert page.evaluate("() => _boardFlipped") is False
    assert _top_bottom_names(page) == {"top": "Bob", "bottom": "Alice"}
    _reset_state(page)


def test_init_hh_noirs_en_bas_retourne_lechiquier(at_menu):
    """Avant #399 : choisir "Noirs en bas" sur l'écran de config HH n'avait
    strictement aucun effet sur l'orientation de l'échiquier à l'écran —
    seul le libellé des champs de saisie des noms en tenait compte."""
    page = at_menu
    page.evaluate("() => { selectColorHH('black'); }")
    _init_hh(page)
    assert page.evaluate("() => _boardFlipped") is True
    # Noirs en bas : haut=Blanc(Alice), bas=Noir(Bob).
    assert _top_bottom_names(page) == {"top": "Alice", "bottom": "Bob"}
    _reset_state(page)


def test_init_hh_nouvelle_partie_reinitialise_lorientation(at_menu):
    """Un échiquier resté retourné depuis la partie HH précédente ne doit
    pas fausser l'orientation automatique de la partie suivante."""
    page = at_menu
    page.evaluate("() => { selectColorHH('black'); }")
    _init_hh(page)
    assert page.evaluate("() => _boardFlipped") is True
    page.evaluate("() => { selectColorHH('white'); }")
    _init_hh(page)
    assert page.evaluate("() => _boardFlipped") is False
    assert _top_bottom_names(page) == {"top": "Bob", "bottom": "Alice"}
    _reset_state(page)
