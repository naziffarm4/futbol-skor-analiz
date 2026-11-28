"""4 lig için ücretsiz, açık kimlikli oyuncu sezon istatistikleri ve kadro kalitesi adaptörü."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import unicodedata
from collections.abc import Collection, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import httpx

from engine.config import PROJECT_ROOT, LeagueId, get_current_season, get_season_start_year
from engine.scrapers.base import normalize_team_name
from engine.scrapers.sources import make_source_diagnostic
from engine.scrapers.sources.espn import ESPN_LEAGUE_SLUGS
from engine.scrapers.sources.understat import FOTMOB_XG_ROUTES, UNDERSTAT_LEAGUE_SLUGS

logger = logging.getLogger(__name__)

PLAYER_STATS_USER_AGENT = "FutbolSkorAnaliz/1.0 (+https://github.com/naziffarm4/futbol)"
DEFAULT_PLAYER_CACHE_DIR = PROJECT_ROOT / "engine" / "data" / "api_cache"
DEFAULT_PLAYER_CACHE_TTL = 21600.0

FPL_BOOTSTRAP_URL = "https://fantasy.premierleague.com/api/bootstrap-static/"

FPL_SOURCE_NAME = "FPL-PlayerStats"
FOTMOB_PLAYER_SOURCE_NAME = "FotMob-PlayerStats"
UNDERSTAT_PLAYER_SOURCE_NAME = "Understat-PlayerStats"
ESPN_PLAYER_SOURCE_NAME = "ESPN-PlayerStats"

ROLE_STAR = "Yıldız / As"
ROLE_STARTER = "İlk 11"
ROLE_ROTATION = "Rotasyon"
ROLE_BENCH = "Yedek"

_PLAYERS_DATA_RE = re.compile(
    r"playersData\s*=\s*JSON\.parse\(\s*'([^']+)'\s*\)",
    re.DOTALL,
)
_HEX_ESCAPE_RE = re.compile(r"\\x([0-9a-fA-F]{2})")
_NEXT_DATA_RE = re.compile(
    r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>',
    re.DOTALL,
)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_CHAR_MAP = str.maketrans(
    {
        "ç": "c",
        "Ç": "c",
        "ğ": "g",
        "Ğ": "g",
        "ı": "i",
        "İ": "i",
        "I": "i",
        "ö": "o",
        "Ö": "o",
        "ş": "s",
        "Ş": "s",
        "ü": "u",
        "Ü": "u",
        "ß": "ss",
        "æ": "ae",
        "Æ": "ae",
        "œ": "oe",
        "Œ": "oe",
        "ø": "o",
        "Ø": "o",
        "ł": "l",
        "Ł": "l",
        "đ": "d",
        "Đ": "d",
        "ă": "a",
        "Ă": "a",
        "ș": "s",
        "Ș": "s",
        "ț": "t",
        "Ț": "t",
    }
)


def _fold_name(text: str) -> str:
    translated = normalize_team_name(text).translate(_CHAR_MAP)
    decomposed = unicodedata.normalize("NFKD", translated)
    no_marks = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = _NON_ALNUM_RE.sub(" ", no_marks.lower()).strip()
    return " ".join(cleaned.split())


def _names_match(name_a: str, name_b: str) -> bool:
    fa = _fold_name(name_a)
    fb = _fold_name(name_b)
    if not fa or not fb:
        return False
    if fa == fb or SequenceMatcher(None, fa, fb).ratio() >= 0.82:
        return True
    toks_a, toks_b = fa.split(), fb.split()
    set_a, set_b = set(toks_a), set(toks_b)
    if len(toks_a) == 1 and len(toks_a[0]) >= 4 and toks_a[0] in set_b:
        return True
    if len(toks_b) == 1 and len(toks_b[0]) >= 4 and toks_b[0] in set_a:
        return True
    if len(set_a) >= 2 and set_a.issubset(set_b):
        return True
    if len(set_b) >= 2 and set_b.issubset(set_a):
        return True
    if len(toks_a[-1]) >= 3 and toks_a[-1] == toks_b[-1] and toks_a[0][0] == toks_b[0][0]:
        return True
    return False


@dataclass(frozen=True, slots=True)
class PlayerSeasonStats:
    player_name: str
    team_name: str
    position: str | None
    minutes: int
    appearances: int
    goals: int
    assists: int
    xg: float | None
    rating: float | None
    minute_share: float
    goal_contribution_share: float
    importance_score: float
    role_label: str
    aliases: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class PlayerStatsLeagueData:
    league_id: LeagueId
    players: list[PlayerSeasonStats] = field(default_factory=list)
    source_name: str = "PlayerStats"


@dataclass(slots=True)
class _RawPlayerRow:
    player_name: str
    team_name: str
    position: str | None
    minutes: int
    appearances: int
    goals: int
    assists: int
    xg: float | None = None
    rating: float | None = None
    sub_ins: int = 0
    aliases: tuple[str, ...] = ()


def compute_player_importance(
    minute_share: float,
    goal_contribution_share: float,
    appearances: int = 0,
    rating: float | None = None,
) -> tuple[float, str]:
    """Dakika payı ve gol/asist katkısından [0.10, 1.00] önem skoru ve Türkçe rol etiketi üretir."""
    m_share = min(1.0, max(0.0, float(minute_share)))
    g_share = min(1.0, max(0.0, float(goal_contribution_share)))
    r_bonus = (
        min(0.04, max(-0.02, (float(rating) - 6.80) * 0.04))
        if rating is not None and rating > 0.0
        else 0.0
    )

    if m_share < 0.15 and g_share < 0.10:
        app_nudge = 0.01 if appearances > 0 else 0.0
        raw = 0.10 + 0.10 * (m_share / 0.15) + 0.04 * (g_share / 0.10) + app_nudge
        score = round(min(0.25, max(0.10, raw)), 4)
        return score, ROLE_BENCH

    if m_share >= 0.65 or g_share >= 0.20:
        m_prog = max(0.0, (m_share - 0.65) / 0.35)
        g_prog = min(1.0, g_share / 0.35)
        raw = 0.80 + 0.11 * m_prog + 0.09 * g_prog + max(0.0, r_bonus)
        score = round(min(1.0, max(0.80, raw)), 4)
        role = (
            ROLE_STAR
            if (score >= 0.88 or g_share >= 0.20 or m_share >= 0.80)
            else ROLE_STARTER
        )
        return score, role

    m_norm = min(1.0, max(0.0, (m_share - 0.15) / 0.50))
    g_norm = min(1.0, g_share / 0.20)
    raw = 0.30 + 0.38 * m_norm + 0.10 * g_norm + r_bonus
    score = round(min(0.78, max(0.30, raw)), 4)
    role = ROLE_STARTER if m_share >= 0.45 else ROLE_ROTATION
    return score, role


def compute_squad_quality_score(
    players: Sequence[PlayerSeasonStats],
    injured_names: Collection[str] = frozenset(),
) -> float:
    """Sakat olmayan sağlam ilk 11 çekirdeğinin istikrar, üretim ve reytinginden 0-100 puan hesaplar."""
    if not players:
        return 0.0

    healthy = [
        p
        for p in players
        if not any(
            _names_match(p.player_name, inj_n)
            or any(_names_match(al, inj_n) for al in p.aliases)
            for inj_n in injured_names
        )
    ]
    if not healthy:
        return 25.0

    core = sorted(
        healthy,
        key=lambda p: (p.minutes, p.importance_score, p.goals + p.assists),
        reverse=True,
    )[:11]

    denom = max(1, len(core))
    avg_min_share = sum(p.minute_share for p in core) / denom
    stability = min(1.0, max(0.0, avg_min_share / 0.82))

    est_matches = max(
        1.0,
        max((p.minutes for p in players), default=90) / 90.0,
        float(max((p.appearances for p in players), default=1)),
    )
    core_gpg = sum(max(0, p.goals) for p in core) / est_matches
    has_xg = any(p.xg is not None for p in core)
    if has_xg:
        core_xg_pg = sum(max(0.0, p.xg or 0.0) for p in core) / est_matches
        eff_gpg = 0.60 * core_gpg + 0.40 * core_xg_pg
    else:
        eff_gpg = core_gpg
    productivity = min(1.0, max(0.0, eff_gpg / 2.20))

    rated = [p.rating for p in core if p.rating is not None and p.rating > 0.0]
    if rated:
        avg_rating = sum(rated) / len(rated)
        rating_norm = min(1.0, max(0.0, (avg_rating - 6.0) / 1.6))
    else:
        rating_norm = min(1.0, max(0.0, sum(p.importance_score for p in core) / denom))

    score = 25.0 + 70.0 * (0.35 * stability + 0.35 * productivity + 0.30 * rating_norm)
    return round(min(100.0, max(0.0, score)), 2)


def _finalize_league_players(raw_rows: Sequence[_RawPlayerRow]) -> list[PlayerSeasonStats]:
    by_team: dict[str, list[_RawPlayerRow]] = {}
    for row in raw_rows:
        t_clean = normalize_team_name(row.team_name)
        if not t_clean or not row.player_name.strip():
            continue
        by_team.setdefault(t_clean, []).append(row)

    out: list[PlayerSeasonStats] = []
    for team_name, t_rows in by_team.items():
        max_mins = max((r.minutes for r in t_rows), default=0)
        max_apps = max((r.appearances for r in t_rows), default=0)
        denom_minutes = max(max_mins, max_apps * 90, 90)
        team_total_goals = sum(max(0, r.goals) for r in t_rows)

        for r in t_rows:
            if r.minutes > 0:
                eff_minutes = r.minutes
            elif r.appearances > 0:
                starts = max(0, r.appearances - max(0, r.sub_ins))
                eff_minutes = starts * 82 + max(0, r.sub_ins) * 22
            else:
                eff_minutes = 0

            min_share = round(min(1.0, max(0.0, eff_minutes / denom_minutes)), 4)
            goal_share = round(
                min(
                    1.0,
                    max(
                        0.0,
                        (max(0, r.goals) + 0.7 * max(0, r.assists)) / max(team_total_goals, 1),
                    ),
                ),
                4,
            )
            imp_score, role_lbl = compute_player_importance(
                min_share,
                goal_share,
                appearances=r.appearances,
                rating=r.rating,
            )
            out.append(
                PlayerSeasonStats(
                    player_name=r.player_name.strip(),
                    team_name=team_name,
                    position=r.position,
                    minutes=max(0, eff_minutes),
                    appearances=max(0, r.appearances),
                    goals=max(0, r.goals),
                    assists=max(0, r.assists),
                    xg=round(r.xg, 3) if r.xg is not None else None,
                    rating=round(r.rating, 2) if r.rating is not None else None,
                    minute_share=min_share,
                    goal_contribution_share=goal_share,
                    importance_score=imp_score,
                    role_label=role_lbl,
                    aliases=r.aliases,
                )
            )
    return out


_FPL_POS_MAP: dict[int, str] = {1: "GK", 2: "DEF", 3: "MID", 4: "FW"}


def parse_fpl_bootstrap_players(payload: dict[str, Any]) -> list[PlayerSeasonStats]:
    """Resmi FPL bootstrap-static JSON yanıtından Premier League oyuncu istatistiklerini ayrıştırır."""
    teams_raw = payload.get("teams")
    elements = payload.get("elements")
    if not isinstance(teams_raw, list) or not isinstance(elements, list):
        return []

    team_map: dict[int, str] = {}
    for t in teams_raw:
        if isinstance(t, dict) and t.get("id") is not None:
            tname = str(t.get("name") or "").strip()
            if tname:
                team_map[int(t["id"])] = tname

    raw_rows: list[_RawPlayerRow] = []
    for el in elements:
        if not isinstance(el, dict):
            continue
        tid = el.get("team")
        team_name = team_map.get(int(tid)) if isinstance(tid, int) else None
        if not team_name:
            continue

        first = str(el.get("first_name") or "").strip()
        second = str(el.get("second_name") or "").strip()
        web = str(el.get("web_name") or "").strip()
        full_name = f"{first} {second}".strip() or web
        if not full_name:
            continue

        mins = int(el.get("minutes") or 0)
        starts = int(el.get("starts") or 0)
        apps = max(starts, (mins + 89) // 90 if mins > 0 else 0)
        goals = int(el.get("goals_scored") or 0)
        assists = int(el.get("assists") or 0)

        xg_val: float | None = None
        if el.get("expected_goals") is not None:
            try:
                xg_val = float(el["expected_goals"])
            except (TypeError, ValueError):
                xg_val = None

        el_type = el.get("element_type")
        pos = _FPL_POS_MAP.get(int(el_type)) if isinstance(el_type, int) else None
        aliases = (web,) if (web and web != full_name) else ()

        raw_rows.append(
            _RawPlayerRow(
                player_name=full_name,
                team_name=team_name,
                position=pos,
                minutes=mins,
                appearances=apps,
                goals=goals,
                assists=assists,
                xg=xg_val,
                rating=None,
                aliases=aliases,
            )
        )

    return _finalize_league_players(raw_rows)


def _decode_understat_escaped(escaped: str) -> str:
    step1 = _HEX_ESCAPE_RE.sub(lambda m: chr(int(m.group(1), 16)), escaped)
    return (
        step1.replace('\\"', '"')
        .replace("\\'", "'")
        .replace("\\\\", "\\")
        .replace("\\/", "/")
    )


def _map_understat_pos(raw_pos: str) -> str | None:
    p = raw_pos.strip().upper()
    if not p:
        return None
    if p.startswith("GK"):
        return "GK"
    if p.startswith("D"):
        return "DEF"
    if p.startswith(("F", "S")):
        return "FW"
    if p.startswith(("M", "A")):
        return "MID"
    return None


def parse_understat_players_data(raw_payload: dict[str, Any] | str) -> list[PlayerSeasonStats]:
    """Understat getLeagueData JSON sözlüğündeki veya HTML playersData değişkenindeki oyuncuları ayrıştırır."""
    players_list: list[Any] | None = None

    if isinstance(raw_payload, str):
        stripped = raw_payload.strip()
        if stripped.startswith("{") or stripped.startswith("["):
            try:
                loaded = json.loads(stripped)
                if isinstance(loaded, dict) and isinstance(loaded.get("players"), list):
                    players_list = loaded["players"]
                elif isinstance(loaded, list):
                    players_list = loaded
            except json.JSONDecodeError:
                players_list = None
        if players_list is None:
            m = _PLAYERS_DATA_RE.search(raw_payload)
            if m:
                decoded = _decode_understat_escaped(m.group(1))
                loaded = json.loads(decoded)
                if isinstance(loaded, list):
                    players_list = loaded
    elif isinstance(raw_payload, dict):
        if isinstance(raw_payload.get("players"), list):
            players_list = raw_payload["players"]

    if not isinstance(players_list, list):
        return []

    raw_rows: list[_RawPlayerRow] = []
    for item in players_list:
        if not isinstance(item, dict):
            continue
        pname = str(item.get("player_name") or "").strip()
        raw_team = str(item.get("team_title") or "").strip()
        team_name = raw_team.split(",")[-1].strip() if raw_team else ""
        if not pname or not team_name:
            continue
        try:
            mins = int(float(item.get("time") or 0))
            apps = int(float(item.get("games") or 0))
            goals = int(float(item.get("goals") or 0))
            assists = int(float(item.get("assists") or 0))
        except (TypeError, ValueError):
            continue
        xg_val: float | None = None
        if item.get("xG") is not None:
            try:
                xg_val = float(item["xG"])
            except (TypeError, ValueError):
                xg_val = None
        pos = _map_understat_pos(str(item.get("position") or ""))
        raw_rows.append(
            _RawPlayerRow(
                player_name=pname,
                team_name=team_name,
                position=pos,
                minutes=mins,
                appearances=apps,
                goals=goals,
                assists=assists,
                xg=xg_val,
            )
        )
    return _finalize_league_players(raw_rows)


def _map_fotmob_positions(positions: Any) -> str | None:
    if not isinstance(positions, list) or not positions:
        return None
    try:
        code = int(positions[0])
    except (TypeError, ValueError):
        return None
    if code == 11:
        return "GK"
    if 20 <= code < 60:
        return "DEF"
    if 60 <= code < 100:
        return "MID"
    if code >= 100:
        return "FW"
    return None


def _extract_fotmob_stat_rows(payload: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        return []
    top_lists = payload.get("TopLists")
    if not isinstance(top_lists, list) or not top_lists or not isinstance(top_lists[0], dict):
        return []
    stat_list = top_lists[0].get("StatList")
    return [r for r in stat_list if isinstance(r, dict)] if isinstance(stat_list, list) else []


def parse_fotmob_stat_lists(
    *,
    mins_payload: dict[str, Any],
    goals_payload: dict[str, Any] | None = None,
    assists_payload: dict[str, Any] | None = None,
    rating_payload: dict[str, Any] | None = None,
    xg_payload: dict[str, Any] | None = None,
) -> list[PlayerSeasonStats]:
    """FotMob sezonluk oyuncu istatistik JSON dosyalarını oyuncu kimliğinde birleştirir."""
    merged: dict[str, _RawPlayerRow] = {}

    def _row_key(item: dict[str, Any]) -> str:
        pid = item.get("ParticiantId") or item.get("ParticipantId")
        if pid is not None:
            return f"id:{pid}"
        return f"nm:{item.get('TeamName')}:{item.get('ParticipantName')}"

    def _ensure_player(item: dict[str, Any]) -> _RawPlayerRow | None:
        pname = str(item.get("ParticipantName") or "").strip()
        tname = str(item.get("TeamName") or "").strip()
        if not pname or not tname:
            return None
        key = _row_key(item)
        existing = merged.get(key)
        mins = int(float(item.get("MinutesPlayed") or 0))
        apps = int(float(item.get("MatchesPlayed") or 0))
        pos = _map_fotmob_positions(item.get("Positions"))
        if existing is None:
            row = _RawPlayerRow(
                player_name=pname,
                team_name=tname,
                position=pos,
                minutes=mins,
                appearances=apps,
                goals=0,
                assists=0,
            )
            merged[key] = row
            return row
        if mins > existing.minutes:
            existing.minutes = mins
        if apps > existing.appearances:
            existing.appearances = apps
        if existing.position is None and pos is not None:
            existing.position = pos
        return existing

    for item in _extract_fotmob_stat_rows(mins_payload):
        row = _ensure_player(item)
        if row is not None and row.minutes == 0:
            try:
                row.minutes = int(float(item.get("StatValue") or 0))
            except (TypeError, ValueError):
                pass

    for item in _extract_fotmob_stat_rows(goals_payload):
        row = _ensure_player(item)
        if row is not None:
            try:
                row.goals = int(round(float(item.get("StatValue") or 0.0)))
            except (TypeError, ValueError):
                pass

    for item in _extract_fotmob_stat_rows(assists_payload):
        row = _ensure_player(item)
        if row is not None:
            try:
                row.assists = int(round(float(item.get("StatValue") or 0.0)))
            except (TypeError, ValueError):
                pass

    for item in _extract_fotmob_stat_rows(rating_payload):
        row = _ensure_player(item)
        if row is not None and item.get("StatValue") is not None:
            try:
                row.rating = float(item["StatValue"])
            except (TypeError, ValueError):
                pass

    for item in _extract_fotmob_stat_rows(xg_payload):
        row = _ensure_player(item)
        if row is not None and item.get("StatValue") is not None:
            try:
                row.xg = float(item["StatValue"])
            except (TypeError, ValueError):
                pass

    return _finalize_league_players(list(merged.values()))


def _map_espn_pos(abbr: str) -> str | None:
    p = abbr.strip().upper()
    if p in {"G", "GK"}:
        return "GK"
    if p in {"D", "CD", "CB", "LB", "RB", "DF"}:
        return "DEF"
    if p in {"M", "CM", "DM", "AM", "LM", "RM", "MF"}:
        return "MID"
    if p in {"F", "FW", "ST", "CF", "LW", "RW"}:
        return "FW"
    return None


def parse_espn_roster_players(
    team_rosters: Sequence[tuple[str, dict[str, Any]]],
) -> list[PlayerSeasonStats]:
    """ESPN takım kadrosu (roster) JSON yanıtlarından lig oyuncu istatistiklerini ayrıştırır."""
    raw_rows: list[_RawPlayerRow] = []
    for team_name, payload in team_rosters:
        athletes = payload.get("athletes")
        if not isinstance(athletes, list):
            continue
        for ath in athletes:
            if not isinstance(ath, dict):
                continue
            pname = str(ath.get("displayName") or ath.get("fullName") or "").strip()
            if not pname:
                continue
            short_n = str(ath.get("shortName") or "").strip()
            pos_obj = ath.get("position")
            pos_abbr = str(pos_obj.get("abbreviation") or "") if isinstance(pos_obj, dict) else ""
            pos = _map_espn_pos(pos_abbr)

            stat_vals: dict[str, float] = {}
            splits = (ath.get("statistics") or {}).get("splits") or {}
            cats = splits.get("categories") if isinstance(splits, dict) else None
            if isinstance(cats, list):
                for cat in cats:
                    if not isinstance(cat, dict):
                        continue
                    for st in cat.get("stats") or []:
                        if isinstance(st, dict) and st.get("name") and st.get("value") is not None:
                            try:
                                stat_vals[str(st["name"])] = float(st["value"])
                            except (TypeError, ValueError):
                                pass

            apps = int(stat_vals.get("appearances", 0.0))
            sub_ins = int(stat_vals.get("subIns", 0.0))
            mins = int(stat_vals.get("minutesPlayed", stat_vals.get("minutes", 0.0)))
            goals = int(stat_vals.get("totalGoals", stat_vals.get("goals", 0.0)))
            assists = int(stat_vals.get("goalAssists", stat_vals.get("assists", 0.0)))
            aliases = (short_n,) if (short_n and short_n != pname) else ()

            raw_rows.append(
                _RawPlayerRow(
                    player_name=pname,
                    team_name=team_name,
                    position=pos,
                    minutes=mins,
                    appearances=apps,
                    goals=goals,
                    assists=assists,
                    sub_ins=sub_ins,
                    aliases=aliases,
                )
            )
    return _finalize_league_players(raw_rows)


class PlayerStatsAdapter:
    """4 ligin tamamı için açık kimlikli ücretsiz oyuncu sezon istatistiklerini çeken adaptör."""

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        timeout: float = 14.0,
        cache_dir: Path | None = None,
        cache_ttl_seconds: float = DEFAULT_PLAYER_CACHE_TTL,
        enable_cache: bool | None = None,
    ) -> None:
        self._owns_client = client is None
        self._enable_cache = self._owns_client if enable_cache is None else bool(enable_cache)
        self._cache_dir = cache_dir or DEFAULT_PLAYER_CACHE_DIR
        self._cache_ttl = cache_ttl_seconds
        self._client = client or httpx.Client(
            headers={
                "User-Agent": PLAYER_STATS_USER_AGENT,
                "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
            },
            follow_redirects=True,
            timeout=timeout,
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> PlayerStatsAdapter:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _cache_path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
        safe_prefix = re.sub(r"[^a-zA-Z0-9_-]+", "_", key)[:40]
        return self._cache_dir / f"player_stats_{safe_prefix}_{digest}.json"

    def _read_cache(self, key: str) -> tuple[list[PlayerSeasonStats], str, str] | None:
        if not self._enable_cache:
            return None
        path = self._cache_path(key)
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            if time.time() - float(raw.get("ts", 0.0)) > self._cache_ttl:
                return None
            players = [
                PlayerSeasonStats(
                    player_name=str(p["player_name"]),
                    team_name=str(p["team_name"]),
                    position=p.get("position"),
                    minutes=int(p["minutes"]),
                    appearances=int(p["appearances"]),
                    goals=int(p["goals"]),
                    assists=int(p["assists"]),
                    xg=float(p["xg"]) if p.get("xg") is not None else None,
                    rating=float(p["rating"]) if p.get("rating") is not None else None,
                    minute_share=float(p["minute_share"]),
                    goal_contribution_share=float(p["goal_contribution_share"]),
                    importance_score=float(p["importance_score"]),
                    role_label=str(p["role_label"]),
                    aliases=tuple(p.get("aliases") or ()),
                )
                for p in raw.get("players", [])
            ]
            if players:
                return players, str(raw.get("source") or "PlayerStats"), str(raw.get("url") or "")
        except Exception as exc:
            logger.debug("Oyuncu önbellek okuma hatası (%s): %s", key, exc)
        return None

    def _write_cache(
        self,
        key: str,
        players: Sequence[PlayerSeasonStats],
        source: str,
        url: str,
    ) -> None:
        if not self._enable_cache or not players:
            return
        try:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            payload = {
                "ts": time.time(),
                "source": source,
                "url": url,
                "players": [p.to_dict() for p in players],
            }
            self._cache_path(key).write_text(
                json.dumps(payload, ensure_ascii=False), encoding="utf-8"
            )
        except Exception as exc:
            logger.debug("Oyuncu önbellek yazma hatası (%s): %s", key, exc)

    def _try_fpl(self) -> tuple[list[PlayerSeasonStats], int | None, str]:
        resp = self._client.get(FPL_BOOTSTRAP_URL)
        if resp.status_code != 200:
            return [], resp.status_code, FPL_BOOTSTRAP_URL
        players = parse_fpl_bootstrap_players(resp.json())
        return players, 200, FPL_BOOTSTRAP_URL

    def _try_understat(
        self, league_id: LeagueId, start_year: int
    ) -> tuple[list[PlayerSeasonStats], int | None, str]:
        slug = UNDERSTAT_LEAGUE_SLUGS.get(league_id)
        if slug is None:
            return [], None, ""
        last_status: int | None = None
        last_url = f"https://understat.com/getLeagueData/{slug}/{start_year}"
        for yr in (start_year, start_year - 1):
            ajax_url = f"https://understat.com/getLeagueData/{slug}/{yr}"
            last_url = ajax_url
            resp = self._client.get(
                ajax_url,
                headers={
                    "X-Requested-With": "XMLHttpRequest",
                    "Referer": f"https://understat.com/league/{slug}/{yr}",
                },
            )
            last_status = resp.status_code
            if resp.status_code == 200:
                players = parse_understat_players_data(resp.text)
                if players:
                    return players, 200, ajax_url
                if "We will come back soon" in resp.text or "/css/errors.css" in resp.text:
                    break
        return [], last_status, last_url

    def _try_fotmob(
        self, league_id: LeagueId, season: str
    ) -> tuple[list[PlayerSeasonStats], int | None, str]:
        lid_num, slug = FOTMOB_XG_ROUTES[league_id]
        stats_url = f"https://www.fotmob.com/leagues/{lid_num}/stats/{slug}"
        resp = self._client.get(stats_url)
        if resp.status_code != 200:
            return [], resp.status_code, stats_url

        m = _NEXT_DATA_RE.search(resp.text)
        if not m:
            return [], 200, stats_url
        nd = json.loads(m.group(1))
        stat_links = (
            ((nd.get("props") or {}).get("pageProps") or {}).get("stats") or {}
        ).get("seasonStatLinks") or []

        target_name = season.replace("-", "/")
        chosen_sid: str | None = None
        for item in stat_links:
            if isinstance(item, dict) and str(item.get("Name") or "") == target_name:
                chosen_sid = str(item.get("TournamentId") or "")
                break
        if not chosen_sid and stat_links and isinstance(stat_links[0], dict):
            chosen_sid = str(stat_links[0].get("TournamentId") or "")
        if not chosen_sid:
            return [], 200, stats_url

        base = f"https://data.fotmob.com/stats/{lid_num}/season/{chosen_sid}"
        mins_url = f"{base}/mins_played.json"
        r_mins = self._client.get(mins_url)
        if r_mins.status_code != 200:
            return [], r_mins.status_code, mins_url

        def _opt_json(filename: str) -> dict[str, Any] | None:
            try:
                r = self._client.get(f"{base}/{filename}")
                return r.json() if r.status_code == 200 else None
            except Exception:
                return None

        players = parse_fotmob_stat_lists(
            mins_payload=r_mins.json(),
            goals_payload=_opt_json("goals.json"),
            assists_payload=_opt_json("goal_assist.json"),
            rating_payload=_opt_json("rating.json"),
            xg_payload=_opt_json("expected_goals.json"),
        )
        return players, 200, mins_url

    def _try_espn_roster(
        self, league_id: LeagueId
    ) -> tuple[list[PlayerSeasonStats], int | None, str]:
        slug = ESPN_LEAGUE_SLUGS[league_id]
        teams_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/teams"
        rt = self._client.get(teams_url)
        if rt.status_code != 200:
            return [], rt.status_code, teams_url

        sports = rt.json().get("sports") or []
        leagues = (sports[0].get("leagues") if sports and isinstance(sports[0], dict) else None) or []
        team_items = (
            leagues[0].get("teams") if leagues and isinstance(leagues[0], dict) else None
        ) or []

        team_targets: list[tuple[str, str]] = []
        for wrapper in team_targets_src if (team_targets_src := team_items) else []:
            t_obj = wrapper.get("team") if isinstance(wrapper, dict) else None
            if isinstance(t_obj, dict) and t_obj.get("id") and t_obj.get("displayName"):
                team_targets.append((str(t_obj["id"]), str(t_obj["displayName"])))

        if not team_targets:
            return [], 200, teams_url

        def _fetch_one(tid_name: tuple[str, str]) -> tuple[str, dict[str, Any]] | None:
            tid, tname = tid_name
            r_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/teams/{tid}/roster"
            try:
                rr = self._client.get(r_url)
                if rr.status_code == 200:
                    return (tname, rr.json())
            except Exception:
                return None
            return None

        rosters: list[tuple[str, dict[str, Any]]] = []
        if self._owns_client and len(team_targets) > 1:
            with ThreadPoolExecutor(max_workers=6) as pool:
                for item in pool.map(_fetch_one, team_targets):
                    if item is not None:
                        rosters.append(item)
        else:
            for target in team_targets:
                item = _fetch_one(target)
                if item is not None:
                    rosters.append(item)

        players = parse_espn_roster_players(rosters)
        return players, 200, teams_url

    def fetch_league(
        self,
        league_id: LeagueId,
        *,
        season: str | None = None,
    ) -> tuple[PlayerStatsLeagueData, dict[str, Any]]:
        """Belirtilen lig için birincil + yedekli ücretsiz kaynaklardan oyuncu sezon verisini çeker."""
        resolved_season = (season or "").strip() or get_current_season()
        start_year = get_season_start_year(resolved_season)
        cache_key = f"{league_id.value}_{resolved_season}"

        cached = self._read_cache(cache_key)
        if cached is not None:
            c_players, c_source, c_url = cached
            return (
                PlayerStatsLeagueData(
                    league_id=league_id, players=c_players, source_name=c_source
                ),
                make_source_diagnostic(
                    c_source,
                    ok=True,
                    http_status=200,
                    records=len(c_players),
                    url=c_url,
                    note=f"{len(c_players)} oyuncu sezon istatistiği (önbellek)",
                ),
            )

        errors: list[str] = []
        last_status: int | None = None
        last_url = ""

        if league_id == LeagueId.PREMIER_LEAGUE:
            try:
                players, st, url = self._try_fpl()
                last_status, last_url = st, url
                if players:
                    self._write_cache(cache_key, players, FPL_SOURCE_NAME, url)
                    return (
                        PlayerStatsLeagueData(
                            league_id=league_id, players=players, source_name=FPL_SOURCE_NAME
                        ),
                        make_source_diagnostic(
                            FPL_SOURCE_NAME,
                            ok=True,
                            http_status=200,
                            records=len(players),
                            url=url,
                            note=f"{len(players)} oyuncu resmi FPL sezon verisi",
                        ),
                    )
                errors.append(f"FPL HTTP {st}")
            except Exception as exc:
                errors.append(f"FPL: {exc}")

        if league_id in UNDERSTAT_LEAGUE_SLUGS:
            try:
                players, st, url = self._try_understat(league_id, start_year)
                if st is not None:
                    last_status, last_url = st, url
                if players:
                    self._write_cache(cache_key, players, UNDERSTAT_PLAYER_SOURCE_NAME, url)
                    return (
                        PlayerStatsLeagueData(
                            league_id=league_id,
                            players=players,
                            source_name=UNDERSTAT_PLAYER_SOURCE_NAME,
                        ),
                        make_source_diagnostic(
                            UNDERSTAT_PLAYER_SOURCE_NAME,
                            ok=True,
                            http_status=200,
                            records=len(players),
                            url=url,
                            note=f"{len(players)} oyuncu Understat sezon verisi",
                        ),
                    )
            except Exception as exc:
                errors.append(f"Understat: {exc}")

        try:
            players, st, url = self._try_fotmob(league_id, resolved_season)
            if st is not None:
                last_status, last_url = st, url
            if players:
                self._write_cache(cache_key, players, FOTMOB_PLAYER_SOURCE_NAME, url)
                return (
                    PlayerStatsLeagueData(
                        league_id=league_id,
                        players=players,
                        source_name=FOTMOB_PLAYER_SOURCE_NAME,
                    ),
                    make_source_diagnostic(
                        FOTMOB_PLAYER_SOURCE_NAME,
                        ok=True,
                        http_status=200,
                        records=len(players),
                        url=url,
                        note=f"{len(players)} oyuncu FotMob Opta sezon verisi",
                    ),
                )
            errors.append(f"FotMob HTTP {st}")
        except Exception as exc:
            errors.append(f"FotMob: {exc}")

        try:
            players, st, url = self._try_espn_roster(league_id)
            if st is not None:
                last_status, last_url = st, url
            if players:
                self._write_cache(cache_key, players, ESPN_PLAYER_SOURCE_NAME, url)
                return (
                    PlayerStatsLeagueData(
                        league_id=league_id,
                        players=players,
                        source_name=ESPN_PLAYER_SOURCE_NAME,
                    ),
                    make_source_diagnostic(
                        ESPN_PLAYER_SOURCE_NAME,
                        ok=True,
                        http_status=200,
                        records=len(players),
                        url=url,
                        note=f"{len(players)} oyuncu ESPN kadro sezon verisi",
                    ),
                )
            errors.append(f"ESPN HTTP {st}")
        except Exception as exc:
            errors.append(f"ESPN: {exc}")

        return (
            PlayerStatsLeagueData(league_id=league_id, players=[], source_name="PlayerStats"),
            make_source_diagnostic(
                "PlayerStats",
                ok=False,
                http_status=last_status,
                records=0,
                url=last_url,
                error="; ".join(errors) if errors else "Oyuncu istatistik verisi alınamadı",
            ),
        )
