"""
config_manager.py — AlChess

Point d'accès centralisé à data/config.json.

load_config()/save_config() servent de base commune aux consommateurs du
panneau Paramètres (jeton Lichess, noms de joueur, réglages des écrans
Exercices/Finales/Analyse). pedagogique.py et human.py gardent leurs
propres load_config() locaux (defaults et niveau de log différents) mais
délèguent la lecture/fusion JSON à read_json_with_defaults() ci-dessous.
"""

import json
import logging
import os
import tempfile

from pathlib import Path

from nicsoft.config import DATA_DIR

logger = logging.getLogger("NL config_manager")

CONFIG_FILE = DATA_DIR / "config.json"

DEFAULT_CONFIG = {
    "stockfish_level": 5,
    "game_type": "Pedagogical",
    "turn_signal": "both",
    "pedagogique_pause": "blunder",
    "lichess_token": "",        # jeton personnel Lichess (issue #306)
    "lichess_beep_opponent_move": False,  # bip échiquier aux coups/nulle/fin adverses (issue #331)
    "lichess_puzzle_session_size": 25,  # nombre de problèmes d'une séance (issue #387) — 0 = sans limite
    "lichess_puzzle_series_mode": "mix",    # "mix" | "theme" | "phase" (issue #388, point 2)
    "lichess_puzzle_theme": "",              # dernier thème choisi (clé de puzzle_themes.PUZZLE_THEME_KEYS)
    "lichess_puzzle_favorite_themes": [],    # thèmes favoris de l'écran de réglages (issue #504) — jamais localStorage
    "lichess_puzzle_phase": "middlegame",    # dernière phase choisie (puzzle_themes.PUZZLE_PHASE_KEYS)
    "lichess_puzzle_chain_enabled": False,   # enchaînement thème puis phase milieu de partie (issue #409)
    "lichess_puzzle_chain_theme_count": 10,  # nb de problèmes de la 1ère série de l'enchaînement (issue #409)
    "lichess_puzzle_chain_phase_count": 10,  # nb de problèmes de la 2e série de l'enchaînement (issue #409)
    "lichess_favorite_cadence": "",          # cadence favorite présélectionnée (issue #418) — "" = aucune (15+10)
    "puzzles_last_tab": "mes_puzzles",       # dernier onglet Puzzles ouvert, "mes_puzzles" | "lichess_puzzle" (issue #555 — remplace le localStorage niclink_puzzles_last_tab de #554)
    "show_review_arrows": True,  # flèches des 3 meilleures lignes + coup joué, écran d'analyse (issue #335)
    "drill_prioritize_missed": False,  # case « lignes ratées en priorité », écran Exercices (issue #478, ex-#443)
    "drill_prioritize_new": False,     # case « lignes jamais jouées en priorité », écran Exercices (issue #478, ex-#449)
    "player_names": [],  # issue #454 : noms/pseudos de l'utilisateur, pour orienter l'échiquier d'analyse (voir #451)
    "finales_hachures": True,  # case « Hachures » de l'écran de la partie Finales (issue #481/#484) — cochée par défaut, même mécanisme que drill_prioritize_missed (#478) : config.json, jamais localStorage.
    "finales_camps_inverses": False,  # case « Camps inversés » de l'écran de la partie Finales (issue #484) — décochée par défaut, lue par le serveur au lancement de la partie (jamais localStorage).
    "finales_indice": False,  # case « Indice : coup à jouer », écran de la partie Finales (issue #487) — décochée par défaut, même mécanisme que finales_hachures (jamais localStorage).
    "finales_coup_du": True,  # case « Montrer le coup que j'aurais dû jouer », écran de la partie Finales (issue #489) — cochée par défaut, relue à chaque coup d'Alain (jamais localStorage, voir core/game_manager_modes/finales.py).
    "finales_adversaire_varie": True,  # case « Défenses variées de l'adversaire », écran de la partie Finales (issue #487) — cochée par défaut, relue à chaque coup de l'ordinateur (voir core/game_manager_modes/finales.py).
    "finales_montrer_resultat": True,  # case « Montrer le résultat », écran de la partie Finales — positions placées/importées/tirées seulement (issue #518) — cochée par défaut, purement côté écran (jamais relue côté serveur).
    "finales_signaler_erreurs": False,  # case « Signaler mes erreurs », écran de la partie Finales — positions placées/importées/tirées, partie libre seulement (issue #518) — décochée par défaut, relue à chaque coup d'Alain (jamais localStorage, voir core/game_manager_modes/finales.py).
    "finales_enregistrer_parties": False,  # case « Enregistrer mes parties », écran de choix des Finales (issue #528) — décochée par défaut, lue au lancement de chaque partie (jamais pendant une partie en cours, la case vivant sur l'écran de choix).
    "finales_enregistrer_dossier": "",  # dossier choisi par Alain pour l'enregistrement ci-dessus (issue #528) — "" = dossier par défaut (GAMES_DIR/Finales, voir finale_enregistrement.dossier_par_defaut), jamais localStorage.
}


