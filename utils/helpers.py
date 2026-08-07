"""
Helper and Utility Functions for USTEC_Tested_V1_Engine.
Preserves 100% of indicators, VSA calculations, VWAP tracking, invalidation rules, and execution/logging logic.
"""

import os
import sys
import time
import ctypes
import csv
import math
import threading
import requests
import MetaTrader5 as mt5
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, timezone

import config

# --- GLOBAL SESSION TRACKER ---
session_data = {
    "date": datetime.now(timezone.utc).date(),
    "asia_high": None,
    "asia_low": None,
    "orb_high": None,
    "orb_low": None,
    "orb_established": False,
    "vwap": None,
    "prior_close": None,
    "prior_high": None,
    "prior_low": None,
    "gap_analyzed": False,
    "gap_size": None,
    "gap_direction": None,
    "minutes_below_vwap": 0,
    "reclaim_fired_today": False,
    "last_vwap_check": None,
    "was_below_vwap": False,
    "amd_fired_today": False,
    "amd_sweep_low": None,
    "amd_sweep_high": None,
    "amd_sweep_detected": False,
    "amd_in_sweep_phase": False,
    "orb_traded_today": False
}

daily_stats = {
    "date": datetime.now(timezone.utc).date(),
    "trade_count": 0,
    "last_trade_profit": 0.0,
    "consecutive_losses": 0
}

active_positions_state = {}


def send_discord_notification(title, description, color=0x00FF00, webhook_url=None):
    """Sends a formatted embed message to Discord silently without error clutter."""
    url = webhook_url or config.DISCORD_WEBHOOK_URL
    if not url or "YOUR/WEBHOOK/URL/HERE" in url:
        return
        
    data = {
        "embeds": [
            {
                "title": title,
                "description": description,
                "color": color,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
        ]
    }
    
    try:
        requests.post(url, json=data, timeout=3)
    except Exception:
        pass


def send_windows_notification(title, message):
    """Shows a Windows desktop popup notification for the new architecture bot."""
    if not config.WINDOWS_NOTIFICATION_ENABLED or os.name != "nt":
        return
    try:
        threading.Thread(
            target=lambda: ctypes.windll.user32.MessageBoxW(0, message, title, 0x40 | 0x10000),
            daemon=True
        ).start()
    except Exception:
        pass


def get_data(symbol, timeframe, num_candles):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, num_candles)
    if rates is None or len(rates) == 0: 
        return None
    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')
    return df


def get_vsa_analysis(symbol, timeframe, lookback=20):
    """Analyzes Volume and Spread to find Institutional activity."""
    df = get_data(symbol, timeframe, lookback + 5)
    if df is None or len(df) < lookback:
        return {"signal": "NEUTRAL", "rv": 1.0, "spread_type": "NORMAL"}

    df['vol_sma'] = df['tick_volume'].rolling(window=lookback).mean()
    current_vol = df['tick_volume'].iloc[-1]
    avg_vol = df['vol_sma'].iloc[-1]
    rv = current_vol / avg_vol if avg_vol > 0 else 1.0

    df['spread'] = df['high'] - df['low']
    avg_spread = df['spread'].rolling(window=lookback).mean().iloc[-1]
    current_spread = df['high'].iloc[-1] - df['low'].iloc[-1]

    vsa_signal = "NEUTRAL"
    spread_type = "WIDE" if current_spread > avg_spread else "NARROW"

    if rv > 2.0 and spread_type == "NARROW":
        vsa_signal = "ABSORPTION"
    elif rv > 1.5 and spread_type == "WIDE":
        vsa_signal = "CONFIRMED_MOMENTUM"
    elif rv < 0.7:
        vsa_signal = "NO_DEMAND_SUPPLY"

    return {"signal": vsa_signal, "rv": round(rv, 2), "spread_type": spread_type}    


def get_trend_bias(symbol):
    """Returns trend strength for buy-only bias selection"""
    df = get_data(symbol, mt5.TIMEFRAME_H1, 50)
    if df is None or len(df) < 50: 
        return "UNKNOWN", 0.0
    
    df['ema_20'] = df['close'].ewm(span=20, adjust=False).mean()
    df['ema_50'] = df['close'].ewm(span=50, adjust=False).mean()
    
    price = df['close'].iloc[-1]
    ema20 = df['ema_20'].iloc[-1]
    ema50 = df['ema_50'].iloc[-1]
    
    score = 0
    if price > ema20: score += 30
    if price > ema50: score += 30
    if ema20 > ema50: score += 40
    
    if score >= 80:
        return "STRONG_BULL", score
    elif score >= 50:
        return "WEAK_BULL", score
    elif score >= 30:
        return "RECOVERY", score
    else:
        return "BEAR", score


def get_h1_momentum_slope(symbol=config.SYMBOL):
    """Checks short-term H1 momentum direction."""
    df = get_data(symbol, mt5.TIMEFRAME_H1, 5)
    if df is None or len(df) < 3:
        return 'FLAT'
    closes = df['close'].values[-3:]
    if closes[-1] < closes[-2] < closes[-3]:
        return 'DECLINING'
    elif closes[-1] > closes[-2] > closes[-3]:
        return 'RISING'
    return 'FLAT'


