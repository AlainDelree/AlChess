"""
nicsoft/tests/e2e/test_issue498_finale_layout_e2e.py — AlChess

Issue #498 (suite de #496, étape 4a) : le panneau de l'écran de jeu des
Finales, mis en DEUX colonnes toutes deux à droite de l'échiquier par #496,
débordait à 1912×958 (titre et bouton "Recommencer l'étape" hors cadre,
explications sur de nombreuses lignes, aides sorties du bas de l'écran)
pendant qu'environ 300px restaient vides à gauche de l'échiquier. Ce correctif
répartit les réglages de part et d'autre de l'échiquier, comme l'écran des
exercices (#screen-exercice-running) : étape d'entraînement à GAUCHE, jeu +
aides à DROITE (deux cartes empilées, .finale-col-right).

Issue #501 (espacements) : #screen-finale-playing passe de `display:grid`
(piste centrale `minmax(0,1fr)`, qui laissait ~250-360px de vide ENTRE
chaque panneau et l'échiquier plutôt qu'à l'extérieur, voir rapport de
clôture) à `display:flex; justify-content:center` — 3 enfants de largeur
propre (18rem/23rem, étaient 15rem/18.75rem) séparés par un écart FIXE
(1.75rem), le vide restant allant désormais à l'extérieur du groupe. Les
tests déjà présents (ci-dessous) continuent de passer tels quels avec cette
disposition (aucune attente modifiée : ils comparent des positions relatives,
jamais une largeur de colonne en dur) — seuls les tests de la section
"Issue #501" en bas de fichier sont nouveaux, pour les exigences propres à
cette issue (écart fixe réduit, alignement de la bande des lettres, "Aides"
entièrement visible sans AUCUN défilement — pas seulement l'absence de
défilement de la PAGE déjà couverte ci-dessus — aux 3 résolutions, titres
"Coups"/"Aides" à taille propre, boutons de sortie compacts côte à côte).
2490×1290 (2e écran d'Alain) ajouté à _RESOLUTIONS, requis par #501.

Issue #503 (suite de #501) : les 3rem fixes de .finale-moves-list (#501,
point 3/4) devaient prendre toute la hauteur restante de la carte "jeu",
pas seulement deux lignes — .finale-moves-list passe de `height:3rem` à
`flex:1 1 auto; min-height:3rem` (3rem devient un plancher), .finale-card-
jeu devient elle-même une colonne flex (`flex:1 1 auto; min-height:0`) dans
.finale-col-right (hauteur FIXE désormais, `height:calc(100vh - 5.75rem)`,
remplace `max-height`+`overflow-y:auto` sur TOUTE la colonne — qui aurait
fait défiler "jeu" ET "aides" ensemble en cas de dépassement, masquant
"aides" tant qu'on n'a pas fait défiler) — "aides" (.finale-card-aides,
flex-shrink:0) garde sa taille naturelle, ancrée en bas, toujours
entièrement visible. res-small (panier unique, `.finale-col-right` en
`display:contents`) : comportement inchangé, `.finale-moves-list`/
`.finale-card-jeu` reviennent explicitement à leur taille fixe d'avant
cette issue (pas de hauteur imposée en colonne unique). Les tests de la
section "Issue #503" en bas de fichier mesurent la hauteur RÉELLEMENT
RENDUE de la liste (jamais la formule CSS) : elle grandit avec la fenêtre,
diffère selon l'étape (boutons de navigation de démonstration en plus),
mais JAMAIS selon le nombre de coups ni le message affiché (déjà couvert
pour la POSITION par les tests #498 ci-dessus — ici pour la HAUTEUR elle-
même).

Ce test MESURE le rendu réel dans un navigateur Playwright (jamais une
simulation de la formule CSS --bd-size) : taille de l'échiquier comparée
PIXEL À PIXEL à un autre écran à offset par défaut (#screen-pos-init),
absence de débordement aux résolutions demandées par l'issue et dans une
fenêtre étroite, immobilité des boutons/aides quand un message apparaît ou
que la liste des coups s'allonge, et ordre du panneau unique replié.

Technique reprise telle quelle de test_issue398_board_uniform_size_e2e.py
(gel/dégel de "app_state" réseau, déclenchement direct des listeners
socket.io déjà enregistrés par app.js/app_finales.js) : aucun appel réseau
réel, aucun moteur/table Syzygy réel nécessaire pour cet écran (ALCHESS_
FINALES_FAKE_ENGINE déjà réglé par conftest.py, de toute façon jamais
sollicité ici puisque la partie n'est jamais réellement jouée — seuls des
évènements "finale_etat" synthétiques sont injectés côté client).

Lancer : pytest nicsoft/tests/e2e/test_issue498_finale_layout_e2e.py -v
"""
import pytest

pytestmark = pytest.mark.slow

_VIEWPORT_DEFAUT = {"width": 1400, "height": 900}
_RESOLUTIONS = [(1920, 1080), (1912, 958), (2490, 1290), (1366, 768)]
_LARGEUR_ETROITE = {"width": 900, "height": 900}

_FEN_INIT = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
_FEN_FINALE = "7k/4N1p1/8/8/8/8/2K5/R7 w - - 0 1"


# ── Infrastructure reprise de test_issue398 (gel/dégel "app_state", voir ce
# fichier pour le détail des raisons) — dupliquée ici volontairement : pas de
# module d'aide partagé entre fichiers e2e dans ce dépôt, chaque fichier
# reste autonome. ───────────────────────────────────────────────────────────

