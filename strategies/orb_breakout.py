"""
Opening Range Breakout (ORB) Strategy.
Extracted 100% from USTEC_Tested_V1.py.
"""

from datetime import datetime, timezone
import MetaTrader5 as mt5
import config
import web_server
from utils import helpers
from .base_strategy import BaseStrategy

class ORBBreakoutStrategy(BaseStrategy):
    @property
    def strategy_name(self) -> str:
        return "ORB_Breakout"

    @property
    def magic_number(self) -> int:
        return config.MAGIC_NUMBERS["ORB_Breakout"]

    def run_strategy_step(self, symbol: str, corr_symbol: str, mt5_lock=None, logger=None) -> None:
        if helpers.session_data.get("orb_traded_today", False):
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="ORB Already Traded Today (1 Setup/Session)"
            )
            return

        current_hour = datetime.now(timezone.utc).hour
        current_minute = datetime.now(timezone.utc).minute
        if current_hour < 14 or (current_hour == 17 and current_minute > 0):
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action=f"Outside Window (14:45-17:00 UTC). Current: {current_hour}:{current_minute:02d}"
            )
            return

        orb_high = helpers.session_data.get("orb_high")
        orb_low = helpers.session_data.get("orb_low")
        if orb_high is None or orb_low is None or orb_high == orb_low:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="Waiting for 14:30-14:45 ORB Establishment..."
            )
            return

        orb_range = orb_high - orb_low
        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return

        current_price = tick.ask
        price_pct = (orb_range / current_price) * 100 if current_price > 0 else 0

        if price_pct > 0.8 or price_pct < 0.2:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="ORB Range Out of Bounds"
            )
            return

        if current_price <= orb_high:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="RUNNING",
                last_action="Waiting for Breakout Above ORB High..."
            )
            return

        vol_pass, current_vol, avg_vol = helpers.get_orb_volume_filter(symbol)
        upper_zone = orb_high + 5.0
        lower_zone = orb_high - 10.0

        triggered, pattern, conf = helpers.check_ltf_trigger_v4_advanced(symbol, lower_zone, upper_zone, aggressive=True)
        if not triggered or conf < 75:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="RUNNING",
                last_action="Above ORB High! Scanning M1 Confirmation..."
            )
            return

        if not vol_pass:
            conf = int(conf * 0.8)

        account = mt5.account_info()
        if account is None:
            return

        sl = orb_high - (orb_range * 0.25)
        tp = orb_high + (orb_range * 0.5)

        ticket = helpers.execute_buy_trade(
            symbol, current_price, sl, tp, account.balance,
            f"ORB-15Min-{pattern}", self.magic_number,
            confidence_score=conf,
            mt5_lock=mt5_lock
        )
        if ticket:
            helpers.session_data["orb_traded_today"] = True
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="POSITION_ACTIVE",
                last_action=f"Trade Executed! Ticket #{ticket}",
                position={"ticket": ticket, "entry_price": round(current_price, 2), "sl": round(sl, 2), "tp": round(tp, 2), "profit": 0.0}
            )
            if logger:
                logger.info(f"ORB Breakout executed. Ticket: {ticket}")
