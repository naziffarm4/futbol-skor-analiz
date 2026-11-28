"""Türkiye resmi İddaa program JSON adaptörü (MBS, 1X2, 2.5 Alt/Üst, KG, 9'lu İY/MS) ve dürüst yedekleme."""

from __future__ import annotations

import gzip
import json
import logging
import math
import os
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx

from engine.config import DEFAULT_SEASON, PROJECT_ROOT, LeagueId
from engine.models.schemas import Team
from engine.scrapers.base import DEFAULT_USER_AGENT, clean_text, normalize_team_name
from engine.scrapers.sources import make_source_diagnostic
from engine.scrapers.sources.the_odds_api import devig_three_way, devig_two_way

if TYPE_CHECKING:
    from engine.scrapers.fusion import TeamAliasResolver

logger = logging.getLogger(__name__)

IDDAA_TR_SOURCE_NAME: str = "Iddaa-TR"
THE_ODDS_FALLBACK_SOURCE_NAME: str = "TheOddsAPI-Fallback"

IDDAA_EVENTS_URL: str = "https://sportsbookv2.iddaa.com/sportsbook/events?st=1&type=0&version=0"
IDDAA_COMPETITIONS_URL: str = "https://sportsbookv2.iddaa.com/sportsbook/competitions"
NESINE_PREBULTEN_URL: str = "https://bulten.nesine.com/api/bulten/getprebultenfull"

DEFAULT_IDDAA_CACHE_PATH: Path = (
    PROJECT_ROOT / "engine" / "data" / "api_cache" / "iddaa_tr_cache.json"
)
DEFAULT_IDDAA_CACHE_TTL_SECONDS: float = 21600.0

_TR_TZ = timezone(timedelta(hours=3))

# İddaa / Sportradar merkezi bülteninde doğrulanan resmi 4 üst lig kimliği
_OFFICIAL_COMPETITION_IDS: dict[int, str] = {
    584: LeagueId.SUPER_LIG.value,
    43: LeagueId.PREMIER_LEAGUE.value,
    129: LeagueId.LA_LIGA.value,
    381: LeagueId.LIGUE_1.value,
}

# Yanlış pozitifleri kesin engelleyen alt lig, kupa, genç/kadın ve özel market kimlikleri
_EXCLUDED_COMPETITION_IDS: frozenset[int] = frozenset(
    {
        12,
        24,
        52,
        149,
        151,
        262,
        343,
        401,
        566,
        569,
        614,
        1865,
        1951,
        1980,
        33472,
        33968,
        69905,
        80674,
        80675,
        80676,
        80677,
    }
)

_DISQUALIFYING_COMP_SUBSTRINGS: tuple[str, ...] = (
    "u17",
    "u18",
    "u19",
    "u20",
    "u21",
    "u23",
    "juvenil",
    "gencler",
    "women",
    "kadin",
    "femenina",
    "feminin",
    "kupa",
    "cup",
    "coupe",
    "copa",
    "trophy",
    "amator",
    "ozel",
    "haftalik",
    "championship",
    "segunda",
    "tercera",
    "rfef",
    "ulusal",
    "konferans",
    "dusme",
    "sampiyon",
    "la liga 2",
    "laliga 2",
    "ligue 2",
    "lig 2",
    "premier lig 2",
    "premier league 2",
    "1 lig",
    "2 lig",
    "yunanistan",
    "greece",
    "isvicre",
    "danimarka",
    "rusya",
    "portekiz",
    "iskocya",
    "kuzey irlanda",
    "ukrayna",
    "azerbaycan",
    "slovakya",
    "hindistan",
    "singapur",
    "malezya",
    "zambiya",
    "kenya",
    "etiyopya",
    "sili",
    "guney afrika",
    "belarus",
    "tayvan",
    "kuveyt",
    "bahreyn",
    "lubnan",
    "lebanon",
    "bosna",
    "malta",
    "fas",
    "yeni zelanda",
    "arnavutluk",
    "cekya",
)

_HT_FT_BY_OUTCOME_NO: dict[int, str] = {
    1: "1/1",
    2: "1/X",
    3: "1/2",
    4: "X/1",
    5: "X/X",
    6: "X/2",
    7: "2/1",
    8: "2/X",
    9: "2/2",
}

_VALID_HT_FT_CODES: frozenset[str] = frozenset(_HT_FT_BY_OUTCOME_NO.values())

_LEAGUE_ALIASES: dict[str, str] = {
    "super_lig": LeagueId.SUPER_LIG.value,
    "super-lig": LeagueId.SUPER_LIG.value,
    "superlig": LeagueId.SUPER_LIG.value,
    "premier_league": LeagueId.PREMIER_LEAGUE.value,
    "premier-league": LeagueId.PREMIER_LEAGUE.value,
    "epl": LeagueId.PREMIER_LEAGUE.value,
    "la_liga": LeagueId.LA_LIGA.value,
    "la-liga": LeagueId.LA_LIGA.value,
    "laliga": LeagueId.LA_LIGA.value,
    "ligue_1": LeagueId.LIGUE_1.value,
    "ligue-1": LeagueId.LIGUE_1.value,
    "ligue1": LeagueId.LIGUE_1.value,
}


def normalize_league_id_str(raw: LeagueId | str | None) -> str:
    if isinstance(raw, LeagueId):
        return raw.value
    cleaned = str(raw or "").strip().lower()
    if not cleaned:
        return ""
    return _LEAGUE_ALIASES.get(cleaned, cleaned.replace("-", "_"))


