"""
Fixtures e2e — Lance le serveur AlChess en subprocess et fournit
une page Playwright connectée pour les tests end-to-end.
"""
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import threading
import time
import pytest
import requests

# Racine du dépôt (ou worktree) où tournent ces tests, déduite de
# l'emplacement de ce fichier : nicsoft/tests/e2e/conftest.py → remonter de 3.
REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# Python de l'environnement virtuel de l'utilisateur (hidapi, Flask-SocketIO,
# etc.) — seul le code importé (REPO_DIR) doit venir du dépôt testé, pas ce
# Python lui-même.
PYTHON = os.path.join(os.path.expanduser("~/NicLink"), "venv", "bin", "python")

# Dossier utilisateur réel (où vivent les données ECO/livres non versionnées
# nécessaires à certains tests e2e non-Lichess) — jamais utilisé directement
# comme ALCHESS_DIR du serveur de test, voir _build_isolated_alchess_dir.
REAL_USER_DIR = os.path.expanduser("~/NicLink")

# Limite stricte d'attente de l'URL du serveur (issue #312) — au-delà, on
# arrête le process et on fait échouer le test plutôt que de rester bloqué.
STARTUP_TIMEOUT_S = 20

# Issue #553 : plage de ports réservée à tout serveur AlChess lancé par les
# tests (ALCHESS_TEST_PORT_BASE, lu par nicsoft/web/alchess.py::main()),
# loin de la plage 5000+ qu'utilise un AlChess lancé normalement — un
# onglet resté ouvert sur un ancien AlChess réel ne doit jamais pouvoir se
# reconnecter tout seul à un serveur de test. _find_free_port() cherche le
# premier port libre à partir de là (deux suites en parallèle restent
# possibles, chacune prenant le premier port encore libre).
TEST_PORT_BASE = "23000"

# Ressources volumineuses en lecture seule (ECO, livres d'ouverture) dont
# certains tests e2e non-Lichess ont réellement besoin — jamais
# config.json ni logs/ : ceux-là restent toujours neufs et vides, voir
# _build_isolated_alchess_dir ci-dessous. Restent des LIENS symboliques vers
# les vrais fichiers (une copie serait trop lourde, surtout pour books/) :
# aucun code de sauvegarde ne les modifie (vérifié ci-dessous), donc le
# risque de #419 (voir _REAL_DATA_ITEMS_A_COPIER) ne s'applique pas à eux.
_REAL_DATA_ITEMS_EN_LIEN = (
    "books", "eco_a.tsv", "eco_b.tsv", "eco_c.tsv", "eco_d.tsv", "eco_e.tsv",
    "eco_hierarchy.json",
)

# Données réelles qu'une action de SAUVEGARDE pourrait modifier (lignes
# personnelles, bibliothèque PGN, noms de joueurs Humain vs Humain) — issue
# #419, point 4 : un lien symbolique laisserait un futur test e2e de
# sauvegarde écrire dans les vrais fichiers d'Alain. Copiées (jamais liées)
# dans le dossier isolé : une écriture ultérieure du serveur de test ne
# touche alors qu'une copie temporaire, jamais les vrais fichiers. Restent
# de taille modeste (générées/alimentées à l'usage, pas des données de
# référence volumineuses comme ECO/books ci-dessus).
_REAL_DATA_ITEMS_A_COPIER = (
    "mes_lignes", "mes_lignes.json", "pgn_library", "players.json",
)


