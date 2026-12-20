"""
nicsoft/modes/exercices/stats.py — NicLink
Statistiques d'entraînement sur les lignes personnelles (Drill et ligne
seule) : essais par position, lignes jouées, temps moyen — issue #442.

Persisté dans data/mes_lignes_stats.json, à côté de mes_lignes.json. Un
fichier absent ou abîmé ne doit jamais empêcher de jouer : load_stats()
repart alors de zéro et se contente de journaliser l'incident.

Ne concerne QUE les lignes personnelles et les Drills (ouvertures du
catalogue Polyglot exclues) — reconnues par la présence du champ "source"
("drill" pour un Drill, nom du fichier PGN pour une ligne seule).
"""

import json
import logging
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

import chess

from nicsoft.config import DATA_DIR
from nicsoft.engine.board_utils import san_ep

logger = logging.getLogger("NL exercices.stats")

STATS_JSON = DATA_DIR / "mes_lignes_stats.json"

I18N_DIR = Path(__file__).resolve().parents[2] / "web" / "static" / "i18n"

# Un passage dont la durée dépasse ce seuil (3x la médiane des passages déjà
# enregistrés pour cette ligne/ce groupe, avec un plancher de 60s pour ne
# pas écarter les lignes courtes à la première séance) est jugé anormal —
# pause, fenêtre en arrière-plan, attente du plateau... — et exclu du temps
# MOYEN affiché. Il reste dans l'historique brut : rien n'est jamais retiré
# des données enregistrées, seulement de la moyenne calculée à l'affichage.
_OUTLIER_FACTOR = 3
_OUTLIER_FLOOR_SEC = 60.0


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _default_data() -> dict:
    return {"reset_at": None, "positions": {}, "lines": {}}