@dataclass(slots=True)
class IddaaMatchOdds:
    league_id: str
    home_team: str
    away_team: str
    kickoff_utc: str | None = None
    mbs: int = 1
    odds_source: str = IDDAA_TR_SOURCE_NAME
    odds_1x2: dict[str, float] = field(default_factory=dict)
    odds_ou25: dict[str, float] = field(default_factory=dict)
    odds_btts: dict[str, float] = field(default_factory=dict)
    odds_ht_ft: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "league_id": self.league_id,
            "home_team": self.home_team,
            "away_team": self.away_team,
            "kickoff_utc": self.kickoff_utc,
            "mbs": int(max(1, self.mbs)),
            "odds_source": self.odds_source,
            "odds_1x2": dict(self.odds_1x2),
            "odds_ou25": dict(self.odds_ou25),
            "odds_btts": dict(self.odds_btts),
            "odds_ht_ft": dict(self.odds_ht_ft),
        }

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> IddaaMatchOdds | None:
        lg = normalize_league_id_str(str(raw.get("league_id") or ""))
        home = normalize_team_name(clean_text(raw.get("home_team")))
        away = normalize_team_name(clean_text(raw.get("away_team")))
        if not lg or not home or not away:
            return None
        try:
            mbs = max(1, int(raw.get("mbs") or 1))
        except (TypeError, ValueError):
            mbs = 1
        kick = clean_text(raw.get("kickoff_utc")) or None
        src = clean_text(raw.get("odds_source")) or IDDAA_TR_SOURCE_NAME
        return cls(
            league_id=lg,
            home_team=home,
            away_team=away,
            kickoff_utc=kick,
            mbs=mbs,
            odds_source=src,
            odds_1x2=_sanitize_odds_dict(raw.get("odds_1x2")),
            odds_ou25=_sanitize_odds_dict(raw.get("odds_ou25")),
            odds_btts=_sanitize_odds_dict(raw.get("odds_btts")),
            odds_ht_ft=_sanitize_odds_dict(raw.get("odds_ht_ft")),
        )


def _valid_odd(value: Any) -> float | None:
    if value is None:
        return None
    try:
        val = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(val) or val <= 1.0:
        return None
    return round(val, 2)


def _sanitize_odds_dict(raw: Any) -> dict[str, float]:
    if not isinstance(raw, Mapping):
        return {}
    out: dict[str, float] = {}
    for k, v in raw.items():
        odd = _valid_odd(v)
        if odd is not None:
            out[str(k)] = odd
    return out


def _fold_tr_ascii(text: str) -> str:
    from engine.scrapers.fusion import fold_ascii

    return fold_ascii(text)


def _parse_iso_utc(value: str | date | datetime) -> datetime:
    if isinstance(value, datetime):
        return value.astimezone(UTC) if value.tzinfo is not None else value.replace(tzinfo=UTC)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=UTC)
    cleaned = str(value).strip()
    if not cleaned:
        raise ValueError("Boş tarih dizgesi.")
    if cleaned.endswith(("Z", "z")):
        cleaned = f"{cleaned[:-1]}+00:00"
    if len(cleaned) == 10 and cleaned[4] == "-" and cleaned[7] == "-":
        d = date.fromisoformat(cleaned)
        return datetime(d.year, d.month, d.day, tzinfo=UTC)
    dt = datetime.fromisoformat(cleaned)
    return dt.astimezone(UTC) if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def map_iddaa_competition_to_league(
    comp_id: Any = None,
    comp_name: str = "",
    country_code: str = "",
) -> str | None:
    """İddaa/Nesine turnuva kimliğini ve adını yalnızca 4 üst ligle eşler; alt/kupa/genç ligleri reddeder."""
    folded_name = _fold_tr_ascii(comp_name)
    if folded_name and any(bad in folded_name for bad in _DISQUALIFYING_COMP_SUBSTRINGS):
        return None

    if comp_id is not None and str(comp_id).strip() != "":
        try:
            cid_int = int(comp_id)
        except (TypeError, ValueError):
            cid_int = None
        if cid_int is not None:
            if cid_int in _EXCLUDED_COMPETITION_IDS:
                return None
            if cid_int in _OFFICIAL_COMPETITION_IDS:
                return _OFFICIAL_COMPETITION_IDS[cid_int]

    if not folded_name:
        return None

    cc = country_code.strip().upper()
    if "super lig" in folded_name and (
        cc == "TR" or "turkiye" in folded_name or folded_name == "super lig"
    ):
        return LeagueId.SUPER_LIG.value
    if ("premier lig" in folded_name or "premier league" in folded_name) and (
        cc in ("GB", "ENG", "GB-ENG")
        or "ingiltere" in folded_name
        or "england" in folded_name
        or folded_name in ("premier lig", "premier league")
    ):
        return LeagueId.PREMIER_LEAGUE.value
    if ("la liga" in folded_name or "laliga" in folded_name) and (
        cc == "ES"
        or "ispanya" in folded_name
        or "spain" in folded_name
        or folded_name in ("la liga", "laliga")
    ):
        return LeagueId.LA_LIGA.value
    if ("ligue 1" in folded_name or "lig 1" in folded_name) and (
        cc == "FR"
        or "fransa" in folded_name
        or "france" in folded_name
        or folded_name in ("ligue 1", "lig 1")
    ):
        return LeagueId.LIGUE_1.value
    return None


def _normalize_ht_ft_label(raw_label: str, outcome_no: int | None) -> str | None:
    cleaned = raw_label.strip().upper().replace("0", "X").replace(" ", "")
    if cleaned in _VALID_HT_FT_CODES:
        return cleaned
    if outcome_no is not None:
        return _HT_FT_BY_OUTCOME_NO.get(outcome_no)
    return None


def _epoch_to_utc_iso(raw_ts: Any) -> str | None:
    if raw_ts is None:
        return None
    if isinstance(raw_ts, str):
        s = raw_ts.strip()
        if not s:
            return None
        if not s.isdigit():
            try:
                return _parse_iso_utc(s).isoformat()
            except ValueError:
                return None
    try:
        val = float(raw_ts)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(val) or val <= 0:
        return None
    if val > 1e11:
        val /= 1000.0
    return datetime.fromtimestamp(val, tz=UTC).isoformat()


def _parse_nesine_date_time(date_str: str, time_str: str) -> str | None:
    d_clean = date_str.strip()
    t_clean = time_str.strip() or "17:00"
    if not d_clean:
        return None
    for fmt in ("%d.%m.%Y %H:%M", "%Y-%m-%d %H:%M"):
        try:
            dt_tr = datetime.strptime(f"{d_clean} {t_clean[:5]}", fmt).replace(tzinfo=_TR_TZ)
            return dt_tr.astimezone(UTC).isoformat()
        except ValueError:
            continue
    return None


