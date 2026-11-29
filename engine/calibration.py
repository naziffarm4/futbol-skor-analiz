"""Karneden ders alan otomatik sıcaklık ölçekleme (Temperature Scaling) kalibrasyon modülü."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from engine.config import CURRENT_MODEL_VERSION
from engine.models.schemas import ALL_HT_FT_CODES

MIN_TEMPERATURE: float = 0.80
MAX_TEMPERATURE: float = 1.35
DEFAULT_MIN_SAMPLES: int = 30
DEFAULT_IMPROVEMENT_THRESHOLD: float = 0.002
HISTORICAL_PRIOR_TEMPERATURE: float = 1.0

_LOG_LOSS_EPS: float = 1e-15
_POWER_SCALE_EPS: float = 1e-12
_GOLDEN_INV_PHI: float = (math.sqrt(5.0) - 1.0) / 2.0


def _normalize_probs(
    p_home: float,
    p_draw: float,
    p_away: float,
) -> tuple[float, float, float]:
    ph = float(p_home) if math.isfinite(p_home) and p_home > 0.0 else 0.0
    pd = float(p_draw) if math.isfinite(p_draw) and p_draw > 0.0 else 0.0
    pa = float(p_away) if math.isfinite(p_away) and p_away > 0.0 else 0.0
    total = ph + pd + pa
    if total <= 1e-15:
        return (1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0)
    return (ph / total, pd / total, pa / total)


def _round_basis_points(
    raw_weights: Sequence[float],
    target_bp: int,
    tie_ranks: Sequence[int],
) -> list[int]:
    """Toplamı tam target_bp (10000 baz puan = 1.0000) olacak şekilde en büyük kalanla yuvarlar."""
    n = len(raw_weights)
    if n == 0 or target_bp <= 0:
        return [0] * n
    w_sum = sum(max(0.0, w) for w in raw_weights)
    if w_sum > 1e-12:
        scaled = [(max(0.0, w) / w_sum) * target_bp for w in raw_weights]
    else:
        scaled = [target_bp / n for _ in raw_weights]
    floors = [int(math.floor(x + 1e-12)) for x in scaled]
    rem = target_bp - sum(floors)
    if rem > 0:
        order = sorted(
            range(n),
            key=lambda i: (-(scaled[i] - floors[i]), -scaled[i], tie_ranks[i]),
        )
        for idx in order[:rem]:
            floors[idx] += 1
    elif rem < 0:
        order = sorted(
            range(n),
            key=lambda i: (scaled[i] - floors[i], scaled[i], -tie_ranks[i]),
        )
        for idx in order:
            if rem == 0:
                break
            if floors[idx] > 0:
                floors[idx] -= 1
                rem += 1
    return floors


def apply_temperature_scaling(
    p_home: float,
    p_draw: float,
    p_away: float,
    temperature: float,
) -> tuple[float, float, float]:
    """1X2 olasılıklarını log-olasılık (power) sıcaklık ölçeklemesiyle normalize eder."""
    nh, nd, na = _normalize_probs(p_home, p_draw, p_away)
    if not math.isfinite(temperature) or temperature <= 0.0:
        return (nh, nd, na)
    t = min(MAX_TEMPERATURE, max(MIN_TEMPERATURE, float(temperature)))
    if abs(t - 1.0) < 1e-9:
        return (nh, nd, na)

    inv_t = 1.0 / t
    wh = max(_POWER_SCALE_EPS, nh) ** inv_t
    wd = max(_POWER_SCALE_EPS, nd) ** inv_t
    wa = max(_POWER_SCALE_EPS, na) ** inv_t
    total = wh + wd + wa
    if total <= 0.0 or not math.isfinite(total):
        return (nh, nd, na)
    return (wh / total, wd / total, wa / total)


def rescale_ht_ft_marginals(
    ht_ft_probs: Mapping[str, float],
    scaled_1x2: tuple[float, float, float],
) -> dict[str, float]:
    """9'lu İY/MS dağılımını yeni 1X2 marjinalleriyle tam tutarlı (sum == 1.0000) yeniden ölçekler."""
    nh, nd, na = _normalize_probs(scaled_1x2[0], scaled_1x2[1], scaled_1x2[2])
    bp_home, bp_draw, bp_away = _round_basis_points((nh, nd, na), 10000, (0, 1, 2))

    rounded_ht_ft: dict[str, float] = {}
    for ft_sign, bp_target in (("1", bp_home), ("X", bp_draw), ("2", bp_away)):
        grp_codes = (f"1/{ft_sign}", f"X/{ft_sign}", f"2/{ft_sign}")
        grp_raw: list[float] = []
        for code in grp_codes:
            raw_val = ht_ft_probs.get(code, 0.0)
            grp_raw.append(float(raw_val) if math.isfinite(raw_val) and raw_val > 0.0 else 0.0)
        grp_ties = [ALL_HT_FT_CODES.index(c) for c in grp_codes]
        grp_bps = _round_basis_points(grp_raw, bp_target, grp_ties)
        for c, bp in zip(grp_codes, grp_bps, strict=True):
            rounded_ht_ft[c] = round(bp / 10000.0, 4)

    return {code: rounded_ht_ft[code] for code in ALL_HT_FT_CODES}