def _geler_app_state_reseau(page):
    page.evaluate(
        "() => {"
        "  if (window.__appStateGele) return;"
        "  window.__appStateGele = true;"
        "  window.__appStateHandlersReels = socket.listeners('app_state').slice();"
        "  socket.off('app_state');"
        "  socket.on('app_state', (data) => {"
        "    if (!data || !data.__test_synthetic) return;"
        "    const propre = Object.assign({}, data);"
        "    delete propre.__test_synthetic;"
        "    window.__appStateHandlersReels.forEach((cb) => cb(propre));"
        "  });"
        "}"
    )


def _degeler_app_state_reseau(page):
    page.evaluate(
        "() => {"
        "  if (!window.__appStateGele) return;"
        "  socket.off('app_state');"
        "  (window.__appStateHandlersReels || []).forEach((cb) => socket.on('app_state', cb));"
        "  window.__appStateGele = false;"
        "}"
    )


def _declencher_evenement_socket_client(page, event, data):
    payload = data
    if event == "app_state":
        _geler_app_state_reseau(page)
        payload = {**data, "__test_synthetic": True}
    page.evaluate(
        "([event, data]) => { "
        "const cbs = socket.listeners(event) || []; "
        "if (cbs.length === 0) throw new Error('aucun listener pour ' + event); "
        "cbs.forEach((cb) => cb(data)); "
        "}",
        [event, payload],
    )


def _retour_menu(page):
    _degeler_app_state_reseau(page)
    page.evaluate("sendAction({type: 'back_menu'})")
    page.wait_for_selector("#screen-menu", state="visible", timeout=5000)


def _sans_debordement(page):
    return page.evaluate(
        "() => document.documentElement.scrollWidth <= "
        "document.documentElement.clientWidth + 1 && "
        "document.documentElement.scrollHeight <= "
        "document.documentElement.clientHeight + 1"
    )


def _box(page, selector):
    box = page.locator(selector).bounding_box()
    assert box is not None, f"{selector} introuvable ou invisible"
    return box


@pytest.fixture
def _viewport_restaure(at_menu):
    yield at_menu
    _degeler_app_state_reseau(at_menu)
    at_menu.set_viewport_size(_VIEWPORT_DEFAUT)


def _montrer_position_initiale(page):
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "position_initiale", "fen": _FEN_INIT,
        "expected_fen": _FEN_INIT, "color": "white", "puzzle": False,
    })
    page.wait_for_selector("#screen-pos-init", state="visible", timeout=5000)


def _etat_finale_base(etape="partie_libre", **overrides):
    etat = {
        "fen": _FEN_FINALE, "camp_alain": "blancs", "camp_perdant": "noirs",
        "camps_inverses": False, "camps_inverses_modifiable": True,
        "trait": "blancs", "camp_depart": "blancs", "fullmove_depart": 1,
        "coups": [], "fin": None, "cinquante_coups": None, "hachures": [],
        "coup_du": [], "dernier_coup_du": None, "etape": etape,
        "lignes_demo": [], "ligne_demo_choisie": None, "reflexion": False,
        "hachures_pref": True, "indice_pref": False, "coup_du_pref": True,
        "adversaire_varie_pref": True,
    }
    etat.update(overrides)
    return etat


def _montrer_finale_playing(page, etape="partie_libre", **overrides):
    """Affiche #screen-finale-playing sans jamais lancer de vraie partie ni
    solliciter le serveur — "app_state" (state=finale_playing, requis par
    app.js pour afficher l'écran et par finaleInitPlaying) puis un
    "finale_etat" synthétique (même évènement que le serveur envoie
    réellement, voir core/game_manager_modes/finales.py::PartieFinale.etat/
    SessionDemo.etat) portent toute l'information nécessaire à l'affichage."""
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "finale_playing", "nom": "Test finale",
    })
    page.wait_for_selector("#screen-finale-playing", state="visible", timeout=5000)
    etat = _etat_finale_base(etape=etape, **overrides)
    _declencher_evenement_socket_client(page, "finale_etat", etat)
    return etat


# ── Rule 6 : échiquier de même taille qu'un autre écran à offset par défaut,
# aux 3 résolutions imposées par l'issue — mesure réelle, jamais la formule
# CSS (voir test_issue398, même principe). ──────────────────────────────────

@pytest.mark.parametrize("width,height", _RESOLUTIONS)
def test_echiquier_meme_taille_quun_ecran_a_offset_par_defaut(_viewport_restaure, width, height):
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})

    _montrer_position_initiale(page)
    ref = _box(page, "#board-pos-init")
    _retour_menu(page)

    _montrer_finale_playing(page)
    finale = _box(page, "#finale-board")

    assert abs(finale["width"] - finale["height"]) <= 2, (
        f"Échiquier des Finales non carré à {width}x{height}"
    )
    assert abs(finale["width"] - ref["width"]) <= 3, (
        f"Échiquier des Finales ({finale['width']}px) différent de celui de "
        f"#screen-pos-init ({ref['width']}px) à {width}x{height}"
    )
    assert _sans_debordement(page), f"Débordement (Finales) à {width}x{height}"
    _retour_menu(page)


def test_aucun_defilement_de_page_1912x958_partie_libre(_viewport_restaure):
    """Point 6 de l'issue : à 1912x958, l'étape "Partie libre" tient sans
    défilement de la PAGE — si la hauteur manque, c'est le panneau qui
    défile (.finale-col-left/.finale-col-right, overflow-y:auto)."""
    page = _viewport_restaure
    page.set_viewport_size({"width": 1912, "height": 958})
    _montrer_finale_playing(page, etape="partie_libre")
    assert page.evaluate(
        "() => document.documentElement.scrollHeight <= "
        "document.documentElement.clientHeight + 1"
    ), "La page défile à 1912x958 en Partie libre"
    assert _sans_debordement(page)
    _retour_menu(page)


# Lignes de démonstration (issue #500, point 4) : une seule entrée valide
# suffit à activer les deux radios de répétition (grisées sinon, point 3).
_LIGNES_DEMO_UNE_VALIDE = [{"fichier": "ligne.pgn", "titre": "Ligne de test", "valide": True}]