def check_volatility_and_chop_v2(symbol):
    """Wider ATR bounds for more opportunities"""
    df = get_data(symbol, mt5.TIMEFRAME_M15, 20)
    if df is None: 
        return False, 0.0, "NEUTRAL"
    
    df['prev_close'] = df['close'].shift(1)
    df['tr0'] = abs(df['high'] - df['low'])
    df['tr1'] = abs(df['high'] - df['prev_close'])
    df['tr2'] = abs(df['low'] - df['prev_close'])
    df['tr'] = df[['tr0', 'tr1', 'tr2']].max(axis=1)
    atr = df['tr'].rolling(window=14).mean().iloc[-1]
    
    atr_trend = "EXPANDING" if atr > df['tr'].iloc[-5:].mean() else "CONTRACTING"
    is_safe = (config.MIN_ATR <= atr <= config.MAX_ATR)
    return is_safe, atr, atr_trend


def is_spread_acceptable(symbol, atr):
    """Dynamic spread check - spread must be < 15% of ATR"""
    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        return False, 999.0
    
    spread = abs(tick.ask - tick.bid)
    spread_pct_of_atr = (spread / atr) * 100 if atr > 0 else 999
    
    acceptable = spread <= config.MAX_SPREAD and spread_pct_of_atr <= 15.0
    return acceptable, spread


def check_sp500_confluence_optional():
    """Optional boost, not requirement"""
    try:
        df = get_data(config.CORR_SYMBOL, mt5.TIMEFRAME_M15, 30)
        if df is None: 
            return True 
        df['ema_20'] = df['close'].ewm(span=20, adjust=False).mean()
        return df['close'].iloc[-1] > df['ema_20'].iloc[-1]
    except:
        return True


def calculate_rsi(series, period=14):
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss.replace(0, 0.001)
    return 100 - (100 / (1 + rs))


def is_in_trading_window(hour):
    for window_name, (start, end) in config.TRADING_WINDOWS.items():
        if start <= hour < end:
            return True, window_name
    return False, None


def is_premarket(hour):
    return config.PRE_MARKET_START_HOUR <= hour < config.PRE_MARKET_END_HOUR


def current_weekday_name(weekday_int):
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    return days[weekday_int] if 0 <= weekday_int < 7 else "Unknown"


def calculate_vwap(symbol, lookback=100):
    """Calculate Daily VWAP resetting at 14:00 UTC."""
    df = get_data(symbol, mt5.TIMEFRAME_M15, lookback)
    if df is None or len(df) < 5:
        return None
    
    current_hour = datetime.now(timezone.utc).hour
    current_date = datetime.now(timezone.utc).date()
    
    df['typical_price'] = (df['high'] + df['low'] + df['close']) / 3
    df['pv'] = df['typical_price'] * df['tick_volume']
    
    if current_hour >= config.NY_VWAP_RESET_HOUR:
        df_session = df[df['time'].dt.date == current_date]
        df_session = df_session[df_session['time'].dt.hour >= config.NY_VWAP_RESET_HOUR]
    else:
        yesterday = current_date - timedelta(days=1)
        df_session = df[df['time'].dt.date == yesterday]
        df_session = df_session[df_session['time'].dt.hour >= config.NY_VWAP_RESET_HOUR]
    
    if df_session.empty or df_session['tick_volume'].sum() == 0:
        return None
    
    cum_pv = df_session['pv'].sum()
    cum_vol = df_session['tick_volume'].sum()
    return cum_pv / cum_vol if cum_vol > 0 else None


def get_prior_day_data(symbol):
    df = get_data(symbol, mt5.TIMEFRAME_D1, 10)
    if df is None or len(df) < 2:
        return None
    prior_day = df.iloc[-2]
    return {
        'close': float(prior_day['close']),
        'high': float(prior_day['high']),
        'low': float(prior_day['low']),
        'open': float(prior_day['open'])
    }


def analyze_gap(symbol):
    global session_data
    if session_data.get("gap_analyzed"):
        return
    current_date = datetime.now(timezone.utc).date()
    prior_data = get_prior_day_data(symbol)
    if prior_data is None:
        return
    df_today = get_data(symbol, mt5.TIMEFRAME_M15, 10)
    if df_today is None:
        return
    today_df = df_today[df_today['time'].dt.date == current_date]
    if today_df.empty:
        return
    first_candle = today_df.iloc[0]
    current_open = float(first_candle['open'])
    prior_close = prior_data['close']
    prior_high = prior_data['high']
    prior_low = prior_data['low']
    gap_size = prior_close - current_open
    
    session_data["prior_close"] = prior_close
    session_data["prior_high"] = prior_high
    session_data["prior_low"] = prior_low
    session_data["gap_size"] = gap_size
    session_data["gap_direction"] = "DOWN" if gap_size > 0 else ("UP" if gap_size < 0 else None)
    session_data["gap_analyzed"] = True


