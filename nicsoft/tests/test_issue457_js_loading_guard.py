"""
nicsoft/tests/test_issue457_js_loading_guard.py — AlChess

Issue #457, étape 0 : prépare le terrain pour le futur découpage de
`static/app.js` (~13 600 lignes) en plusieurs fichiers par écran, SANS rien
découper ici. Garde-fou sans navigateur ni matériel (analyse statique du
source, sur le modèle de test_issue359_event_handler_guard.py) qui verrouille
trois invariants nécessaires AVANT toute découpe :

1. chaque script local référencé par `index.html` existe bien sur disque ;
2. tout `socket.on(...)`/`socket.once(...)` écrit au premier niveau d'un
   script (pas dans une fonction) se trouve, une fois les scripts concaténés
   dans l'ordre du document, APRÈS `const socket = io();` — sinon
   `ReferenceError` (zone morte temporaire) dès le chargement (voir "app.js"
   dans docs/contexte/architecture.md, issue #369) ;
3. chaque script propre à l'application (tiers exclus) porte un numéro de
   version anti-cache (`?v=...`) sur sa balise `<script src="...">`.

Le jour où un fichier JS d'écran sera extrait d'app.js et ajouté dans
`index.html`, ce test le couvre automatiquement via `nicsoft.tests.js_source`
— aucune modification de ce fichier n'est nécessaire.
"""
import re

from nicsoft.tests.js_source import (
    app_scripts_text,
    local_script_files,
    local_script_raw_srcs,
)

_SOCKET_DECL_RE = re.compile(r"(?m)^const socket = io\(")
_TOP_LEVEL_SOCKET_ON_RE = re.compile(r"(?m)^socket\.(?:on|once)\(")


def test_chaque_script_local_de_index_html_existe_sur_disque():
    fichiers = local_script_files()
    assert fichiers, "aucun script local trouvé dans index.html"
    manquants = [str(f) for f in fichiers if not f.is_file()]
    assert not manquants, (
        "script(s) référencé(s) par une balise <script src=\"...\"> de "
        "index.html mais introuvable(s) sur disque : " + ", ".join(manquants)
    )


def test_tout_socket_on_premier_niveau_est_charge_apres_const_socket_io():
    texte = app_scripts_text()
    decl = _SOCKET_DECL_RE.search(texte)
    assert decl, (
        "« const socket = io(); » introuvable dans les scripts de "
        "l'application (nicsoft.tests.js_source.app_scripts_text()) — "
        "a-t-elle été renommée ou déplacée ?"
    )
    trop_tot = [m.start() for m in _TOP_LEVEL_SOCKET_ON_RE.finditer(texte) if m.start() < decl.start()]
    assert not trop_tot, (
        f"{len(trop_tot)} appel(s) socket.on/once écrit(s) au premier niveau "
        "d'un script se trouvent AVANT « const socket = io(); » une fois les "
        "scripts concaténés dans l'ordre de chargement du navigateur : "
        "ReferenceError garantie au chargement (zone morte temporaire). "
        "Un futur fichier JS d'écran contenant un socket.on de premier "
        "niveau doit être chargé APRÈS celui qui déclare « const socket = "
        "io(); » dans index.html."
    )


def test_chaque_script_propre_a_application_porte_un_numero_de_version():
    manquants = [raw for raw in local_script_raw_srcs() if "?v=" not in raw]
    assert not manquants, (
        "script(s) propre(s) à l'application sans numéro de version "
        "anti-cache (?v=...) sur leur balise <script src=\"...\"> dans "
        "index.html — un navigateur pourrait garder une ancienne version en "
        "cache après une modification : " + ", ".join(manquants)
    )
