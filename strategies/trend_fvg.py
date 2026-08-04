"""
Trend FVG Strategy.
Extracted 100% from USTEC_Tested_V1.py.
"""

from datetime import datetime, timezone
import MetaTrader5 as mt5
import config
import web_server
from utils import helpers
from .base_strategy import BaseStrategy

class TrendFVGStrategy(BaseStrategy):
    @property
    def strategy_name(self) -> str:
        return "Trend_FVG"

    @property
    def magic_number(self) -> int:
        return config.MAGIC_NUMBERS["Trend_FVG"]

    def run_strategy_step(self, symbol: str, corr_symbol: str, mt5_lock=None, logger=None) -> None:
        current_hour = datetime.now(timezone.utc).hour
        if current_hour == 14:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="NY Open Volatility Hour Blocked (14:00-15:00 UTC)"
            )
            return

        if 15 <= current_hour < 16:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="Silver Bullet Window Active (FVG Deprioritized)"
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

        fvg_bot, fvg_top, ob_high, ob_low, vp_data = helpers.find_fvg_and_ob(symbol)
        if fvg_bot is None:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="No Active FVG / OrderBlock Zone"
            )
            return

        if not helpers.check_price_above_vwap(symbol):
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="Global Filter: Price Below VWAP"
            )
            return

        vol_safe, atr, _ = helpers.check_volatility_and_chop_v2(symbol)
        if not vol_safe:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="Volatility Filter Unsafe"
            )
            return

        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return

        web_server.update_strategy_state(
            self.strategy_name, self.magic_number,
            status="RUNNING",
            last_action="Scanning for Trend FVG Entry Zone..."
        )

        entry_zone_top, entry_zone_bot = fvg_bot + 5.0, ob_low - 5.0
        if entry_zone_bot <= tick.ask <= entry_zone_top:
            conf_boost = 10 if helpers.check_sp500_confluence_optional() else 0
            triggered, pattern, conf = helpers.check_ltf_trigger_v3_vsa(symbol, entry_zone_bot, entry_zone_top, aggressive=True)
            if triggered:
                account = mt5.account_info()
                if account is None:
                    return
                sl = ob_low - 8.0
                sl_distance = abs(tick.ask - sl)
                if sl_distance < 25:
                    return

                tp = helpers.calculate_dynamic_tp(tick.ask, sl, atr, vp_data, multiplier=2.5)

                ticket = helpers.execute_buy_trade(
                    symbol, tick.ask, sl, tp, account.balance,
                    f"Trend-FVG-{pattern}", self.magic_number,
                    confidence_score=conf + conf_boost,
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
                        logger.info(f"Trend FVG executed. Ticket: {ticket}")
