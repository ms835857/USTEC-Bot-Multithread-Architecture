"""
Pre-Market Liquidity Sweep Strategy (VSA Enhanced).
Extracted 100% from USTEC_Tested_V1.py.
"""

from datetime import datetime, timezone
import MetaTrader5 as mt5
import config
import web_server
from utils import helpers
from .base_strategy import BaseStrategy

class PreMarketSweepStrategy(BaseStrategy):
    @property
    def strategy_name(self) -> str:
        return "PreMarket_Sweep"

    @property
    def magic_number(self) -> int:
        return config.MAGIC_NUMBERS["PreMarket_Sweep"]

    def run_strategy_step(self, symbol: str, corr_symbol: str, mt5_lock=None, logger=None) -> None:
        current_hour = datetime.now(timezone.utc).hour
        if not helpers.is_premarket(current_hour) and current_hour not in [14, 15]:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action=f"Outside Window (13:00-15:00 UTC). Current: {current_hour}:00"
            )
            return

        pm_high, pm_low, source = helpers.get_premarket_range_v2(symbol)
        if pm_low is None:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="PreMarket Range Not Available"
            )
            return

        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return

        sweep_threshold = pm_low * 0.9985
        web_server.update_strategy_state(
            self.strategy_name, self.magic_number,
            status="RUNNING",
            last_action="Scanning for Pre-Market Sweep Target..."
        )

        if tick.ask < sweep_threshold:
            upper, lower = pm_low + 15.0, pm_low - 20.0
            vsa_data = helpers.get_vsa_analysis(symbol, mt5.TIMEFRAME_M1)
            triggered, pattern, conf = helpers.check_ltf_trigger_v4_advanced(symbol, lower, upper, aggressive=True)

            if triggered and conf >= 85:
                account = mt5.account_info()
                if account is None:
                    return
                sl = min(pm_low - 8.0, tick.ask - 15.0)
                tp_distance = abs(pm_high - tick.ask) * 0.8
                tp = tick.ask + max(tp_distance, 20.0)

                ticket = helpers.execute_buy_trade(
                    symbol, tick.ask, sl, tp, account.balance,
                    f"PreMkt-Sweep-{pattern}", self.magic_number,
                    confidence_score=conf,
                    vsa_signal=vsa_data['signal'],
                    vsa_rv=vsa_data['rv'],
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
                        logger.info(f"PreMarket Sweep executed. Ticket: {ticket}")