def _etat_repetition_guidee(**overrides):
    """État synthétique minimal d'une répétition guidée EN COURS (ligne pas
    encore finie) — mêmes champs que SessionRepetition.etat() (voir
    nicsoft/modes/finales/finale_repetition.py)."""
    base = dict(
        etape="repetition_guidee", lignes_demo=_LIGNES_DEMO_UNE_VALIDE,
        ligne_demo_choisie="ligne.pgn", ligne_titre="Ligne de test", ligne_fichier="ligne.pgn",
        rep_mode="guidee", rep_erreurs=0, rep_aides=0, rep_aussi_valables=0,
        rep_diverged=False, rep_hint_dispo=True, rep_hint_deja_utilise=False,
        rep_commentaire=None, rep_commentaire_coup=None, rep_resume=None,
        coups=["Kg7"],
    )
    base.update(overrides)
    return _etat_finale_base(**base)


def _etat_resume_guidee(**overrides):
    """Même ligne, mais TERMINÉE (point 17/18) : résumé sans aucune erreur
    ni aide — le cas le plus fréquent, et celui que point 17 demande
    d'énoncer clairement malgré des compteurs à zéro."""
    base = dict(
        fin={"gagnant": "blancs", "raison": "echec_et_mat"},
        rep_resume={"ligne_titre": "Ligne de test", "nb_coups": 2, "erreurs": 0, "aides": 0, "aussi_valables": 0},
    )
    base.update(overrides)
    return _etat_repetition_guidee(**base)


def test_aucun_defilement_de_page_1912x958_repetition_guidee(_viewport_restaure):
    """Issue #500, point 19 : la répétition guidée EN COURS (radios, menu
    Ligne, compteurs, "Voir le coup") tient sans défilement de page à
    1912x958 — même exigence que la partie libre (#498, point 6)."""
    page = _viewport_restaure
    page.set_viewport_size({"width": 1912, "height": 958})
    _montrer_finale_playing(page, etape="repetition_guidee", **{
        k: v for k, v in _etat_repetition_guidee().items() if k != "etape"
    })
    assert page.evaluate(
        "() => document.documentElement.scrollHeight <= "
        "document.documentElement.clientHeight + 1"
    ), "La page défile à 1912x958 en répétition guidée"
    assert _sans_debordement(page)
    _retour_menu(page)


def test_resume_visible_sans_defilement_1912x958(_viewport_restaure):
    """Issue #500, point 19 : le résumé de fin de ligne (titre, compteurs,
    boutons "Rejouer"/"Autre ligne") doit être ENTIÈREMENT visible sans
    défiler à 1912x958, sans avoir déplacé "Reprendre mon coup"/"Voir le
    coup" (masqués pendant que le résumé est affiché, voir
    finaleRenderEtape, app_finales.js)."""
    page = _viewport_restaure
    page.set_viewport_size({"width": 1912, "height": 958})
    _montrer_finale_playing(page, etape="repetition_guidee", **{
        k: v for k, v in _etat_resume_guidee().items() if k != "etape"
    })
    assert page.evaluate(
        "() => document.documentElement.scrollHeight <= "
        "document.documentElement.clientHeight + 1"
    ), "La page défile à 1912x958 avec le résumé affiché"
    assert _sans_debordement(page)

    panel = _box(page, "#finale-repetition-resume-panel")
    viewport = page.evaluate("() => ({w: window.innerWidth, h: window.innerHeight})")
    assert panel["y"] + panel["height"] <= viewport["h"] + 1, (
        "Le panneau de résumé déborde verticalement du viewport à 1912x958"
    )
    assert page.locator("#finale-repetition-rejouer-btn").is_visible()
    assert page.evaluate("() => document.getElementById('finale-reprendre-btn').style.display") == "none"
    assert page.evaluate("() => document.getElementById('finale-repetition-voir-coup-btn').style.display") == "none"
    # Issue #501 : la ligne de compteurs (#finale-repetition-stats, hors de
    # .finale-messages depuis #501) répète les mêmes chiffres que le résumé
    # dans une phrase complète — affichée en même temps, elle se chevauchait
    # visuellement avec le panneau de résumé juste en dessous (constaté sur
    # capture d'écran, corrigé dans finaleRenderRepetitionStats).
    assert page.evaluate("() => document.getElementById('finale-repetition-stats').style.display") == "none"
    assert page.locator("#finale-moves-title").evaluate("el => el.style.display") == "none"
    assert page.locator("#finale-moves-list").evaluate("el => el.style.display") == "none"
    _retour_menu(page)


# ── Point 1/2/3 : disposition — étape à gauche, jeu+aides à droite ─────────

def test_disposition_colonnes_gauche_centre_droite(_viewport_restaure):
    page = _viewport_restaure
    page.set_viewport_size({"width": 1920, "height": 1080})
    _montrer_finale_playing(page)

    gauche = _box(page, ".finale-col-left")
    centre = _box(page, ".finale-col-center")
    jeu = _box(page, ".finale-card-jeu")
    aides = _box(page, ".finale-card-aides")

    assert gauche["x"] < centre["x"] < jeu["x"], (
        "Ordre des colonnes attendu : étape (gauche) / échiquier / jeu+aides (droite)"
    )
    # Jeu (quitter/nom/messages/reprendre/coups) au-dessus des aides, même
    # colonne (point 3).
    assert abs(jeu["x"] - aides["x"]) <= 1
    assert jeu["y"] < aides["y"]

    # Ordre interne de la carte "jeu" (point 2) : quitter, nom, messages,
    # reprendre, coups.
    quit_btns = _box(page, ".finale-quit-btns")
    titre = _box(page, "#finale-playing-titre")
    messages = _box(page, "#finale-messages")
    reprendre = _box(page, "#finale-reprendre-btn")
    coups_h3 = _box(page, "#finale-moves-title")  # issue #516 : h3 déplacé dans .finale-moves-header, id stable
    assert quit_btns["y"] < titre["y"] < messages["y"] < reprendre["y"] < coups_h3["y"]

    # Ordre interne de la carte "étape" (point 1) : titre, étape,
    # camps-inversés, recommencer.
    etape_titre = _box(page, ".finale-col-left h2")
    etape_items = _box(page, "#finale-etape-demonstration")
    camps_inv = _box(page, ".finale-camps-inverses-item")
    recommencer = _box(page, "#finale-recommencer-etape-btn")
    assert etape_titre["y"] < etape_items["y"] < camps_inv["y"] < recommencer["y"]

    _retour_menu(page)