def load_stats() -> dict:
    """Charge les statistiques. Fichier absent ou abîmé → on repart de zéro
    (jamais d'exception propagée : ne doit jamais empêcher de jouer)."""
    if not STATS_JSON.exists():
        return _default_data()
    try:
        data = json.loads(STATS_JSON.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("format inattendu (pas un objet JSON)")
        data.setdefault("reset_at", None)
        data.setdefault("positions", {})
        data.setdefault("lines", {})
        return data
    except Exception as e:
        logger.warning(f"load_stats : fichier de statistiques abîmé ({STATS_JSON}), reprise à zéro : {e}")
        return _default_data()


def save_stats(data: dict) -> None:
    """Écriture atomique (fichier temporaire + rename) — un crash en cours
    d'écriture ne doit jamais laisser un fichier à moitié écrit."""
    try:
        STATS_JSON.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATS_JSON.with_suffix(STATS_JSON.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(STATS_JSON)
    except Exception as e:
        logger.warning(f"save_stats : écriture échouée ({STATS_JSON}) : {e}")


def position_key(board: chess.Board) -> str:
    """Clé stable d'une position, indépendante de la ligne qui y mène —
    une erreur sur une position partagée par plusieurs lignes compte pour
    toutes les lignes encore possibles à ce moment-là (issue #442)."""
    return f"{board.board_fen()}_{'w' if board.turn == chess.WHITE else 'b'}"


def _average_duration(durations: list) -> float | None:
    """Moyenne des durées en excluant les passages anormalement longs (voir
    _OUTLIER_FACTOR ci-dessus) — règle choisie pour qu'une pause (bouton
    pause, fenêtre en arrière-plan, attente du plateau) ne gonfle pas le
    temps moyen affiché, sans avoir à instrumenter chaque pause possible."""
    if not durations:
        return None
    if len(durations) == 1:
        return durations[0]
    median = statistics.median(durations)
    threshold = max(median * _OUTLIER_FACTOR, _OUTLIER_FLOOR_SEC)
    filtered = [d for d in durations if d <= threshold]
    if not filtered:
        filtered = durations
    return statistics.mean(filtered)


def _ema_miss_rate(passages: list, decay: float) -> float:
    """Moyenne mobile (0 = toujours réussi récemment, 1 = toujours raté
    récemment) sur des passages triés du plus ancien au plus récent (ordre
    d'enregistrement de record_passage) — réservée au tirage pondéré du
    Drill (DrillSession._fork_weight, issue #443). Un passage réussi
    plusieurs fois de suite fait redescendre le score progressivement
    plutôt que d'un coup, et un très vieux passage raté finit par ne plus
    peser dans le score."""
    score = 0.0
    for p in passages:
        missed = 1.0 if p.get("attempts", 1) > 1 else 0.0
        score = decay * missed + (1 - decay) * score
    return score


def _path_to_board_and_pgn(path_uci: list) -> tuple:
    """Rejoue path_uci depuis le début et retourne (texte_pgn, board_après).
    texte_pgn est la suite de coups en notation anglaise avec numérotation
    PGN, terminée par ' ?' (position où le coup attendu doit être joué) —
    ex. '1.d4 d5 2.c4 c6 3.Nc3 Nf6 4.e3 Bf5 5.Qb3 ?'."""
    board = chess.Board()
    parts = []
    for uci in path_uci or []:
        try:
            move = chess.Move.from_uci(uci)
        except Exception:
            break
        if move not in board.legal_moves:
            break
        if board.turn == chess.WHITE:
            parts.append(f"{board.fullmove_number}.{san_ep(board, move)}")
        else:
            parts.append(san_ep(board, move))
        board.push(move)
    parts.append("?")
    return " ".join(parts), board


class ExerciceStats:
    """Enveloppe le dict JSON persisté + les opérations de lecture/écriture."""

    def __init__(self, data: dict | None = None):
        self.data = data if data is not None else load_stats()

    @classmethod
    def load(cls) -> "ExerciceStats":
        return cls(load_stats())

    def save(self) -> None:
        save_stats(self.data)

    # ── Enregistrement pendant une séance ───────────────────────────────────

    def record_passage(self, pos_key: str, path_uci: list, expected_uci: str,
                        wrong_ucis: list, line_keys: list) -> None:
        """Enregistre UN passage complet sur une position : le nombre
        d'essais nécessaires = len(wrong_ucis) + 1, et les coups ratés joués
        avant le bon. `line_keys` = lignes encore possibles à ce moment-là
        (partagées en cas de position commune, issue #442)."""
        pos = self.data["positions"].setdefault(pos_key, {
            "path_uci": path_uci, "expected_uci": expected_uci, "passages": [],
        })
        pos["expected_uci"] = expected_uci
        if path_uci:
            pos["path_uci"] = path_uci
        pos["passages"].append({
            "attempts": len(wrong_ucis) + 1,
            "wrong_uci": list(wrong_ucis),
            "line_keys": list(line_keys),
            "ts": _now_iso(),
        })
        self.save()

    def record_line(self, line_key: str, nom: str, flawless: bool, duration_sec) -> None:
        """Enregistre une ligne personnelle jouée jusqu'au bout — une ligne
        abandonnée en cours (retour menu, choix d'une autre ligne) n'appelle
        jamais cette méthode, donc ne compte jamais ici (issue #442)."""
        line = self.data["lines"].setdefault(line_key, {
            "nom": nom, "played": 0, "flawless": 0, "durations_sec": [], "last_played": None,
        })
        line["nom"] = nom or line.get("nom", "")
        line["played"] += 1
        if flawless:
            line["flawless"] += 1
        if duration_sec is not None and duration_sec > 0:
            line["durations_sec"].append(round(duration_sec, 1))
        line["last_played"] = _now_iso()
        self.save()

    # ── Remise à zéro ────────────────────────────────────────────────────────

    def reset(self, line_keys) -> None:
        """Remise à zéro totale (line_keys=None, met aussi à jour la date
        globale de remise à zéro) ou d'un sous-ensemble de lignes/groupe
        (line_keys = ensemble de clés de ligne — ne retire une position que
        si TOUTES les lignes encore possibles lors de chacun de ses passages
        appartiennent à ce sous-ensemble ; la date globale `reset_at` n'est
        alors PAS modifiée, une remise à zéro partielle ne redéfinissant pas
        la période couverte par les autres groupes)."""
        if line_keys is None:
            self.data = _default_data()
            self.data["reset_at"] = _now_iso()
            self.save()
            return
        keys = set(line_keys)
        for key in list(keys):
            self.data["lines"].pop(key, None)
        for pos_key, pos in list(self.data["positions"].items()):
            kept = [p for p in pos["passages"] if not set(p.get("line_keys", [])) <= keys]
            if kept:
                pos["passages"] = kept
            else:
                del self.data["positions"][pos_key]
        self.save()

    # ── Pondération Drill « lignes ratées en priorité » (issue #443) ───────────

    def line_recent_miss_score(self, line_key: str, decay: float = 0.4) -> float:
        """Score de rate récent (0..1) d'une ligne personnelle, pour le
        tirage pondéré du Drill — la pire des positions encore associées à
        cette ligne (`line_keys` des passages, voir position_key), calculée
        UNIQUEMENT sur les passages où cette ligne était possible (une
        position partagée par plusieurs lignes ne fait pas hériter les
        ratés d'une ligne à l'autre). 0 si la ligne n'a aucun passage
        enregistré (jamais jouée, ou statistiques remises à zéro) — elle
        garde alors le poids normal."""
        best = 0.0
        for pos in self.data["positions"].values():
            passages = [p for p in pos.get("passages", []) if line_key in p.get("line_keys", [])]
            if not passages:
                continue
            score = _ema_miss_rate(passages, decay)
            if score > best:
                best = score
        return best

    # ── Rapport ──────────────────────────────────────────────────────────────

    def group_summary(self, line_keys: list) -> dict:
        played = flawless = 0
        durations = []
        last_played = None
        for key in line_keys:
            line = self.data["lines"].get(key)
            if not line:
                continue
            played += line["played"]
            flawless += line["flawless"]
            durations.extend(line.get("durations_sec", []))
            if line.get("last_played") and (last_played is None or line["last_played"] > last_played):
                last_played = line["last_played"]
        return {
            "played": played, "flawless": flawless,
            "avg_duration_sec": _average_duration(durations),
            "last_played": last_played,
        }

    def line_summary(self, line_key: str) -> dict | None:
        line = self.data["lines"].get(line_key)
        if not line or not line.get("played"):
            return None
        return {
            "played": line["played"],
            "flawless": line["flawless"],
            "avg_duration_sec": _average_duration(line.get("durations_sec", [])),
            "last_played": line.get("last_played"),
        }

    def weakpoints(self, limit: int = 50) -> list:
        """Positions triées de la plus ratée à la moins ratée — une position
        jamais ratée (0 mauvais coup sur tous les passages) n'apparaît pas."""
        result = []
        for pos_key, pos in self.data["positions"].items():
            passages = pos.get("passages", [])
            total_wrong = sum(len(p.get("wrong_uci", [])) for p in passages)
            if total_wrong == 0:
                continue
            first_try  = sum(1 for p in passages if p.get("attempts") == 1)
            second_try = sum(1 for p in passages if p.get("attempts") == 2)
            third_plus = sum(1 for p in passages if p.get("attempts", 0) >= 3)
            wrong_counts: dict = {}
            line_keys: set = set()
            for p in passages:
                for uci in p.get("wrong_uci", []):
                    wrong_counts[uci] = wrong_counts.get(uci, 0) + 1
                line_keys.update(p.get("line_keys", []))
            path_str, board_after = _path_to_board_and_pgn(pos.get("path_uci", []))
            try:
                expected_san = san_ep(board_after, chess.Move.from_uci(pos["expected_uci"]))
            except Exception:
                expected_san = pos.get("expected_uci", "?")
            wrong_moves = []
            for uci, count in sorted(wrong_counts.items(), key=lambda kv: -kv[1]):
                try:
                    san = san_ep(board_after, chess.Move.from_uci(uci))
                except Exception:
                    san = uci
                wrong_moves.append({"san": san, "count": count})
            result.append({
                "pos_key":      pos_key,
                "fen":          board_after.fen(),
                "path_uci":     pos.get("path_uci", []),
                "path":         path_str,
                "expected_san": expected_san,
                "wrong_moves":  wrong_moves,
                "line_keys":    sorted(line_keys),
                "total_wrong":  total_wrong,
                "passages":     len(passages),
                "first_try":    first_try,
                "second_try":   second_try,
                "third_plus":   third_plus,
            })
        result.sort(key=lambda r: (-r["total_wrong"], -r["passages"]))
        return result[:limit]


def lignes_summary_map(mes_lignes: list, exstats: "ExerciceStats" = None) -> dict:
    """Map {source: résumé} pour les cartes de l'onglet ★ Mes lignes — ne
    contient que les lignes déjà jouées au moins une fois."""
    exstats = exstats or ExerciceStats.load()
    out = {}
    for ligne in mes_lignes:
        source = ligne.get("source")
        if not source:
            continue
        summary = exstats.line_summary(source)
        if summary:
            out[source] = summary
    return out


# ── Texte du bilan copiable — i18n lu directement depuis les fichiers JSON ──
# (jamais de texte français codé en dur ici : la clé est résolue dans la
# locale demandée depuis les mêmes fichiers que le reste de l'interface,
# nicsoft/web/static/i18n/<locale>.json — une seule source de vérité).

_i18n_cache: dict = {}


def _load_locale(locale: str) -> dict:
    if locale not in _i18n_cache:
        path = I18N_DIR / f"{locale}.json"
        try:
            _i18n_cache[locale] = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning(f"_load_locale : lecture de {path} échouée : {e}")
            _i18n_cache[locale] = {}
    return _i18n_cache[locale]


def _t(key: str, locale: str = "fr", **vars) -> str:
    data = _load_locale(locale)
    text = data.get(key, key)
    for k, v in vars.items():
        text = text.replace(f"{{{k}}}", str(v))
    return text


def _fmt_date(iso: str | None, locale: str) -> str:
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(iso)
        return dt.strftime("%Y-%m-%d %H:%M")
    except Exception:
        return iso


def _fmt_duration(sec, locale: str) -> str:
    if sec is None:
        return _t("exercices.bilan.duree_aucune", locale)
    total = int(round(sec))
    m, s = divmod(total, 60)
    if m:
        return _t("exercices.bilan.duree_min_sec", locale, m=m, s=f"{s:02d}")
    return _t("exercices.bilan.duree_sec", locale, s=s)


def build_report(exstats: "ExerciceStats", mes_lignes: list, locale: str = "fr") -> dict:
    """Construit les données structurées du bilan (« Mes points faibles »)
    et le texte brut prêt à copier (issue #442), dans la locale demandée."""
    groups: dict = {}
    for ligne in mes_lignes:
        nom = ligne.get("nom") or "?"
        groups.setdefault(nom, []).append(ligne.get("source"))

    group_reports = []
    for nom, sources in groups.items():
        keys = [s for s in sources if s]
        summary = exstats.group_summary(keys)
        if summary["played"] == 0:
            continue
        group_reports.append({"nom": nom, "line_keys": keys, **summary})
    group_reports.sort(key=lambda g: g["nom"].lower())

    weakpoints = exstats.weakpoints()

    text = _render_clipboard_text(exstats.data.get("reset_at"), group_reports, weakpoints, locale)
    return {
        "reset_at":       exstats.data.get("reset_at"),
        "groups":         group_reports,
        "weakpoints":     weakpoints,
        "clipboard_text": text,
    }


def _render_clipboard_text(reset_at, group_reports: list, weakpoints: list, locale: str) -> str:
    now = _now_iso()
    lines = [_t("exercices.bilan.titre", locale)]
    if reset_at:
        lines.append(_t("exercices.bilan.periode", locale,
                         debut=_fmt_date(reset_at, locale), fin=_fmt_date(now, locale)))
    else:
        lines.append(_t("exercices.bilan.periode_jamais", locale, fin=_fmt_date(now, locale)))
    lines.append("")
    lines.append(_t("exercices.bilan.section_lignes", locale))
    if not group_reports:
        lines.append(_t("exercices.bilan.aucune_ligne", locale))
    for g in group_reports:
        lines.append(_t(
            "exercices.bilan.ligne_groupe", locale,
            nom=g["nom"], played=g["played"], flawless=g["flawless"],
            duree=_fmt_duration(g["avg_duration_sec"], locale),
        ))
    lines.append("")
    lines.append(_t("exercices.bilan.section_points_faibles", locale))
    if not weakpoints:
        lines.append(_t("exercices.bilan.aucune_erreur", locale))
    for w in weakpoints:
        mauvais = ", ".join(
            _t("exercices.bilan.mauvais_coup_fois", locale, san=m["san"], count=m["count"])
            if m["count"] > 1 else m["san"]
            for m in w["wrong_moves"]
        )
        lines.append(_t(
            "exercices.bilan.position_ligne", locale,
            path=w["path"], attendu=w["expected_san"], mauvais=mauvais,
            e1=w["first_try"], e2=w["second_try"], e3=w["third_plus"],
        ))
    return "\n".join(lines)
