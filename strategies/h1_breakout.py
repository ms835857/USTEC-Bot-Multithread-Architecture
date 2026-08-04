"""
H1 Breakout Strategy.
Extracted 100% from USTEC_Tested_V1.py.
"""

import MetaTrader5 as mt5
import config
import web_server
from utils import helpers
from .base_strategy import BaseStrategy

class H1BreakoutStrategy(BaseStrategy):
    @property
    def strategy_name(self) -> str:
        return "H1_Breakout"

    @property
    def magic_number(self) -> int:
        return config.MAGIC_NUMBERS["H1_Breakout"]

    def run_strategy_step(self, symbol: str, corr_symbol: str, mt5_lock=None, logger=None) -> None:
        h1_slope = helpers.get_h1_momentum_slope(symbol)
        if h1_slope == 'DECLINING':
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="H1 Momentum Declining. Waiting for slope to stabilize."
            )
            return

        breakout_level = helpers.find_breakout_level(symbol)
        if breakout_level is None:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="Breakout Level Not Available"
            )
            return

        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return

        web_server.update_strategy_state(
            self.strategy_name, self.magic_number,
            status="RUNNING",
            last_action="Scanning for H1 Breakout Setup..."
        )

        if tick.ask > breakout_level * 1.001:
            triggered, pattern, conf = helpers.check_ltf_trigger_v4_advanced(symbol, breakout_level, breakout_level * 1.005, aggressive=True)
            if triggered or conf >= 70:
                account = mt5.account_info()
                if account is None:
                    return
                sl = breakout_level * 0.998
                tp = tick.ask + (tick.ask - sl) * 1.5

                ticket = helpers.execute_buy_trade(
                    symbol, tick.ask, sl, tp, account.balance,
                    f"H1-Breakout-{pattern}", self.magic_number,
                    confidence_score=max(conf, 70),
                    mt5_lock=mt5_lock
                )
                if ticket:
                    web_server.update_strategy_state(
                        self.strategy_name, self.magic_number,
                        status="POSITION_ACTIVE",
                        last_action=f"Trade Executed! Ticket #{ticket}",
                        position={"ticket": ticket, "entry_price": round(tick.ask, 2), "sl": round(sl, 2), "tp": round(tp, 2), "profit": 0.0}
                    )
                    if logger:
                        logger.info(f"H1 Breakout executed. Ticket: {ticket}")
