"""Script de mesure visuelle ponctuelle issue #544 (jamais commité) —
démarre un serveur AlChess isolé (ALCHESS_SKIP_BOARD=1, pas de jeton réel,
réseau Lichess simulé via ALCHESS_LICHESS_FAKE_NETWORK_FILE) et prend des
captures des écrans Puzzles / Parties en ligne, coupure réseau simulée,
à 1912x958 et 1366x768, en fr et de."""
import json
import os
import re
import subprocess
import sys
import time

REPO_DIR = "/home/alain/worktrees/alchess-issue544"
PYTHON = os.path.expanduser("~/NicLink/venv/bin/python")
BASE = "/home/alain/worktrees/alchess-issue544/.tmp_test_logs_544/visualcheck_dir"
OUT = "/home/alain/worktrees/alchess-issue544/.tmp_test_logs_544/screenshots"
os.makedirs(OUT, exist_ok=True)

FAKE_NET_FILE = os.path.join(BASE, "netstatus.txt")
open(FAKE_NET_FILE, "w").write("")

env = os.environ.copy()
env["BROWSER"] = "/bin/true"
env["ALCHESS_SKIP_BOARD"] = "1"
env["ALCHESS_NO_BROWSER"] = "1"
env["ALCHESS_DIR"] = BASE
env["ALCHESS_SKIP_SINGLE_INSTANCE"] = "1"
env["ALCHESS_SKIP_AUTO_ANALYSE"] = "1"
env["ALCHESS_LICHESS_FAKE_NETWORK_FILE"] = FAKE_NET_FILE

proc = subprocess.Popen(
    [PYTHON, "-m", "nicsoft.web"],
    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    cwd=REPO_DIR, env=env,
)

url = None
lines = []
deadline = time.time() + 20
try:
    while time.time() < deadline:
        line = proc.stdout.readline()
        if not line:
            break
        lines.append(line)
        m = re.search(r"http://127\.0\.0\.1:(\d+)", line)
        if m:
            url = f"http://127.0.0.1:{m.group(1)}"
            break

    if not url:
        print("ECHEC demarrage serveur:", "".join(lines))
        sys.exit(1)

    print("Serveur demarre:", url, "PID", proc.pid)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        results = []
        for width, height in [(1912, 958), (1366, 768)]:
            for locale in ["fr", "de"]:
                page = browser.new_page(viewport={"width": width, "height": height})
                page.goto(url)
                page.wait_for_selector("#screen-menu", state="visible", timeout=10000)
                page.wait_for_selector("#startup-overlay", state="hidden", timeout=10000)
                page.evaluate("(l) => i18n.load(l)", locale)
                page.wait_for_timeout(300)

                # Jeton fictif pour activer check_lichess_network_status()
                page.evaluate(
                    "(t) => { socket.emit('config_save', {lichess_token: t}); }",
                    "lip_e2e_fake_token_issue544_visualcheck",
                )
                page.wait_for_timeout(300)

                # Ecran Puzzles en coupure simulee
                open(FAKE_NET_FILE, "w").write("network_error")
                page.evaluate("sendAction({type: 'mode', value: 'lichess_puzzle'})")
                page.wait_for_selector("#screen-config-lichess-puzzle", state="visible", timeout=10000)
                page.wait_for_timeout(500)
                fname = f"{OUT}/puzzles_{width}x{height}_{locale}.png"
                page.screenshot(path=fname, full_page=False)
                results.append(fname)

                # Ecran Parties en ligne en coupure simulee
                page.evaluate("sendAction({type: 'back_menu'})")
                page.wait_for_selector("#screen-menu", state="visible", timeout=5000)
                page.evaluate("sendAction({type: 'mode', value: 'lichess'})")
                page.wait_for_selector("#screen-config-lichess", state="visible", timeout=10000)
                page.wait_for_timeout(500)
                fname = f"{OUT}/lichess_{width}x{height}_{locale}.png"
                page.screenshot(path=fname, full_page=False)
                results.append(fname)

                page.evaluate("sendAction({type: 'back_menu'})")
                page.close()

        open(FAKE_NET_FILE, "w").write("")
        browser.close()

    print("OK captures:", results)
finally:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    print("Serveur arrete, code", proc.returncode)