def _extract_outcome_odd(out: Mapping[str, Any]) -> float | None:
    for key in ("odd", "O", "wodd", "price", "value"):
        cand = _valid_odd(out.get(key))
        if cand is not None:
            return cand
    return None


def _parse_market_into_odds(
    *,
    m_type: int | None,
    m_subtype: int | None,
    sov: float | None,
    outcomes: Sequence[Any],
    odds_1x2: dict[str, float],
    odds_ou25: dict[str, float],
    odds_btts: dict[str, float],
    odds_ht_ft: dict[str, float],
) -> int | None:
    """İddaa/Nesine ortak Sportradar market alt-tipinden (1_1, 2_101, 2_89, 2_90) oranları çıkarır."""
    if m_type == 1 and m_subtype == 1 and not odds_1x2:
        cand_1x2: dict[str, float] = {}
        for out in outcomes:
            if not isinstance(out, Mapping):
                continue
            odd = _extract_outcome_odd(out)
            if odd is None:
                continue
            no_raw = out.get("no") if out.get("no") is not None else out.get("N")
            no = int(no_raw) if isinstance(no_raw, (int, float)) else None
            lbl = clean_text(out.get("n") or out.get("NM")).upper()
            if lbl == "1" or no == 1:
                cand_1x2["1"] = odd
            elif lbl in ("0", "X") or no == 2:
                cand_1x2["X"] = odd
            elif lbl == "2" or no == 3:
                cand_1x2["2"] = odd
        if len(cand_1x2) == 3:
            odds_1x2.update(cand_1x2)
        return 1

    if (
        m_type == 2
        and m_subtype == 101
        and sov is not None
        and abs(sov - 2.5) < 1e-6
        and not odds_ou25
    ):
        cand_ou: dict[str, float] = {}
        for out in outcomes:
            if not isinstance(out, Mapping):
                continue
            odd = _extract_outcome_odd(out)
            if odd is None:
                continue
            no_raw = out.get("no") if out.get("no") is not None else out.get("N")
            no = int(no_raw) if isinstance(no_raw, (int, float)) else None
            lbl_fold = _fold_tr_ascii(clean_text(out.get("n") or out.get("NM")))
            if lbl_fold in ("alt", "under") or no == 1:
                cand_ou["Alt"] = odd
            elif lbl_fold in ("ust", "over") or no == 2:
                cand_ou["Üst"] = odd
        if len(cand_ou) == 2:
            odds_ou25.update(cand_ou)
        return None

    if m_type == 2 and m_subtype == 89 and not odds_btts:
        cand_kg: dict[str, float] = {}
        for out in outcomes:
            if not isinstance(out, Mapping):
                continue
            odd = _extract_outcome_odd(out)
            if odd is None:
                continue
            no_raw = out.get("no") if out.get("no") is not None else out.get("N")
            no = int(no_raw) if isinstance(no_raw, (int, float)) else None
            lbl_fold = _fold_tr_ascii(clean_text(out.get("n") or out.get("NM")))
            if lbl_fold in ("var", "kg var", "yes") or no == 1:
                cand_kg["KG Var"] = odd
            elif lbl_fold in ("yok", "kg yok", "no") or no == 2:
                cand_kg["KG Yok"] = odd
        if len(cand_kg) == 2:
            odds_btts.update(cand_kg)
        return None

    if m_type == 2 and m_subtype == 90 and not odds_ht_ft:
        cand_htft: dict[str, float] = {}
        for out in outcomes:
            if not isinstance(out, Mapping):
                continue
            odd = _extract_outcome_odd(out)
            if odd is None:
                continue
            no_raw = out.get("no") if out.get("no") is not None else out.get("N")
            no = int(no_raw) if isinstance(no_raw, (int, float)) else None
            code = _normalize_ht_ft_label(clean_text(out.get("n") or out.get("NM")), no)
            if code is not None:
                cand_htft[code] = odd
        if cand_htft:
            odds_ht_ft.update(cand_htft)
    return None


def parse_iddaa_v2_events(
    payload: Mapping[str, Any],
    *,
    competitions_by_id: Mapping[int, Mapping[str, Any]] | None = None,
) -> list[IddaaMatchOdds]:
    """Resmi sportsbookv2.iddaa.com events JSON gövdesinden 4 hedef lig oranlarını ayrıştırır."""
    data_obj = payload.get("data")
    events_raw = data_obj.get("events") if isinstance(data_obj, Mapping) else payload.get("events")
    if not isinstance(events_raw, list):
        return []

    comp_lookup = competitions_by_id or {}
    results: list[IddaaMatchOdds] = []

    for ev in events_raw:
        if not isinstance(ev, Mapping):
            continue
        if ev.get("sid") not in (None, 1, "1"):
            continue

        ci_raw = ev.get("ci")
        comp_meta: Mapping[str, Any] = {}
        if isinstance(ci_raw, int) and ci_raw in comp_lookup:
            comp_meta = comp_lookup[ci_raw]
        comp_name = clean_text(
            ev.get("cn") or ev.get("ln") or comp_meta.get("n") or comp_meta.get("sn")
        )
        country_code = clean_text(ev.get("cid") or comp_meta.get("cid"))
        league_id = map_iddaa_competition_to_league(ci_raw, comp_name, country_code)
        if league_id is None:
            continue

        home_team = normalize_team_name(clean_text(ev.get("hn")))
        away_team = normalize_team_name(clean_text(ev.get("an")))
        if not home_team or not away_team:
            continue

        try:
            event_mbs = max(1, int(ev.get("mbc") or ev.get("mbs") or 1))
        except (TypeError, ValueError):
            event_mbs = 1

        kickoff_utc = _epoch_to_utc_iso(ev.get("d") or ev.get("kickoff_utc"))
        odds_1x2: dict[str, float] = {}
        odds_ou25: dict[str, float] = {}
        odds_btts: dict[str, float] = {}
        odds_ht_ft: dict[str, float] = {}
        ms_mbs: int | None = None

        markets = ev.get("m")
        if isinstance(markets, list):
            for mk in markets:
                if not isinstance(mk, Mapping):
                    continue
                try:
                    m_type = int(mk["t"]) if mk.get("t") is not None else None
                    m_subtype = int(mk["st"]) if mk.get("st") is not None else None
                except (TypeError, ValueError):
                    continue
                sov_val: float | None = None
                if mk.get("sov") is not None and str(mk.get("sov")).strip() != "":
                    try:
                        sov_val = float(str(mk["sov"]).replace(",", "."))
                    except (TypeError, ValueError):
                        sov_val = None
                outcomes = mk.get("o")
                if not isinstance(outcomes, list):
                    continue
                matched_ms = _parse_market_into_odds(
                    m_type=m_type,
                    m_subtype=m_subtype,
                    sov=sov_val,
                    outcomes=outcomes,
                    odds_1x2=odds_1x2,
                    odds_ou25=odds_ou25,
                    odds_btts=odds_btts,
                    odds_ht_ft=odds_ht_ft,
                )
                if matched_ms == 1 and mk.get("mbc") is not None:
                    try:
                        ms_mbs = max(1, int(mk["mbc"]))
                    except (TypeError, ValueError):
                        pass

        if not (odds_1x2 or odds_ou25 or odds_btts or odds_ht_ft):
            continue

        results.append(
            IddaaMatchOdds(
                league_id=league_id,
                home_team=home_team,
                away_team=away_team,
                kickoff_utc=kickoff_utc,
                mbs=ms_mbs if ms_mbs is not None else event_mbs,
                odds_source=IDDAA_TR_SOURCE_NAME,
                odds_1x2=odds_1x2,
                odds_ou25=odds_ou25,
                odds_btts=odds_btts,
                odds_ht_ft=odds_ht_ft,
            )
        )
    return results


