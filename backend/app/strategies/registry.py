"""The strategies this platform offers, in display order."""

from __future__ import annotations

from app.strategies.atr.service import AtrStrategy
from app.strategies.bollinger.service import BollingerStrategy
from app.strategies.common.base import StrategyService
from app.strategies.donchian.service import DonchianStrategy
from app.strategies.ema_crossover.service import EmaCrossoverStrategy
from app.strategies.macd.service import MacdStrategy
from app.strategies.momentum.service import MomentumStrategy
from app.strategies.rsi.service import RsiStrategy

STRATEGIES: dict[str, StrategyService] = {
    strategy.key: strategy
    for strategy in (
        RsiStrategy(), MomentumStrategy(), BollingerStrategy(), AtrStrategy(),
        MacdStrategy(), EmaCrossoverStrategy(), DonchianStrategy(),
    )
}
