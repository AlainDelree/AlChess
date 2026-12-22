"""
nicsoft/tests/test_issue477_refresh_dynamic_labels_guard.py — AlChess

Issue #477, point 1a : garde-fou statique (sans navigateur) qui verrouille le
retour anticipé ajouté en tête de `_refreshDynamicLabels()` (`app.js`) —
tant que `document.readyState === "loading"`, la fonction ne doit rien faire
(voir test comportemental correspondant dans
`nicsoft/tests/e2e/test_issue477_refresh_dynamic_labels_e2e.py`). Lit le JS
via `nicsoft.tests.js_source.app_scripts_text()`, jamais `app.js` seul (voir
docs/contexte/architecture.md, "Découpe d'app.js par écran").
"""
import re

from nicsoft.tests.js_source import app_scripts_text

_FN_START_RE = re.compile(r"function _refreshDynamicLabels\(\)\s*\{")
_GUARD = 'if (document.readyState === "loading") return;'


def test_refresh_dynamic_labels_retourne_tot_si_document_en_chargement():
    texte = app_scripts_text()
    m = _FN_START_RE.search(texte)
    assert m, "_refreshDynamicLabels() introuvable dans les scripts de l'application"

    apres = texte[m.end():m.end() + 600]
    lignes_utiles = [
        l.strip() for l in apres.splitlines() if l.strip() and not l.strip().startswith("//")
    ]
    assert lignes_utiles, "corps de _refreshDynamicLabels() vide ou illisible"
    assert lignes_utiles[0] == _GUARD, (
        "_refreshDynamicLabels() ne commence plus par le retour anticipé sur "
        f"document.readyState === \"loading\" (première ligne utile : {lignes_utiles[0]!r}) — "
        "i18n.js peut l'appeler avant que tous les app_*.js soient chargés."
    )
