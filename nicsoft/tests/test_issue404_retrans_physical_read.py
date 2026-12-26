"""
nicsoft/tests/test_issue404_retrans_physical_read.py — AlChess

Issue #404 : l'option "Échiquier physique" de l'écran de choix de la
position de départ en retranscription (#401, point 2) restait bloquée sur
"Lecture de l'échiquier…" sans jamais afficher la position ni un message
d'erreur, alors que le badge indiquait l'échiquier connecté.

Cause établie en lisant _read_physical_fen_once (nicsoft/web/alchess.py) :
NicLinkManager.__init__ (driver.py) appelle sys.exit("board connection
error.") — pas une exception normale — quand la connexion échoue.
`except Exception` ne l'intercepte PAS (SystemExit hérite de BaseException,
pas de Exception) : le fil mourait alors en silence sans jamais envoyer
l'événement retrans_physical_fen, laissant l'écran bloqué indéfiniment.
_check_board_at_startup (même fichier) interceptait déjà ce même cas —
appliqué ici aussi.

Sans lien avec le défaut du laboratoire (#402, _nl_inst_ref jamais
réinitialisée entre deux sessions) : _read_physical_fen_once ouvre et
referme sa PROPRE connexion à chaque appel, sans jamais passer par cette
référence globale — voir test_lecture_apres_session_labo_virtuelle_
fonctionne ci-dessous, qui le démontre directement.

Aucun matériel requis : hid_backend.check_physically_present et
create_board sont mockés (même procédé que test_issue299_check_board_
presence_silent.py).
Depuis l'issue #521 (point 6), la lecture elle-même est centralisée dans
read_physical_board_position() (nicsoft/modes/retranscription/
retranscription.py), réutilisée par le bouton "Position de l'échiquier
physique" en cours de partie — alchess.py n'en garde qu'un appel direct.
Les mocks ci-dessous ciblent donc ce module (ARC-001 : modes/ n'importe
jamais nicsoft.web, l'inverse est permis).
"""
from unittest.mock import patch

from nicsoft.niclink import hid_backend
from nicsoft.web import alchess


class _FakePhysicalBoard:
    """Double minimal du NicLinkManager temporaire créé par
    _read_physical_fen_once — seuls current_fen et disconnect() sont
    utilisés par cette fonction."""

    def __init__(self, fen):
        self.current_fen = fen
        self.disconnected = False

    def disconnect(self):
        self.disconnected = True


def _lire_physique(monkeypatch, fen_physique, present=True):
    """Appelle _read_physical_fen_once avec un échiquier simulé (jamais de
    matériel réel) et retourne (event_type, data) envoyés par
    send_event, plus le double d'échiquier créé (pour vérifier la
    déconnexion finale)."""
    monkeypatch.delenv("ALCHESS_SKIP_BOARD", raising=False)
    monkeypatch.setattr(hid_backend, "check_physically_present", lambda: present)
    board = _FakePhysicalBoard(fen_physique) if present else None
    with patch("nicsoft.web.alchess.send_event") as mock_send, \
         patch("nicsoft.modes.retranscription.retranscription.create_board", return_value=board) as mock_create:
        alchess._read_physical_fen_once()
    return mock_send, mock_create, board


# ── Lecture réussie (échiquier simulé) ───────────────────────────────────────

