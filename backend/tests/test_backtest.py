from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.strategies.common.backtest import BacktestCosts, run_backtest

DAY0 = date(2026, 1, 1)
FREE = BacktestCosts(initial_capital=1000, cost_bps_per_side=0, slippage_bps_per_side=0)


def rows(*items):
    return [
        {"date": DAY0 + timedelta(days=i), "open": o, "high": max(o, c, l), "low": l, "close": c, "volume": 1,
         "enter": e, "exit": x, "label": "signal", **extra}
        for i, (o, l, c, e, x, extra) in enumerate(items)
    ]


def test_fills_at_the_next_open_with_exact_profit():
    data = rows((10, 10, 10, True, False, {}), (20, 19, 25, False, True, {}), (30, 29, 31, False, False, {}))
    result = run_backtest(data, DAY0, FREE)
    trade = result["trades"][0]
    assert (trade["entry_price"], trade["exit_price"], trade["quantity"], trade["net_pnl"]) == (20, 30, 50, 500)
    assert result["summary"]["total_return_pct"] == pytest.approx(50)
    assert result["summary"]["win_rate_pct"] == 100
    assert result["summary"]["profit_factor"] is None


def test_costs_and_slippage_reduce_the_result():
    data = rows((10, 10, 10, True, False, {}), (20, 20, 20, False, True, {}), (20, 20, 20, False, False, {}))
    result = run_backtest(data, DAY0, BacktestCosts(initial_capital=10_000, cost_bps_per_side=100, slippage_bps_per_side=100))
    trade = result["trades"][0]
    buy, sell, quantity = 20 * 1.01, 20 * 0.99, int(10_000 // (20 * 1.01 * 1.01))
    assert trade["quantity"] == quantity
    assert trade["net_pnl"] == pytest.approx(quantity * (sell * 0.99 - buy * 1.01))
    assert result["summary"]["final_equity"] == pytest.approx(10_000 + trade["net_pnl"])


def test_stop_and_gap_through_stop():
    stop = {"stop_loss": 18.0}
    hit = rows((10, 10, 20, True, False, stop), (20, 19, 20, False, False, {}), (20, 17, 19, False, False, {}))
    assert run_backtest(hit, DAY0, FREE)["trades"][0]["exit_price"] == 18
    gap = rows((10, 10, 20, True, False, stop), (20, 19, 20, False, False, {}), (15, 14, 16, False, False, {}))
    assert run_backtest(gap, DAY0, FREE)["trades"][0]["exit_price"] == 15


def test_trailing_stop_only_acts_from_the_next_day():
    data = rows((10, 10, 20, True, False, {"stop_loss": 15.0}),
                (20, 18, 30, False, False, {"trailing_stop": 27.0}),
                (30, 26, 29, False, False, {"trailing_stop": 27.0}))
    trade = run_backtest(data, DAY0, FREE)["trades"][0]
    assert (trade["exit_date"], trade["exit_price"]) == (DAY0 + timedelta(days=2), 27)


def test_drawdown_and_open_position_closed_at_the_end():
    data = rows((10, 10, 10, True, False, {}), (10, 10, 20, False, False, {}), (20, 10, 10, False, False, {}))
    result = run_backtest(data, DAY0, FREE)
    assert result["summary"]["max_drawdown_pct"] == pytest.approx(-50)
    assert result["trades"][0]["exit_reason"] == "End of test window"
    assert result["summary"]["cagr_pct"] is None


def test_signal_just_before_the_window_is_used_but_earlier_ones_are_not():
    data = rows((10, 10, 10, True, False, {}), (10, 10, 10, False, False, {}), (10, 10, 10, False, False, {}))
    assert run_backtest(data, DAY0 + timedelta(days=1), FREE)["summary"]["trade_count"] == 1
    assert run_backtest(data, DAY0 + timedelta(days=2), FREE)["summary"]["trade_count"] == 0


def test_no_trades():
    summary = run_backtest(rows((10, 10, 10, False, False, {})), DAY0, FREE)["summary"]
    assert (summary["trade_count"], summary["win_rate_pct"], summary["sharpe_ratio"]) == (0, None, None)