def _build_isolated_alchess_dir(tmp_path_factory):
    """Construit un ALCHESS_DIR isolé pour toute la session de tests e2e
    (issue #326, point 9).

    Avant ce correctif, ALCHESS_DIR pointait directement sur le dossier
    utilisateur réel d'Alain (~/NicLink) : tout test e2e qui ouvrait l'écran
    de menu Lichess (`sendAction({type:'mode', value:'lichess'})`)
    déclenchait, côté serveur, `check_lichess_resumable()` (nicsoft/web/
    alchess.py) avec le VRAI jeton lu dans data/config.json, donc un vrai
    appel réseau à /api/account/playing chez Lichess — constaté dans le
    journal réel d'Alain le 14/11/2026 (parties en cours détectées sur son
    vrai compte) et constaté également dans son vrai fichier niclink.log
    (LOGS_DIR, lui aussi dérivé d'ALCHESS_DIR).

    Ce dossier isolé reproduit, par liens symboliques en lecture seule, les
    données réelles volumineuses non versionnées dont certains tests e2e
    non-Lichess ont besoin (ECO, livres d'ouverture —
    _REAL_DATA_ITEMS_EN_LIEN ci-dessus), mais fournit un data/config.json
    tout neuf, sans aucun jeton Lichess (donc jamais le vrai), et un logs/
    tout neuf et vide (jamais le vrai journal d'Alain). Avec un jeton vide,
    check_lichess_resumable() s'arrête avant tout appel réseau
    (load_config().get("lichess_token") vide → retour immédiat, voir
    nicsoft/core/game_manager_modes/lichess.py) : aucun test de ce dossier
    ne contacte donc jamais le vrai Lichess, avec ou sans jeton.

    Les données qu'une sauvegarde pourrait modifier (lignes personnelles,
    bibliothèque PGN, players.json — _REAL_DATA_ITEMS_A_COPIER ci-dessus)
    sont COPIÉES, jamais liées (issue #419, point 4) : un futur test e2e
    qui sauvegarderait écrit alors dans cette copie temporaire, jamais dans
    les vrais fichiers d'Alain."""
    base = tmp_path_factory.mktemp("alchess_e2e_dir")
    data_dir = base / "data"
    data_dir.mkdir()
    real_data_dir = os.path.join(REAL_USER_DIR, "data")
    for name in _REAL_DATA_ITEMS_EN_LIEN:
        real_path = os.path.join(real_data_dir, name)
        if os.path.exists(real_path):
            os.symlink(real_path, data_dir / name)
    for name in _REAL_DATA_ITEMS_A_COPIER:
        real_path = os.path.join(real_data_dir, name)
        dest_path = data_dir / name
        if os.path.isdir(real_path):
            shutil.copytree(real_path, dest_path)
        elif os.path.isfile(real_path):
            shutil.copy2(real_path, dest_path)
    (data_dir / "config.json").write_text(
        json.dumps({"lichess_token": ""}, ensure_ascii=False), encoding="utf-8",
    )
    (base / "logs").mkdir()
    (base / "games").mkdir()
    return base


def _start_line_reader(stream):
    """
    Démarre un fil daemon qui lit `stream` ligne par ligne et empile chaque
    ligne dans une queue.Queue. readline() peut bloquer indéfiniment sur ce
    fil (processus silencieux, pipe jamais fermé) sans jamais bloquer
    l'appelant : seul ce fil daemon reste coincé, le thread principal
    continue de consommer la queue avec un timeout réel (issue #312 — avant
    cette fixture, la lecture bloquante de stdout empêchait la limite de
    20s d'être jamais vérifiée).
    """
    line_queue = queue.Queue()

    def _reader():
        try:
            for line in iter(stream.readline, ""):
                line_queue.put(line)
        except (ValueError, OSError):
            pass  # flux fermé (process terminé pendant la lecture)
        finally:
            line_queue.put(None)  # sentinelle : fin de flux

    thread = threading.Thread(target=_reader, daemon=True)
    thread.start()
    return line_queue


# Signaux de plantage (issue #494) — jamais l'arrêt forcé volontaire d'un
# test (terminate() -> SIGTERM -> code 0 côté AlChess, qui l'intercepte et
# se ferme proprement ; ou kill() -> SIGKILL -> code -9, accepté).
_CRASH_SIGNALS = {-signal.SIGABRT: "SIGABRT", -signal.SIGSEGV: "SIGSEGV"}


def _drain_available_lines(line_queue, max_lines=20):
    """Vide ce qui est immédiatement disponible dans `line_queue` (jamais
    bloquant — n'attend jamais une ligne qui ne viendra pas) pour inclure
    les dernières lignes de sortie du serveur dans un message d'échec."""
    if line_queue is None:
        return []
    lines = []
    while True:
        try:
            line = line_queue.get_nowait()
        except queue.Empty:
            break
        if line is None:
            break
        lines.append(line)
    return lines[-max_lines:]