def update_session_data(symbol):
    global session_data
    current_date = datetime.now(timezone.utc).date()
    current_hour = datetime.now(timezone.utc).hour
    current_minute = datetime.now(timezone.utc).minute
    
    if session_data["date"] != current_date:
        session_data = {
            "date": current_date,
            "asia_high": None,
            "asia_low": None,
            "orb_high": None,
            "orb_low": None,
            "orb_established": False,
            "vwap": None,
            "prior_close": None,
            "prior_high": None,
            "prior_low": None,
            "gap_analyzed": False,
            "gap_size": None,
            "gap_direction": None,
            "minutes_below_vwap": 0,
            "reclaim_fired_today": False,
            "last_vwap_check": None,
            "was_below_vwap": False,
            "amd_fired_today": False,
            "amd_sweep_low": None,
            "amd_sweep_high": None,
            "amd_sweep_detected": False,
            "amd_in_sweep_phase": False,
            "orb_traded_today": False
        }
    
    df = get_data(symbol, mt5.TIMEFRAME_M15, 100)
    if df is None:
        return
    
    today_df = df[df['time'].dt.date == current_date]
    asia_today = today_df[(today_df['time'].dt.hour >= config.ASIA_START_HOUR) & 
                           (today_df['time'].dt.hour < config.ASIA_END_HOUR)]
    if not asia_today.empty:
        session_data["asia_high"] = asia_today['high'].max()
        session_data["asia_low"] = asia_today['low'].min()
     
    combined_orb = today_df[(today_df['time'].dt.hour == config.ORB_START_HOUR) & 
                            (today_df['time'].dt.minute >= config.ORB_START_MINUTE)]
    
    if not combined_orb.empty:
        session_data["orb_high"] = combined_orb['high'].max()
        session_data["orb_low"] = combined_orb['low'].min()
        if current_hour > config.ORB_END_HOUR or (current_hour == config.ORB_END_HOUR and current_minute > config.ORB_END_MINUTE):
            session_data["orb_established"] = True
    
    session_data["vwap"] = calculate_vwap(symbol)
    
    tick = mt5.symbol_info_tick(symbol)
    if tick and session_data["vwap"]:
        current_price = tick.ask
        is_below = current_price < session_data["vwap"]
        current_time = datetime.now(timezone.utc)
        if session_data["last_vwap_check"] is not None:
            time_diff = (current_time - session_data["last_vwap_check"]).total_seconds() / 60.0
            if session_data["was_below_vwap"] and is_below:
                session_data["minutes_below_vwap"] += time_diff
        session_data["last_vwap_check"] = current_time
        session_data["was_below_vwap"] = is_below
    
    if current_hour >= 14 and not session_data.get("gap_analyzed"):
        analyze_gap(symbol)


def get_orb_volume_filter(symbol, lookback=20):
    df = get_data(symbol, mt5.TIMEFRAME_M15, lookback + 5)
    if df is None or len(df) < lookback + 2:
        return True, 0, 0
    current_vol = df['tick_volume'].iloc[-1]
    avg_vol = df['tick_volume'].iloc[-lookback:-1].mean()
    threshold = avg_vol * 1.30
    return current_vol >= threshold, current_vol, avg_vol


def check_price_above_vwap(symbol=config.SYMBOL):
    if session_data["vwap"] is None:
        return True
    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        return True
    return tick.ask > session_data["vwap"]


def check_m5_vwap_below(symbol):
    vwap = session_data.get("vwap")
    if vwap is None:
        return False
    df = get_data(symbol, mt5.TIMEFRAME_M5, 3)
    if df is None or len(df) < 2:
        return False
    return df['close'].iloc[-2] < vwap


def get_m5_swing_low(symbol, lookback=10):
    df = get_data(symbol, mt5.TIMEFRAME_M5, lookback + 5)
    if df is None or len(df) < lookback:
        return None
    for i in range(len(df) - 2, 2, -1):
        if df['low'].iloc[i] < df['low'].iloc[i-1] and df['low'].iloc[i] < df['low'].iloc[i+1]:
            return float(df['low'].iloc[i])
    return None


def get_m5_bos_level(symbol, lookback=20):
    df = get_data(symbol, mt5.TIMEFRAME_M5, lookback + 5)
    if df is None or len(df) < lookback:
        return None
    for i in range(len(df) - 2, 3, -1):
        if df['low'].iloc[i] < df['low'].iloc[i-1] and df['low'].iloc[i] < df['low'].iloc[i+1]:
            return float(df['high'].iloc[i-1])
    return None