@dataclass(frozen=True, slots=True)
class CalibrationState:
    """Canlı veya tarihsel kalibrasyon durumunu ve doğrulama Log-Loss metriklerini taşır."""

    temperature: float = 1.0
    active: bool = False
    source: str = "neutral"
    settled_matches_used: int = 0
    min_samples_required: int = DEFAULT_MIN_SAMPLES
    improvement_threshold: float = DEFAULT_IMPROVEMENT_THRESHOLD
    log_loss_before: float | None = None
    log_loss_after: float | None = None
    log_loss_improvement: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "temperature": round(float(self.temperature), 4),
            "active": bool(self.active),
            "source": str(self.source),
            "settled_matches_used": int(self.settled_matches_used),
            "min_samples_required": int(self.min_samples_required),
            "improvement_threshold": round(float(self.improvement_threshold), 6),
            "log_loss_before": (
                round(float(self.log_loss_before), 4)
                if self.log_loss_before is not None
                else None
            ),
            "log_loss_after": (
                round(float(self.log_loss_after), 4)
                if self.log_loss_after is not None
                else None
            ),
            "log_loss_improvement": (
                round(float(self.log_loss_improvement), 4)
                if self.log_loss_improvement is not None
                else None
            ),
        }


@dataclass(frozen=True, slots=True)
class _CalibrationSample:
    sort_key: tuple[int, float, int]
    p_home: float
    p_draw: float
    p_away: float
    outcome_idx: int


def _read_field(rec: Mapping[str, Any] | Any, *keys: str) -> Any:
    for key in keys:
        val = rec.get(key) if isinstance(rec, Mapping) else getattr(rec, key, None)
        if val is not None:
            return val
    return None


def _parse_timestamp_epoch(raw: Any) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        dt = raw.astimezone(UTC) if raw.tzinfo is not None else raw.replace(tzinfo=UTC)
        return dt.timestamp()
    if isinstance(raw, date):
        return datetime(raw.year, raw.month, raw.day, tzinfo=UTC).timestamp()
    text = str(raw).strip()
    if not text:
        return None
    if text.endswith(("Z", "z")):
        text = f"{text[:-1]}+00:00"
    try:
        if len(text) == 10 and text[4] == "-" and text[7] == "-":
            d = date.fromisoformat(text)
            return datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp()
        dt = datetime.fromisoformat(text)
        dt_utc = dt.astimezone(UTC) if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
        return dt_utc.timestamp()
    except ValueError:
        return None


def _extract_outcome_idx(rec: Mapping[str, Any] | Any) -> int | None:
    hs = _read_field(rec, "home_score", "home_goals")
    as_ = _read_field(rec, "away_score", "away_goals")
    if hs is not None and as_ is not None and not isinstance(hs, bool) and not isinstance(as_, bool):
        try:
            h_int = int(hs)
            a_int = int(as_)
            return 0 if h_int > a_int else (1 if h_int == a_int else 2)
        except (TypeError, ValueError):
            pass

    code_raw = _read_field(rec, "actual_1x2")
    if code_raw is not None:
        code = str(code_raw).strip().upper()
        if code == "1":
            return 0
        if code == "X":
            return 1
        if code == "2":
            return 2
    return None