# ── Point 4 : aucun déplacement pendant le jeu ──────────────────────────────

def test_boutons_et_aides_immobiles_quand_un_message_apparait(_viewport_restaure):
    page = _viewport_restaure
    page.set_viewport_size({"width": 1366, "height": 768})
    _montrer_finale_playing(page, etape="partie_libre")

    avant_reprendre = _box(page, "#finale-reprendre-btn")
    avant_aides = _box(page, ".finale-card-aides")
    avant_coups_h3 = _box(page, "#finale-moves-title")  # issue #516 : h3 déplacé dans .finale-moves-header, id stable

    # Un message (règle des 50 coups) apparaît dans la zone réservée
    # (#finale-messages, min-height) — rien après elle ne doit bouger.
    _declencher_evenement_socket_client(page, "finale_etat", _etat_finale_base(
        etape="partie_libre",
        cinquante_coups={"type": "proposition"},
    ))

    apres_reprendre = _box(page, "#finale-reprendre-btn")
    apres_aides = _box(page, ".finale-card-aides")
    apres_coups_h3 = _box(page, "#finale-moves-title")  # issue #516 : h3 déplacé dans .finale-moves-header, id stable

    assert avant_reprendre["y"] == apres_reprendre["y"], "Reprendre mon coup a bougé"
    assert avant_coups_h3["y"] == apres_coups_h3["y"], "Coups a bougé"
    assert avant_aides["y"] == apres_aides["y"], "Les aides ont bougé"
    _retour_menu(page)


def test_boutons_et_aides_immobiles_quand_la_liste_des_coups_sallonge(_viewport_restaure):
    page = _viewport_restaure
    page.set_viewport_size({"width": 1366, "height": 768})
    _montrer_finale_playing(page, etape="partie_libre")

    avant_aides = _box(page, ".finale-card-aides")
    avant_gauche = _box(page, ".finale-col-left")

    longue_liste = ["Kb2", "Kg7", "Ra1", "Kf6", "Rh1", "Ke5"] * 10
    _declencher_evenement_socket_client(page, "finale_etat", _etat_finale_base(
        etape="partie_libre", coups=longue_liste,
    ))

    apres_aides = _box(page, ".finale-card-aides")
    apres_gauche = _box(page, ".finale-col-left")

    assert avant_aides["y"] == apres_aides["y"], (
        "Les aides ont bougé quand la liste des coups s'est allongée"
    )
    assert avant_gauche["y"] == apres_gauche["y"]
    # La liste elle-même défile en interne (hauteur plafonnée) plutôt que
    # de pousser la carte "jeu" vers le bas.
    moves_box = _box(page, "#finale-moves-list")
    jeu_box = _box(page, ".finale-card-jeu")
    assert moves_box["y"] + moves_box["height"] <= jeu_box["y"] + jeu_box["height"] + 1
    assert _sans_debordement(page)
    _retour_menu(page)


# ── Point 7 : fenêtre trop étroite pour deux panneaux ──────────────────────

def test_fenetre_etroite_un_seul_panneau_dans_lordre_impose(_viewport_restaure):
    page = _viewport_restaure
    page.set_viewport_size(_LARGEUR_ETROITE)
    _montrer_finale_playing(page, etape="partie_libre")

    jeu = _box(page, ".finale-card-jeu")
    centre = _box(page, ".finale-col-center")
    gauche = _box(page, ".finale-col-left")
    aides = _box(page, ".finale-card-aides")

    assert jeu["y"] < centre["y"] < gauche["y"] < aides["y"], (
        f"Ordre inattendu en fenêtre étroite : jeu={jeu['y']}, "
        f"échiquier={centre['y']}, étape={gauche['y']}, aides={aides['y']}"
    )
    # Seul le débordement HORIZONTAL est interdit ici — le débordement
    # vertical (page qui défile) est le comportement voulu de res-small
    # (colonne unique, "défilement naturel", voir docs/contexte/
    # interface.md) : _sans_debordement (qui interdit les deux) ne
    # convient donc qu'aux résolutions larges testées plus haut.
    assert page.evaluate(
        "() => document.documentElement.scrollWidth <= "
        "document.documentElement.clientWidth + 1"
    ), "Débordement horizontal en fenêtre étroite"
    _retour_menu(page)


# ── Point 5 : aucun débordement en fr/en/de ─────────────────────────────────