def check_tier1_invalidation(symbol, strategy_reason, orb_high, bos_level, entry_price, current_price, tp_price, elapsed):
    if elapsed < 180:
        return False, None
    reward_distance = tp_price - entry_price
    half_tp_distance = reward_distance * 0.50
    
    if "ORB" in strategy_reason and orb_high is not None:
        df_m5 = get_data(symbol, mt5.TIMEFRAME_M5, 3)
        if df_m5 is not None and len(df_m5) >= 2:
            if df_m5['close'].iloc[-2] < orb_high:
                return True, "EXIT_ORB_FAILURE"
    
    if ("Silver_Bullet" in strategy_reason or "AMD" in strategy_reason) and bos_level is not None:
        df_m5 = get_data(symbol, mt5.TIMEFRAME_M5, 3)
        if df_m5 is not None and len(df_m5) >= 2:
            if df_m5['close'].iloc[-2] < bos_level:
                return True, "EXIT_SB_AMD_FAILURE"
    
    if current_price < entry_price:
        trend_bias, trend_score = get_trend_bias(symbol)
        if trend_score < 30:
            if (entry_price - current_price) < half_tp_distance:
                return True, "EXIT_TREND_FLIP"
        if check_m5_vwap_below(symbol):
            return True, "EXIT_VWAP_BREAKDOWN"
    
    return False, None


def check_ltf_trigger_v2(symbol, zone_low, zone_high, aggressive=True):
    df = get_data(symbol, mt5.TIMEFRAME_M1, 10)
    if df is None or len(df) < 5:
        return False, "NO_DATA", 0
    latest = df.iloc[-1]
    prev = df.iloc[-2]
    buffer = (zone_high - zone_low) * 0.05 if zone_high > zone_low else 3.0
    touched_zone = (zone_low - buffer) <= latest['low'] <= (zone_high + buffer) or \
                   (zone_low - buffer) <= prev['low'] <= (zone_high + buffer)
                    
    if not touched_zone and not aggressive:
        return False, "OUT_OF_ZONE", 0
        
    patterns = []
    body = abs(latest['close'] - latest['open'])
    lower_wick = min(latest['open'], latest['close']) - latest['low']
    upper_wick = latest['high'] - max(latest['open'], latest['close'])
    
    if lower_wick > (body * 2.5) and lower_wick > upper_wick and latest['close'] > latest['open']:
        patterns.append(("EXHAUSTION_PIN", 95))
    if (prev['close'] < prev['open'] and latest['close'] > latest['open'] and latest['close'] > prev['high'] and latest['open'] <= prev['close']):
        patterns.append(("VIOLENT_ENGULFING", 90))
    if prev['low'] < (zone_low - buffer) and latest['close'] > zone_low and latest['close'] > latest['open']:
        patterns.append(("SWEEP_RECOVERY", 85))
    if lower_wick > body * 1.5 and latest['close'] >= prev['close']:
        patterns.append(("HAMMER", 75))
    if latest['close'] > latest['open'] and prev['close'] > prev['open'] and latest['close'] > prev['close']:
        patterns.append(("MOMENTUM_2CANDLE", 65))
        
    if patterns:
        best_pattern = max(patterns, key=lambda x: x[1])
        return True, best_pattern[0], best_pattern[1]
    return False, "NO_PATTERN", 0


def check_ltf_trigger_v3_vsa(symbol, zone_low, zone_high, aggressive=True):
    triggered, pattern, base_conf = check_ltf_trigger_v2(symbol, zone_low, zone_high, aggressive)
    if not triggered:
        return False, "NO_PATTERN", 0
    vsa = get_vsa_analysis(symbol, mt5.TIMEFRAME_M1)
    vsa_bonus = 0
    if vsa['signal'] == "ABSORPTION" or vsa['rv'] > 1.8:
        vsa_bonus = 15
    elif vsa['signal'] == "NO_DEMAND_SUPPLY":
        vsa_bonus = -20
    final_conf = min(100, max(0, base_conf + vsa_bonus))
    if vsa['rv'] < 0.6 and not aggressive:
        return False, f"{pattern}_LOW_VOL", 0
    return True, f"{pattern}_VSA_{vsa['signal']}", final_conf


def check_ltf_trigger_v4_advanced(symbol, zone_low, zone_high, aggressive=True):
    triggered, pattern, final_conf = check_ltf_trigger_v3_vsa(symbol, zone_low, zone_high, aggressive)
    if not triggered:
        return False, "NO_PATTERN", 0
    smt_type, smt_mult = check_smt_divergence()
    if smt_type == "BULLISH_SMT":
        final_conf = min(100, final_conf * smt_mult + 10)
        pattern += "_SMT_CONFIRMED"
    return True, pattern, final_conf


def get_premarket_range_v2(symbol):
    today = datetime.now(timezone.utc).date()
    df = get_data(symbol, mt5.TIMEFRAME_M15, 100)
    if df is not None:
        pm_df = df[(df['time'].dt.date == today) & 
                   (df['time'].dt.hour >= config.PRE_MARKET_START_HOUR) & 
                   (df['time'].dt.hour < config.PRE_MARKET_END_HOUR)]
        if not pm_df.empty:
            return pm_df['high'].max(), pm_df['low'].min(), "TODAY"
    yest_df = df[df['time'].dt.date == today - timedelta(days=1)] if df is not None else None
    if yest_df is not None and not yest_df.empty:
        return yest_df['high'].max(), yest_df['low'].min(), "YESTERDAY"
    return None, None, "NONE"