def _assert_no_crash_signal(proc, line_queue=None):
    """Point commun (issue #494), appelé uniquement par `_kill_process` —
    jamais à recopier dans chaque test : si le serveur AlChess arrêté s'est
    en réalité terminé par SIGABRT/SIGSEGV (le plantage sporadique signalé
    en production, #337/#494, jamais reproduit sous test à ce jour) plutôt
    que par un arrêt normal ou un arrêt forcé volontaire du test, fait
    échouer le test avec les dernières lignes de sortie du serveur."""
    returncode = getattr(proc, "returncode", None)
    if returncode not in _CRASH_SIGNALS:
        return
    lignes = _drain_available_lines(line_queue)
    derniere = "".join(lignes) or "(aucune sortie récente capturée)"
    raise AssertionError(
        f"Serveur AlChess arrêté par {_CRASH_SIGNALS[returncode]} "
        f"(code {returncode}) — plantage interpréteur probable (voir "
        f"issues #337/#494), pas un arrêt normal ni un arrêt forcé "
        f"volontaire du test. Dernières lignes de sortie :\n{derniere}"
    )


def _kill_process(proc, line_queue=None):
    """Arrête `proc` par son PID exact : terminate(), puis kill() si le
    process ne répond pas dans les quelques secondes qui suivent. Vérifie
    ensuite, dans tous les cas (déjà arrêté tout seul, arrêté par
    terminate(), ou forcé par kill()), que l'arrêt ne cache pas un
    plantage SIGABRT/SIGSEGV — voir _assert_no_crash_signal."""
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    _assert_no_crash_signal(proc, line_queue)


def wait_for_server_url(proc, line_queue, timeout_s=STARTUP_TIMEOUT_S):
    """
    Consomme `line_queue` (remplie par un fil de lecture non bloquant,
    voir _start_line_reader) jusqu'à trouver l'URL du serveur AlChess
    (ligne "[NicLink] Interface disponible sur http://...", garantie par
    nicsoft/web/server.py indépendamment de la configuration de
    journalisation — issue #312) ou jusqu'à expiration de `timeout_s`.

    Ne bloque jamais plus de `timeout_s` au total, quel que soit l'état du
    process (silencieux, planté, boucle infinie sans sortie). En cas de
    dépassement ou de fin de flux sans URL trouvée, arrête `proc` par son
    PID exact et lève RuntimeError avec les dernières lignes lues.
    Retourne (url, lignes_lues) en cas de succès.
    """
    lines = []
    deadline = time.time() + timeout_s
    url = None
    while time.time() < deadline:
        remaining = deadline - time.time()
        try:
            line = line_queue.get(timeout=max(0.0, min(0.2, remaining)))
        except queue.Empty:
            continue
        if line is None:
            break  # flux terminé (process a fermé stdout) — pas d'URL trouvée
        lines.append(line)
        m = re.search(r"http://127\.0\.0\.1:(\d+)", line)
        if m:
            url = f"http://127.0.0.1:{m.group(1)}"
            break

    if not url:
        _kill_process(proc)
        derniere = "".join(lines[-20:]) or "(aucune sortie lue)"
        raise RuntimeError(
            f"Serveur AlChess non démarré — URL non trouvée en {timeout_s}s. "
            f"Dernières lignes lues :\n{derniere}"
        )
    return url, lines


@pytest.fixture(scope="session")
def lichess_fake_network_file_path(tmp_path_factory):
    """Chemin du fichier de statut réseau Lichess SIMULÉ (issue #544) — lu
    par `client.py::test_token()` quand `ALCHESS_LICHESS_FAKE_NETWORK_FILE`
    (passé au serveur de test, voir `server_url` ci-dessous) est défini.
    Absent/vide -> statut "ok" (voir `_fake_test_token_from_file`) : ne
    change rien pour les tests qui n'y touchent jamais. Seule façon de
    tester RÉELLEMENT la détection/récupération réseau (minuterie
    périodique navigateur + serveur, sans jamais émettre à la main
    l'évènement qui débloquerait l'écran) sans le moindre appel réseau
    réel — même famille qu'ALCHESS_FINALES_FAKE_TABLEBASE ci-dessous."""
    return tmp_path_factory.mktemp("lichess_fake_network") / "status.txt"