def parse_nesine_prebulten(payload: Mapping[str, Any]) -> list[IddaaMatchOdds]:
    """Nesine yasal bayii getprebultenfull JSON gövdesinden 4 hedef lig İddaa oranlarını ayrıştırır."""
    sg = payload.get("sg")
    ea = sg.get("EA") if isinstance(sg, Mapping) else payload.get("EA")
    if not isinstance(ea, list):
        return []

    results: list[IddaaMatchOdds] = []
    for ev in ea:
        if not isinstance(ev, Mapping):
            continue
        if ev.get("TYPE") not in (None, 1) or ev.get("GT") not in (None, 1):
            continue

        lc = ev.get("LC")
        comp_name = clean_text(ev.get("LN") or ev.get("CN"))
        league_id = map_iddaa_competition_to_league(lc, comp_name, clean_text(ev.get("CID")))
        if league_id is None:
            continue

        home_team = normalize_team_name(clean_text(ev.get("HN")))
        away_team = normalize_team_name(clean_text(ev.get("AN")))
        if not home_team or not away_team:
            continue

        try:
            event_mbs = max(1, int(ev.get("EMBS") or ev.get("MBS") or 1))
        except (TypeError, ValueError):
            event_mbs = 1

        kickoff_utc = _epoch_to_utc_iso(ev.get("ESD") or ev.get("ED")) or _parse_nesine_date_time(
            clean_text(ev.get("D")), clean_text(ev.get("T"))
        )
        odds_1x2: dict[str, float] = {}
        odds_ou25: dict[str, float] = {}
        odds_btts: dict[str, float] = {}
        odds_ht_ft: dict[str, float] = {}
        ms_mbs: int | None = None

        markets = ev.get("MA")
        if isinstance(markets, list):
            for mk in markets:
                if not isinstance(mk, Mapping):
                    continue
                try:
                    m_type = int(mk["MT"]) if mk.get("MT") is not None else None
                    m_subtype = int(mk["MST"]) if mk.get("MST") is not None else None
                except (TypeError, ValueError):
                    continue
                sov_val: float | None = None
                if mk.get("SOV") is not None:
                    try:
                        sov_val = float(mk["SOV"])
                    except (TypeError, ValueError):
                        sov_val = None
                outcomes = mk.get("OCA")
                if not isinstance(outcomes, list):
                    continue
                matched_ms = _parse_market_into_odds(
                    m_type=m_type,
                    m_subtype=m_subtype,
                    sov=sov_val,
                    outcomes=outcomes,
                    odds_1x2=odds_1x2,
                    odds_ou25=odds_ou25,
                    odds_btts=odds_btts,
                    odds_ht_ft=odds_ht_ft,
                )
                if matched_ms == 1 and mk.get("MBS") is not None:
                    try:
                        ms_mbs = max(1, int(mk["MBS"]))
                    except (TypeError, ValueError):
                        pass

        if not (odds_1x2 or odds_ou25 or odds_btts or odds_ht_ft):
            continue

        results.append(
            IddaaMatchOdds(
                league_id=league_id,
                home_team=home_team,
                away_team=away_team,
                kickoff_utc=kickoff_utc,
                mbs=ms_mbs if ms_mbs is not None else event_mbs,
                odds_source=IDDAA_TR_SOURCE_NAME,
                odds_1x2=odds_1x2,
                odds_ou25=odds_ou25,
                odds_btts=odds_btts,
                odds_ht_ft=odds_ht_ft,
            )
        )
    return results


def parse_iddaa_program_payload(
    payload: Mapping[str, Any],
    *,
    competitions_by_id: Mapping[int, Mapping[str, Any]] | None = None,
) -> list[IddaaMatchOdds]:
    """Hem sportsbookv2.iddaa.com hem bulten.nesine.com JSON şemalarını tek noktadan ayrıştırır."""
    if "sg" in payload or "EA" in payload:
        return parse_nesine_prebulten(payload)
    return parse_iddaa_v2_events(payload, competitions_by_id=competitions_by_id)


def _decode_json_response(resp: httpx.Response) -> Any:
    raw = resp.content
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return json.loads(raw.decode("utf-8"))


