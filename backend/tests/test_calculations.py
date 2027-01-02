"""Strategy maths checked against published values, hand calculations and an independent pandas version."""

from __future__ import annotations

import math
from datetime import date

import pandas as pd
import pytest

from app.market_data import Bar
from app.strategies.atr.schemas import AtrParams
from app.strategies.bollinger.schemas import BollingerParams
from app.strategies.common.calendar import latest_expected_session, market_status, months_before
from app.strategies.common.indicators import ema, rolling_max, rolling_min, sma, wilder
from app.strategies.common.validation import InsufficientDataError, check_usable, clean_bars
from app.strategies.donchian.schemas import DonchianParams
from app.strategies.ema_crossover.schemas import EmaParams
from app.strategies.macd.schemas import MacdParams
from app.strategies.momentum.schemas import MomentumParams
from app.strategies.registry import STRATEGIES
from app.strategies.rsi.calculator import rsi_path
from app.strategies.rsi.schemas import RsiParams
from tests.helpers import make_bars, random_walk

BARS = make_bars(random_walk(7))
FRAME = pd.DataFrame([{"high": b.high, "low": b.low, "close": b.close, "volume": b.volume} for b in BARS])
ALL = list(STRATEGIES.values())


def last(key, params=None, bars=BARS):
    strategy = STRATEGIES[key]
    return strategy.build_rows(bars, params or strategy.params_model(), tail=1)[-1]


def seeded_ema(series: pd.Series, period: int) -> pd.Series:
    """EMA through pandas' own recursion, started from the SMA seed."""
    values = series.dropna()
    seeded = pd.concat([pd.Series([values.iloc[:period].mean()], index=[values.index[period - 1]]), values.iloc[period:]])
    return seeded.ewm(span=period, adjust=False).mean()


def test_rsi_matches_published_wilder_example():
    # StockCharts' widely used 14-period worksheet; first RSI is 70.53 and the next ones follow.
    closes = [44.3389, 44.0902, 44.1497, 43.6124, 44.3278, 44.8264, 45.0955, 45.4245, 45.8433, 46.0826, 45.8931,
              46.0328, 45.6140, 46.2820, 46.2820, 46.0028, 46.0328, 46.4116, 46.2222, 45.6439]
    path = rsi_path(make_bars(closes), 14)
    assert path[13] is None
    assert path[14:] == pytest.approx([70.53, 66.32, 66.55, 69.41, 66.36, 57.97], abs=0.06)


def test_average_rsi_uses_only_the_last_70_closes():
    row = last("rsi")
    assert row["average_rsi"] == pytest.approx((row["rsi_short"] + row["rsi_medium"] + row["rsi_long"]) / 3)
    assert last("rsi", bars=BARS[-70:])["average_rsi"] == row["average_rsi"]
    closes = FRAME["close"].iloc[-70:].reset_index(drop=True)
    delta = closes.diff()
    for period, key in ((22, "rsi_short"), (44, "rsi_medium"), (66, "rsi_long")):
        gain, loss = delta.clip(lower=0), -delta.clip(upper=0)
        avg_gain, avg_loss = gain[1 : period + 1].mean(), loss[1 : period + 1].mean()
        for i in range(period + 1, 70):
            avg_gain, avg_loss = avg_gain + (gain[i] - avg_gain) / period, avg_loss + (loss[i] - avg_loss) / period
        assert row[key] == pytest.approx(100 * avg_gain / (avg_gain + avg_loss), rel=1e-9)


def test_rsi_report_window_ends_at_the_ranked_value():
    strategy, params = STRATEGIES["rsi"], RsiParams()
    window = strategy.report_rows(BARS, params, 70)
    assert len(window) == 70
    assert window[-1]["average_rsi"] == last("rsi")["average_rsi"]


def test_momentum_matches_the_formula():
    row = last("momentum")
    series = pd.Series([b.close for b in BARS], index=pd.to_datetime([b.date for b in BARS]))
    now = series.iloc[-1]
    six = (now / series[: "2026-06-30"].iloc[-1] - 1) * 100
    twelve = (now / series[: "2025-12-31"].iloc[-1] - 1) * 100
    volatility = series.pct_change()["2026-01-01":].std() * math.sqrt(252) * 100
    assert row["return_short"] == pytest.approx(six)
    assert row["return_long"] == pytest.approx(twelve)
    assert row["volatility"] == pytest.approx(volatility)
    assert row["momentum_score"] == pytest.approx((six / volatility + twelve / volatility) / 2)