def get_volume_profile_poc(df, lookback=50):
    if df is None or len(df) < lookback:
        return {'poc': None, 'vah': None, 'val': None, 'profile': {}}
    df = df.iloc[-lookback:].copy()
    df['typical'] = (df['high'] + df['low'] + df['close']) / 3
    price_bins = pd.cut(df['typical'], bins=20)
    volume_by_price = df.groupby(price_bins, observed=True)['tick_volume'].sum()
    if volume_by_price.empty:
        return {'poc': None, 'vah': None, 'val': None, 'profile': {}}
    total_volume = volume_by_price.sum()
    poc_price = volume_by_price.idxmax().mid
    cumsum_vol = 0
    vah_price, val_price = poc_price, poc_price
    for bin_range, vol in volume_by_price.sort_index().items():
        cumsum_vol += vol
        if cumsum_vol <= total_volume * 0.70:
            vah_price = bin_range.mid
        if cumsum_vol >= total_volume * 0.30:
            val_price = bin_range.mid
            break
    return {'poc': float(poc_price) if poc_price else None,
            'vah': float(vah_price) if vah_price else None,
            'val': float(val_price) if val_price else None,
            'profile': volume_by_price.to_dict()}


def find_fvg_and_ob(symbol, timeframe=mt5.TIMEFRAME_M15, lookback=50):
    df = get_data(symbol, timeframe, lookback)
    if df is None or len(df) < 10:
        return None, None, None, None, None
    vp_data = get_volume_profile_poc(df, lookback)
    for i in range(len(df)-1, 3, -1):
        if df['low'].iloc[i] > df['high'].iloc[i-2]:
            fvg_top = df['high'].iloc[i-2]
            fvg_bot = df['low'].iloc[i]
            for j in range(i-2, max(0, i-8), -1):
                if df['close'].iloc[j] < df['open'].iloc[j]: 
                    return fvg_bot, fvg_top, df['high'].iloc[j], df['low'].iloc[j], vp_data
    return None, None, None, None, vp_data


def calculate_dynamic_tp(entry_price, sl_price, atr, vp_data, multiplier=2.5):
    atr_tp = entry_price + (atr * multiplier)
    if vp_data is None:
        return atr_tp
    poc, vah = vp_data.get('poc'), vp_data.get('vah')
    if vah and vah > entry_price:
        diff_poc = abs(atr_tp - poc) if poc else float('inf')
        diff_vah = abs(atr_tp - vah)
        if diff_vah < diff_poc * 2:
            return vah
    return atr_tp


def find_ema20_zone(symbol):
    df = get_data(symbol, mt5.TIMEFRAME_M5, 30)
    if df is None: return None, None
    df['ema20'] = df['close'].ewm(span=20, adjust=False).mean()
    ema20 = df['ema20'].iloc[-1]
    return ema20 * 0.998, ema20 * 1.001


def find_breakout_level(symbol):
    df = get_data(symbol, mt5.TIMEFRAME_H1, 5)
    if df is None or len(df) < 3: return None
    return max(df['high'].iloc[-2], df['high'].iloc[-3])


def check_smt_divergence(timeframe=mt5.TIMEFRAME_M5, lookback=30):
    df_main = get_data(config.SYMBOL, timeframe, lookback)
    df_corr = get_data(config.CORR_SYMBOL, timeframe, lookback)
    if df_main is None or df_corr is None:
        return "NEUTRAL", 0.0
    def find_recent_lows(df):
        lows = []
        for i in range(1, len(df)-1):
            if df['low'].iloc[i] < df['low'].iloc[i-1] and df['low'].iloc[i] < df['low'].iloc[i+1]:
                lows.append(df['low'].iloc[i])
        return lows[-2:] if len(lows) >= 2 else None
    lows_main = find_recent_lows(df_main)
    lows_corr = find_recent_lows(df_corr)
    if not lows_main or not lows_corr:
        return "NEUTRAL", 0.0
    if lows_main[1] < lows_main[0] and lows_corr[1] > lows_corr[0]:
        return "BULLISH_SMT", 1.2
    return "NEUTRAL", 1.0


def get_smt_details(symbol, corr_symbol, timeframe=mt5.TIMEFRAME_M5, lookback=30):
    df_main = get_data(symbol, timeframe, lookback)
    df_corr = get_data(corr_symbol, timeframe, lookback)
    if df_main is None or df_corr is None:
        return {"has_smt": False, "type": "NEUTRAL", "manipulation_low": None}
    def find_recent_lows(df):
        lows = []
        for i in range(1, len(df) - 1):
            if df['low'].iloc[i] < df['low'].iloc[i - 1] and df['low'].iloc[i] < df['low'].iloc[i + 1]:
                lows.append(df['low'].iloc[i])
        return lows[-2:] if len(lows) >= 2 else None
    lows_main = find_recent_lows(df_main)
    lows_corr = find_recent_lows(df_corr)
    if not lows_main or not lows_corr:
        return {"has_smt": False, "type": "NEUTRAL", "manipulation_low": None}
    if lows_main[1] < lows_main[0] and lows_corr[1] > lows_corr[0]:
        return {"has_smt": True, "type": "BULLISH_SMT", "manipulation_low": lows_main[1], "corr_low": lows_corr[1]}
    return {"has_smt": False, "type": "NEUTRAL", "manipulation_low": None}


