"""Maç öncesi değişmez (append-only) tahmin defteri ve kanonik maç anahtarı modülü."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import tempfile
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from engine.config import CURRENT_MODEL_VERSION, PROJECT_ROOT
from engine.predictors.dc_fit import DEFAULT_DC_CARRY_WEIGHT, DEFAULT_DC_REG_LAMBDA
from engine.predictors.poisson import DEFAULT_DIXON_COLES_RHO
from engine.predictors.ratings import DEFAULT_TIME_DECAY_XI
from engine.scrapers.fusion import TeamAliasResolver, fold_ascii

logger = logging.getLogger(__name__)

GENESIS_PREV_HASH: str = "GENESIS"
DEFAULT_LEDGER_DIR: Path = PROJECT_ROOT / "engine" / "data" / "ledger"
_SHADOW_NO_INJURY_KEYS: tuple[str, ...] = (
    "lambda_home",
    "lambda_away",
    "prob_home_win",
    "prob_draw",
    "prob_away_win",
    "prob_over_25",
    "prob_btts_yes",
)

DEFAULT_PARAMS_SNAPSHOT: dict[str, float] = {
    "reg_lambda": float(DEFAULT_DC_REG_LAMBDA),
    "carry_weight": float(DEFAULT_DC_CARRY_WEIGHT),
    "time_decay_xi": float(DEFAULT_TIME_DECAY_XI),
    "default_rho": float(DEFAULT_DIXON_COLES_RHO),
}
PARAMS_SNAPSHOT: dict[str, float] = DEFAULT_PARAMS_SNAPSHOT

_DEFAULT_ALIAS_RESOLVER = TeamAliasResolver()


def parse_utc_datetime(value: str | date | datetime) -> datetime:
    """ISO-8601 dizgesi, date veya datetime nesnesini saat dilimi farkındalıklı UTC datetime'a çevirir."""
    if isinstance(value, datetime):
        return value.astimezone(UTC) if value.tzinfo is not None else value.replace(tzinfo=UTC)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=UTC)
    cleaned = str(value).strip()
    if not cleaned:
        raise ValueError("Tarih/saat dizgesi boş olamaz.")
    if cleaned.endswith(("Z", "z")):
        cleaned = f"{cleaned[:-1]}+00:00"
    if len(cleaned) == 10 and cleaned[4] == "-" and cleaned[7] == "-":
        parsed_d = date.fromisoformat(cleaned)
        return datetime(parsed_d.year, parsed_d.month, parsed_d.day, tzinfo=UTC)
    parsed_dt = datetime.fromisoformat(cleaned)
    return parsed_dt.astimezone(UTC) if parsed_dt.tzinfo is not None else parsed_dt.replace(tzinfo=UTC)


def canonical_team_slug(raw_name: str, resolver: TeamAliasResolver | None = None) -> str:
    """Kulüp adı varyantlarını ('Fenerbahçe', 'Fenerbahce SK') tek kanonik anahtara indirger."""
    alias = resolver or _DEFAULT_ALIAS_RESOLVER
    slug = alias.canonical_key(raw_name)
    return slug if slug else fold_ascii(raw_name)


def canonical_match_key(
    league_id: str,
    season: str,
    home_name: str,
    away_name: str,
    kickoff_date: str | date | datetime,
) -> str:
    """Deterministik maç anahtarı: '{league_id}|{season}|{canon_home}|{canon_away}|{YYYY-MM-DD}'."""
    canon_home = canonical_team_slug(home_name)
    canon_away = canonical_team_slug(away_name)
    iso_date = parse_utc_datetime(kickoff_date).date().isoformat()
    return f"{league_id.strip().lower()}|{season.strip()}|{canon_home}|{canon_away}|{iso_date}"


def load_ledger_records(ledger_path: Path) -> list[dict[str, Any]]:
    """JSONL defter dosyasını UTF-8 olarak güvenli okur; bozuk/boş satırları uyarıyla atlar."""
    path = Path(ledger_path)
    if not path.is_file():
        return []
    records: list[dict[str, Any]] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        logger.warning("Defter dosyası okunamadı (%s): %s", path, exc)
        return []

    for line_no, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError as exc:
            logger.warning("Bozuk JSONL satırı atlandı (%s:%d): %s", path, line_no, exc)
            continue
        if not isinstance(obj, dict):
            logger.warning("Sözlük olmayan JSONL satırı atlandı (%s:%d).", path, line_no)
            continue
        records.append(obj)
    return records


