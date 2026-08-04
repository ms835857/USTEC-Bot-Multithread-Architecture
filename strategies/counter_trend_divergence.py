"""
Counter-Trend RSI Divergence Strategy.
Extracted 100% from USTEC_Tested_V1.py.
"""

import config
import web_server
from .base_strategy import BaseStrategy

class CounterTrendDivergenceStrategy(BaseStrategy):
    @property
    def strategy_name(self) -> str:
        return "Counter_Trend_Divergence"

    @property
    def magic_number(self) -> int:
        return config.MAGIC_NUMBERS["Counter_Trend_Divergence"]

    def run_strategy_step(self, symbol: str, corr_symbol: str, mt5_lock=None, logger=None) -> None:
        web_server.update_strategy_state(
            self.strategy_name, self.magic_number,
            status="DISABLED",
            last_action="RSI Counter-Trend Divergence Strategy Disabled"
        )
