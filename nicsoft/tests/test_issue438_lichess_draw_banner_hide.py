"""
nicsoft/tests/test_issue438_lichess_draw_banner_hide.py — AlChess

Issue #438 : pendant une partie Lichess, quand l'adversaire propose la
nulle, le bandeau "L'adversaire propose la nulle" (#lichess-draw-offer-
banner côté navigateur, piloté par l'évènement socket lichess_draw_offered)
restait affiché après que l'utilisateur ait cliqué Accepter ou Refuser.

Cause confirmée en lisant LichessGame._process_browser_actions()
(nicsoft/modes/lichess/game.py) : les handlers "lichess_draw_accept"/
"lichess_draw_refuse" mettaient directement self._draw_offered_by_opponent
à False, sans jamais envoyer lichess_draw_offered(offered=False) au
navigateur. Cet évènement n'est normalement envoyé que par
_apply_game_state(), et seulement si l'indicateur REÇU diffère de la valeur
déjà mémorisée — or elle est déjà à False juste après la réponse de
l'utilisateur, donc aucun changement n'est jamais détecté côté réception
d'état, et l'ordre de masquage n'était jamais émis.

Corrigé en envoyant lichess_draw_offered(offered=False) directement dans
les deux handlers, au moment de la réponse de l'utilisateur — avant même
l'appel réseau answer_draw() (le bandeau doit disparaître quelle que soit
l'issue de cet appel, la décision de l'utilisateur étant déjà prise).

Entièrement sans réseau ni matériel (faux transport/client/plateau), comme
les autres tests du mode Lichess.
"""
import nicsoft.core.config_manager as config_manager

from nicsoft.tests.test_issue311_lichess_sequencing import _make_bare_game
from nicsoft.tests.test_issue318_lichess_draw_refusal import _started_white


# ═══════════════════════════════════════════════════════════════════════
# 1. Défaut reproduit : réponse de l'utilisateur, puis réception d'un état
#    SANS changement de l'indicateur — l'écran doit malgré tout avoir reçu
#    l'ordre de masquer le bandeau. Échoue sans la correction (aucun
#    évènement lichess_draw_offered(False) n'est alors jamais émis dans ce
#    scénario).
# ═══════════════════════════════════════════════════════════════════════

def test_refus_masque_le_bandeau_meme_si_l_etat_suivant_est_sans_changement(monkeypatch):
    game, events, _, actions = _make_bare_game(monkeypatch)
    client = game.client
    _started_white(game, client, monkeypatch)
    monkeypatch.setattr(client, "answer_draw", lambda game_id, accept: None)

    # L'adversaire (noirs, l'utilisateur étant blanc) propose la nulle.
    game._apply_game_state({"status": "started", "moves": "", "bdraw": True})
    assert game._draw_offered_by_opponent is True
    assert ("lichess_draw_offered", {"offered": True}) in events

    # L'utilisateur refuse — l'indicateur interne retombe immédiatement à
    # False, SANS qu'aucun état Lichess n'ait encore été reçu.
    actions.put({"type": "lichess_draw_refuse"})
    game._process_browser_actions()
    assert game._draw_offered_by_opponent is False

    # Scénario réel du défaut : l'état suivant reçu ne montre AUCUN
    # changement de l'indicateur (déjà retombé à False en interne) — avant
    # la correction, ceci ne déclenchait jamais lichess_draw_offered(False)
    # nulle part, et le bandeau restait affiché indéfiniment.
    game._apply_game_state({"status": "started", "moves": "", "bdraw": False})

    assert ("lichess_draw_offered", {"offered": False}) in events