def _extract_ordered_samples(records: Sequence[Mapping[str, Any] | Any]) -> list[_CalibrationSample]:
    samples: list[_CalibrationSample] = []
    for idx, rec in enumerate(records):
        raw_ph = _read_field(rec, "p_home")
        raw_pd = _read_field(rec, "p_draw")
        raw_pa = _read_field(rec, "p_away")
        if raw_ph is None or raw_pd is None or raw_pa is None:
            continue
        if isinstance(raw_ph, bool) or isinstance(raw_pd, bool) or isinstance(raw_pa, bool):
            continue
        try:
            f_ph = float(raw_ph)
            f_pd = float(raw_pd)
            f_pa = float(raw_pa)
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(f_ph) and math.isfinite(f_pd) and math.isfinite(f_pa)):
            continue
        if f_ph < 0.0 or f_pd < 0.0 or f_pa < 0.0 or (f_ph + f_pd + f_pa) <= 1e-9:
            continue

        outcome_idx = _extract_outcome_idx(rec)
        if outcome_idx is None:
            continue

        nh, nd, na = _normalize_probs(f_ph, f_pd, f_pa)
        epoch = _parse_timestamp_epoch(_read_field(rec, "kickoff_utc", "match_date", "settled_at"))
        sort_key = (0, epoch, idx) if epoch is not None else (1, float(idx), idx)
        samples.append(
            _CalibrationSample(
                sort_key=sort_key,
                p_home=nh,
                p_draw=nd,
                p_away=na,
                outcome_idx=outcome_idx,
            )
        )

    samples.sort(key=lambda s: s.sort_key)
    return samples


def _mean_log_loss(samples: Sequence[_CalibrationSample], temperature: float) -> float:
    if not samples:
        return 0.0
    total_ll = 0.0
    for s in samples:
        scaled = apply_temperature_scaling(s.p_home, s.p_draw, s.p_away, temperature)
        target_p = scaled[s.outcome_idx]
        total_ll += -math.log(max(_LOG_LOSS_EPS, min(1.0, target_p)))
    return total_ll / len(samples)


def _optimize_temperature_on_samples(samples: Sequence[_CalibrationSample]) -> float:
    if not samples:
        return 1.0

    step = 0.005
    grid_count = int(round((MAX_TEMPERATURE - MIN_TEMPERATURE) / step)) + 1
    best_t = 1.0
    best_loss = _mean_log_loss(samples, 1.0)

    for i in range(grid_count):
        cand_t = min(MAX_TEMPERATURE, MIN_TEMPERATURE + i * step)
        cand_loss = _mean_log_loss(samples, cand_t)
        if cand_loss < best_loss - 1e-12:
            best_loss = cand_loss
            best_t = cand_t

    lo = max(MIN_TEMPERATURE, best_t - step)
    hi = min(MAX_TEMPERATURE, best_t + step)
    c = hi - _GOLDEN_INV_PHI * (hi - lo)
    d = lo + _GOLDEN_INV_PHI * (hi - lo)
    fc = _mean_log_loss(samples, c)
    fd = _mean_log_loss(samples, d)

    for _ in range(32):
        if abs(hi - lo) < 1e-7:
            break
        if fc <= fd:
            hi = d
            d = c
            fd = fc
            c = hi - _GOLDEN_INV_PHI * (hi - lo)
            fc = _mean_log_loss(samples, c)
        else:
            lo = c
            c = d
            fc = fd
            d = lo + _GOLDEN_INV_PHI * (hi - lo)
            fd = _mean_log_loss(samples, d)

    mid = 0.5 * (lo + hi)
    mid_loss = _mean_log_loss(samples, mid)
    final_t = mid if mid_loss < best_loss - 1e-12 else best_t
    return min(MAX_TEMPERATURE, max(MIN_TEMPERATURE, final_t))


def optimize_temperature(records: Sequence[Mapping[str, Any] | Any]) -> float:
    """Verilen kayıt kümesi üzerinde ortalama 1X2 Log-Loss'u minimize eden sıcaklığı döndürür."""
    samples = _extract_ordered_samples(records)
    return round(_optimize_temperature_on_samples(samples), 4)