def test_bollinger_bands():
    row = last("bollinger")
    window = FRAME["close"].iloc[-20:]
    middle, deviation = window.mean(), window.std(ddof=0)
    assert row["middle"] == pytest.approx(middle)
    assert row["std"] == pytest.approx(deviation)
    assert row["upper"] == pytest.approx(middle + 2 * deviation)
    assert row["percent_b"] == pytest.approx((BARS[-1].close - middle + 2 * deviation) / (4 * deviation) * 100)
    assert row["bandwidth"] == pytest.approx(4 * deviation / middle * 100)


def test_atr_is_wilder_smoothed():
    previous = FRAME["close"].shift()
    ranges = pd.concat([FRAME.high - FRAME.low, (FRAME.high - previous).abs(), (FRAME.low - previous).abs()], axis=1).max(axis=1)[1:]
    seeded = pd.concat([pd.Series([ranges.iloc[:14].mean()]), ranges.iloc[14:]])
    expected = seeded.ewm(alpha=1 / 14, adjust=False).mean().iloc[-1]
    row = last("atr")
    assert row["atr"] == pytest.approx(expected)
    assert row["previous_high"] == pytest.approx(FRAME.high.iloc[-21:-1].max())
    assert row["previous_low"] == pytest.approx(FRAME.low.iloc[-21:-1].min())


def test_macd_and_ema():
    close = FRAME["close"]
    line = (seeded_ema(close, 12) - seeded_ema(close, 26)).dropna()
    signal = seeded_ema(line, 9)
    row = last("macd")
    assert row["macd"] == pytest.approx(line.iloc[-1])
    assert row["signal_line"] == pytest.approx(signal.iloc[-1])
    assert row["histogram"] == pytest.approx(line.iloc[-1] - signal.iloc[-1])
    trend = last("ema")
    for period, key in ((20, "ema_fast"), (50, "ema_slow"), (200, "ema_trend")):
        assert trend[key] == pytest.approx(seeded_ema(close, period).iloc[-1])


def test_donchian_channel_excludes_today():
    row = last("donchian")
    assert row["upper"] == pytest.approx(FRAME.high.iloc[-21:-1].max())
    assert row["lower"] == pytest.approx(FRAME.low.iloc[-21:-1].min())


def test_primitives():
    assert sma([1, 2, 3, 4], 2) == [None, 1.5, 2.5, 3.5]
    assert ema([1, 2, 3, 4], 3) == [None, None, 2, 3]
    assert wilder([None, 3, 3, 6], 2) == [None, None, 3, 4.5]
    values = random_walk(3, 200)
    frame = pd.Series(values)
    assert rolling_max(values, 20)[19:] == frame.rolling(20).max()[19:].tolist()
    assert rolling_min(values, 20)[19:] == frame.rolling(20).min()[19:].tolist()


@pytest.mark.parametrize("strategy", ALL, ids=lambda s: s.key)
def test_no_look_ahead(strategy):
    """Adding later bars must not change any value, signal or score already calculated."""
    params = strategy.params_model()
    full = strategy.build_rows(BARS, params)
    for cut in (400, 555, 700):
        partial = strategy.build_rows(BARS[:cut], params)
        assert partial == full[:cut]
        assert strategy.score(partial[-1], params) == strategy.score(full[cut - 1], params)


@pytest.mark.parametrize("strategy", ALL, ids=lambda s: s.key)
def test_minimum_bars_is_enough_and_enforced(strategy):
    params = strategy.params_model()
    required = strategy.minimum_bars(params)
    with pytest.raises(InsufficientDataError, match="only"):
        strategy.evaluate("X", "X", BARS[-(required - 1) :], params, BARS[-1].date)
    extra = 25 if strategy.key == "momentum" else 0  # needs the exact calendar dates, not a bar count
    result = strategy.evaluate("X", "X", BARS[-(required + extra) :], params, BARS[-1].date)
    assert math.isfinite(result.score)


