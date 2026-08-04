"""
EMA20 Bounce Strategy.
Extracted 100% from USTEC_Tested_V1.py.
"""

from datetime import datetime, timezone
import MetaTrader5 as mt5
import config
import web_server
from utils import helpers
from .base_strategy import BaseStrategy

class EMABounceStrategy(BaseStrategy):
    @property
    def strategy_name(self) -> str:
        return "EMA20_Bounce"

    @property
    def magic_number(self) -> int:
        return config.MAGIC_NUMBERS["EMA20_Bounce"]

    def run_strategy_step(self, symbol: str, corr_symbol: str, mt5_lock=None, logger=None) -> None:
        current_hour = datetime.now(timezone.utc).hour
        if current_hour == 14:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="NY Open Volatility Hour Blocked (14:00-15:00 UTC)"
            )
            return

        h1_slope = helpers.get_h1_momentum_slope(symbol)
        if h1_slope == 'DECLINING':
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="H1 Momentum Declining. Waiting for stabilization."
            )
            return

        zone_low, zone_high = helpers.find_ema20_zone(symbol)
        if zone_low is None:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="EMA20 Zone Not Available"
            )
            return

        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return

        web_server.update_strategy_state(
            self.strategy_name, self.magic_number,
            status="RUNNING",
            last_action="Scanning for EMA20 Bounce Setup..."
        )

        if tick.ask <= zone_high * 1.002:
            triggered, pattern, conf = helpers.check_ltf_trigger_v4_advanced(symbol, zone_low, zone_high, aggressive=True)
            if triggered and conf >= 80:
                account = mt5.account_info()
                if account is None:
                    return
                sl = min(zone_low - 5.0, tick.ask - 15.0)
                risk_distance = abs(tick.ask - sl)
                tp = tick.ask + (risk_distance * 2)

                ticket = helpers.execute_buy_trade(
                    symbol, tick.ask, sl, tp, account.balance,
                    f"EMA20-Bounce-{pattern}", self.magic_number,
                    confidence_score=conf,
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
                        logger.info(f"EMA20 Bounce executed. Ticket: {ticket}")