@pytest.fixture(scope="session")
def server_url(tmp_path_factory, lichess_fake_network_file_path):
    """Lance le serveur AlChess (code de REPO_DIR) et retourne son URL."""
    env = os.environ.copy()
    env["BROWSER"] = "/bin/true"  # empêche l'ouverture automatique du navigateur
    env["ALCHESS_SKIP_BOARD"] = "1"  # n'interroge pas l'échiquier USB réel
    env["ALCHESS_TEST_PORT_BASE"] = TEST_PORT_BASE  # issue #553 — jamais la plage 5000+
    # ALCHESS_DIR isolé (issue #326, point 9) : données ECO/livres réelles en
    # lecture seule (lien symbolique) pour les tests qui en dépendent, mais
    # config.json et logs/ toujours neufs — jamais le vrai jeton Lichess
    # d'Alain, jamais son vrai journal. Voir _build_isolated_alchess_dir.
    env["ALCHESS_DIR"] = str(_build_isolated_alchess_dir(tmp_path_factory))
    # ALCHESS_DIR ci-dessus étant désormais un dossier isolé (pas celui du
    # vrai serveur d'Alain), ce réglage n'a plus d'effet pratique ici, mais
    # reste inoffensif à garder (issue #324) si un test futur repointe un
    # jour ALCHESS_DIR vers le vrai dossier.
    env["ALCHESS_SKIP_SINGLE_INSTANCE"] = "1"
    # Issue #342 : l'écran d'analyse lance désormais l'analyse complète
    # automatiquement dès qu'une partie est chargée (ex. "Coller PGN",
    # utilisé par de nombreux tests e2e sans rapport avec l'analyse
    # elle-même, #335/#338/#339/#341) — sans ce garde-fou, un vrai
    # Stockfish installé par le système sur la machine de test (ex.
    # /usr/games/stockfish) serait réellement exécuté en arrière-plan par
    # CHAQUE test e2e qui charge un PGN, jamais voulu en test automatisé.
    env["ALCHESS_SKIP_AUTO_ANALYSE"] = "1"
    # Issue #481 : le scénario Finales démarre une partie contre un
    # adversaire "moteur pleine force" — sans ce réglage, un vrai Stockfish
    # installé par le système serait réellement exécuté (voir commentaire
    # ALCHESS_SKIP_AUTO_ANALYSE ci-dessus, même principe). Sans effet sur
    # les autres scénarios.
    env["ALCHESS_FINALES_FAKE_ENGINE"] = "1"
    # Issue #482 : léger délai avant la réponse du faux moteur — donne au
    # scénario Finales une fenêtre fiable pour observer l'état "réflexion"
    # (indicateur, bouton "Reprendre mon coup" inactif, coup envoyé entre-
    # temps ignoré) entre le coup d'Alain et la réponse de l'adversaire.
    env["ALCHESS_FINALES_FAKE_ENGINE_DELAY_S"] = "0.6"
    # Issue #539 : le verdict informatif de "Nouvelle position" (et plus
    # généralement tout ce qui sonde finale_tablebase.py — DTM, tirage,
    # meilleur coup adverse) interroge sinon le VRAI service
    # tablebase.lichess.ovh, avec un délai de 6s (FINALE_TABLEBASE_TIMEOUT_S)
    # dépassant largement les attentes des tests e2e — cause reproduite de
    # l'échec intermittent de test_hachure_survit_sous_le_dernier_coup
    # (test_issue516_finale_hachures_dernier_coup_e2e.py). Coupe ce seul
    # point d'appel réseau réel du module (voir finale_tablebase.py::
    # _requete_lichess) : repli local (Syzygy/estimation) déjà existant et
    # jamais bloquant, comportement de production inchangé (env var absente
    # par défaut).
    env["ALCHESS_FINALES_FAKE_TABLEBASE"] = "1"
    # Issue #544 : voir lichess_fake_network_file_path ci-dessus.
    env["ALCHESS_LICHESS_FAKE_NETWORK_FILE"] = str(lichess_fake_network_file_path)

    proc = subprocess.Popen(
        [PYTHON, "-m", "nicsoft.web"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        cwd=REPO_DIR,
        env=env,
    )

    line_queue = None
    try:
        line_queue = _start_line_reader(proc.stdout)
        try:
            url, _lines = wait_for_server_url(proc, line_queue)
        except RuntimeError as e:
            pytest.fail(str(e))

        # Attendre que Flask réponde — sans ouvrir de navigateur avant ça.
        ready = False
        for _ in range(30):
            try:
                if requests.get(url, timeout=1).status_code == 200:
                    ready = True
                    break
            except requests.exceptions.RequestException:
                pass  # boucle de polling pendant le démarrage du serveur de test
            time.sleep(0.3)
        if not ready:
            _kill_process(proc, line_queue)
            pytest.fail(f"Serveur AlChess démarré ({url}) mais ne répond jamais 200")

        yield url
    finally:
        # Finaliseur : le serveur est arrêté dans tous les cas (succès,
        # échec de démarrage, exception dans un test) — issue #312.
        _kill_process(proc, line_queue)


@pytest.fixture(scope="session")
def page(server_url):
    """
    Page Playwright connectée au serveur, mode virtuel activé.
    Session-scoped : une seule page pour toute la suite de tests,
    ce qui évite de déclencher le timer de déconnexion (30s depuis #483).
    """
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1400, "height": 900})
        pg = ctx.new_page()

        pg.goto(server_url, wait_until="networkidle")

        # L'overlay de démarrage disparaît 5s après la connexion SocketIO
        pg.wait_for_selector("#startup-overlay", state="hidden", timeout=15000)

        # Mode virtuel coché par défaut sur la carte Pédagogique (issue #205 —
        # le bouton unique "menu-btn-primary" + checkbox globale #chk-virtual-mode
        # ont été remplacés par une checkbox "Mode virtuel" par carte lors du
        # refactoring des cartes menu Pédagogique/Labo).
        pg.wait_for_selector(
            ".menu-card-primary .menu-card-head",
            timeout=5000,
        )

        yield pg

        browser.close()