@pytest.mark.parametrize("locale", ["fr", "en", "de"])
def test_aucun_debordement_selon_la_langue(_viewport_restaure, locale):
    page = _viewport_restaure
    page.set_viewport_size({"width": 1912, "height": 958})
    try:
        page.evaluate("(l) => i18n.load(l)", locale)
        page.wait_for_timeout(200)
        # Issue #500, point 3/4/5 : les 4 étapes (dont le résumé de fin de
        # ligne, texte le plus long des quatre) — jamais seulement
        # "partie_libre" comme avant #500.
        etats = [
            ("partie_libre", {}),
            ("demonstration", {}),
            ("repetition_guidee", {k: v for k, v in _etat_repetition_guidee().items() if k != "etape"}),
            ("repetition_sans_filet", {k: v for k, v in _etat_resume_guidee(
                rep_mode="sans_filet", rep_aussi_valables=None,
                rep_resume={"ligne_titre": "Ligne de test", "nb_coups": 3, "erreurs": 1, "aides": 1, "aussi_valables": None},
            ).items() if k != "etape"}),
        ]
        for etape, overrides in etats:
            _montrer_finale_playing(page, etape=etape, **overrides)
            assert _sans_debordement(page), f"Débordement (locale={locale}, étape={etape})"
            # Aucun texte ne doit dépasser visuellement du cadre de sa carte.
            for selector in (".finale-col-left", ".finale-card-jeu", ".finale-card-aides"):
                carte = _box(page, selector)
                enfants = page.eval_on_selector_all(
                    f"{selector} *",
                    "els => els.map(e => e.getBoundingClientRect().right)"
                )
                if enfants:
                    assert max(enfants) <= carte["x"] + carte["width"] + 2, (
                        f"Débordement de texte hors de {selector} (locale={locale}, étape={etape})"
                    )
        _retour_menu(page)
    finally:
        page.evaluate("() => i18n.load('fr')")
        page.wait_for_timeout(200)


# ═══════════════════════════════════════════════════════════════════════════
# Issue #501 : panneaux rapprochés de l'échiquier, "Aides" visible en entier.
# ═══════════════════════════════════════════════════════════════════════════

def _etat_demonstration(**overrides):
    base = dict(
        etape="demonstration", lignes_demo=_LIGNES_DEMO_UNE_VALIDE,
        ligne_demo_choisie="ligne.pgn", coups=["Kg7", "Ra8+", "Kh7"],
        demo_cursor=2, demo_peut_reculer=True, demo_peut_avancer=False,
        jouer_ici_dispo=True,
        demo_commentaire="Commentaire de démonstration assez long pour occuper plusieurs lignes dans la zone de messages réduite.",
    )
    base.update(overrides)
    return _etat_finale_base(**base)


def _etat_resume_sans_filet(**overrides):
    base = dict(
        etape="repetition_sans_filet", rep_mode="sans_filet", rep_erreurs=1,
        rep_aides=1, rep_aussi_valables=None, rep_diverged=True,
        fin={"gagnant": "blancs", "raison": "echec_et_mat"},
        rep_resume={"ligne_titre": "Ligne de test", "nb_coups": 4, "erreurs": 1, "aides": 1, "aussi_valables": None},
    )
    base.update(overrides)
    return _etat_finale_base(**base)


# ── Point 1/2 : écart fixe et symétrique entre chaque panneau et l'échiquier,
# vide restant à l'extérieur du groupe (jamais entre un panneau et
# l'échiquier, voir docstring en tête de fichier) ──────────────────────────

@pytest.mark.parametrize("width,height", _RESOLUTIONS)
def test_ecart_panneaux_echiquier_fixe_et_symetrique(_viewport_restaure, width, height):
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    _montrer_finale_playing(page)

    # Écart mesuré contre .finale-col-center (bande des chiffres + échiquier),
    # jamais contre #finale-board seul : la bande des chiffres (coord-rank,
    # ~1rem) vit à l'intérieur de cette même colonne centrale, à gauche de
    # l'échiquier — un écart mesuré contre le seul échiquier serait donc
    # TOUJOURS plus grand à gauche qu'à droite d'environ 1rem, sans que ce
    # soit un défaut de centrage (confirmé en pratique : écart gauche-droite
    # mesuré contre #finale-board valait exactement la largeur de coord-rank).
    centre = _box(page, ".finale-col-center")
    gauche = _box(page, ".finale-col-left")
    jeu = _box(page, ".finale-card-jeu")
    viewport = page.evaluate("() => ({w: window.innerWidth})")

    ecart_gauche = centre["x"] - (gauche["x"] + gauche["width"])
    ecart_droite = jeu["x"] - (centre["x"] + centre["width"])
    # Avant #501 (grid, piste centrale "1fr") cet écart valait ~250-360px —
    # désormais l'écart fixe du flex (1.75rem), largement sous cette ancienne
    # valeur à toutes les résolutions testées.
    assert 5 <= ecart_gauche <= 60, f"Écart panneau gauche/échiquier inattendu : {ecart_gauche}px"
    assert abs(ecart_gauche - ecart_droite) <= 2, (
        f"Écarts gauche ({ecart_gauche}px) et droite ({ecart_droite}px) devraient être égaux"
    )
    vide_gauche_fenetre = gauche["x"]
    vide_droite_fenetre = viewport["w"] - (jeu["x"] + jeu["width"])
    assert abs(vide_gauche_fenetre - vide_droite_fenetre) <= 2, (
        "Le groupe panneau gauche + échiquier + panneau droit n'est pas centré dans la fenêtre "
        f"(vide gauche={vide_gauche_fenetre}px, vide droite={vide_droite_fenetre}px)"
    )
    _retour_menu(page)


# ── Point 5 : bande des lettres alignée sous l'échiquier, les deux
# orientations ("Camps inversés") ───────────────────────────────────────────

@pytest.mark.parametrize("camps_inverses", [False, True])
def test_bande_des_lettres_alignee_sous_lechiquier(_viewport_restaure, camps_inverses):
    page = _viewport_restaure
    page.set_viewport_size({"width": 1912, "height": 958})
    _montrer_finale_playing(page, camps_inverses=camps_inverses)

    board = _box(page, "#finale-board")
    coordfile = _box(page, "#finale-coord-file")
    assert abs(coordfile["x"] - board["x"]) <= 1, (
        f"Bande des lettres décalée à gauche (camps_inverses={camps_inverses}) : "
        f"coord-file.x={coordfile['x']} board.x={board['x']}"
    )
    assert abs((coordfile["x"] + coordfile["width"]) - (board["x"] + board["width"])) <= 1, (
        f"Bande des lettres décalée à droite (camps_inverses={camps_inverses})"
    )
    _retour_menu(page)


