"""
ICT Silver Bullet Strategy (15:00-16:00 UTC).
Extracted 100% from USTEC_Tested_V1.py.
"""

from datetime import datetime, timezone
import MetaTrader5 as mt5
import config
import web_server
from utils import helpers
from .base_strategy import BaseStrategy

class SilverBulletStrategy(BaseStrategy):
    @property
    def strategy_name(self) -> str:
        return "Silver_Bullet"

    @property
    def magic_number(self) -> int:
        return config.MAGIC_NUMBERS["Silver_Bullet"]

    def run_strategy_step(self, symbol: str, corr_symbol: str, mt5_lock=None, logger=None) -> None:
        current_hour = datetime.now(timezone.utc).hour
        if not (15 <= current_hour < 16):
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action=f"Outside Window (15:00-16:00 UTC). Current: {current_hour}:00"
            )
            return

        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            return

        current_price = tick.ask
        asia_low = helpers.session_data.get("asia_low")
        orb_low = helpers.session_data.get("orb_low")
        asia_high = helpers.session_data.get("asia_high")
        orb_high = helpers.session_data.get("orb_high")

        if asia_low is None and orb_low is None:
            web_server.update_strategy_state(
                self.strategy_name, self.magic_number,
                status="BLOCKED",
                last_action="Waiting for Session Ranges (Asia / ORB Low)"
            )
            return

        sweep_target = min(asia_low, orb_low) if (asia_low and orb_low) else (asia_low or orb_low)
        sweep_threshold = sweep_target * 0.999 if sweep_target else None

        web_server.update_strategy_state(
            self.strategy_name, self.magic_number,
            status="RUNNING",
            last_action=f"Scanning Liquidity Sweep: Target < {sweep_target:.2f} | Price {current_price:.2f}"
        )

        if sweep_threshold and current_price < sweep_threshold:
            has_bos, bos_level, prev_high = helpers.check_market_structure_shift(symbol)
            if has_bos:
                fvg_bot, fvg_top = helpers.find_displacement_fvg(symbol, 5)
                if fvg_bot and fvg_bot <= current_price <= fvg_top + 5.0:
                    account = mt5.account_info()
                    if account is None:
                        return
                    sl = current_price - 20.0
                    tp_target = max(asia_high or 0, orb_high or 0)
                    tp = tp_target if tp_target > current_price else current_price + 40.0

                    ticket = helpers.execute_buy_trade(
                        symbol, current_price, sl, tp, account.balance,
                        "Silver_Bullet", self.magic_number,
                        confidence_score=85,
                        mt5_lock=mt5_lock
                    )
                    if ticket:
                        web_server.update_strategy_state(
                            self.strategy_name, self.magic_number,
                            status="TRADE_OPEN",
                            last_action=f"Trade Executed! Ticket #{ticket}"
                        )
                        if logger:
                            logger.info(f"Silver Bullet executed. Ticket: {ticket}")