def read_json_with_defaults(path, defaults: dict, on_error=None) -> dict:
    """
    Lit `path` (JSON) et fusionne sur `defaults`.
    Retombe sur `defaults` si le fichier est absent ou invalide ;
    `on_error(exc)`, si fourni, est appelé dans ce cas (ex. pour logger).
    """
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return {**defaults, **data}
        except Exception as exc:
            if on_error:
                on_error(exc)
    return dict(defaults)


def load_config() -> dict:
    """Lit data/config.json avec fallback sur DEFAULT_CONFIG."""
    return read_json_with_defaults(
        CONFIG_FILE, DEFAULT_CONFIG,
        on_error=lambda exc: logger.warning(f"config.json illisible, valeurs par défaut utilisées : {exc}"),
    )


def validated_engine_path(cfg: dict, key: str = "engine_path", default: str = "") -> str:
    """Retourne le path moteur sauvegardé seulement s'il existe sur cette plateforme."""
    p = cfg.get(key, default)
    if p and Path(p).exists():
        return p
    return default


def normalize_player_names(names) -> list:
    """Nettoie une liste brute de noms de joueur (issue #454) : espaces
    superflus retirés, valeurs vides écartées, doublons fusionnés
    (comparaison insensible à la casse et aux espaces — la première
    orthographe rencontrée est conservée)."""
    seen = set()
    cleaned = []
    for n in names or []:
        n = (n or "").strip()
        if not n:
            continue
        key = n.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(n)
    return cleaned


def normalize_favorite_puzzle_themes(raw) -> list:
    """Nettoie la liste des thèmes favoris des problèmes Lichess (issue
    #504) : ne garde que les clés connues de
    puzzle_themes.PUZZLE_THEME_KEYS, sans doublon, dans l'ordre reçu.
    `raw` qui n'est pas une liste (valeur abîmée/absente dans config.json)
    donne une liste vide, jamais une erreur — même esprit que
    normalize_player_names ci-dessus."""
    from nicsoft.modes.lichess.puzzle_themes import PUZZLE_THEME_KEYS
    if not isinstance(raw, list):
        return []
    valid = set(PUZZLE_THEME_KEYS)
    seen = set()
    cleaned = []
    for key in raw:
        if key in valid and key not in seen:
            seen.add(key)
            cleaned.append(key)
    return cleaned


def parse_player_names_input(raw: str) -> list:
    """Découpe le champ Paramètres « Mes noms de joueur » (une chaîne,
    noms séparés par des virgules) en liste normalisée (issue #454)."""
    return normalize_player_names((raw or "").split(","))


def add_player_name(name: str) -> list:
    """Ajoute `name` (ex. pseudo Lichess connu via une partie ou « Tester
    la connexion ») à data/config.json::player_names s'il n'y figure pas
    déjà — comparaison insensible à la casse et aux espaces, jamais de
    doublon, jamais d'appel réseau (issue #454). Retourne la liste à jour,
    déjà enregistrée."""
    name = (name or "").strip()
    cfg = load_config()
    names = list(cfg.get("player_names", []))
    if not name:
        return names
    key = name.lower()
    if any((n or "").strip().lower() == key for n in names):
        return names
    names.append(name)
    save_config({"player_names": names})
    return names