# ── Point 3/4 : "Aides" entièrement visible SANS AUCUN défilement (pas
# seulement l'absence de défilement de la page — également sans défilement
# interne de .finale-col-right) aux résolutions demandées, pour les 4
# étapes ────────────────────────────────────────────────────────────────────

_ETATS_501 = {
    "partie_libre": lambda: _etat_finale_base(),
    "demonstration": _etat_demonstration,
    "repetition_guidee": _etat_repetition_guidee,
    "resume_guidee": _etat_resume_guidee,
    "resume_sans_filet": _etat_resume_sans_filet,
}


@pytest.mark.parametrize("width,height", [(1912, 958), (2490, 1290), (1366, 768)])
@pytest.mark.parametrize("nom_etat", list(_ETATS_501.keys()))
def test_aides_entierement_visible_sans_aucun_defilement(_viewport_restaure, width, height, nom_etat):
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    etat = _ETATS_501[nom_etat]()
    _montrer_finale_playing(page, etape=etat.pop("etape"), **etat)

    aides = _box(page, ".finale-card-aides")
    viewport = page.evaluate("() => ({h: window.innerHeight})")
    assert aides["y"] + aides["height"] <= viewport["h"] + 1, (
        f"Carte 'Aides' pas entièrement visible à {width}x{height}, étape={nom_etat} "
        f"(bas={aides['y'] + aides['height']}, fenêtre={viewport['h']})"
    )
    assert _sans_debordement(page)
    _retour_menu(page)


# ── Point 6 : titres "Coups"/"Aides" à taille propre (en rem), jamais la
# taille par défaut du navigateur ───────────────────────────────────────────

def test_titres_coups_aides_taille_propre(_viewport_restaure):
    page = _viewport_restaure
    page.set_viewport_size({"width": 1912, "height": 958})
    _montrer_finale_playing(page)

    tailles = page.evaluate(
        "() => { const root = parseFloat(getComputedStyle(document.documentElement).fontSize); "
        "const coups = document.getElementById('finale-moves-title'); "
        "const aides = document.querySelector('.finale-card-aides h3'); "
        "return { root, "
        "coupsSize: parseFloat(getComputedStyle(coups).fontSize), "
        "coupsMargin: parseFloat(getComputedStyle(coups).marginBottom), "
        "aidesSize: parseFloat(getComputedStyle(aides).fontSize), "
        "aidesMargin: parseFloat(getComputedStyle(aides).marginBottom) }; }"
    )
    attendu = tailles["root"] * 0.95
    assert abs(tailles["coupsSize"] - attendu) <= 0.5, tailles
    assert abs(tailles["aidesSize"] - attendu) <= 0.5, tailles
    # "Aides" collé à la première case (point 6) — marge sous le titre requise.
    assert tailles["coupsMargin"] > 0
    assert tailles["aidesMargin"] > 0
    _retour_menu(page)


# ── Point 2 : boutons de sortie compacts, côte à côte ───────────────────────

@pytest.mark.parametrize("locale", ["fr", "de"])
def test_boutons_de_sortie_compacts_cote_a_cote(_viewport_restaure, locale):
    page = _viewport_restaure
    page.set_viewport_size({"width": 1366, "height": 768})
    try:
        page.evaluate("(l) => i18n.load(l)", locale)
        page.wait_for_timeout(200)
        _montrer_finale_playing(page)

        btns = page.locator(".finale-quit-btns button")
        assert btns.count() == 2
        b1 = btns.nth(0).bounding_box()
        b2 = btns.nth(1).bounding_box()
        assert abs(b1["y"] - b2["y"]) <= 1, (
            f"Boutons de sortie pas côte à côte en {locale} à 1366x768 : {b1} / {b2}"
        )
        assert _sans_debordement(page)
        _retour_menu(page)
    finally:
        page.evaluate("() => i18n.load('fr')")
        page.wait_for_timeout(200)


# ═══════════════════════════════════════════════════════════════════════════
# Issue #503 : la liste des coups prend toute la hauteur restante de la
# carte "jeu" (3rem devient un plancher), "Aides" reste entièrement visible.
# ═══════════════════════════════════════════════════════════════════════════

def _rem_en_px(page):
    return page.evaluate(
        "() => parseFloat(getComputedStyle(document.documentElement).fontSize)"
    )


@pytest.mark.parametrize("width,height", [(1912, 958), (2490, 1290), (1366, 768)])
def test_liste_des_coups_depasse_le_plancher_de_3rem(_viewport_restaure, width, height):
    """La liste des coups (#finale-moves-list) doit dépasser largement son
    ancien plancher fixe de 3rem dès qu'il reste de la place sous la carte
    "Aides" — sinon #501 n'aurait jamais laissé d'espace inutilisé sous
    cette carte (voir rapport de clôture #503)."""
    page = _viewport_restaure
    page.set_viewport_size({"width": width, "height": height})
    _montrer_finale_playing(page, etape="partie_libre")

    moves = _box(page, "#finale-moves-list")
    rem = _rem_en_px(page)
    assert moves["height"] > 3 * rem * 1.5, (
        f"Liste des coups encore proche de son ancien plancher fixe (3rem) à "
        f"{width}x{height} : {moves['height']}px pour {rem}px/rem"
    )
    aides = _box(page, ".finale-card-aides")
    viewport = page.evaluate("() => ({h: window.innerHeight})")
    assert aides["y"] + aides["height"] <= viewport["h"] + 1, (
        f"Carte 'Aides' pas entièrement visible à {width}x{height}"
    )
    assert _sans_debordement(page)
    _retour_menu(page)


