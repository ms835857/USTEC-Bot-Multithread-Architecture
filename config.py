"""
Master Configuration for USTEC_Tested_V1 Multi-Threaded Engine.
"""

from datetime import datetime

# --- SYMBOL CONFIGURATION ---
SYMBOL = "USTEC"
CORR_SYMBOL = "US500"

# --- RISK & SPREAD PARAMETERS ---
RISK_PERCENT = 0.5              # Risk per trade (% of balance)
MAX_SPREAD = 5.0                # Maximum allowed spread points
MIN_ATR = 8.0                   # ATR floor for volatility filter
MAX_ATR = 120.0                 # ATR ceiling for volatility filter
MAX_DAILY_TRADES = 100          # Max daily trade cap
COOLDOWN_AFTER_LOSS_MIN = 5     # Pause duration after loss (minutes)

# --- MAGIC NUMBERS FOR STRATEGIES ---
MAGIC_NUMBERS = {
    "PreMarket_Sweep": 99971,
    "EMA20_Bounce": 99972,
    "H1_Breakout": 99973,
    "Trend_FVG": 99974,
    "Counter_Trend_Divergence": 99975,
    "Deep_Oversold_Scalp": 99976,
    "ORB_Breakout": 99977,
    "Gap_Fill": 99978,
    "VWAP_Reclaim": 99979,
    "AMD_Sweep": 99980,
    "Silver_Bullet": 99981,
}

# --- DISCORD & DESKTOP NOTIFICATIONS ---
DISCORD_WEBHOOK_URL = "https://discord.com/api/webhooks/1496442845882748978/pkwTu8eTWuO5htCyRPOjqIpLzJ1ZbJmW_PJ8AwKbRAMuylZPUdSdAG7ZIaBAv1GoLuol"
WINDOWS_NOTIFICATION_ENABLED = True
WINDOWS_NOTIFICATION_TITLE = "[USTEC Engine V1] New Architecture Bot"

# --- TRADING WINDOWS (UTC Hours) ---
TRADING_WINDOWS = {
    "ASIA_OPEN": (0, 6),
    "LONDON_AM": (6, 12),
    "LONDON_PM": (12, 16),
    "NY_OPEN": (14, 17),
    "NY_AM": (15, 19),
    "LUNCH": (17, 19),
    "NY_PM": (19, 23),
}
PRE_MARKET_START_HOUR = 13
PRE_MARKET_END_HOUR = 15

# --- SESSION BOUNDARIES (UTC) ---
ASIA_START_HOUR = 0
ASIA_END_HOUR = 6
ORB_START_HOUR = 14
ORB_START_MINUTE = 30
ORB_END_HOUR = 14
ORB_END_MINUTE = 45
NY_VWAP_RESET_HOUR = 14
