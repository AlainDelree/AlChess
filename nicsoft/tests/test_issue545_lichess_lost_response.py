"""
nicsoft/tests/test_issue545_lichess_lost_response.py — AlChess

Issue #545, suite de la #544 : une réponse réseau perdue (jamais reçue par
le navigateur, quelle qu'en soit la raison — voir
test_issue545_lichess_lost_response_e2e.py pour la cause réelle reproduite
et la démonstration complète côté navigateur) laissait
`_lichessNetworkCheckPending` (app_lichess.js) vrai pour toujours, ce qui
bloquait définitivement `_lichessNetworkCheckNow()` (garde `if
(_lichessNetworkCheckPending) return;`) — donc chaque vérification
suivante, périodique ou déclenchée par la reconnexion.

Ce fichier couvre, SANS navigateur réel (lecture du source JS comme du
texte, voir js_source.py) : la présence du garde-fou côté client
(minuterie de secours qui relâche `_lichessNetworkCheckPending` même sans
réponse). Le scénario complet (navigateur réel, coupure simulée, aucun
appel réseau réel) est dans test_issue545_lichess_lost_response_e2e.py.

Couvre aussi, côté serveur (sans réseau, import direct) : qu'aucun autre
élément des écrans Puzzles/Parties en ligne (tableau de bord par thème,
parties en cours) n'est gardé par un mécanisme de verrou client "une seule
fois jamais relâché" comparable — ces deux appels (`check_lichess_puzzle_
dashboard`, `check_lichess_resumable`) sont de simples envois, rejouables à
volonté, jamais bloqués par une réponse perdue côté navigateur (point 2 de
la demande #545).
"""
import re

from nicsoft.tests.js_source import app_scripts_text


def test_lichess_network_check_now_a_un_garde_fou_de_minuterie():
    """`_lichessNetworkCheckNow()` doit poser un `setTimeout` qui relâche
    `_lichessNetworkCheckPending` même si aucune réponse n'arrive jamais —
    sans quoi une seule réponse perdue bloque cette fonction pour toujours
    (`if (_lichessNetworkCheckPending) return;`)."""
    src = app_scripts_text()
    idx = src.index("function _lichessNetworkCheckNow()")
    bloc = src[idx:idx + 600]
    assert "setTimeout" in bloc, (
        "_lichessNetworkCheckNow() ne pose aucun garde-fou de minuterie — "
        "une réponse perdue bloquerait les vérifications suivantes pour "
        "toujours (issue #545)"
    )
    # Le callback du setTimeout doit réellement relâcher le drapeau.
    timeout_bloc = bloc[bloc.index("setTimeout"):]
    assert re.search(r"_lichessNetworkCheckPending\s*=\s*false", timeout_bloc), (
        "le setTimeout de _lichessNetworkCheckNow() ne relâche pas "
        "_lichessNetworkCheckPending — garde-fou sans effet (issue #545)"
    )


def test_reponse_recue_annule_le_garde_fou_de_minuterie():
    """Le handler `socket.on("lichess_network_status", ...)` (réponse
    réellement arrivée) doit annuler ce `setTimeout` (`clearTimeout`) —
    sinon un garde-fou tardif pourrait, dans de rares cas, relâcher à tort
    le drapeau d'une vérification plus récente déjà en cours (jamais
    observé ici grâce à l'invariant « une seule vérification à la fois »,
    mais la source doit quand même le faire proprement)."""
    src = app_scripts_text()
    idx = src.index('socket.on("lichess_network_status", (data) => {')
    bloc = src[idx:src.index("\n});", idx)]
    assert "clearTimeout" in bloc, (
        "socket.on(\"lichess_network_status\", ...) n'annule jamais le "
        "garde-fou de minuterie posé par _lichessNetworkCheckNow() (issue #545)"
    )


def test_delai_du_garde_fou_reste_au_dessus_de_la_borne_serveur():
    """Le délai du garde-fou client doit rester strictement au-dessus de
    `_INDICATOR_CHECK_TIMEOUT_S` (8s, borne RÉELLE côté serveur depuis la
    #544) — sinon un garde-fou trop court relâcherait le drapeau AVANT
    qu'une réponse lente mais normale ait la moindre chance d'arriver,
    provoquant des vérifications en rafale."""
    import nicsoft.core.game_manager_modes.lichess as lichess_launcher

    src = app_scripts_text()
    m = re.search(r"LICHESS_NETWORK_CHECK_PENDING_TIMEOUT_MS\s*=\s*(\d+)", src)
    assert m, "constante LICHESS_NETWORK_CHECK_PENDING_TIMEOUT_MS introuvable (issue #545)"
    delai_client_s = int(m.group(1)) / 1000.0
    assert delai_client_s > lichess_launcher._INDICATOR_CHECK_TIMEOUT_S, (
        f"le garde-fou client ({delai_client_s}s) doit rester au-dessus de la "
        f"borne serveur _INDICATOR_CHECK_TIMEOUT_S ({lichess_launcher._INDICATOR_CHECK_TIMEOUT_S}s)"
    )


def test_tableau_de_bord_et_parties_en_cours_ne_sont_jamais_gardes_par_un_verrou_client():
    """Point 2 de la demande #545 : `check_lichess_puzzle_dashboard` et
    `check_lichess_resumable` envoient toujours leur évènement (succès ou
    échec, jamais rien — voir leurs `send_event` inconditionnels) et ne
    sont protégés côté navigateur par AUCUN drapeau "une seule fois,
    jamais relâché" comparable à `_lichessNetworkCheckPending` — une
    réponse perdue pour l'un de ces deux appels n'empêche donc jamais le
    suivant (prochaine ouverture d'écran, ou résultat déjà géré par
    #543/#544 pour le tableau de bord)."""
    src = app_scripts_text()
    for event_name in ("lichess_puzzle_dashboard", "lichess_resumable"):
        pattern = re.compile(r"let\s+_\w*[Pp]ending\w*\s*=.*" + re.escape(event_name))
        assert not pattern.search(src), (
            f"un drapeau 'pending' semble désormais associé à {event_name} — "
            f"vérifier qu'il ne peut pas rester bloqué pour toujours comme "
            f"_lichessNetworkCheckPending avant #545"
        )