class IddaaTrAdapter:
    """6 saatlik disk önbellekli, sıfır WAF/bot atlatmalı resmi Türkiye İddaa program adaptörü."""

    SOURCE_NAME = IDDAA_TR_SOURCE_NAME

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        cache_path: Path | None = None,
        cache_ttl_seconds: float = DEFAULT_IDDAA_CACHE_TTL_SECONDS,
        timeout: float = 10.0,
        now_fn: Callable[[], float] = time.time,
    ) -> None:
        self._owns_client = client is None
        self.cache_path = Path(cache_path) if cache_path is not None else DEFAULT_IDDAA_CACHE_PATH
        self.cache_ttl_seconds = float(cache_ttl_seconds)
        self._now = now_fn
        self._client = client or httpx.Client(
            headers={
                "User-Agent": DEFAULT_USER_AGENT,
                "Accept": "application/json",
                "Accept-Encoding": "gzip, deflate",
            },
            follow_redirects=True,
            timeout=timeout,
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> IddaaTrAdapter:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def load_cached_program(self, *, allow_stale: bool = False) -> list[IddaaMatchOdds] | None:
        if not self.cache_path.is_file():
            return None
        try:
            raw = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.debug("İddaa önbellek dosyası okunamadı (%s): %s", self.cache_path, exc)
            return None
        if not isinstance(raw, Mapping):
            return None
        try:
            fetched_at = float(raw.get("fetched_at") or 0.0)
        except (TypeError, ValueError):
            return None
        age = self._now() - fetched_at
        if not allow_stale and (fetched_at <= 0.0 or age > self.cache_ttl_seconds):
            return None
        items = raw.get("matches")
        if not isinstance(items, list):
            return None
        parsed: list[IddaaMatchOdds] = []
        for item in items:
            if isinstance(item, Mapping):
                obj = IddaaMatchOdds.from_mapping(item)
                if obj is not None:
                    parsed.append(obj)
        return parsed if parsed else None

    def _save_cached_program(self, matches: Sequence[IddaaMatchOdds], source_url: str) -> None:
        payload = {
            "fetched_at": self._now(),
            "source_url": source_url,
            "matches": [m.to_dict() for m in matches],
        }
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix=f".{self.cache_path.stem}_",
                suffix=".tmp",
                dir=str(self.cache_path.parent),
            )
            tmp_path = Path(tmp_name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle, ensure_ascii=False)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(tmp_path, self.cache_path)
            except Exception:
                if tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
                raise
        except OSError as exc:
            logger.warning("İddaa önbellek dosyası yazılamadı (%s): %s", self.cache_path, exc)

    def _fetch_competitions_map(self) -> dict[int, Mapping[str, Any]]:
        try:
            resp = self._client.get(IDDAA_COMPETITIONS_URL)
            if resp.status_code != 200:
                return {}
            body = _decode_json_response(resp)
            data_list = body.get("data") if isinstance(body, Mapping) else None
            if not isinstance(data_list, list):
                return {}
            out: dict[int, Mapping[str, Any]] = {}
            for item in data_list:
                if isinstance(item, Mapping) and isinstance(item.get("i"), int):
                    out[item["i"]] = item
            return out
        except Exception:
            return {}

    def fetch_program(
        self,
        *,
        force_refresh: bool = False,
    ) -> tuple[list[IddaaMatchOdds], dict[str, Any]]:
        """4 hedef lig için resmi İddaa programını çeker (6s önbellek -> İddaa v2 -> Nesine yedeği)."""
        if not force_refresh:
            cached = self.load_cached_program(allow_stale=False)
            if cached is not None:
                return (
                    cached,
                    make_source_diagnostic(
                        self.SOURCE_NAME,
                        ok=True,
                        http_status=200,
                        records=len(cached),
                        url=IDDAA_EVENTS_URL,
                        note=f"{len(cached)} maç resmi İddaa oranı (6s önbellek)",
                    ),
                )

        errors: list[str] = []
        last_status: int | None = None

        # 1. Birincil: sportsbookv2.iddaa.com
        try:
            resp = self._client.get(IDDAA_EVENTS_URL)
            last_status = resp.status_code
            if resp.status_code == 200:
                payload = _decode_json_response(resp)
                if isinstance(payload, Mapping):
                    matches = parse_iddaa_v2_events(payload)
                    if not matches:
                        comp_map = self._fetch_competitions_map()
                        if comp_map:
                            matches = parse_iddaa_v2_events(payload, competitions_by_id=comp_map)
                    if matches:
                        self._save_cached_program(matches, IDDAA_EVENTS_URL)
                        return (
                            matches,
                            make_source_diagnostic(
                                self.SOURCE_NAME,
                                ok=True,
                                http_status=200,
                                records=len(matches),
                                url=IDDAA_EVENTS_URL,
                                note=f"{len(matches)} maç resmi İddaa oranı",
                            ),
                        )
                    errors.append("iddaa.com bülteninde hedef lig maçı bulunamadı")
            else:
                errors.append(f"iddaa.com HTTP {resp.status_code}")
        except Exception as exc:
            errors.append(f"iddaa.com: {exc}")

        # 2. İkincil yasal bayii yedeği: bulten.nesine.com
        try:
            nes_resp = self._client.get(NESINE_PREBULTEN_URL)
            last_status = nes_resp.status_code
            if nes_resp.status_code == 200:
                nes_payload = _decode_json_response(nes_resp)
                if isinstance(nes_payload, Mapping):
                    nes_matches = parse_nesine_prebulten(nes_payload)
                    if nes_matches:
                        self._save_cached_program(nes_matches, NESINE_PREBULTEN_URL)
                        return (
                            nes_matches,
                            make_source_diagnostic(
                                self.SOURCE_NAME,
                                ok=True,
                                http_status=200,
                                records=len(nes_matches),
                                url=NESINE_PREBULTEN_URL,
                                note=f"{len(nes_matches)} maç yasal İddaa bülteni (Nesine JSON)",
                            ),
                        )
                    errors.append("nesine.com bülteninde hedef lig maçı bulunamadı")
            else:
                errors.append(f"nesine.com HTTP {nes_resp.status_code}")
        except Exception as exc:
            errors.append(f"nesine.com: {exc}")

        return (
            [],
            make_source_diagnostic(
                self.SOURCE_NAME,
                ok=False,
                http_status=last_status,
                records=0,
                url=IDDAA_EVENTS_URL,
                note="Resmi İddaa uç noktasına erişilemedi; TheOddsAPI-Fallback kullanılacak",
                error="; ".join(errors) if errors else "Veri alınamadı",
            ),
        )

    def fetch_league(
        self,
        league_id: LeagueId | str,
        *,
        force_refresh: bool = False,
    ) -> tuple[list[IddaaMatchOdds], dict[str, Any]]:
        norm_lg = normalize_league_id_str(league_id)
        all_matches, diag = self.fetch_program(force_refresh=force_refresh)
        lg_matches = [m for m in all_matches if normalize_league_id_str(m.league_id) == norm_lg]
        lg_diag = dict(diag)
        lg_diag["records"] = len(lg_matches)
        lg_diag["ok"] = bool(diag.get("ok")) and len(lg_matches) > 0
        if diag.get("ok"):
            lg_diag["note"] = f"{len(lg_matches)} maç resmi İddaa oranı"
        return lg_matches, lg_diag