def compute_record_hash(record: Mapping[str, Any]) -> str:
    """Kaydın `record_hash` alanı hariç kanonik JSON SHA-256 hex özetini üretir."""
    payload = {k: v for k, v in record.items() if k != "record_hash"}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _last_valid_record_hash(records: Sequence[Mapping[str, Any]]) -> str:
    if not records:
        return GENESIS_PREV_HASH
    raw_last = records[-1].get("record_hash")
    if isinstance(raw_last, str) and raw_last.strip():
        return raw_last.strip()
    return GENESIS_PREV_HASH


def seal_new_ledger_records(
    existing_records: Sequence[Mapping[str, Any]],
    new_records: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Mevcut kayıtları değiştirmeden yalnızca yeni kayıtlara prev_hash ve record_hash mühürler."""
    prev_hash = _last_valid_record_hash(existing_records)
    sealed: list[dict[str, Any]] = []
    for raw_rec in new_records:
        rec = {k: v for k, v in raw_rec.items() if k not in ("prev_hash", "record_hash")}
        rec["prev_hash"] = prev_hash
        rec_hash = compute_record_hash(rec)
        rec["record_hash"] = rec_hash
        prev_hash = rec_hash
        sealed.append(rec)
    return sealed


def rechain_records_preserving_legacy(
    records: Sequence[Mapping[str, Any]],
    *,
    start_index: int = 0,
) -> list[dict[str, Any]]:
    """Eski (hash'siz) kayıtlara dokunmadan start_index sonrasındaki hash'li kayıt zincirini günceller."""
    eff_start = max(0, int(start_index))
    out: list[dict[str, Any]] = [dict(r) for r in records[:eff_start]]
    prev_hash = _last_valid_record_hash(out)
    for raw_rec in records[eff_start:]:
        rec = dict(raw_rec)
        raw_hash = rec.get("record_hash")
        if raw_hash is None:
            out.append(rec)
            prev_hash = GENESIS_PREV_HASH
            continue
        rec["prev_hash"] = prev_hash
        rec_hash = compute_record_hash(rec)
        rec["record_hash"] = rec_hash
        prev_hash = rec_hash
        out.append(rec)
    return out


def verify_ledger_hash_chain(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Defter kayıtlarının SHA-256 hash zincirini doğrular; eski hash'siz kayıtları ayrı sayar."""
    checked_count = 0
    legacy_unhashed_count = 0
    broken_indices: list[int] = []

    for idx, rec in enumerate(records):
        raw_hash = rec.get("record_hash")
        if "record_hash" not in rec or raw_hash is None:
            if rec.get("prev_hash") is not None:
                broken_indices.append(idx)
            else:
                legacy_unhashed_count += 1
            continue

        checked_count += 1
        if idx == 0:
            expected_prev = GENESIS_PREV_HASH
        else:
            prev_raw = records[idx - 1].get("record_hash")
            expected_prev = (
                prev_raw.strip()
                if isinstance(prev_raw, str) and prev_raw.strip()
                else GENESIS_PREV_HASH
            )

        if (
            not isinstance(raw_hash, str)
            or not raw_hash.strip()
            or rec.get("prev_hash") != expected_prev
            or raw_hash != compute_record_hash(rec)
        ):
            broken_indices.append(idx)

    return {
        "valid": len(broken_indices) == 0,
        "checked_count": checked_count,
        "legacy_unhashed_count": legacy_unhashed_count,
        "broken_indices": broken_indices,
    }


def _normalize_shadow_no_injury(raw: Any) -> dict[str, float] | None:
    if not isinstance(raw, Mapping):
        return None
    out: dict[str, float] = {}
    for key in _SHADOW_NO_INJURY_KEYS:
        val = raw.get(key)
        if val is None or isinstance(val, bool):
            return None
        try:
            fval = float(val)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(fval):
            return None
        out[key] = round(fval, 6)
    return out


def _write_jsonl_atomic(target: Path, records: list[dict[str, Any]]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.stem}_",
        suffix=".tmp",
        dir=str(target.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            for rec in records:
                handle.write(json.dumps(rec, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def merge_jsonl_records(
    primary_path: Path,
    backup_path: Path,
    *,
    output_path: Path | None = None,
    key_fields: tuple[str, ...] = ("match_key", "model_version"),
    sort_field: str = "frozen_at",
) -> list[dict[str, Any]]:
    """İki JSONL dosyasını en erken kaydı koruyarak (asla üzerine yazmadan) birleştirir."""
    primary = Path(primary_path)
    backup = Path(backup_path)
    combined = load_ledger_records(primary) + load_ledger_records(backup)

    by_key: dict[tuple[str, ...], dict[str, Any]] = {}
    for rec in combined:
        key = tuple(str(rec.get(field, "")).strip() for field in key_fields)
        if not all(key):
            continue
        existing = by_key.get(key)
        if existing is None:
            by_key[key] = rec
            continue
        cand_ts = str(rec.get(sort_field) or "")
        exist_ts = str(existing.get(sort_field) or "")
        if cand_ts and (not exist_ts or cand_ts < exist_ts):
            if existing.get("actual_ht_ft") is not None and rec.get("actual_ht_ft") is None:
                enriched = dict(rec)
                for ht_field in (
                    "ht_home_score",
                    "ht_away_score",
                    "actual_ht_ft",
                    "hit_ht_ft_top1",
                    "hit_ht_ft_top3",
                    "log_loss_ht_ft",
                ):
                    enriched[ht_field] = existing.get(ht_field)
                by_key[key] = enriched
            else:
                by_key[key] = rec
        elif existing.get("actual_ht_ft") is None and rec.get("actual_ht_ft") is not None:
            enriched = dict(existing)
            for ht_field in (
                "ht_home_score",
                "ht_away_score",
                "actual_ht_ft",
                "hit_ht_ft_top1",
                "hit_ht_ft_top3",
                "log_loss_ht_ft",
            ):
                enriched[ht_field] = rec.get(ht_field)
            by_key[key] = enriched

    merged = rechain_records_preserving_legacy(
        sorted(
            by_key.values(),
            key=lambda r: (
                str(r.get(sort_field) or ""),
                tuple(str(r.get(f, "")) for f in key_fields),
            ),
        )
    )
    target = Path(output_path) if output_path is not None else primary
    if merged or output_path is not None:
        _write_jsonl_atomic(target, merged)
    return merged


def _extract_team_name(raw_team: Any) -> str:
    if isinstance(raw_team, Mapping):
        return str(raw_team.get("name") or "").strip()
    return str(raw_team or "").strip()


def freeze_bulletin_predictions(
    bulletin: Mapping[str, Any],
    ledger_path: Path,
    *,
    now_utc: datetime | None = None,
    model_version: str = CURRENT_MODEL_VERSION,
    params_snapshot: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Henüz başlamamış (kickoff_utc > now) maçların saf model tahminlerini deftere dondurur."""
    target = Path(ledger_path)
    now = parse_utc_datetime(now_utc) if now_utc is not None else datetime.now(UTC)
    existing = load_ledger_records(target)

    existing_keys: set[tuple[str, str]] = set()
    existing_fixtures: set[tuple[str, str, str, str, int, str]] = set()
    for rec in existing:
        rec_key = str(rec.get("match_key", "")).strip()
        rec_ver = str(rec.get("model_version") or CURRENT_MODEL_VERSION).strip()
        if rec_key:
            existing_keys.add((rec_key, rec_ver))
        lg_id = str(rec.get("league_id", "")).strip().lower()
        seas = str(rec.get("season", "")).strip()
        c_home = str(rec.get("canon_home") or canonical_team_slug(str(rec.get("home_team", ""))))
        c_away = str(rec.get("canon_away") or canonical_team_slug(str(rec.get("away_team", ""))))
        rnd = int(rec.get("round") or 0)
        if lg_id and seas and c_home and c_away and rnd > 0:
            existing_fixtures.add((lg_id, seas, c_home, c_away, rnd, rec_ver))

    base_params: dict[str, Any] = dict(DEFAULT_PARAMS_SNAPSHOT)
    if params_snapshot is not None:
        base_params.update(params_snapshot)

    newly_appended: list[dict[str, Any]] = []
    leagues_raw = bulletin.get("leagues")
    leagues = leagues_raw if isinstance(leagues_raw, list) else []

    for lg in leagues:
        if not isinstance(lg, Mapping):
            continue
        league_id = str(lg.get("id", "")).strip()
        if not league_id:
            continue
        league_name = str(lg.get("name") or league_id).strip()
        season = str(lg.get("season") or bulletin.get("season") or "").strip()
        matches_raw = lg.get("matches")
        matches = matches_raw if isinstance(matches_raw, list) else []

        for match in matches:
            if not isinstance(match, Mapping):
                continue
            if str(match.get("status", "SCHEDULED")).strip().upper() != "SCHEDULED":
                continue
            pred = match.get("prediction")
            if not isinstance(pred, Mapping):
                continue
            raw_kickoff = match.get("match_date")
            if raw_kickoff is None:
                continue
            try:
                kickoff_dt = parse_utc_datetime(raw_kickoff)
            except (TypeError, ValueError):
                continue

            # Değişmezlik kuralı: Başlama düdüğü çalmış/geçmiş hiçbir maç dondurulamaz veya değiştirilemez.
            if kickoff_dt <= now:
                continue

            home_team = _extract_team_name(match.get("home_team"))
            away_team = _extract_team_name(match.get("away_team"))
            if not home_team or not away_team:
                continue

            canon_home = canonical_team_slug(home_team)
            canon_away = canonical_team_slug(away_team)
            m_key = canonical_match_key(league_id, season, home_team, away_team, kickoff_dt)
            round_num = int(match.get("round") or 0)
            fixture_sig = (league_id.lower(), season, canon_home, canon_away, round_num, model_version)

            if (m_key, model_version) in existing_keys:
                continue
            if round_num > 0 and fixture_sig in existing_fixtures:
                continue

            rec_params = dict(base_params)
            if pred.get("rho") is not None:
                rec_params["rho"] = float(pred["rho"])

            pred_home = int(pred.get("predicted_home_score", 0))
            pred_away = int(pred.get("predicted_away_score", 0))
            market_comp = pred.get("market_comparison")

            record: dict[str, Any] = {
                "match_key": m_key,
                "league_id": league_id,
                "league_name": league_name,
                "season": season,
                "round": round_num,
                "canon_home": canon_home,
                "canon_away": canon_away,
                "home_team": home_team,
                "away_team": away_team,
                "kickoff_utc": kickoff_dt.isoformat(),
                "frozen_at": now.isoformat(),
                "model_version": model_version,
                "params_snapshot": rec_params,
                "predicted_home_score": pred_home,
                "predicted_away_score": pred_away,
                "predicted_ht_home_score": int(pred.get("predicted_ht_home_score", 0)),
                "predicted_ht_away_score": int(pred.get("predicted_ht_away_score", 0)),
                "predicted_score": f"{pred_home}-{pred_away}",
                "ht_ft_prediction": str(pred.get("ht_ft_prediction", "X/X")),
                "p_home": float(pred.get("p_home", 0.0)),
                "p_draw": float(pred.get("p_draw", 0.0)),
                "p_away": float(pred.get("p_away", 0.0)),
                "p_over25": float(pred.get("p_over25", 0.0)),
                "p_under25": float(pred.get("p_under25", 0.0)),
                "p_btts_yes": float(pred.get("p_btts_yes", 0.0)),
                "p_btts_no": float(pred.get("p_btts_no", 0.0)),
                "confidence_rate": float(pred.get("confidence_rate", 0.0)),
                "top_scores_json": list(pred.get("top_scores_json") or []),
                "top_ht_ft_json": list(pred.get("top_ht_ft_json") or []),
                "all_ht_ft_json": list(pred.get("all_ht_ft_json") or []),
                "market_comparison": (
                    dict(market_comp) if isinstance(market_comp, Mapping) else None
                ),
                "shadow_no_injury": _normalize_shadow_no_injury(pred.get("shadow_no_injury")),
            }

            existing_keys.add((m_key, model_version))
            if round_num > 0:
                existing_fixtures.add(fixture_sig)
            newly_appended.append(record)

    target.parent.mkdir(parents=True, exist_ok=True)
    if newly_appended:
        newly_appended = seal_new_ledger_records(existing, newly_appended)
        with target.open("a", encoding="utf-8") as handle:
            for rec in newly_appended:
                handle.write(json.dumps(rec, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
    elif not target.exists():
        target.touch()

    return existing + newly_appended
