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
from nicsoft.engine.board_utils import pgn_move_number, san_ep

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
    peser dans le score. Depuis l'issue #456, DrillSession._line_weight
    (renommée depuis _fork_weight) applique ce score à une ligne entière
    tirée une fois par passage, plus à un embranchement partagé par
    plusieurs lignes."""
    score = 0.0
    for p in passages:
        missed = 1.0 if p.get("attempts", 1) > 1 else 0.0
        score = decay * missed + (1 - decay) * score
    return score


def _path_to_board_and_pgn(path_uci: list, question: bool = True) -> tuple:
    """Rejoue path_uci depuis le début et retourne (texte_pgn, board_après).
    texte_pgn est la suite de coups en notation anglaise avec numérotation
    PGN — ex. '1.d4 d5 2.c4 c6 3.Nc3 Nf6 4.e3 Bf5 5.Qb3 ?' (question=True,
    position où le coup attendu doit être joué) ou sans le ' ?' final
    (question=False, label d'une ligne entière — voir _line_label)."""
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
    if question:
        parts.append("?")
    return " ".join(parts), board


def _move_no_label(half_moves: int, white_to_move: bool) -> str:
    """Numéro de coup PGN affiché devant une erreur de ligne — '5.' si les
    blancs doivent jouer à cette position, '5...' si ce sont les noirs."""
    n = pgn_move_number(half_moves)
    return f"{n}." if white_to_move else f"{n}..."


def _line_label(ligne: dict) -> str:
    """Libellé compact d'une ligne personnelle dans le bilan condensé —
    sa description (commentaire du 1er coup du PGN) si renseignée, sinon
    la suite de coups elle-même (tronquée), pour distinguer deux lignes
    partageant le même nom de groupe (issue #448). Préfixé par le nom de la
    ligne (champ "titre", issue #517) s'il en a un : "Slave d'échange —
    1.d4 d5 2.c4 c6" — le texte des coups reste affiché même avec un nom,
    le bilan copié servant à faire analyser les erreurs."""
    desc = (ligne.get("desc") or "").strip()
    if desc:
        base = desc
    else:
        moves = ligne.get("line", ligne.get("init", []))
        if not moves:
            base = ligne.get("nom") or ligne.get("source") or "?"
        else:
            text, _board = _path_to_board_and_pgn(moves, question=False)
            base = text if text else (ligne.get("nom") or ligne.get("source") or "?")
            if len(base) > 60:
                base = base[:57] + "…"
    titre = (ligne.get("titre") or "").strip()
    return f"{titre} — {base}" if titre else base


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
                        wrong_ucis: list, line_keys: list,
                        good_ucis: list | None = None) -> None:
        """Enregistre UN passage complet sur une position : le nombre
        d'essais nécessaires = len(wrong_ucis) + 1, et les coups ratés joués
        avant le bon. `line_keys` = lignes encore possibles à ce moment-là
        (partagées en cas de position commune, issue #442). `good_ucis`
        (issue #450) : coups « bons aussi » joués avant le bon — jamais
        comptés dans `attempts`/`wrong_uci`, stockés à part pour le bilan
        « Mes statistiques » (voir line_top_good_moves ci-dessous)."""
        pos = self.data["positions"].setdefault(pos_key, {
            "path_uci": path_uci, "expected_uci": expected_uci, "passages": [],
        })
        pos["expected_uci"] = expected_uci
        if path_uci:
            pos["path_uci"] = path_uci
        pos["passages"].append({
            "attempts": len(wrong_ucis) + 1,
            "wrong_uci": list(wrong_ucis),
            "good_uci": list(good_ucis or []),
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

    def line_ever_played(self, line_key: str) -> bool:
        """Vrai si cette ligne a déjà été terminée au moins une fois
        (`record_line`) — jamais sur un simple abandon (issue #449, même
        notion que le bilan « Mes statistiques », voir #448). Utilisé par
        la case « Jouer en priorité les lignes jamais jouées » : une ligne
        remise à zéro redevient "jamais jouée" (ExerciceStats.reset retire
        son entrée de self.data["lines"])."""
        line = self.data["lines"].get(line_key)
        return bool(line and line.get("played"))

    def line_recent_miss_score(self, line_key: str, decay: float = 0.4) -> float:
        """Score de rate récent (0..1) d'une ligne personnelle, pour le
        tirage pondéré du Drill — la pire des positions encore associées à
        cette ligne (`line_keys` des passages, voir position_key), calculée
        UNIQUEMENT sur les passages où cette ligne était la SEULE possible
        (`line_keys == [line_key]` — une position partagée par plusieurs
        lignes ne fait pas hériter les ratés d'une ligne à l'autre). Un
        passage enregistré avant l'issue #456, quand plusieurs lignes du
        groupe pouvaient encore être en cours à la fois (`line_keys` à
        plusieurs entrées), est ignoré ici : on ne sait plus laquelle était
        réellement jouée, et le compter pour chacune gonflerait leur score
        à tort (voir _line_error_rows ci-dessous, même choix). 0 si la
        ligne n'a aucun passage non ambigu enregistré (jamais jouée, ou
        statistiques remises à zéro) — elle garde alors le poids normal."""
        best = 0.0
        for pos in self.data["positions"].values():
            passages = [p for p in pos.get("passages", []) if p.get("line_keys", []) == [line_key]]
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

    def _line_error_rows(self, line_key: str) -> list:
        """Erreurs agrégées PAR LIGNE (issue #448) — une ligne de résultat
        par (position, mauvais coup), triée de la plus fréquente à la moins
        fréquente. Ne regarde, pour chaque position, que les passages où
        `line_key` était la SEULE ligne possible (`line_keys == [line_key]`
        — une position partagée par plusieurs lignes ne mélange pas leurs
        statistiques respectives). Un passage antérieur à l'issue #456,
        enregistré avec plusieurs lignes encore possibles à la fois, est
        ignoré plutôt que compté pour chacune d'elles : il n'indique plus
        de façon fiable laquelle était réellement en cours, et l'afficher
        sous toutes dupliquerait l'erreur (c'était le bug n°2 de l'issue
        #456) — choix documenté dans docs/contexte/exercices.md."""
        rows = []
        for pos_key, pos in self.data["positions"].items():
            passages = [p for p in pos.get("passages", []) if p.get("line_keys", []) == [line_key]]
            if not passages:
                continue
            wrong_counts: dict = {}
            for p in passages:
                for uci in p.get("wrong_uci", []):
                    wrong_counts[uci] = wrong_counts.get(uci, 0) + 1
            if not wrong_counts:
                continue
            path_uci = pos.get("path_uci", [])
            _path_str, board_after = _path_to_board_and_pgn(path_uci)
            move_no = _move_no_label(len(path_uci), board_after.turn == chess.WHITE)
            try:
                expected_san = san_ep(board_after, chess.Move.from_uci(pos["expected_uci"]))
            except Exception:
                expected_san = pos.get("expected_uci", "?")
            for uci, count in wrong_counts.items():
                try:
                    wrong_san = san_ep(board_after, chess.Move.from_uci(uci))
                except Exception:
                    wrong_san = uci
                rows.append({
                    "pos_key":      pos_key,
                    "move_no":      move_no,
                    "expected_san": expected_san,
                    "wrong_san":    wrong_san,
                    "count":        count,
                    "fen":          board_after.fen(),
                    "path_uci":     path_uci,
                })
        rows.sort(key=lambda r: -r["count"])
        return rows

    def line_top_errors(self, line_key: str, limit: int = 5) -> tuple:
        """Les `limit` erreurs les plus fréquentes de cette ligne (issue
        #448), et le nombre total d'erreurs toutes confondues (pour trier
        les lignes entre elles, voir build_report) — (top_errors, total)."""
        rows = self._line_error_rows(line_key)
        total = sum(r["count"] for r in rows)
        return rows[:limit], total

    def _line_good_rows(self, line_key: str) -> list:
        """« Bons coups aussi » agrégés PAR LIGNE (issue #450) — même
        principe que `_line_error_rows`, mais pour les coups sous le seuil
        Stockfish (`BON_COUP_AUSSI_SEUIL_PIONS` de exercices.py), jamais
        mélangés aux vraies erreurs : une ligne de résultat par (position,
        coup joué), triée de la plus fréquente à la moins fréquente."""
        rows = []
        for pos_key, pos in self.data["positions"].items():
            passages = [p for p in pos.get("passages", []) if p.get("line_keys", []) == [line_key]]
            if not passages:
                continue
            good_counts: dict = {}
            for p in passages:
                for uci in p.get("good_uci", []):
                    good_counts[uci] = good_counts.get(uci, 0) + 1
            if not good_counts:
                continue
            path_uci = pos.get("path_uci", [])
            _path_str, board_after = _path_to_board_and_pgn(path_uci)
            move_no = _move_no_label(len(path_uci), board_after.turn == chess.WHITE)
            try:
                expected_san = san_ep(board_after, chess.Move.from_uci(pos["expected_uci"]))
            except Exception:
                expected_san = pos.get("expected_uci", "?")
            for uci, count in good_counts.items():
                try:
                    played_san = san_ep(board_after, chess.Move.from_uci(uci))
                except Exception:
                    played_san = uci
                rows.append({
                    "pos_key":      pos_key,
                    "move_no":      move_no,
                    "expected_san": expected_san,
                    "played_san":   played_san,
                    "count":        count,
                    "fen":          board_after.fen(),
                    "path_uci":     path_uci,
                })
        rows.sort(key=lambda r: -r["count"])
        return rows

    def line_top_good_moves(self, line_key: str, limit: int = 5) -> tuple:
        """Les `limit` « bons coups aussi » les plus fréquents de cette
        ligne (issue #450) et le nombre total — même forme que
        `line_top_errors`, affichés À PART (jamais mélangés aux erreurs)."""
        rows = self._line_good_rows(line_key)
        total = sum(r["count"] for r in rows)
        return rows[:limit], total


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


def _fmt_wrong(san: str, count: int, locale: str) -> str:
    if count > 1:
        return _t("exercices.bilan.mauvais_coup_fois", locale, san=san, count=count)
    return san


def _fmt_good(san: str, count: int, locale: str) -> str:
    if count > 1:
        return _t("exercices.bilan.coup_fois", locale, san=san, count=count)
    return san


def _line_reports(exstats: "ExerciceStats", lignes: list, locale: str) -> list:
    """Entrées condensées PAR LIGNE (issue #448) pour un groupe — triées de
    la plus ratée à la moins ratée (nombre total d'erreurs, toutes
    confondues, pas seulement le top 5 affiché). Une ligne jamais terminée
    (abandonnée avant la fin, ou jamais jouée) n'apparaît pas du tout —
    aucune trace, voir ExerciceSession._finalize_line_stats."""
    reports = []
    for ligne in lignes:
        key = ligne.get("source")
        if not key:
            continue
        summary = exstats.line_summary(key)
        if not summary:
            continue
        top_errors, total_wrong = exstats.line_top_errors(key)
        top_goods, _total_good = exstats.line_top_good_moves(key)
        reports.append({
            "source":      key,
            "label":       _line_label(ligne),
            "played":      summary["played"],
            "flawless":    summary["flawless"],
            "top_errors":  top_errors,
            "top_goods":   top_goods,
            "_total_wrong": total_wrong,
        })
    reports.sort(key=lambda l: (-l["_total_wrong"], l["flawless"] / l["played"]))
    for l in reports:
        del l["_total_wrong"]
    return reports


def _drill_session_lines(mes_lignes: list, drill_line_points: list) -> list:
    """Détail par ligne de la dernière séance de Drill (issue #542), pour le
    texte copiable UNIQUEMENT — regroupe `drill_line_points` (voir
    nicsoft.core.game_manager_modes.exercices.get_drill_line_points, points
    {"key", "flawless"} dans l'ordre réel de la séance) par clé "source",
    dans l'ordre de 1re apparition de chaque ligne. Un point dont la clé ne
    correspond à aucune ligne de `mes_lignes` (ligne supprimée depuis, ou
    groupe filtré — voir build_report) est ignoré, comme une ligne de
    `mes_lignes` qui n'a aucun point (jamais jouée dans CETTE séance) :
    seules les lignes réellement jouées dans la séance ET présentes dans
    `mes_lignes` apparaissent. Lignes ratées au moins une fois en premier
    (tri stable : ordre de 1re apparition conservé au sein de chaque
    sous-groupe)."""
    ligne_by_key = {l["source"]: l for l in mes_lignes if l.get("source")}
    order: list[str] = []
    passages_by_key: dict[str, list[bool]] = {}
    for p in drill_line_points:
        key = p.get("key")
        if not key or key not in ligne_by_key:
            continue
        if key not in passages_by_key:
            passages_by_key[key] = []
            order.append(key)
        passages_by_key[key].append(bool(p.get("flawless")))

    result = []
    for key in order:
        passages = passages_by_key[key]
        missed = [i + 1 for i, ok in enumerate(passages) if not ok]
        result.append({
            "key":     key,
            "label":   _line_label(ligne_by_key[key]),
            "played":  len(passages),
            "missed":  missed,
        })
    result.sort(key=lambda l: 0 if l["missed"] else 1)
    return result


def build_report(exstats: "ExerciceStats", mes_lignes: list, locale: str = "fr",
                  drill_line_points: list | None = None) -> dict:
    """Construit les données structurées du bilan (« Mes statistiques »)
    et le texte brut prêt à copier (issue #448 — condensé PAR LIGNE,
    remplace l'ancien affichage par position de l'issue #442), dans la
    locale demandée.

    `drill_line_points` (issue #542, optionnel) : détail par ligne de la
    séance de Drill encore en mémoire (voir get_drill_line_points), pour la
    seule partie « Dernière séance de Drill » du texte copiable — n'affecte
    jamais "groups" ci-dessous (inchangé)."""
    groups: dict = {}
    for ligne in mes_lignes:
        nom = ligne.get("nom") or "?"
        groups.setdefault(nom, []).append(ligne)

    group_reports = []
    for nom, lignes in groups.items():
        keys = [l.get("source") for l in lignes if l.get("source")]
        summary = exstats.group_summary(keys)
        if summary["played"] == 0:
            continue
        lines_report = _line_reports(exstats, lignes, locale)
        group_reports.append({"nom": nom, "line_keys": keys, "lines": lines_report, **summary})
    group_reports.sort(key=lambda g: g["nom"].lower())

    drill_lines = _drill_session_lines(mes_lignes, drill_line_points or [])
    text = _render_clipboard_text(exstats.data.get("reset_at"), group_reports, locale, drill_lines)
    return {
        "reset_at":       exstats.data.get("reset_at"),
        "groups":         group_reports,
        "clipboard_text": text,
    }


def _render_clipboard_text(reset_at, group_reports: list, locale: str, drill_lines: list | None = None) -> str:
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
        for l in g["lines"]:
            lines.append(_t(
                "exercices.bilan.ligne_detail", locale,
                label=l["label"], flawless=l["flawless"], played=l["played"],
            ))
            for e in l["top_errors"]:
                mauvais = _fmt_wrong(e["wrong_san"], e["count"], locale)
                lines.append(_t(
                    "exercices.bilan.ligne_erreur", locale,
                    move_no=e["move_no"], attendu=e["expected_san"], mauvais=mauvais,
                ))
            # « Bons coups aussi » (issue #450) — affichés à part, de façon
            # discrète, jamais mélangés aux erreurs ci-dessus.
            for g in l.get("top_goods", []):
                joue = _fmt_good(g["played_san"], g["count"], locale)
                lines.append(_t(
                    "exercices.bilan.ligne_bon_coup_aussi", locale,
                    move_no=g["move_no"], attendu=g["expected_san"], joue=joue,
                ))
    # Issue #542 : détail par ligne de la dernière séance de Drill encore en
    # mémoire — absente si aucune séance en mémoire, ou si aucune de ses
    # lignes n'appartient au groupe copié (voir _drill_session_lines) ;
    # n'affecte jamais la section ci-dessus.
    if drill_lines:
        lines.append("")
        lines.append(_t("exercices.bilan.section_drill", locale))
        for l in drill_lines:
            if l["missed"]:
                nums = ", ".join(str(n) for n in l["missed"])
                lines.append(_t(
                    "exercices.bilan.drill_ligne_ratee", locale,
                    label=l["label"], played=l["played"], nums=nums,
                ))
            else:
                lines.append(_t(
                    "exercices.bilan.drill_ligne_ok", locale,
                    label=l["label"], played=l["played"],
                ))
    return "\n".join(lines)
