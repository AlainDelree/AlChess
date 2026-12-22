"""
nicsoft/tests/test_issue475_lichess_js_order_guard.py — AlChess

Issue #475, étape 10 (dernière) du découpage d'`app.js` par écran : garde-fou
dédié sur l'ORDRE de chargement entre `app_lichess.js` (partie en ligne,
réseau, baromètre — cette étape) et `app_lichess_puzzles.js` (problèmes,
issue #474) — les deux fichiers partagent l'écran Lichess, mais
`app_lichess_puzzles.js` exécute au chargement `selectPuzzleModeLichess(...)`,
qui lit `_lichessNetworkAvailable` (déclarée dans `app_lichess.js` depuis
cette étape, auparavant dans `app.js`). Dans l'ordre inverse, la page
planterait au chargement (`ReferenceError`) chez les utilisateurs dont le
mode problème mémorisé est « Sur l'écran » — voir "Découpe d'app.js par
écran" dans docs/contexte/architecture.md.
"""
from nicsoft.tests.js_source import local_script_url_paths


def test_app_lichess_charge_avant_app_lichess_puzzles():
    chemins = local_script_url_paths()
    assert "/static/app_lichess.js" in chemins, "app_lichess.js absent de index.html"
    assert "/static/app_lichess_puzzles.js" in chemins, "app_lichess_puzzles.js absent de index.html"
    assert chemins.index("/static/app_lichess.js") < chemins.index("/static/app_lichess_puzzles.js"), (
        "app_lichess.js doit être chargé AVANT app_lichess_puzzles.js : ce "
        "dernier lit _lichessNetworkAvailable (déclarée dans app_lichess.js) "
        "dès son exécution au premier niveau (selectPuzzleModeLichess)."
    )