def test_hauteur_liste_croit_avec_la_fenetre(_viewport_restaure):
    """La hauteur de la liste dépend de la fenêtre (constrainte de l'issue)
    — strictement croissante entre les 3 résolutions imposées, même étape
    ("partie_libre")."""
    page = _viewport_restaure
    hauteurs = {}
    for width, height in [(1366, 768), (1912, 958), (2490, 1290)]:
        page.set_viewport_size({"width": width, "height": height})
        _montrer_finale_playing(page, etape="partie_libre")
        hauteurs[(width, height)] = _box(page, "#finale-moves-list")["height"]
        _retour_menu(page)

    h_1366 = hauteurs[(1366, 768)]
    h_1912 = hauteurs[(1912, 958)]
    h_2490 = hauteurs[(2490, 1290)]
    assert h_1366 < h_1912 < h_2490, (
        f"Hauteur de la liste pas strictement croissante avec la fenêtre : "
        f"1366x768={h_1366}px, 1912x958={h_1912}px, 2490x1290={h_2490}px"
    )


def test_hauteur_liste_depend_de_letape_jamais_du_contenu(_viewport_restaure):
    """La hauteur de la liste dépend de l'étape (navigation de démonstration
    en plus dans la carte "jeu", donc moins de place pour la liste) mais
    JAMAIS du nombre de coups ni du message affiché, à fenêtre fixe
    (1912x958, résolution imposée par l'issue)."""
    page = _viewport_restaure
    page.set_viewport_size({"width": 1912, "height": 958})

    _montrer_finale_playing(page, etape="partie_libre")
    h_partie_libre = _box(page, "#finale-moves-list")["height"]
    _retour_menu(page)

    _montrer_finale_playing(page, **{
        k: v for k, v in _etat_demonstration().items() if k != "etape"
    }, etape="demonstration")
    h_demonstration = _box(page, "#finale-moves-list")["height"]
    assert h_demonstration < h_partie_libre, (
        "La liste en démonstration (navigation en plus dans la carte 'jeu') "
        f"devrait être plus basse qu'en partie libre : demo={h_demonstration}px, "
        f"partie_libre={h_partie_libre}px"
    )

    # Toujours en démonstration : ni un long commentaire, ni une longue
    # liste de coups ne doit faire varier cette hauteur.
    h_avant = h_demonstration
    _declencher_evenement_socket_client(page, "finale_etat", _etat_demonstration(
        coups=["Kg7", "Ra8+", "Kh7", "Rh8+", "Kg6", "Rg8+", "Kf5", "Rf8+"] * 5,
        demo_commentaire="Commentaire très long " * 40,
    ))
    h_apres = _box(page, "#finale-moves-list")["height"]
    assert h_avant == h_apres, (
        f"La hauteur de la liste a bougé avec le contenu en démonstration : "
        f"avant={h_avant}px, après={h_apres}px"
    )
    _retour_menu(page)


def test_liste_masquee_pendant_le_resume_naugmente_pas_les_aides(_viewport_restaure):
    """Masquée pendant le résumé de fin de ligne (#501, point 4, inchangé) —
    "Aides" reste entièrement visible et à sa position naturelle malgré la
    carte "jeu" qui occupe alors moins de hauteur utile (liste masquée)."""
    page = _viewport_restaure
    page.set_viewport_size({"width": 1912, "height": 958})
    _montrer_finale_playing(page, etape="repetition_guidee", **{
        k: v for k, v in _etat_resume_guidee().items() if k != "etape"
    })
    assert page.locator("#finale-moves-list").evaluate("el => el.style.display") == "none"
    aides = _box(page, ".finale-card-aides")
    viewport = page.evaluate("() => ({h: window.innerHeight})")
    assert aides["y"] + aides["height"] <= viewport["h"] + 1
    assert _sans_debordement(page)
    _retour_menu(page)


def test_fenetre_etroite_liste_taille_fixe_conservee(_viewport_restaure):
    """res-small (fenêtre étroite) : comportement conservé — la liste garde
    sa taille fixe d'avant cette issue (3rem), elle ne grandit jamais pour
    occuper une hauteur de colonne qui n'existe plus en disposition
    repliée (.finale-col-right en display:contents, page en défilement
    naturel)."""
    page = _viewport_restaure
    page.set_viewport_size(_LARGEUR_ETROITE)
    _montrer_finale_playing(page, etape="partie_libre")

    moves = _box(page, "#finale-moves-list")
    rem = _rem_en_px(page)
    assert abs(moves["height"] - 3 * rem) <= 2, (
        f"Liste des coups ne garde plus sa taille fixe (3rem) en fenêtre "
        f"étroite : {moves['height']}px pour {rem}px/rem"
    )
    _retour_menu(page)


# ═══════════════════════════════════════════════════════════════════════════
# Issue #525 : la liste des coups ("Coups") n'avait presque plus de place
# (47-63px constaté) dès que le panneau "Aides" affiche ses 6 cases (depuis
# #518) ET que le titre passe sur 2 lignes — .finale-aides-list laissait
# jusqu'ici à .finale-card-jeu une hauteur fixe en dur (19.6rem, #518),
# calculée pour un titre SUR UNE SEULE LIGNE et sans tenir compte du nombre
# de cases réellement affichées. Corrigé en retirant les explications de
# sous chaque case (derrière un « ? », voir index.html/app_finales.js) :
# le contenu réel du panneau "Aides" devient alors bien plus petit que
# l'ancien plafond, qui cesse d'être contraignant — AUCUNE formule CSS
# recalculée n'a été nécessaire. Ce test échoue avec la disposition
# d'AVANT cette issue (6 cases, chacune avec sa description, + titre sur
# 2 lignes) : la liste des coups n'y montre alors que 2 à 3 lignes, et le
# dernier coup y est coupé à certaines résolutions.
# ═══════════════════════════════════════════════════════════════════════════

