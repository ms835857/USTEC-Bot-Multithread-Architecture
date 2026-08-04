"""
AMD Manipulation Sweep Strategy (Asia/London).
Extracted 100% from USTEC_Tested_V1.py.
"""

from datetime import datetime, timezone
import MetaTrader5 as mt5
import config
import web_server
from utils import helpers
from .base_strategy import BaseStrategy

class AMDSweepStrategy(BaseStrategy):
    @property
    def strategy_name(self) -> str:
        return "AMD_Sweep"

    @property
    def magic_number(self) -> int:
        return config.MAGIC_NUMBERS["AMD_Sweep"]

    def run_strategy_step(self, symbol: str, corr_symbol: str, mt5_lock=None, logger=None) -> None:
        current_hour = datetime.now(timezone.utc).hour
        if not (6 <= current_hour < 12):
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action=f"Outside London Window (06:00-12:00 UTC). Current: {current_hour}:00"
            )
            return

        asia_low = helpers.session_data.get("asia_low")
        asia_high = helpers.session_data.get("asia_high")
        if asia_low is None or asia_high is None:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="Asia Range Not Established Yet"
            )
            return

        if helpers.session_data.get("amd_fired_today"):
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="AMD Sweep Already Fired Today (1 Setup/Session)"
            )
            return

        trend_bias, trend_score = helpers.get_trend_bias(symbol)
        if trend_bias not in ["RECOVERY", "WEAK_BULL"]:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action=f"Trend Bias Blocked ({trend_bias}). Need RECOVERY/WEAK_BULL."
            )
            return

        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return

        current_price = tick.ask
        sweep_detected, sweep_low, sweep_high, bos_confirmed, bos_level = helpers.check_amd_sweep_and_bos(symbol, asia_low)

        web_server.update_strategy_state(
            self.strategy_name, self.magic_number,
            status="RUNNING",
            last_action=f"Scanning AMD Sweep: Sweep {'Detected' if sweep_detected else 'Pending'}"
        )

        if not sweep_detected or not bos_confirmed:
            return

        vol_safe, atr, _ = helpers.check_volatility_and_chop_v2(symbol)
        if not vol_safe:
            return

        vsa = helpers.get_vsa_analysis(symbol, mt5.TIMEFRAME_M5)
        sl = sweep_low - 6.0
        tp1 = asia_high

        base_confidence = 80
        if sweep_low < asia_low * 0.995:
            base_confidence += 10
        if vsa.get('signal') == "CONFIRMED_MOMENTUM":
            base_confidence += 5
        if vsa.get('rv', 1.0) > 1.3:
            base_confidence += 5

        account = mt5.account_info()
        if account is None:
            return

        helpers.session_data["amd_fired_today"] = True

        ticket = helpers.execute_buy_trade(
            symbol, current_price, sl, tp1, account.balance,
            "AMD-Sweep", self.magic_number,
            confidence_score=base_confidence,
            vsa_signal=vsa.get('signal', 'NONE'),
            vsa_rv=vsa.get('rv', 1.0),
            mt5_lock=mt5_lock
        )
        if ticket:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="POSITION_ACTIVE",
                last_action=f"Trade Executed! Ticket #{ticket}",
                position={"ticket": ticket, "entry_price": round(current_price, 2), "sl": round(sl, 2), "tp": round(tp1, 2), "profit": 0.0}
            )
            if logger:
                logger.info(f"AMD Sweep executed. Ticket: {ticket}")