def fit_temperature_from_records(
    records: Sequence[Mapping[str, Any]],
    *,
    min_samples: int = DEFAULT_MIN_SAMPLES,
    improvement_threshold: float = DEFAULT_IMPROVEMENT_THRESHOLD,
) -> CalibrationState:
    """Kronolojik %60 eğitim / %40 doğrulama bölünmesi ve aşırı-uyum kalkanıyla T uydurur."""
    eff_min = max(2, int(min_samples))
    eff_thresh = max(0.0, float(improvement_threshold))
    ordered = _extract_ordered_samples(records)
    n = len(ordered)

    if n < eff_min:
        return CalibrationState(
            temperature=1.0,
            active=False,
            source="neutral",
            settled_matches_used=n,
            min_samples_required=eff_min,
            improvement_threshold=eff_thresh,
        )

    raw_train_end = max(1, int(n * 0.60))
    val_count = min(n - 1, max(5, n - raw_train_end))
    train_end = max(1, n - val_count)
    train_slice = ordered[:train_end]
    val_slice = ordered[train_end:]

    raw_best_t = _optimize_temperature_on_samples(train_slice)
    fitted_t = round(raw_best_t, 4)

    ll_before = _mean_log_loss(val_slice, 1.0)
    ll_after = _mean_log_loss(val_slice, fitted_t)
    improvement = ll_before - ll_after

    if improvement >= eff_thresh and abs(fitted_t - 1.0) >= 1e-4:
        return CalibrationState(
            temperature=fitted_t,
            active=True,
            source="live_ledger_feedback",
            settled_matches_used=n,
            min_samples_required=eff_min,
            improvement_threshold=eff_thresh,
            log_loss_before=round(ll_before, 4),
            log_loss_after=round(ll_after, 4),
            log_loss_improvement=round(improvement, 4),
        )

    return CalibrationState(
        temperature=1.0,
        active=False,
        source="live_ledger_neutral_locked",
        settled_matches_used=n,
        min_samples_required=eff_min,
        improvement_threshold=eff_thresh,
        log_loss_before=round(ll_before, 4),
        log_loss_after=round(ll_after, 4),
        log_loss_improvement=round(improvement, 4),
    )


def _deduplicate_settled_records(
    settled_records: Sequence[Mapping[str, Any]],
) -> list[Mapping[str, Any]]:
    by_key: dict[str, tuple[int, Mapping[str, Any]]] = {}
    keyless: list[tuple[int, Mapping[str, Any]]] = []

    for idx, rec in enumerate(settled_records):
        raw_key = rec.get("match_key") if isinstance(rec, Mapping) else getattr(rec, "match_key", None)
        m_key = str(raw_key or "").strip()
        if not m_key:
            keyless.append((idx, rec))
            continue
        existing = by_key.get(m_key)
        if existing is None:
            by_key[m_key] = (idx, rec)
            continue
        prev_idx, prev_rec = existing
        cand_ts = str(_read_field(rec, "settled_at") or "")
        prev_ts = str(_read_field(prev_rec, "settled_at") or "")
        if cand_ts and (not prev_ts or cand_ts < prev_ts):
            by_key[m_key] = (prev_idx, rec)

    combined = [*by_key.values(), *keyless]
    combined.sort(key=lambda pair: pair[0])
    return [pair[1] for pair in combined]


def resolve_calibration_state(
    settled_records: Sequence[Mapping[str, Any]],
    *,
    historical_prior_temp: float = HISTORICAL_PRIOR_TEMPERATURE,
    min_samples: int = DEFAULT_MIN_SAMPLES,
    improvement_threshold: float = DEFAULT_IMPROVEMENT_THRESHOLD,
    model_version: str | None = CURRENT_MODEL_VERSION,
) -> CalibrationState:
    """Canlı karne yeterliyse karneden, değilse tarihsel öncelden veya nötr 1.0'dan durumu çözer."""
    eff_min = max(2, int(min_samples))
    eff_thresh = max(0.0, float(improvement_threshold))
    filtered_records = (
        [r for r in settled_records if _read_field(r, "model_version") == model_version]
        if model_version is not None
        else list(settled_records)
    )
    deduped = _deduplicate_settled_records(filtered_records)
    valid_samples = _extract_ordered_samples(deduped)
    n = len(valid_samples)

    if n >= eff_min:
        return fit_temperature_from_records(
            deduped,
            min_samples=eff_min,
            improvement_threshold=eff_thresh,
        )

    if math.isfinite(historical_prior_temp) and historical_prior_temp > 0.0:
        prior_t = round(min(MAX_TEMPERATURE, max(MIN_TEMPERATURE, float(historical_prior_temp))), 4)
    else:
        prior_t = 1.0

    if abs(prior_t - 1.0) >= 1e-4:
        return CalibrationState(
            temperature=prior_t,
            active=True,
            source="historical_prior",
            settled_matches_used=n,
            min_samples_required=eff_min,
            improvement_threshold=eff_thresh,
        )

    return CalibrationState(
        temperature=1.0,
        active=False,
        source="neutral",
        settled_matches_used=n,
        min_samples_required=eff_min,
        improvement_threshold=eff_thresh,
    )