def test_lecture_reussie_envoie_le_fen_et_deconnecte(monkeypatch):
    # Rois/tours tous sur leur case de départ (issue #523, point 1) : les
    # quatre roques sont désormais autorisés, jamais "-" par défaut.
    mock_send, mock_create, board = _lire_physique(
        monkeypatch, "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR",
    )
    mock_create.assert_called_once()
    mock_send.assert_called_once_with("retrans_physical_fen", {
        "ok": True, "fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    })
    assert board.disconnected is True


# ── Sans échiquier connecté : échec immédiat, jamais de connexion tentée ────

def test_sans_echiquier_detecte_echoue_sans_tenter_de_connexion(monkeypatch):
    mock_send, mock_create, _board = _lire_physique(monkeypatch, "", present=False)
    mock_create.assert_not_called()
    mock_send.assert_called_once_with("retrans_physical_fen", {"ok": False})


# ── Position physique invalide (plusieurs rois, etc.) ───────────────────────

def test_position_invalide_est_rejetee_avec_message_clair(monkeypatch):
    mock_send, _mock_create, board = _lire_physique(
        monkeypatch, "4K3/8/8/8/8/8/8/4K3",  # deux rois blancs, aucun roi noir
    )
    mock_send.assert_called_once()
    event_type, data = mock_send.call_args.args
    assert event_type == "retrans_physical_fen"
    assert data["ok"] is False
    assert data["invalid"] is True
    assert data["message_key"] == "position_editor.err_rois"
    assert board.disconnected is True


# ── Cause réelle du blocage (#404) : connexion impossible → SystemExit ──────

def test_connexion_impossible_envoie_echec_au_lieu_de_bloquer_indefiniment(monkeypatch):
    """Reproduit exactement la défaillance de NicLinkManager.__init__
    (driver.py) : sys.exit("board connection error.") sur RuntimeError de
    connexion, donc SystemExit — pas une Exception normale. Avant le
    correctif, cette exception traversait _read_physical_fen_once sans
    jamais envoyer retrans_physical_fen : le fil mourait en silence et
    l'écran restait bloqué sur "Lecture de l'échiquier…" indéfiniment,
    malgré un échiquier physiquement présent (check_physically_present
    True)."""
    monkeypatch.delenv("ALCHESS_SKIP_BOARD", raising=False)
    monkeypatch.setattr(hid_backend, "check_physically_present", lambda: True)

    def _create_board_echoue(**kwargs):
        raise SystemExit("board connection error.")

    with patch("nicsoft.web.alchess.send_event") as mock_send, \
         patch("nicsoft.modes.retranscription.retranscription.create_board", side_effect=_create_board_echoue):
        alchess._read_physical_fen_once()  # ne doit jamais laisser SystemExit s'échapper

    mock_send.assert_called_once_with("retrans_physical_fen", {"ok": False})


def test_echec_de_lecture_fen_vide_apres_connexion(monkeypatch):
    """Connexion réussie mais current_fen reste vide (plateau connecté mais
    aucun paquet FEN stabilisé) — échec propre, pas de blocage."""
    mock_send, _mock_create, board = _lire_physique(monkeypatch, "")
    mock_send.assert_called_once_with("retrans_physical_fen", {"ok": False})
    assert board.disconnected is True


def test_autre_exception_est_aussi_rattrapee(monkeypatch):
    """Toute autre erreur inattendue pendant la connexion/lecture (OSError,
    etc.) ne doit pas non plus laisser l'écran bloqué."""
    monkeypatch.delenv("ALCHESS_SKIP_BOARD", raising=False)
    monkeypatch.setattr(hid_backend, "check_physically_present", lambda: True)

    def _create_board_echoue(**kwargs):
        raise OSError("périphérique débranché pendant la lecture")

    with patch("nicsoft.web.alchess.send_event") as mock_send, \
         patch("nicsoft.modes.retranscription.retranscription.create_board", side_effect=_create_board_echoue):
        alchess._read_physical_fen_once()

    mock_send.assert_called_once_with("retrans_physical_fen", {"ok": False})


def test_sans_effet_avec_alchess_skip_board(monkeypatch):
    monkeypatch.setenv("ALCHESS_SKIP_BOARD", "1")
    with patch("nicsoft.web.alchess.send_event") as mock_send, \
         patch("nicsoft.modes.retranscription.retranscription.create_board") as mock_create:
        alchess._read_physical_fen_once()
    mock_create.assert_not_called()
    mock_send.assert_called_once_with("retrans_physical_fen", {"ok": False})


# ── Après une session de laboratoire virtuel (lien avec #402) ───────────────

def test_lecture_apres_session_labo_virtuelle_fonctionne(monkeypatch):
    """Enchaînement « laboratoire virtuel, retour au menu, retranscription,
    lecture physique » (scénario exact signalé par Alain, antérieur à cette
    issue). _read_physical_fen_once n'utilise jamais _nl_inst_ref (état
    global du laboratoire, state.py) : même si une session labo virtuelle a
    tourné juste avant et laissé cette référence non nulle, la lecture
    physique de la retranscription doit recevoir le NOUVEAU plateau
    physique qu'elle vient d'ouvrir elle-même, jamais l'ancien échiquier
    virtuel du labo."""
    from nicsoft.core.game_manager_modes.state import set_nl_inst_ref, set_virtual_mode

    class _FakeVirtualBoard:
        current_fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR"  # position initiale, labo virtuel

    try:
        set_virtual_mode(True)
        set_nl_inst_ref(_FakeVirtualBoard())  # session labo virtuelle tournée juste avant

        mock_send, mock_create, board = _lire_physique(
            monkeypatch, "8/8/8/4k3/8/8/4K3/8",  # position physique réelle, différente
        )
        mock_create.assert_called_once()
        mock_send.assert_called_once_with("retrans_physical_fen", {
            "ok": True, "fen": "8/8/8/4k3/8/8/4K3/8 w - - 0 1",
        })
        assert board.disconnected is True
        # La référence globale du labo n'a pas été consultée ni modifiée.
        from nicsoft.core.game_manager_modes.state import get_nl_inst_ref
        assert isinstance(get_nl_inst_ref(), _FakeVirtualBoard)
    finally:
        set_nl_inst_ref(None)
        set_virtual_mode(False)