def get_h1_retracement_target(symbol, lookback=50):
    df = get_data(symbol, mt5.TIMEFRAME_H1, lookback)
    if df is None or len(df) < 20:
        return None
    h1_high = df['high'].iloc[-20:].max()
    h1_low = df['low'].iloc[-20:].min()
    range_size = h1_high - h1_low
    return {"h1_high": h1_high, "h1_low": h1_low, "range": range_size, "retracement_50": h1_low + (range_size * 0.50)}


def check_m5_reclaim_candle(symbol, vwap):
    df = get_data(symbol, mt5.TIMEFRAME_M5, 3)
    if df is None or len(df) < 2:
        return False, None, None
    last_closed = df.iloc[-2]
    if last_closed['close'] > vwap and last_closed['open'] < vwap:
        return True, float(last_closed['low']), float(last_closed['close'])
    return False, None, None


def check_amd_sweep_and_bos(symbol, asia_low):
    if asia_low is None:
        return False, None, None, False, None
    df_m15 = get_data(symbol, mt5.TIMEFRAME_M15, 20)
    if df_m15 is None or len(df_m15) < 10:
        return False, None, None, False, None
    recent_swept = False
    sweep_low = None
    sweep_high = None
    for i in range(len(df_m15)-1, max(0, len(df_m15)-8), -1):
        if df_m15['low'].iloc[i] < asia_low:
            recent_swept = True
            sweep_low = df_m15['low'].iloc[i]
            sweep_high = df_m15['high'].iloc[i]
            break
    if not recent_swept:
        return False, None, None, False, None
    df_m5 = get_data(symbol, mt5.TIMEFRAME_M5, 10)
    if df_m5 is None or len(df_m5) < 5:
        return False, sweep_low, sweep_high, False, None
    bos_level = get_m5_bos_level(symbol)
    if bos_level and df_m5['close'].iloc[-1] > bos_level:
        return True, sweep_low, sweep_high, True, bos_level
    return False, sweep_low, sweep_high, False, None


def check_market_structure_shift(symbol, lookback=20):
    df = get_data(symbol, mt5.TIMEFRAME_M5, lookback)
    if df is None or len(df) < 10:
        return False, None
    swing_high = None
    for i in range(len(df)-2, 2, -1):
        if df['high'].iloc[i] > df['high'].iloc[i-1] and df['high'].iloc[i] > df['high'].iloc[i+1]:
            swing_high = df['high'].iloc[i]
            break
    if swing_high and df['close'].iloc[-1] > swing_high:
        return True, swing_high
    return False, None


def find_displacement_fvg(symbol, displacement_start_idx):
    df = get_data(symbol, mt5.TIMEFRAME_M5, 15)
    if df is None or len(df) < 5:
        return None, None
    for i in range(len(df)-1, 2, -1):
        if df['low'].iloc[i] > df['high'].iloc[i-2]:
            return float(df['low'].iloc[i]), float(df['high'].iloc[i-2])
    return None, None


def log_trade_to_csv(ticket, strategy_name, magic_number, lot_size, entry_price, sl_price, tp_price, close_price, profit, outcome, entry_time=None):
    """Appends completed trade details to USTEC_Tested_V1.csv for live logging and dashboard history."""
    log_filename = "USTEC_Tested_V1.csv"
    file_exists = os.path.isfile(log_filename)

    now_dt = datetime.now(timezone.utc)
    now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
    entry_str = entry_time.strftime("%Y-%m-%d %H:%M:%S") if isinstance(entry_time, datetime) else (entry_time or now_str)

    sl_dist = abs(entry_price - sl_price) if sl_price else 0.0
    tp_dist = abs(tp_price - entry_price) if tp_price else 0.0

    try:
        with open(log_filename, mode='a', newline='', encoding='utf-8') as file:
            writer = csv.writer(file)
            if not file_exists:
                writer.writerow([
                    "Entry_Time", "Symbol", "Strategy", "Magic", "Lot_Size",
                    "Entry_Price", "SL", "TP", "SL_Distance", "TP_Distance",
                    "Close_Price", "Profit", "Outcome", "Exit_Time"
                ])
            writer.writerow([
                entry_str, config.SYMBOL, strategy_name, magic_number, lot_size,
                f"{entry_price:.2f}", f"{sl_price:.2f}", f"{tp_price:.2f}",
                f"{sl_dist:.2f}", f"{tp_dist:.2f}",
                f"{close_price:.2f}", f"{profit:.2f}", outcome, now_str
            ])
    except Exception as e:
        print(f"Error logging trade to CSV: {e}")