_TITRE_DEUX_LIGNES = "Position tirée avec les tables — gagnante"

# Lignes PLEINES minimales exigées par l'issue, par résolution (point 2).
_LIGNES_MIN_525 = {(1366, 768): 3, (1805, 923): 6, (1912, 958): 6, (2490, 1290): 6}


def _montrer_finale_playing_six_cases_titre_2_lignes(page, width, height):
    """Même scénario que _montrer_finale_playing, mais avec les 6 cases du
    panneau « Aides » (aides_resultat_dispo, lu depuis "app_state" par
    finaleInitPlaying — jamais "finale_etat") et un titre forcé sur 2
    lignes (texte réellement cité par l'issue), aux 4 résolutions
    demandées."""
    page.set_viewport_size({"width": width, "height": height})
    _declencher_evenement_socket_client(page, "app_state", {
        "state": "finale_playing", "nom": _TITRE_DEUX_LIGNES,
        "aides_resultat_dispo": True,
    })
    page.wait_for_selector("#screen-finale-playing", state="visible", timeout=5000)
    coups_60_demi_coups = [f"Kg{(i % 2) + 6}" for i in range(60)]
    etat = _etat_finale_base(
        etape="partie_libre", coups=coups_60_demi_coups,
        montrer_resultat_pref=True, signaler_erreurs_pref=True,
    )
    _declencher_evenement_socket_client(page, "finale_etat", etat)
    # L'évènement "finale_resultat_depart" (arrivée différée, voir
    # app_finales.js) vient compléter le titre AVEC le résultat — c'est
    # exactement ce texte sur 2 lignes que l'issue cite mot pour mot.
    page.evaluate(
        "(t) => { document.getElementById('finale-playing-titre').textContent = t; }",
        _TITRE_DEUX_LIGNES,
    )
    return etat


@pytest.mark.parametrize("width,height", list(_LIGNES_MIN_525.keys()))
def test_liste_des_coups_assez_de_lignes_six_cases_titre_2_lignes(_viewport_restaure, width, height):
    page = _viewport_restaure
    _montrer_finale_playing_six_cases_titre_2_lignes(page, width, height)

    # Les 6 cases du panneau "Aides" tiennent TOUJOURS sans aucun
    # défilement interne, et sans déborder du viewport (point 4, inchangé).
    n_cases_visibles = page.evaluate(
        "() => Array.from(document.querySelectorAll('.finale-aide-item'))"
        ".filter(el => getComputedStyle(el).display !== 'none').length"
    )
    assert n_cases_visibles == 6, f"6 cases attendues, {n_cases_visibles} visibles à {width}x{height}"
    aides_list_overflow = page.evaluate(
        "() => { const el = document.querySelector('.finale-aides-list'); "
        "return el.scrollHeight - el.clientHeight; }"
    )
    assert aides_list_overflow <= 1, (
        f"Panneau 'Aides' (6 cases) défile en interne à {width}x{height} : "
        f"{aides_list_overflow}px de contenu caché"
    )
    aides = _box(page, ".finale-card-aides")
    viewport = page.evaluate("() => ({h: window.innerHeight})")
    assert aides["y"] + aides["height"] <= viewport["h"] + 1, (
        f"Carte 'Aides' pas entièrement visible à {width}x{height}"
    )

    # Le dernier coup est toujours visible en entier (point 3) — jamais une
    # ligne coupée en bas de la liste.
    dernier_visible = page.evaluate(
        "() => { const list = document.getElementById('finale-moves-list'); "
        "const last = list.lastElementChild; if (!last) return null; "
        "const lb = last.getBoundingClientRect(); const cb = list.getBoundingClientRect(); "
        "return lb.bottom <= cb.bottom + 0.5 && lb.top >= cb.top - 0.5; }"
    )
    assert dernier_visible, f"Dernier coup coupé/hors cadre à {width}x{height}"

    # Au moins N lignes PLEINES de coups visibles (point 2), selon la
    # résolution — mesuré sur la hauteur réelle de la liste, jamais sa
    # formule CSS (voir _rem_en_px/les tests #503 ci-dessus pour le même
    # principe), avec la hauteur de ligne RÉELLEMENT rendue (jamais déduite
    # d'une seule résolution, le texte grossissant avec elle).
    moves = _box(page, "#finale-moves-list")
    line_h = page.evaluate(
        "() => { const cs = getComputedStyle(document.getElementById('finale-moves-list')); "
        "let lh = parseFloat(cs.lineHeight); "
        "if (isNaN(lh)) lh = parseFloat(cs.fontSize) * 1.2; return lh; }"
    )
    lignes_pleines = int(moves["height"] // line_h)
    attendu = _LIGNES_MIN_525[(width, height)]
    assert lignes_pleines >= attendu, (
        f"Seulement {lignes_pleines} ligne(s) pleine(s) de coups visibles à "
        f"{width}x{height} (attendu >= {attendu}) — moves_h={moves['height']}px, "
        f"line_h={line_h}px"
    )

    assert _sans_debordement(page), f"Débordement à {width}x{height}"
    col_right_overflow = page.evaluate(
        "() => { const el = document.querySelector('.finale-col-right'); "
        "return el.scrollHeight - el.clientHeight; }"
    )
    assert col_right_overflow <= 1, (
        f"La colonne de droite déborde de son cadre à {width}x{height} : "
        f"{col_right_overflow}px"
    )
    _retour_menu(page)
