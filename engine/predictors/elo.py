"""Gol farkı çarpanlı ve sezon geçişi ortalamaya dönüşlü saf Python futbol Elo derecelendirme sistemi."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from engine.predictors.poisson import MAX_EXPECTED_GOALS, MIN_EXPECTED_GOALS


@dataclass(slots=True)
class EloConfig:
    """Futbol Elo derecelendirme ve 1X2 olasılık dönüşüm hiperparametreleri."""

    initial_rating: float = 1500.0
    k_factor: float = 22.0
    home_advantage: float = 65.0
    season_reversion: float = 0.28
    draw_base: float = 0.265
    draw_scale: float = 285.0


class EloRatingSystem:
    """Maç sonuçlarından sıralı güncellenen ve 1X2 / beklenen gol üreten futbol Elo modeli."""

    def __init__(
        self,
        config: EloConfig | None = None,
        *,
        ratings: Mapping[int | str, float] | None = None,
    ) -> None:
        self.config: EloConfig = config if config is not None else EloConfig()
        self.ratings: dict[int | str, float] = (
            {tid: float(r) for tid, r in ratings.items()} if ratings is not None else {}
        )
        self.default_new_team_rating: float = self.config.initial_rating

    def get_rating(self, team_id: int | str) -> float:
        """Takımın güncel Elo puanını; ilk kez görülüyorsa varsayılan yeni takım puanını döndürür."""
        return self.ratings.get(team_id, self.default_new_team_rating)

    def predict_1x2(self, home_id: int | str, away_id: int | str) -> tuple[float, float, float]:
        """İç saha avantajlı Elo farkından toplamı tam 1.0 olan (p_home, p_draw, p_away) üretir."""
        elo_diff = self.get_rating(home_id) + self.config.home_advantage - self.get_rating(away_id)
        expected_home = 1.0 / (1.0 + 10.0 ** (-elo_diff / 400.0))

        raw_draw = self.config.draw_base * math.exp(-0.5 * (elo_diff / self.config.draw_scale) ** 2)
        p_draw = min(0.40, max(0.04, raw_draw))

        p_home = min(1.0 - p_draw - 1e-4, max(1e-4, expected_home - 0.5 * p_draw))
        p_away = max(1e-4, 1.0 - p_home - p_draw)
        tot = p_home + p_draw + p_away
        return (p_home / tot, p_draw / tot, p_away / tot)

    def expected_goals_from_elo(
        self,
        home_id: int | str,
        away_id: int | str,
        *,
        avg_total_goals: float = 2.65,
    ) -> tuple[float, float]:
        """Elo güç farkını 2.5 Üst / KG Var / İY-MS değerlendirmesi için (lambda, mu) çiftine eşler."""
        elo_diff = self.get_rating(home_id) + self.config.home_advantage - self.get_rating(away_id)
        share_h = 1.0 / (1.0 + 10.0 ** (-elo_diff / 400.0))
        raw_lam = avg_total_goals * (0.18 + 0.64 * share_h)
        raw_mu = avg_total_goals - raw_lam
        lam = round(min(MAX_EXPECTED_GOALS, max(MIN_EXPECTED_GOALS, raw_lam)), 4)
        mu = round(min(MAX_EXPECTED_GOALS, max(MIN_EXPECTED_GOALS, raw_mu)), 4)
        return lam, mu

    def update_match(
        self,
        home_id: int | str,
        away_id: int | str,
        home_goals: int,
        away_goals: int,
        *,
        weight: float = 1.0,
    ) -> tuple[float, float]:
        """Tek bir maç sonucuna göre ln(|gd|+1) gol farkı çarpanıyla ev ve deplasman Elo puanlarını günceller."""
        r_h = self.get_rating(home_id)
        r_a = self.get_rating(away_id)
        if home_goals > away_goals:
            s_h = 1.0
        elif home_goals == away_goals:
            s_h = 0.5
        else:
            s_h = 0.0

        e_h = 1.0 / (1.0 + 10.0 ** (-(r_h + self.config.home_advantage - r_a) / 400.0))
        gd_mult = 1.0 + math.log(abs(int(home_goals) - int(away_goals)) + 1.0)
        delta = self.config.k_factor * gd_mult * weight * (s_h - e_h)

        new_h = r_h + delta
        new_a = r_a - delta
        self.ratings[home_id] = new_h
        self.ratings[away_id] = new_a
        return new_h, new_a

    def start_new_season(self, active_team_ids: Sequence[int | str] | None = None) -> None:
        """Sezon başında mevcut takımları ortalamaya yaklaştırır; yeni çıkan takımlara alt %25 önsel puanı atar."""
        rev = self.config.season_reversion
        init_r = self.config.initial_rating

        if self.ratings:
            sorted_vals = sorted(self.ratings.values())
            k = max(1, len(sorted_vals) // 4)
            bottom25_mean = sum(sorted_vals[:k]) / k
            promo_rating = (1.0 - rev) * bottom25_mean + rev * init_r
            self.default_new_team_rating = promo_rating

            for tid, old_r in list(self.ratings.items()):
                self.ratings[tid] = (1.0 - rev) * old_r + rev * init_r

            if active_team_ids is not None:
                for tid in active_team_ids:
                    if tid not in self.ratings:
                        self.ratings[tid] = promo_rating
        else:
            self.default_new_team_rating = init_r
            if active_team_ids is not None:
                for tid in active_team_ids:
                    self.ratings.setdefault(tid, init_r)