def save_config(data: dict) -> dict:
    """
    Fusionne `data` avec la config existante et l'écrit sur disque.
    Écriture atomique (fichier temporaire + os.replace) pour éviter
    la corruption de config.json en cas de crash pendant l'écriture.

    config.json contient des secrets (jeton Lichess, clé LLM — SEC-012) :
    le temporaire est créé par tempfile.mkstemp(), qui le rend lisible et
    modifiable seulement par son propriétaire DÈS sa création, sans
    dépendre de l'umask (donc sans jamais passer par des droits trop
    larges, même un instant) ; os.replace conserve ces droits sur
    config.json lui-même, qui finit donc toujours à 0600 — y compris un
    config.json préexistant aux droits trop larges, ramené à 0600 dès ce
    prochain enregistrement. Sous Windows, ces droits n'ont pas le même
    sens mais rien ne casse (mkstemp/os.replace fonctionnent normalement).
    """
    merged = {**load_config(), **data}

    # CONFIG_FILE.parent (pas DATA_DIR) : certains tests remplacent
    # seulement CONFIG_FILE (monkeypatch), pas DATA_DIR — le temporaire
    # doit rester dans le même dossier que la destination pour qu'os.replace
    # reste atomique (même système de fichiers).
    config_dir = CONFIG_FILE.parent
    config_dir.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=config_dir, prefix=f".{CONFIG_FILE.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2, ensure_ascii=False)
        os.replace(tmp_name, CONFIG_FILE)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise

    # Résidu d'un ancien temporaire à nom fixe (avant #524, ex. après un
    # plantage) : peut contenir des secrets, ne doit pas survivre à un
    # enregistrement réussi. N'affecte jamais l'enregistrement lui-même,
    # déjà fait au-dessus avec un nom de temporaire propre à cet appel.
    try:
        CONFIG_FILE.with_suffix(".json.tmp").unlink()
    except OSError:
        pass

    return merged


# Clés retirées de DEFAULT_CONFIG avec la suppression de l'assistant IA et de
# la synthèse vocale (issue #532) — encore présentes, avec leur ancienne
# valeur (dont la clé API), chez les utilisateurs qui avaient déjà lancé
# AlChess avant cette version.
_REMOVED_AI_VOICE_KEYS = ("llm_provider", "llm_api_key", "llm_model", "tts_enabled", "tts_rate", "tts_volume")


def purge_ai_voice_settings() -> None:
    """Retire de data/config.json, s'il existe, les réglages de l'assistant
    IA et de la synthèse vocale (dont la clé API) — fonctionnalité
    supprimée en #532. Appelé une fois au démarrage (alchess.py::main).

    Écriture directe (pas via save_config(), qui ne sait que fusionner ou
    écraser une clé, jamais la retirer) : tous les autres réglages, dont le
    jeton Lichess, sont réécrits tels quels. Un fichier absent, illisible ou
    sans aucune de ces clés ne déclenche aucune écriture et ne doit jamais
    empêcher le démarrage.
    """
    if not CONFIG_FILE.exists():
        return
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        logger.warning(f"purge_ai_voice_settings(): config.json illisible, ignoré : {exc}")
        return
    if not isinstance(data, dict) or not any(k in data for k in _REMOVED_AI_VOICE_KEYS):
        return
    for key in _REMOVED_AI_VOICE_KEYS:
        data.pop(key, None)
    try:
        fd, tmp_name = tempfile.mkstemp(dir=CONFIG_FILE.parent, prefix=f".{CONFIG_FILE.name}.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_name, CONFIG_FILE)
    except Exception as exc:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        logger.warning(f"purge_ai_voice_settings(): écriture de config.json échouée, ignorée : {exc}")


def purge_ai_explanation_cache() -> None:
    """Supprime data/explorer_cache.json (cache des explications de
    l'assistant IA, supprimé en #532), s'il existe. Appelé une fois au
    démarrage (alchess.py::main), aux côtés de purge_ai_voice_settings()."""
    try:
        (DATA_DIR / "explorer_cache.json").unlink()
    except OSError:
        pass