def manage_open_position(symbol, magic_number, logger=None, mt5_lock=None):
    """
    Manages open position for a specific strategy (magic_number).
    Applies Breakeven SL, Trailing SL, and Tier 1 Hard Invalidation.
    Logs completed trade to CSV upon closure.
    """
    if mt5_lock:
        with mt5_lock:
            all_positions = mt5.positions_get(symbol=symbol) or []
    else:
        all_positions = mt5.positions_get(symbol=symbol) or []

    # STRICT MAGIC NUMBER FILTERING
    positions = [p for p in all_positions if p.magic == magic_number]

    if not positions:
        if magic_number in active_positions_state:
            state = active_positions_state.pop(magic_number)
            ticket = state['ticket']
            deals = None
            if mt5_lock:
                with mt5_lock:
                    deals = mt5.history_deals_get(position=ticket)
            else:
                deals = mt5.history_deals_get(position=ticket)

            profit = 0.0
            close_price = state.get('entry_price', 0.0)
            if deals and len(deals) >= 2:
                out_deal = deals[-1]
                profit = round(sum(d.profit for d in deals), 2)
                close_price = out_deal.price

            outcome = "WIN" if profit > 0 else "LOSS" if profit < 0 else "BREAKEVEN"

            log_trade_to_csv(
                ticket=ticket,
                strategy_name=state.get('strategy_name', 'Engine_Strategy'),
                magic_number=magic_number,
                lot_size=state.get('lot_size', 0.01),
                entry_price=state.get('entry_price', 0.0),
                sl_price=state.get('sl_price', 0.0),
                tp_price=state.get('tp_price', 0.0),
                close_price=close_price,
                profit=profit,
                outcome=outcome,
                entry_time=state.get('entry_time')
            )

            msg = f"Trade #{ticket} ({state.get('strategy_name')}) Closed: {outcome} | P&L: ${profit:.2f}"
            if logger:
                logger.info(msg)
            send_discord_notification(f"[CLOSE] Trade Closed (Ticket: #{ticket})", msg, color=0x00FF00 if profit > 0 else 0xFF0000)
        return None

    pos = positions[0]
    ticket = pos.ticket
    current_price = pos.price_current
    entry_price = pos.price_open
    sl_price = pos.sl
    tp_price = pos.tp

    if magic_number not in active_positions_state:
        active_positions_state[magic_number] = {
            "ticket": ticket,
            "strategy_name": f"Magic_{magic_number}",
            "lot_size": pos.volume,
            "entry_time": datetime.now(timezone.utc),
            "entry_price": entry_price,
            "sl_price": sl_price,
            "tp_price": tp_price,
        }

    state = active_positions_state[magic_number]
    elapsed = (datetime.now(timezone.utc) - state["entry_time"]).total_seconds()

    reward_distance = tp_price - entry_price if tp_price > entry_price else 20.0
    distance_in_favor = current_price - entry_price

    # 1. Breakeven Check
    be_trigger = reward_distance * 0.40
    if distance_in_favor >= be_trigger and sl_price < entry_price:
        be_sl = entry_price + 0.15
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "position": ticket,
            "symbol": symbol,
            "sl": be_sl,
            "tp": tp_price,
            "magic": magic_number
        }
        if mt5_lock:
            with mt5_lock:
                res = mt5.order_send(request)
        else:
            res = mt5.order_send(request)
        if res and res.retcode == mt5.TRADE_RETCODE_DONE:
            msg = f"Breakeven SL secured at {be_sl:.2f} for Ticket #{ticket}"
            if logger: logger.info(msg)

    # 2. Trailing SL Check
    activation_points = reward_distance * 0.70
    trail_distance = 15.0
    if distance_in_favor >= activation_points:
        proposed_sl = current_price - trail_distance
        if proposed_sl > (sl_price + 2.0):
            request = {
                "action": mt5.TRADE_ACTION_SLTP,
                "position": ticket,
                "symbol": symbol,
                "sl": proposed_sl,
                "tp": tp_price,
                "magic": magic_number
            }
            if mt5_lock:
                with mt5_lock:
                    res = mt5.order_send(request)
            else:
                res = mt5.order_send(request)
            if res and res.retcode == mt5.TRADE_RETCODE_DONE:
                msg = f"Trailing SL updated to {proposed_sl:.2f} for Ticket #{ticket}"
                if logger: logger.info(msg)

    # 3. Tier 1 Hard Invalidation Check
    should_exit, exit_rsn = check_tier1_invalidation(symbol, "LIVE", None, None, entry_price, current_price, tp_price, elapsed)
    if should_exit:
        if logger: logger.warning(f"Tier 1 Invalidation triggered: {exit_rsn}. Closing ticket #{ticket}...")
        close_trade(ticket, symbol, current_price)

    return {
        "ticket": ticket,
        "entry_price": round(entry_price, 2),
        "sl": round(sl_price, 2),
        "tp": round(tp_price, 2),
        "profit": round(pos.profit, 2)
    }