def _solve_market_implied_lambdas(
    p_home: float,
    p_draw: float,
    p_away: float,
    p_over25: float | None,
) -> tuple[float, float]:
    """The Odds API 1X2 (+ 2.5 Üst) piyasa olasılıklarından zımni (lambda_home, lambda_away) çözer."""
    from engine.predictors.poisson import predict_score_distribution
    if p_over25 is not None and 0.03 < p_over25 < 0.97:
        lo_t, hi_t = 0.55, 5.80
        for _ in range(18):
            mid_t = 0.5 * (lo_t + hi_t)
            p_ov = 1.0 - math.exp(-mid_t) * (1.0 + mid_t + 0.5 * mid_t * mid_t)
            if p_ov < p_over25:
                lo_t = mid_t
            else:
                hi_t = mid_t
        total_goals = 0.5 * (lo_t + hi_t)
    else:
        # Beraberlik olasılığı düşükse toplam gol beklentisi yükselir
        clamped_draw = min(0.42, max(0.12, p_draw))
        total_goals = min(4.20, max(1.60, 3.65 - 3.80 * clamped_draw))

    target_diff = p_home - p_away
    lo_s, hi_s = 0.08, 0.92
    for _ in range(18):
        mid_s = 0.5 * (lo_s + hi_s)
        cand = predict_score_distribution(
            expected_home_goals_override=mid_s * total_goals,
            expected_away_goals_override=(1.0 - mid_s) * total_goals,
        )
        diff = cand.home_win_prob - cand.away_win_prob
        if diff < target_diff:
            lo_s = mid_s
        else:
            hi_s = mid_s

    share = 0.5 * (lo_s + hi_s)
    return round(share * total_goals, 4), round((1.0 - share) * total_goals, 4)


def _margin_odd(prob: float, payout: float, *, floor_odd: float = 1.05, cap_odd: float = 45.0) -> float:
    safe_p = max(1e-4, min(0.995, float(prob)))
    return round(min(cap_odd, max(floor_odd, payout / safe_p)), 2)


def build_the_odds_fallback(
    league_id: str,
    home_team: str,
    away_team: str,
    kickoff_utc: str | None,
    market_data: Mapping[str, Any] | None,
) -> IddaaMatchOdds | None:
    """Yalnızca gerçek The Odds API piyasa verisi mevcutsa dürüst TheOddsAPI-Fallback oranı üretir."""
    if not isinstance(market_data, Mapping) or not market_data:
        return None

    norm_lg = normalize_league_id_str(league_id)
    h_name = normalize_team_name(home_team)
    a_name = normalize_team_name(away_team)
    if not norm_lg or not h_name or not a_name:
        return None

    raw_bm = market_data.get("bookmakers_count")
    if raw_bm is None:
        raw_bm = market_data.get("bookmaker_count")
    if raw_bm is not None:
        try:
            if float(raw_bm) <= 0.0:
                return None
        except (TypeError, ValueError):
            pass

    def _float_field(*keys: str) -> float | None:
        for k in keys:
            v = market_data.get(k)
            if v is not None:
                try:
                    fv = float(v)
                    if math.isfinite(fv):
                        return fv
                except (TypeError, ValueError):
                    continue
        return None

    odd_h = _valid_odd(_float_field("odds_home"))
    odd_d = _valid_odd(_float_field("odds_draw"))
    odd_a = _valid_odd(_float_field("odds_away"))

    p_h = _float_field("p_home", "market_p_home")
    p_d = _float_field("p_draw", "market_p_draw")
    p_a = _float_field("p_away", "market_p_away")

    if (p_h is None or p_d is None or p_a is None) and (
        odd_h is not None and odd_d is not None and odd_a is not None
    ):
        dv = devig_three_way(odd_h, odd_d, odd_a)
        if dv is not None:
            p_h, p_d, p_a = dv[0], dv[1], dv[2]

    if (
        p_h is None
        or p_d is None
        or p_a is None
        or p_h <= 0.0
        or p_d <= 0.0
        or p_a <= 0.0
    ):
        return None

    tot_1x2 = p_h + p_d + p_a
    if tot_1x2 <= 0.0:
        return None
    p_h /= tot_1x2
    p_d /= tot_1x2
    p_a /= tot_1x2

    if odd_h is not None and odd_d is not None and odd_a is not None:
        odds_1x2 = {"1": odd_h, "X": odd_d, "2": odd_a}
    else:
        odds_1x2 = {
            "1": _margin_odd(p_h, 0.94, floor_odd=1.02),
            "X": _margin_odd(p_d, 0.94, floor_odd=1.02),
            "2": _margin_odd(p_a, 0.94, floor_odd=1.02),
        }

    odd_over = _valid_odd(_float_field("odds_over25"))
    odd_under = _valid_odd(_float_field("odds_under25"))
    p_over = _float_field("p_over25", "market_p_over25")
    p_under = _float_field("p_under25", "market_p_under25")
    if p_over is None and odd_over is not None and odd_under is not None:
        dv_ou = devig_two_way(odd_over, odd_under)
        if dv_ou is not None:
            p_over, p_under = dv_ou

    lam_h, lam_a = _solve_market_implied_lambdas(p_h, p_d, p_a, p_over)
    from engine.predictors.poisson import predict_score_distribution

    implied_dist = predict_score_distribution(
        expected_home_goals_override=lam_h,
        expected_away_goals_override=lam_a,
    )

    if odd_over is not None and odd_under is not None:
        odds_ou25 = {"Alt": odd_under, "Üst": odd_over}
    else:
        eff_over = (
            p_over
            if (p_over is not None and 0.0 < p_over < 1.0)
            else implied_dist.over_25_prob
        )
        eff_under = (
            p_under
            if (p_under is not None and 0.0 < p_under < 1.0)
            else max(1e-4, 1.0 - eff_over)
        )
        odds_ou25 = {
            "Alt": _margin_odd(eff_under, 0.94, floor_odd=1.02),
            "Üst": _margin_odd(eff_over, 0.94, floor_odd=1.02),
        }

    p_btts_yes = min(0.98, max(0.02, implied_dist.btts_yes_prob))
    odds_btts = {
        "KG Var": _margin_odd(p_btts_yes, 0.86, floor_odd=1.05),
        "KG Yok": _margin_odd(1.0 - p_btts_yes, 0.86, floor_odd=1.05),
    }

    odds_ht_ft: dict[str, float] = {}
    for item in implied_dist.all_ht_ft:
        odds_ht_ft[item.code] = _margin_odd(item.prob, 0.84, floor_odd=1.05)

    return IddaaMatchOdds(
        league_id=norm_lg,
        home_team=h_name,
        away_team=a_name,
        kickoff_utc=kickoff_utc,
        mbs=1,
        odds_source=THE_ODDS_FALLBACK_SOURCE_NAME,
        odds_1x2=odds_1x2,
        odds_ou25=odds_ou25,
        odds_btts=odds_btts,
        odds_ht_ft=odds_ht_ft,
    )