@pytest.fixture
def at_menu(page):
    """
    Garantit qu'on est sur l'écran menu avant chaque test.
    Utilisez cette fixture plutôt que `page` directement pour les tests qui
    commencent depuis le menu.
    """
    if not page.locator("#screen-menu").is_visible():
        page.evaluate("sendAction({type: 'back_menu'})")
        page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
    return page


# Fichiers e2e dont les tests supposent explicitement de s'exécuter dans leur
# ordre de déclaration, parce qu'ils partagent un état mutable non réinitialisé
# entre tests (serveur et page Playwright `session`-scoped, voir `page` plus
# haut) : `test_outils_exercices_e2e.py` teste la corbeille de session
# (`_session_basket`, nicsoft/web/server.py) vide avant tout ajout, et le
# panel Explorer/l'import PGN avant toute interaction qui les ouvre/remplit.
# pytest-randomly (issue #359 — échec non reproductible signalé pendant #354,
# reproduit ici avec --randomly-seed=1 et --randomly-seed=2) mélange librement
# l'ordre des tests d'un même module, ce qui casse cette hypothèse. Hook
# normal (pas wrapper) : il s'exécute après le shuffle de pytest-randomly,
# comme documenté dans pytest_randomly._reorganize_items (pattern utilisé par
# pytest-django pour regrouper par-dessus l'ordre mélangé) — ne modifie que
# les positions déjà occupées par ce fichier, sans toucher à l'ordre des
# autres fichiers e2e.
_FICHIERS_ORDRE_FIGE = {"test_outils_exercices_e2e.py"}


def pytest_collection_modifyitems(items):
    positions = [
        i for i, item in enumerate(items)
        if os.path.basename(item.location[0]) in _FICHIERS_ORDRE_FIGE
    ]
    if not positions:
        return
    ordonnes = sorted((items[i] for i in positions), key=lambda item: item.location[1])
    for position, item in zip(positions, ordonnes):
        items[position] = item