def execute_buy_trade(symbol, entry_price, sl_price, tp_price, balance, strategy_reason, magic_number, confidence_score=50, vsa_signal="NONE", vsa_rv=0.0, manipulation_low=None, is_smt_trade=False, mt5_lock=None):
    """Executes buy trade with MT5 lock, unique Magic Number, and Windows desktop popup alert."""
    global daily_stats

    if mt5_lock:
        with mt5_lock:
            all_pos = mt5.positions_get(symbol=symbol) or []
    else:
        all_pos = mt5.positions_get(symbol=symbol) or []

    # STRICT MAGIC NUMBER FILTERING
    existing = [p for p in all_pos if p.magic == magic_number]
    if existing:
        return None
    
    is_smt_confirmed = is_smt_trade or "SMT_CONFIRMED" in strategy_reason
    if is_smt_confirmed and manipulation_low is None:
        smt_data = get_smt_details(symbol, config.CORR_SYMBOL, timeframe=mt5.TIMEFRAME_M15)
        manipulation_low = smt_data.get('manipulation_low')
    
    confidence_multiplier = 0.5 + (confidence_score / 200)
    if is_smt_confirmed:
        confidence_multiplier = min(confidence_multiplier, 1.0)
    
    adjusted_risk = config.RISK_PERCENT * confidence_multiplier
    risk_amount = balance * (adjusted_risk / 100.0)
    
    final_sl = sl_price
    final_tp = tp_price
    if is_smt_confirmed and manipulation_low is not None:
        final_sl = manipulation_low - 6.0
        h1_retracement = get_h1_retracement_target(symbol)
        if h1_retracement:
            final_tp = h1_retracement['retracement_50']
    
    sl_distance = abs(entry_price - final_sl)
    if sl_distance == 0: return None
    
    symbol_info = mt5.symbol_info(symbol)
    if symbol_info is None: return None
    
    tick_value = symbol_info.trade_tick_value
    tick_size = symbol_info.trade_tick_size
    point = symbol_info.point
    
    loss_per_lot = (sl_distance / point) * tick_value if tick_size > 0 else sl_distance
    if loss_per_lot <= 0: return None
    
    lot_size = max(0.01, min(10.0, round(risk_amount / loss_per_lot, 2)))
    
    tick = mt5.symbol_info_tick(symbol)
    if tick is None or (tick.ask - tick.bid) > config.MAX_SPREAD:
        return None
        
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": lot_size,
        "type": mt5.ORDER_TYPE_BUY,
        "price": tick.ask,
        "sl": final_sl,
        "tp": final_tp,
        "deviation": 30,
        "magic": magic_number,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOK,
    }
    
    result = None
    if mt5_lock:
        with mt5_lock:
            result = mt5.order_send(request)
    else:
        result = mt5.order_send(request)
        
    if result is None or result.retcode != mt5.TRADE_RETCODE_DONE:
        return None
        
    ticket = result.order

    active_positions_state[magic_number] = {
        "ticket": ticket,
        "strategy_name": strategy_reason,
        "magic": magic_number,
        "lot_size": lot_size,
        "entry_time": datetime.now(timezone.utc),
        "entry_price": entry_price,
        "sl_price": final_sl,
        "tp_price": final_tp,
    }

    # 1. Discord Alert
    msg_desc = (
        f"**Bot:** USTEC_Tested_V1_Engine (New Multi-Threaded Architecture)\n"
        f"**Symbol:** {symbol}\n"
        f"**Strategy:** {strategy_reason}\n"
        f"**Lots:** {lot_size}\n"
        f"**Entry Price:** {entry_price:.2f}\n"
        f"**SL:** {final_sl:.2f} | **TP:** {final_tp:.2f}\n"
        f"**Confidence:** {confidence_score}%\n"
        f"**Magic:** {magic_number}"
    )
    send_discord_notification(f"[BUY] NEW ARCHITECTURE BOT: Trade Executed! (Ticket: #{ticket})", msg_desc, color=0x00FF00)

    # 2. Windows Desktop Popup Notification
    notif_title = f"[USTEC Engine V1] Trade Executed! (#{ticket})"
    notif_body = (
        f"BOT: USTEC_Tested_V1_Engine (New Multi-Threaded Architecture)\n"
        f"STRATEGY: {strategy_reason}\n"
        f"TICKET: #{ticket}\n"
        f"ENTRY: {entry_price:.2f} | SL: {final_sl:.2f} | TP: {final_tp:.2f}"
    )
    send_windows_notification(notif_title, notif_body)

    daily_stats["trade_count"] += 1
    return ticket


def close_trade(ticket, symbol, current_price):
    """Close trade at market price."""
    pos_info = mt5.positions_get(ticket=ticket)
    if pos_info is None or len(pos_info) == 0:
        return False
    
    pos = pos_info[0]
    volume = pos.volume
    
    tick = mt5.symbol_info_tick(symbol)
    if tick is None:
        return False
    
    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": volume,
        "type": mt5.ORDER_TYPE_SELL,
        "price": tick.bid,
        "position": ticket,
        "deviation": 30,
        "magic": pos.magic,
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_FOK,
    }
    
    result = mt5.order_send(request)
    return result is not None and result.retcode == mt5.TRADE_RETCODE_DONE
