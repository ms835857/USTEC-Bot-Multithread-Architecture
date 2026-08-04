"""
Deep Oversold Scalp Strategy (Bear Market EMA Snap-Back).
Extracted 100% from USTEC_Tested_V1.py.
"""

import MetaTrader5 as mt5
import config
import web_server
from utils import helpers
from .base_strategy import BaseStrategy

class DeepOversoldScalpStrategy(BaseStrategy):
    @property
    def strategy_name(self) -> str:
        return "Deep_Oversold_Scalp"

    @property
    def magic_number(self) -> int:
        return config.MAGIC_NUMBERS["Deep_Oversold_Scalp"]

    def run_strategy_step(self, symbol: str, corr_symbol: str, mt5_lock=None, logger=None) -> None:
        df = helpers.get_data(symbol, mt5.TIMEFRAME_M15, 30)
        if df is None:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="M15 Data Not Available"
            )
            return

        df['ema20'] = df['close'].ewm(span=20, adjust=False).mean()
        current_price = df['close'].iloc[-1]
        current_ema = df['ema20'].iloc[-1]

        distance_pct = ((current_ema - current_price) / current_ema) * 100
        if distance_pct < 0.35:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action=f"Price Not Stretched Enough ({distance_pct:.2f}% < 0.35% below M15 EMA)"
            )
            return

        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return

        web_server.update_strategy_state(
            self.strategy_name, self.magic_number,
            status="RUNNING",
            last_action=f"Deeply Oversold! Stretched {distance_pct:.2f}% below M15 EMA"
        )

        triggered, pattern, conf = helpers.check_ltf_trigger_v3_vsa(symbol, tick.ask - 20, tick.ask + 10, aggressive=True)
        if triggered and conf >= 75:
            account = mt5.account_info()
            if account is None:
                return
            sl = tick.ask - 15.0
            target_distance = min((current_ema - tick.ask) * 0.5, 30.0)
            tp = tick.ask + target_distance

            ticket = helpers.execute_buy_trade(
                symbol, tick.ask, sl, tp, account.balance,
                f"EMA-Snap-{pattern}", self.magic_number,
                confidence_score=conf,
                mt5_lock=mt5_lock
            )
            if ticket:
                web_server.update_strategy_state(
                    self.strategy_name, self.magic_number,
                    status="TRADE_OPEN",
                    last_action=f"Trade Executed! Ticket #{ticket}"
                )
                if logger:
                    logger.info(f"Deep Oversold Scalp executed. Ticket: {ticket}")
