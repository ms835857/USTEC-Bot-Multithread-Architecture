"""
Tiny Gap-Down Fill Strategy (14:00-15:30 UTC Wednesdays).
Extracted 100% from USTEC_Tested_V1.py.
"""

from datetime import datetime, timezone
import MetaTrader5 as mt5
import config
import web_server
from utils import helpers
from .base_strategy import BaseStrategy

class GapFillStrategy(BaseStrategy):
    @property
    def strategy_name(self) -> str:
        return "Gap_Fill"

    @property
    def magic_number(self) -> int:
        return config.MAGIC_NUMBERS["Gap_Fill"]

    def run_strategy_step(self, symbol: str, corr_symbol: str, mt5_lock=None, logger=None) -> None:
        current_weekday = datetime.now(timezone.utc).weekday()
        if current_weekday != 2:  # Wednesday only
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action=f"Wednesday Only Strategy (Today: {helpers.current_weekday_name(current_weekday)})"
            )
            return

        d1_df = helpers.get_data(symbol, mt5.TIMEFRAME_D1, 25)
        if d1_df is None or len(d1_df) < 20:
            return
        d1_closes = d1_df['close']
        d1_ema20 = d1_closes.ewm(span=20, adjust=False).mean()
        if float(d1_closes.iloc[-1]) <= float(d1_ema20.iloc[-1]):
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="D1 Trend Filter Blocked (D1 Close <= EMA20)"
            )
            return

        current_hour = datetime.now(timezone.utc).hour
        current_minute = datetime.now(timezone.utc).minute
        if not (14 <= current_hour < 15) or (current_hour == 15 and current_minute > 30):
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action=f"Outside Window (14:00-15:30 UTC). Current: {current_hour}:{current_minute:02d}"
            )
            return

        prior_close = helpers.session_data.get("prior_close")
        prior_high = helpers.session_data.get("prior_high")
        prior_low = helpers.session_data.get("prior_low")
        gap_direction = helpers.session_data.get("gap_direction")
        gap_size = helpers.session_data.get("gap_size")

        if prior_close is None or gap_direction != "DOWN":
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action=f"No Gap-Down (Direction: {gap_direction or 'None'})"
            )
            return

        vol_safe, atr, _ = helpers.check_volatility_and_chop_v2(symbol)
        if not vol_safe:
            return

        gap_pct_of_atr = (gap_size / atr) if atr > 0 else 999
        if gap_pct_of_atr > 0.7:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="Gap Size Exceeds ATR Limit"
            )
            return

        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return

        entry_price = tick.ask
        df_m1 = helpers.get_data(symbol, mt5.TIMEFRAME_M1, 5)
        if df_m1 is None or len(df_m1) < 2:
            return

        latest_candle = df_m1.iloc[-1]
        prev_candle = df_m1.iloc[-2]

        web_server.update_strategy_state(
            self.strategy_name, self.magic_number,
            status="RUNNING",
            last_action="Scanning M1 Gap-Fill Confirmation..."
        )

        if not (latest_candle['close'] > latest_candle['open']):
            return

        if not (prev_candle['close'] > prev_candle['open']) and latest_candle['close'] < latest_candle['high'] * 1.001:
            return

        base_confidence = 80
        inside_range = prior_low <= helpers.session_data.get("current_open", prior_close) <= prior_high if prior_high and prior_low else True
        if inside_range:
            base_confidence += 5
        if gap_pct_of_atr < 0.2:
            base_confidence += 10

        sl = entry_price - 15.0
        tp = prior_close

        account = mt5.account_info()
        if account is None:
            return

        ticket = helpers.execute_buy_trade(
            symbol, entry_price, sl, tp, account.balance,
            f"GapFill-{helpers.current_weekday_name(current_weekday)}", self.magic_number,
            confidence_score=base_confidence,
            mt5_lock=mt5_lock
        )
        if ticket:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="POSITION_ACTIVE",
                last_action=f"Trade Executed! Ticket #{ticket}",
                position={"ticket": ticket, "entry_price": round(entry_price, 2), "sl": round(sl, 2), "tp": round(tp, 2), "profit": 0.0}
            )
            if logger:
                logger.info(f"Gap Fill executed. Ticket: {ticket}")