def build_iddaa_odds_map(
    teams: Sequence[Team],
    *,
    league_id: LeagueId | str,
    resolver: TeamAliasResolver | None = None,
    iddaa_matches: Sequence[IddaaMatchOdds] | None = None,
    market_odds: Mapping[tuple[int, int], Mapping[str, Any]] | None = None,
) -> dict[tuple[int, int], dict[str, Any]]:
    """Pipeline içinde (home_team_id, away_team_id) anahtarlı İddaa + TheOddsAPI-Fallback haritası üretir."""
    from engine.scrapers.fusion import TeamAliasResolver as _TeamAliasResolver

    alias = resolver or _TeamAliasResolver(teams)
    alias.register_teams(teams)
    name_by_id = {t.id: t.name for t in teams if t.id is not None}
    norm_lg = normalize_league_id_str(league_id)

    out: dict[tuple[int, int], dict[str, Any]] = {}
    if iddaa_matches:
        for im in iddaa_matches:
            if normalize_league_id_str(im.league_id) != norm_lg:
                continue
            hid = alias.resolve_team_id(im.home_team)
            aid = alias.resolve_team_id(im.away_team)
            if hid is None or aid is None or hid == aid:
                continue
            out[(hid, aid)] = im.to_dict()

    if market_odds:
        for (hid, aid), m_entry in market_odds.items():
            if (hid, aid) in out:
                continue
            h_name = name_by_id.get(hid, "")
            a_name = name_by_id.get(aid, "")
            if not h_name or not a_name:
                continue
            fb = build_the_odds_fallback(norm_lg, h_name, a_name, None, m_entry)
            if fb is not None:
                out[(hid, aid)] = fb.to_dict()
    return out


def _extract_team_info(raw_team: Any) -> tuple[str, int | None]:
    if isinstance(raw_team, Mapping):
        name = clean_text(raw_team.get("name"))
        raw_id = raw_team.get("id")
        tid: int | None = None
        if raw_id is not None:
            try:
                tid = int(raw_id)
            except (TypeError, ValueError):
                tid = None
        return name, tid
    return clean_text(raw_team), None


def _lookup_cycle_market_entry(
    cycle_market_odds: Mapping[Any, Any] | None,
    *,
    match_key: str,
    home_id: int | None,
    away_id: int | None,
    canon_home: str,
    canon_away: str,
) -> Mapping[str, Any] | None:
    if not isinstance(cycle_market_odds, Mapping) or not cycle_market_odds:
        return None
    from engine.ledger import canonical_team_slug

    if match_key in cycle_market_odds and isinstance(cycle_market_odds[match_key], Mapping):
        return cycle_market_odds[match_key]
    if home_id is not None and away_id is not None:
        for cand_k in ((home_id, away_id), f"{home_id}:{away_id}"):
            val = cycle_market_odds.get(cand_k)
            if isinstance(val, Mapping):
                return val
    for k, val in cycle_market_odds.items():
        if not isinstance(val, Mapping):
            continue
        vh = clean_text(val.get("home_team"))
        va = clean_text(val.get("away_team"))
        if vh and va and canonical_team_slug(vh) == canon_home and canonical_team_slug(va) == canon_away:
            return val
        if isinstance(k, str) and canon_home and canon_away and canon_home in k and canon_away in k:
            if k.find(canon_home) < k.find(canon_away):
                return val
    return None