@pytest.mark.parametrize("strategy", ALL, ids=lambda s: s.key)
def test_flat_prices_never_crash(strategy):
    bars = [Bar(b.date, 100.0, 100.0, 100.0, 100.0, 0, 100.0, True) for b in BARS]
    try:
        assert math.isfinite(strategy.evaluate("X", "X", bars, strategy.params_model(), bars[-1].date).score)
    except InsufficientDataError:
        pass


# ---------- signals ----------

def signals_for(key, closes, params=None, volumes=None):
    strategy = STRATEGIES[key]
    bars = make_bars(closes)
    if volumes:
        bars = [Bar(b.date, b.open, b.high, b.low, b.close, v, b.raw_close, True) for b, v in zip(bars, volumes)]
    return strategy.build_rows(bars, params or strategy.params_model())


WOBBLE = [100 + (i % 2) * 0.5 for i in range(60)]


def test_bollinger_breach_is_not_a_signal_until_confirmed():
    rows = signals_for("bollinger", [*WOBBLE, 92, 98.5])
    assert (rows[-2]["direction"], rows[-2]["enter"]) == ("NEUTRAL", False)
    assert "awaiting confirmation" in rows[-2]["label"]
    assert (rows[-1]["direction"], rows[-1]["enter"]) == ("BULLISH", True)
    immediate = signals_for("bollinger", [*WOBBLE, 92], BollingerParams(confirmation="none"))
    assert immediate[-1]["direction"] == "BULLISH"


def test_bollinger_rsi_confirmation_needs_an_extreme():
    strict = BollingerParams(confirmation="reentry_rsi", rsi_oversold=5)
    assert signals_for("bollinger", [*WOBBLE, 92, 98.5], strict)[-1]["direction"] == "NEUTRAL"
    loose = BollingerParams(confirmation="reentry_rsi", rsi_oversold=35)
    assert signals_for("bollinger", [*WOBBLE, 92, 98.5], loose)[-1]["direction"] == "BULLISH"


def test_bollinger_signal_expires():
    rows = signals_for("bollinger", [*WOBBLE, 92, *[98.5 + (i % 2) * 0.1 for i in range(8)]])
    assert rows[-8]["direction"] == "BULLISH"
    assert rows[-1]["direction"] == "NEUTRAL"


def test_atr_breakouts_need_volatility():
    assert signals_for("atr", [*WOBBLE, 106])[-1]["direction"] == "BULLISH"
    down = signals_for("atr", [*WOBBLE, 94])[-1]
    assert down["direction"] == "BEARISH" and down["stop_loss"] > down["close"]
    quiet = signals_for("atr", [*WOBBLE, 106], AtrParams(expansion_multiple=5))[-1]
    up = signals_for("atr", [*WOBBLE, 106])[-1]
    assert quiet["direction"] == ("BULLISH" if up["expansion"] >= 5 else "NEUTRAL")
    assert up["stop_loss"] == pytest.approx(up["close"] - 2 * up["atr"])
    assert signals_for("atr", WOBBLE)[-1]["label"] == "No breakout"


def test_donchian_volume_confirmation():
    closes = [*WOBBLE, 106]
    quiet = signals_for("donchian", closes)[-1]
    assert (quiet["direction"], quiet["volume_confirmation"]) == ("NEUTRAL", "Not confirmed")
    busy = signals_for("donchian", closes, volumes=[1000] * 60 + [2000])[-1]
    assert (busy["direction"], busy["volume_confirmation"]) == ("BULLISH", "Confirmed")
    missing = signals_for("donchian", closes, volumes=[0] * 61)[-1]
    assert (missing["direction"], missing["volume_confirmation"]) == ("BULLISH", "Unavailable")
    assert signals_for("donchian", closes, DonchianParams(require_volume=False))[-1]["direction"] == "BULLISH"


def test_donchian_volume_ignores_splits():
    bars = make_bars(WOBBLE)
    # A 1:2 split halves raw prices and doubles share volume; adjusted volume stays level.
    split = [Bar(b.date, b.open, b.high, b.low, b.close, 1000 if i < 50 else 2000, b.close * (2 if i < 50 else 1), True)
             for i, b in enumerate(bars)]
    row = STRATEGIES["donchian"].build_rows(split, DonchianParams())[50]
    assert row["volume_ratio"] == pytest.approx(1.0)


