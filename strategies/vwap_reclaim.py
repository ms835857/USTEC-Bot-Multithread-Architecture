"""
VWAP Reclaim Strategy (Crossing VWAP from Below).
Extracted 100% from USTEC_Tested_V1.py.
"""

import MetaTrader5 as mt5
import config
import web_server
from utils import helpers
from .base_strategy import BaseStrategy

class VWAPReclaimStrategy(BaseStrategy):
    @property
    def strategy_name(self) -> str:
        return "VWAP_Reclaim"

    @property
    def magic_number(self) -> int:
        return config.MAGIC_NUMBERS["VWAP_Reclaim"]

    def run_strategy_step(self, symbol: str, corr_symbol: str, mt5_lock=None, logger=None) -> None:
        vwap = helpers.session_data.get("vwap")
        minutes_below = helpers.session_data.get("minutes_below_vwap", 0)
        reclaim_fired = helpers.session_data.get("reclaim_fired_today", False)

        if vwap is None:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="VWAP Not Calculated Yet"
            )
            return

        if reclaim_fired:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="VWAP Reclaim Fired Today (1 Setup/Session)"
            )
            return

        if minutes_below < 120:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action=f"Price Below VWAP for {minutes_below:.0f} mins (Need 120+ mins)"
            )
            return

        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return

        web_server.update_strategy_state(
            self.strategy_name, self.magic_number,
            status="RUNNING",
            last_action=f"Scanning VWAP Reclaim Target (Time Below: {minutes_below:.0f}m)..."
        )

        if tick.ask <= vwap:
            return

        current_price = tick.ask
        is_reclaim, reclaim_low, reclaim_close = helpers.check_m5_reclaim_candle(symbol, vwap)
        if not is_reclaim:
            return

        vsa_reclaim = helpers.get_vsa_analysis(symbol, mt5.TIMEFRAME_M5, lookback=20)
        rv = vsa_reclaim.get('rv', 1.0)
        if rv < 1.3:
            return

        trend_bias, trend_score = helpers.get_trend_bias(symbol)
        if trend_bias == "BEAR" and trend_score < 30:
            return

        vol_safe, atr, _ = helpers.check_volatility_and_chop_v2(symbol)
        if not vol_safe:
            return

        fvg_bot, fvg_top, ob_high, ob_low, vp_data = helpers.find_fvg_and_ob(symbol)
        sl = min(reclaim_low - 5.0, current_price - 30.0)
        tp = helpers.calculate_dynamic_tp(current_price, sl, atr, vp_data, multiplier=2.5)

        base_confidence = 85
        if rv > 1.5:
            base_confidence += 10
        if trend_bias in ["STRONG_BULL", "WEAK_BULL"]:
            base_confidence += 5
        if minutes_below > 180:
            base_confidence += 5

        account = mt5.account_info()
        if account is None:
            return

        helpers.session_data["reclaim_fired_today"] = True

        ticket = helpers.execute_buy_trade(
            symbol, current_price, sl, tp, account.balance,
            "VWAP-Reclaim", self.magic_number,
            confidence_score=base_confidence,
            vsa_signal=vsa_reclaim.get('signal', 'NONE'),
            vsa_rv=rv,
            mt5_lock=mt5_lock
        )
        if ticket:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="POSITION_ACTIVE",
                last_action=f"Trade Executed! Ticket #{ticket}",
                position={"ticket": ticket, "entry_price": round(current_price, 2), "sl": round(sl, 2), "tp": round(tp, 2), "profit": 0.0}
            )
            if logger:
                logger.info(f"VWAP Reclaim executed. Ticket: {ticket}")
