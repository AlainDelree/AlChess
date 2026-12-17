"""
nicsoft/tests/e2e/test_issue430_review_marks_sync_e2e.py — AlChess

Issue #430 : sur l'écran « Révision PGN », en rechargeant un PGN déjà
annoté par AlChess (ex. re-import depuis la bibliothèque personnelle, ou
re-collage du fichier téléchargé), les marques ?!/?/?? affichées à l'écran
pouvaient diverger du contenu réel des commentaires du PGN — alors que le
panneau "meilleur coup" (calcul à la demande, review_multipv.py) et un
export frais restaient corrects. Cause, toutes deux dans parsePgn()
(nicsoft/web/static/app.js) :

1. Le regex d'extraction des commentaires de la ligne principale
   parcourait tout le texte PGN brut, y compris les commentaires des
   variantes RAV ajoutées par `_add_fautif_variations()`
   (nicsoft/engine/pgn_manager.py, jusqu'à 3 par coup fautif) — dès le
   premier coup fautif commenté dans la partie, chaque commentaire suivant
   se retrouvait décalé par rapport à `history()` (chess.js), qui lui
   ignore correctement les variantes. Un vrai coup fautif pouvait alors
   hériter du commentaire d'un coup suivant parfaitement correct (affiché
   "bon", non marqué) tandis qu'un bon coup héritait du commentaire d'un
   coup fautif (marqué à tort).
2. Le texte de qualité était relu en cherchant des caractères "!"/"!!"
   (convention d'échecs classique), jamais utilisés par AlChess, qui
   n'écrit que "?!"/"?"/"??" (voir `qualiteSymbole()`) — aucune gaffe/erreur
   réelle n'était donc jamais reconnue par ce relu, même sans décalage.

Même chemin que test_issue342_auto_analyse_e2e.py / test_issue345_
analyse_lichess_fixes_e2e.py pour atteindre l'écran de revue : menu
« Analyse » → « Coller PGN ». Serveur de test lancé avec
ALCHESS_SKIP_AUTO_ANALYSE=1 (nicsoft/tests/e2e/conftest.py) : AUCUN vrai
moteur n'est jamais sollicité, y compris si l'analyse automatique se
relance (elle resterait simplement sans effet, voir server.py::
on_analyser_pgn) — tests purement côté client.
"""
import pytest

pytestmark = pytest.mark.slow


def _charger_pgn_colle(page, pgn):
    page.locator("button.menu-btn-analyse").click()
    page.wait_for_selector("#panel-gameover", state="visible", timeout=5000)
    page.locator("#panel-gameover button[data-action=\"toggle_coller_pgn\"]").click()
    page.locator("#coller-pgn-input").fill(pgn)
    page.locator("button[data-action=\"charger_pgn_colle\"]").click()
    page.wait_for_selector("#btn-review-prev:not([disabled])", timeout=5000)


def _retour_menu(page):
    page.locator("#panel-gameover button[data-action=\"back_menu\"]").click()
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


# ── 1. Une variante RAV (coup fautif) ne décale plus les marques suivantes ──

# Partie entièrement annotée au format AlChess ("?!"/"?"/"??"/"✓" + "Ncp") :
# 2. Qh5 est un vrai coup fautif ("? 180cp"), avec sa variante alternative
# PGN (2. Nf3 ... ), exactement comme `_add_fautif_variations()` les écrit
# dans le PGN téléchargé — chacune de ses deux demi-coups porte son propre
# commentaire "[%eval ...]", qui ne doit jamais être confondu avec un
# commentaire de la ligne principale. 3. Qf3 est un vrai blunder ("?? 500cp") ;
# 4. Nc3 est un bon coup ("✓ 0cp") — avant correction, le décalage introduit
# par la variante faisait porter à 3. Qf3 le commentaire bénin d'un coup
# suivant (affiché "bon", non marqué) et à 4. Nc3 celui du blunder (marqué
# à tort), symétrique à l'observation d'Alain sur la partie o0C24Rra.
_PGN_AVEC_VARIANTE = (
    "1. e4 { ✓ 0cp } e5 { ✓ 0cp } "
    "2. Qh5 { ? 180cp } ( 2. Nf3 { [%eval 0.30] } Nc6 { [%eval 0.25] } ) g6 { ✓ 0cp } "
    "3. Qf3 { ?? 500cp } Nf6 { ✓ 0cp } "
    "4. Nc3 { ✓ 0cp } Bg7 { ✓ 0cp }"
)


def test_variante_rav_ne_decale_pas_les_marques_suivantes(at_menu):
    _charger_pgn_colle(at_menu, _PGN_AVEC_VARIANTE)

    qualites = at_menu.evaluate("() => reviewMoves.map(m => m.qualite)")
    # [e4, e5, Qh5, g6, Qf3, Nf6, Nc3, Bg7]
    assert qualites == [
        "bon", "bon", "erreur", "bon",
        "blunder", "bon", "bon", "bon",
    ]
    _retour_menu(at_menu)


# ── 2. Symboles de qualité réels (jamais "!"/"!!") correctement reconnus ───

_PGN_TOUS_LES_SYMBOLES = (
    "1. e4 { ✓ 0cp } e5 { ?! 60cp } "
    "2. Nf3 { ? 180cp } Nc6 { ?? 500cp }"
)


def test_symboles_question_reconnus_jamais_point_exclamation(at_menu):
    _charger_pgn_colle(at_menu, _PGN_TOUS_LES_SYMBOLES)

    qualites = at_menu.evaluate("() => reviewMoves.map(m => m.qualite)")
    assert qualites == ["bon", "imprecision", "erreur", "blunder"]
    _retour_menu(at_menu)


# ── 3. Analyse enregistrée périmée/incomplète : invalidée, jamais affichée ──
# telle quelle — un coup au format non reconnu (ex. commentaire d'une
# version/outil différent) doit faire recalculer toute la partie plutôt que
# mélanger marques fraîches et marques non vérifiées (issue #430, point 4).

_PGN_ANALYSE_INCOMPLETE = (
    "1. e4 { ✓ 0cp } e5 { ancien commentaire sans rapport } "
    "2. Nf3 { ✓ 0cp } Nc6 { ✓ 0cp }"
)


def test_analyse_enregistree_incomplete_est_invalidee_et_relancee(at_menu):
    _charger_pgn_colle(at_menu, _PGN_ANALYSE_INCOMPLETE)

    deja_analysee = at_menu.evaluate("() => _isAnalysed")
    analyse_en_cours = at_menu.evaluate("() => _analyseActive")
    assert deja_analysee is False
    assert analyse_en_cours is True  # recalcul relancé, jamais un affichage tel quel

    _retour_menu(at_menu)


# ── 4. Une partie entièrement et correctement annotée reste acceptée ───────
# (non-régression : #342 voulait explicitement ne jamais relancer un calcul
# déjà fait — voir test_issue342_auto_analyse_e2e.py::
# test_pas_de_relance_si_partie_deja_analysee).

def test_partie_entierement_annotee_au_bon_format_nest_pas_relancee(at_menu):
    _charger_pgn_colle(at_menu, _PGN_AVEC_VARIANTE)

    assert at_menu.evaluate("() => _isAnalysed") is True
    assert at_menu.evaluate("() => _analyseActive") is False

    _retour_menu(at_menu)
