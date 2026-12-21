"""
nicsoft/tests/js_source.py — AlChess

Point d'accès UNIQUE pour tout test qui doit lire le JavaScript de
l'application comme du texte (recherche de motif, extraction d'une
fonction, vérification d'ordre) — issue #457, étape 0 avant le découpage
de `static/app.js` (~13 600 lignes) en plusieurs fichiers par écran.

La liste des fichiers vient des balises `<script src="...">` de
`templates/index.html`, dans l'ordre exact du document (important : un
`socket.on(...)` écrit au premier niveau d'un fichier doit se trouver,
une fois concaténé, APRÈS `const socket = io();` — voir ARC, "app.js" dans
docs/contexte/architecture.md), en ignorant le paramètre de version
anti-cache (`?v=...`) et les bibliothèques tierces (`/static/vendor/`).

Aujourd'hui, cela revient à `i18n.js` + `app.js`. Le jour où un nouveau
fichier JS d'écran sera ajouté dans `index.html` (ex. `static/exercices.js`),
il sera inclus automatiquement, SANS modifier ce module ni les tests qui
l'utilisent — c'est tout l'intérêt de ce point d'accès unique : plus aucun
test ne doit faire `(.../"app.js").read_text(...)` directement.
"""
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
NICSOFT_DIR = REPO_ROOT / "nicsoft"
STATIC_DIR = NICSOFT_DIR / "web" / "static"
INDEX_HTML = NICSOFT_DIR / "web" / "templates" / "index.html"

_SCRIPT_SRC_RE = re.compile(r'<script\s+src="(/static/[^"]+)"\s*>\s*</script>')
_VENDOR_PREFIX = "/static/vendor/"


def _strip_version(url_path: str) -> str:
    """Retire le paramètre `?v=...` (ou tout autre paramètre) d'une URL de
    script — seul le chemin du fichier nous intéresse ici."""
    return url_path.split("?", 1)[0]


def _all_script_srcs():
    """Attributs `src` bruts (avec `?v=...` s'il y en a un) de toutes les
    balises `<script src="...">` de `index.html`, tiers compris, dans
    l'ordre du document."""
    html = INDEX_HTML.read_text(encoding="utf-8")
    return _SCRIPT_SRC_RE.findall(html)


def local_script_raw_srcs():
    """Comme `local_script_url_paths()`, mais SANS retirer `?v=...` — pour
    le test de garde qui vérifie justement sa présence."""
    return [raw for raw in _all_script_srcs() if not _strip_version(raw).startswith(_VENDOR_PREFIX)]


def local_script_url_paths():
    """URLs (`/static/...`, sans `?v=...`) des scripts PROPRES à l'application
    référencés par `<script src="...">` dans `index.html`, dans l'ordre exact
    du document — bibliothèques tierces (`/static/vendor/`) exclues."""
    return [_strip_version(raw) for raw in local_script_raw_srcs()]


def local_script_files():
    """Fichiers disque (`Path`) correspondant à `local_script_url_paths()`,
    dans le même ordre."""
    web_dir = NICSOFT_DIR / "web"
    return [web_dir / url_path.lstrip("/") for url_path in local_script_url_paths()]


def app_scripts_text() -> str:
    """Texte concaténé de TOUS les fichiers JS propres à l'application, dans
    l'ordre exact de chargement par le navigateur. C'est la fonction à
    utiliser par tout test qui cherchait auparavant un motif dans
    `static/app.js` seul : quand une fonction aura changé de fichier lors
    du découpage, cette fonction continuera de la trouver, au bon endroit
    relatif les unes par rapport aux autres."""
    return "\n".join(f.read_text(encoding="utf-8") for f in local_script_files())