def resolve_iddaa_odds_for_bulletin(
    bulletin: Mapping[str, Any],
    *,
    cycle_iddaa_odds: Mapping[Any, Any] | None = None,
    cycle_market_odds: Mapping[Any, Any] | None = None,
    raw_iddaa_matches: Sequence[IddaaMatchOdds] | None = None,
    allow_network: bool = True,
    cache_path: Path | None = None,
) -> dict[str, dict[str, Any]]:
    """Bültendeki maçları canonical_match_key altında Iddaa-TR veya TheOddsAPI-Fallback ile eşler."""
    from engine.ledger import canonical_match_key, canonical_team_slug, parse_utc_datetime
    from engine.scrapers.fusion import TeamAliasResolver as _TeamAliasResolver

    leagues_raw = bulletin.get("leagues")
    if not isinstance(leagues_raw, list):
        return {}

    official_pool: list[IddaaMatchOdds] = list(raw_iddaa_matches or ())
    pre_keyed_official: dict[str, dict[str, Any]] = {}
    pre_pair_official: dict[tuple[int, int], dict[str, Any]] = {}
    pre_keyed_fallback: dict[str, dict[str, Any]] = {}
    pre_pair_fallback: dict[tuple[int, int], dict[str, Any]] = {}

    if isinstance(cycle_iddaa_odds, Mapping):
        for raw_k, raw_v in cycle_iddaa_odds.items():
            entry_obj = (
                raw_v
                if isinstance(raw_v, IddaaMatchOdds)
                else (IddaaMatchOdds.from_mapping(raw_v) if isinstance(raw_v, Mapping) else None)
            )
            if entry_obj is None:
                continue
            entry_dict = entry_obj.to_dict()
            is_official = entry_obj.odds_source == IDDAA_TR_SOURCE_NAME
            if is_official and raw_iddaa_matches is None:
                official_pool.append(entry_obj)
            pair_tuple: tuple[int, int] | None = None
            if (
                isinstance(raw_k, tuple)
                and len(raw_k) == 2
                and isinstance(raw_k[0], int)
                and isinstance(raw_k[1], int)
            ):
                pair_tuple = (raw_k[0], raw_k[1])
            elif isinstance(raw_k, str) and ":" in raw_k and "|" not in raw_k:
                parts = raw_k.split(":", 1)
                if parts[0].isdigit() and parts[1].isdigit():
                    pair_tuple = (int(parts[0]), int(parts[1]))

            if pair_tuple is not None:
                if is_official:
                    pre_pair_official[pair_tuple] = entry_dict
                else:
                    pre_pair_fallback[pair_tuple] = entry_dict
            elif isinstance(raw_k, str):
                if is_official:
                    pre_keyed_official[raw_k] = entry_dict
                else:
                    pre_keyed_fallback[raw_k] = entry_dict

    if raw_iddaa_matches is None and not official_pool:
        if allow_network:
            with IddaaTrAdapter(cache_path=cache_path) as adapter:
                fetched, _ = adapter.fetch_program()
                official_pool.extend(fetched)
        elif cache_path is not None and Path(cache_path).is_file():
            with IddaaTrAdapter(cache_path=cache_path) as adapter:
                cached = adapter.load_cached_program(allow_stale=False)
                if cached:
                    official_pool.extend(cached)

    pool_by_league: dict[str, list[IddaaMatchOdds]] = {}
    for item in official_pool:
        pool_by_league.setdefault(normalize_league_id_str(item.league_id), []).append(item)

    resolved: dict[str, dict[str, Any]] = {}

    for lg in leagues_raw:
        if not isinstance(lg, Mapping):
            continue
        raw_lg_id = clean_text(lg.get("id"))
        norm_lg = normalize_league_id_str(raw_lg_id)
        if not raw_lg_id or not norm_lg:
            continue
        season = clean_text(lg.get("season") or bulletin.get("season") or DEFAULT_SEASON)
        matches_raw = lg.get("matches")
        if not isinstance(matches_raw, list):
            continue

        league_team_names: list[str] = []
        for m in matches_raw:
            if isinstance(m, Mapping):
                hn, _ = _extract_team_info(m.get("home_team"))
                an, _ = _extract_team_info(m.get("away_team"))
                if hn:
                    league_team_names.append(hn)
                if an:
                    league_team_names.append(an)
        resolver = _TeamAliasResolver(league_team_names)

        for match in matches_raw:
            if not isinstance(match, Mapping):
                continue
            home_name, home_id = _extract_team_info(match.get("home_team"))
            away_name, away_id = _extract_team_info(match.get("away_team"))
            raw_date = match.get("match_date")
            if not home_name or not away_name or raw_date is None:
                continue
            try:
                kickoff_dt = parse_utc_datetime(raw_date)
            except (TypeError, ValueError):
                continue

            m_key = canonical_match_key(raw_lg_id, season, home_name, away_name, kickoff_dt)

            # 1. Doğrudan veya takım eşleşmeli resmi Iddaa-TR kaydı
            if m_key in pre_keyed_official:
                resolved[m_key] = dict(pre_keyed_official[m_key])
                continue
            if home_id is not None and away_id is not None and (home_id, away_id) in pre_pair_official:
                entry_copy = dict(pre_pair_official[(home_id, away_id)])
                entry_copy["league_id"] = raw_lg_id
                resolved[m_key] = entry_copy
                continue

            matched_iddaa: IddaaMatchOdds | None = None
            for cand in pool_by_league.get(norm_lg, ()):
                if not (
                    resolver.same_team(home_name, cand.home_team)
                    and resolver.same_team(away_name, cand.away_team)
                ):
                    continue
                if cand.kickoff_utc:
                    try:
                        cand_dt = parse_utc_datetime(cand.kickoff_utc)
                        if abs((cand_dt.date() - kickoff_dt.date()).days) > 4:
                            continue
                    except (TypeError, ValueError):
                        pass
                matched_iddaa = cand
                break

            if matched_iddaa is not None:
                matched_dict = matched_iddaa.to_dict()
                matched_dict["league_id"] = raw_lg_id
                resolved[m_key] = matched_dict
                continue

            # 2. Dürüst TheOddsAPI-Fallback (yalnızca gerçek piyasa verisi varsa)
            if m_key in pre_keyed_fallback:
                resolved[m_key] = dict(pre_keyed_fallback[m_key])
                continue
            if home_id is not None and away_id is not None and (home_id, away_id) in pre_pair_fallback:
                fb_copy = dict(pre_pair_fallback[(home_id, away_id)])
                fb_copy["league_id"] = raw_lg_id
                fb_copy.setdefault("kickoff_utc", kickoff_dt.isoformat())
                resolved[m_key] = fb_copy
                continue

            canon_home = canonical_team_slug(home_name, resolver)
            canon_away = canonical_team_slug(away_name, resolver)
            market_entry = _lookup_cycle_market_entry(
                cycle_market_odds,
                match_key=m_key,
                home_id=home_id,
                away_id=away_id,
                canon_home=canon_home,
                canon_away=canon_away,
            )
            if market_entry is None:
                pred = match.get("prediction")
                if isinstance(pred, Mapping) and isinstance(pred.get("market_comparison"), Mapping):
                    market_entry = pred["market_comparison"]

            if market_entry is not None:
                fb_obj = build_the_odds_fallback(
                    raw_lg_id,
                    home_name,
                    away_name,
                    kickoff_dt.isoformat(),
                    market_entry,
                )
                if fb_obj is not None:
                    fb_dict = fb_obj.to_dict()
                    fb_dict["league_id"] = raw_lg_id
                    resolved[m_key] = fb_dict

    return resolved