@pytest.mark.parametrize("key", ["macd", "ema"])
def test_crossovers_happen_once_per_turn(key):
    closes = [100 * 1.004**i for i in range(300)]
    closes += [closes[-1] * 0.99**i for i in range(1, 80)]
    closes += [closes[-1] * 1.01**i for i in range(1, 120)]
    rows = signals_for(key, closes)
    downs = [r for r in rows if "crossed below" in r["label"].lower() or r["label"] == "Bearish crossover" or r.get("crossover") == "Crossed below"]
    ups = [r for r in rows if r["label"] == "Bullish crossover" or r.get("crossover") == "Crossed above"]
    assert downs and ups
    assert downs[0]["date"] < ups[-1]["date"]


def test_rankings_put_the_best_first():
    strategy = STRATEGIES["ema"]
    rising = last("ema", bars=make_bars([100 * 1.002**i for i in range(400)]))
    falling = last("ema", bars=make_bars([100 * 0.998**i for i in range(400)]))
    assert strategy.score(rising, EmaParams()) > 0 > strategy.score(falling, EmaParams())
    assert (rising["direction"], falling["direction"]) == ("BULLISH", "BEARISH")


# ---------- validation ----------

def test_clean_bars_removes_bad_rows_and_future_rows():
    good = make_bars([100, 101, 102, 103])
    bad = Bar(good[1].date, 1, 2, 3, 2, 5, 2, True)  # low above high
    cleaned = clean_bars([good[2], good[0], good[2], bad, good[3]], as_of=good[2].date)
    assert [b.date for b in cleaned.bars] == [good[0].date, good[2].date]
    assert len(cleaned.warnings) == 2


def test_unadjusted_split_is_refused_but_adjusted_is_not():
    closes = [200.0] * 40 + [100.0] * 40
    raw = [Bar(b.date, c, c * 1.01, c * 0.99, c, 1, c, False) for b, c in zip(make_bars(closes), closes)]
    with pytest.raises(InsufficientDataError, match="split"):
        check_usable(raw, 60)
    check_usable(raw, 30)
    with pytest.raises(InsufficientDataError, match="split"):
        check_usable(raw, 30, influence=60)


def test_a_large_genuine_rise_is_not_mistaken_for_a_split():
    closes = [100.0] * 20 + [118.0] * 20
    check_usable([Bar(b.date, c, c, c, c, 1, c, False) for b, c in zip(make_bars(closes), closes)], 40)


def test_missing_latest_bar_is_reported():
    bars = make_bars([100.0] * 40)
    with pytest.raises(InsufficientDataError, match="No bar for 2027-01-01"):
        check_usable(bars, 20, market_date=date(2027, 1, 1))


@pytest.mark.parametrize(
    "model, values",
    [
        (RsiParams, {"short_period": 50}), (RsiParams, {"history_days": 60}), (MomentumParams, {"short_months": 12}),
        (MacdParams, {"fast_period": 30}), (EmaParams, {"slow_period": 10}), (BollingerParams, {"std_dev": 0}),
        (AtrParams, {"stop_multiple": float("nan")}), (DonchianParams, {"unknown": 1}),
    ],
)
def test_invalid_parameters_are_rejected(model, values):
    with pytest.raises(ValueError):
        model(**values)


def test_calendar():
    from datetime import datetime

    utc = lambda *a: datetime.fromisoformat(a[0] + "+05:30")  # noqa: E731
    assert latest_expected_session(utc("2027-01-02T16:00")) == date(2027, 1, 1)
    assert latest_expected_session(utc("2026-12-31T18:00")) == date(2026, 12, 30)
    assert latest_expected_session(utc("2026-12-31T19:30")) == date(2026, 12, 31)
    assert latest_expected_session(utc("2027-01-02T16:00"), frozenset({date(2027, 1, 1)})) == date(2026, 12, 31)
    assert market_status(utc("2027-01-01T10:00")) == "OPEN"
    assert market_status(utc("2027-01-01T16:00")) == "CLOSED"
    assert months_before(date(2026, 8, 31), 6) == date(2026, 2, 28)
    assert months_before(date(2026, 12, 31), 12) == date(2025, 12, 31)
    assert months_before(date(2026, 1, 15), 1) == date(2025, 12, 15)