def test_acceptation_masque_le_bandeau_meme_si_l_etat_suivant_est_sans_changement(monkeypatch):
    """Même défaut, pour l'acceptation — resté invisible en situation
    réelle car la partie se termine juste après (voir rapport de clôture),
    mais le même manque d'évènement existait dans le code."""
    game, events, _, actions = _make_bare_game(monkeypatch)
    client = game.client
    _started_white(game, client, monkeypatch)
    monkeypatch.setattr(client, "answer_draw", lambda game_id, accept: None)

    game._apply_game_state({"status": "started", "moves": "", "bdraw": True})
    assert ("lichess_draw_offered", {"offered": True}) in events

    actions.put({"type": "lichess_draw_accept"})
    game._process_browser_actions()
    assert game._draw_offered_by_opponent is False

    game._apply_game_state({"status": "draw", "moves": "", "bdraw": False, "winner": ""})

    assert ("lichess_draw_offered", {"offered": False}) in events


# ═══════════════════════════════════════════════════════════════════════
# 2. Cas voisins — comportement inchangé par la correction.
# ═══════════════════════════════════════════════════════════════════════

def test_retrait_de_l_offre_par_l_adversaire_masque_toujours_le_bandeau(monkeypatch):
    """L'adversaire retire son offre lui-même (sans réponse de
    l'utilisateur) : déjà détecté normalement par _apply_game_state() via
    le changement d'indicateur reçu — non régressé par cette correction."""
    game, events, _, _ = _make_bare_game(monkeypatch)
    client = game.client
    _started_white(game, client, monkeypatch)

    game._apply_game_state({"status": "started", "moves": "", "bdraw": True})
    assert ("lichess_draw_offered", {"offered": True}) in events

    game._apply_game_state({"status": "started", "moves": "", "bdraw": False})
    assert game._draw_offered_by_opponent is False
    assert ("lichess_draw_offered", {"offered": False}) in events


def test_nouvelle_offre_apres_un_refus_reaffiche_le_bandeau_avec_bip_et_led(monkeypatch):
    """L'adversaire refait une offre après un refus de l'utilisateur : le
    bandeau doit réapparaître, avec le bip et le signal LED habituels
    (_maybe_beep_opponent/_light_opponent_half) — la correction ne touche
    que l'extinction, jamais le réarmement d'une vraie nouvelle offre."""
    game, events, _, actions = _make_bare_game(monkeypatch)
    client = game.client
    _started_white(game, client, monkeypatch)
    monkeypatch.setattr(client, "answer_draw", lambda game_id, accept: None)
    config_manager.save_config({"lichess_beep_opponent_move": True})

    beep_calls = []
    led_calls = []
    monkeypatch.setattr(game, "_maybe_beep_opponent", lambda reason, double=False: beep_calls.append((reason, double)))
    monkeypatch.setattr(game, "_light_opponent_half", lambda reason: led_calls.append(reason))

    game._apply_game_state({"status": "started", "moves": "", "bdraw": True})
    assert len(beep_calls) == 1
    assert len(led_calls) == 1

    actions.put({"type": "lichess_draw_refuse"})
    game._process_browser_actions()
    assert ("lichess_draw_offered", {"offered": False}) in events

    # Nouvelle offre réelle de l'adversaire après le refus.
    game._apply_game_state({"status": "started", "moves": "", "bdraw": True})
    assert game._draw_offered_by_opponent is True
    assert len(beep_calls) == 2
    assert len(led_calls) == 2
    assert events.count(("lichess_draw_offered", {"offered": True})) == 2


def test_fin_de_partie_avec_bandeau_affiche_termine_la_partie_normalement(monkeypatch):
    """La partie se termine (nulle acceptée via le statut) pendant que le
    bandeau de l'adversaire est affiché — doit toujours aboutir à
    game_over, sans lever d'exception ni empêcher la finalisation (le
    masquage du bandeau à l'écran de fin est géré côté navigateur par
    _lichessHideStatusBanners(), hors de portée de ce test Python)."""
    game, events, _, _ = _make_bare_game(monkeypatch)
    client = game.client
    _started_white(game, client, monkeypatch)

    game._apply_game_state({"status": "started", "moves": "", "bdraw": True})
    assert ("lichess_draw_offered", {"offered": True}) in events

    game._apply_game_state({"status": "draw", "moves": "", "bdraw": True, "winner": ""})
    assert game.game_over is True
