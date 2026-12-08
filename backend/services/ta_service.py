"""Daily technical analysis for one stock (pivots, confluence, stock-level regime and setup score).

Indicators come from app.market.indicators (Wilder RSI) and bars from the shared data provider.
`market_regime` here is the *stock's* technical state; the market-wide regime is app.market.regime.
"""
from typing import Any, Dict, List

import pandas as pd

from app.market import data_provider
from app.market.indicators import bollinger, ema, last_rsi, macd, sma
from app.market.universe import bare_symbol

PERIOD_MAP = data_provider.PERIOD_MAP


def _calculate_rsi(series: pd.Series, period: int = 14) -> float:
    """Wilder RSI of the last bar."""
    return last_rsi(series, period)


def _calculate_macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> Dict[str, float]:
    return macd(series, fast, slow, signal)


def _calculate_bollinger_bands(series: pd.Series, period: int = 20, std_dev: int = 2) -> Dict[str, float]:
    return bollinger(series, period, std_dev)


def _calculate_pivots(high: float, low: float, close: float) -> Dict[str, float]:
    """
    Calculate Classic/Traditional Floor Pivot Points.
    P = (H + L + C) / 3
    R1 = (2 * P) - L, R2 = P + (H - L), R3 = P + 2 * (H - L)
    S1 = (2 * P) - H, S2 = P - (H - L), S3 = P - 2 * (H - L)
    """
    pivot = (high + low + close) / 3.0
    r1 = (2 * pivot) - low
    s1 = (2 * pivot) - high
    r2 = pivot + (high - low)
    s2 = pivot - (high - low)
    r3 = pivot + (2 * (high - low))
    s3 = pivot - (2 * (high - low))
    
    return {
        "pivot": round(pivot, 2),
        "r1": round(r1, 2),
        "r2": round(r2, 2),
        "r3": round(r3, 2),
        "s1": round(s1, 2),
        "s2": round(s2, 2),
        "s3": round(s3, 2),
        "major_resistance": round(r3, 2),
        "resistance": round(r2, 2),
        "near_resistance": round(r1, 2),
        "support": round(s1, 2),
        "strong_support": round(s2, 2),
        "major_support": round(s3, 2),
    }

def _build_confluence_zones(current_price: float, pivots: dict, mas: dict) -> Dict[str, List[dict]]:
    """Build multi-level Support and Resistance Confluence Zones with strength scoring."""
    r1, r2, r3 = pivots["r1"], pivots["r2"], pivots["r3"]
    s1, s2, s3 = pivots["s1"], pivots["s2"], pivots["s3"]
    ma20 = mas["ma20"]
    
    # Resistance Zones
    r_zones = []
    # Zone 1: Near Resistance R1
    r1_high = round(max(r1, ma20 if ma20 > current_price else r1), 2)
    r1_low = round(min(r1, ma20 if ma20 > current_price else r1), 2)
    r_zones.append({
        "label": "Near Resistance (R1 Zone)",
        "range": f"₹{r1_low} - ₹{r1_high}" if r1_high != r1_low else f"₹{r1}",
        "min": r1_low, "max": r1_high,
        "strength": "Strong" if abs(r1 - ma20) / current_price < 0.015 else "Moderate",
        "confluence_score": 75 if abs(r1 - ma20) / current_price < 0.015 else 60
    })
    # Zone 2: Resistance R2 / R3
    r_zones.append({
        "label": "Major Resistance (R2 / R3 Zone)",
        "range": f"₹{r2} - ₹{r3}",
        "min": r2, "max": r3,
        "strength": "Very Strong",
        "confluence_score": 85
    })

    # Support Zones
    s_zones = []
    # Zone 1: Immediate Support S1
    s1_high = round(max(s1, ma20 if ma20 < current_price else s1), 2)
    s1_low = round(min(s1, ma20 if ma20 < current_price else s1), 2)
    s_zones.append({
        "label": "Immediate Support (S1 Zone)",
        "range": f"₹{s1_low} - ₹{s1_high}" if s1_high != s1_low else f"₹{s1}",
        "min": s1_low, "max": s1_high,
        "strength": "Strong" if abs(s1 - ma20) / current_price < 0.015 else "Moderate",
        "confluence_score": 70 if abs(s1 - ma20) / current_price < 0.015 else 60
    })
    # Zone 2: Major Support S2 / S3
    s_zones.append({
        "label": "Major Support (S2 / S3 Floor)",
        "range": f"₹{s3} - ₹{s2}",
        "min": s3, "max": s2,
        "strength": "Very Strong",
        "confluence_score": 90
    })

    return {"resistance_zones": r_zones, "support_zones": s_zones}

def get_stock_ta_data(symbol: str, period: str = "6M") -> Dict[str, Any]:
    """
    Fetch price history and compute deterministic technical analysis indicators.
    Uses previous completed session's H, L, C for daily pivot calculation.
    """
    clean = bare_symbol(symbol)
    yf_period = PERIOD_MAP.get(period.upper(), "6mo")
    # Always load a year so MA200-style levels are meaningful, then trim candles to the period.
    for _attempt in (0,):
        try:
            hist = data_provider.daily_history(clean, "1y" if yf_period not in ("2y",) else "2y")
            if len(hist) < 5:
                break
            ticker_symbol = hist.attrs.get("ticker", f"{clean}.NS")
            suffix = ".BO" if ticker_symbol.endswith(".BO") else ".NS"
            window = {"5d": 5, "1mo": 22, "3mo": 66, "6mo": 128, "1y": 260, "2y": 520}.get(yf_period, 128)
            chart_hist = hist.tail(window)
            close = hist["Close"]
            high = hist["High"]
            low = hist["Low"]
            volume = hist["Volume"]

            current_price = round(float(close.iloc[-1]), 2)
            prev_close = round(float(close.iloc[-2]), 2)
            change = round(current_price - prev_close, 2)
            change_pct = round((change / prev_close * 100) if prev_close else 0, 2)

            # Previous COMPLETED session's OHLC for daily pivots (Section 1)
            prev_session_high = float(high.iloc[-2])
            prev_session_low = float(low.iloc[-2])
            prev_session_close = float(close.iloc[-2])

            # Moving Averages
            ma20 = round(float(sma(close, 20).iloc[-1]), 2)
            ma50 = round(float(sma(close, 50).iloc[-1]), 2) if len(hist) >= 50 else ma20
            ma200 = round(float(sma(close, 200).iloc[-1]), 2) if len(hist) >= 200 else ma50
            ema9 = round(float(ema(close, 9).iloc[-1]), 2)
            ema21 = round(float(ema(close, 21).iloc[-1]), 2)

            # Volume status
            avg_vol_20 = int(volume.rolling(20).mean().iloc[-1]) if len(volume) >= 20 else int(volume.iloc[-1])
            curr_vol = int(volume.iloc[-1])
            volume_status = "Volume Confirmed (> Avg)" if curr_vol >= avg_vol_20 else "Volume Weak (< Avg)"

            # Technical Oscillators
            rsi = _calculate_rsi(close, 14)
            macd = _calculate_macd(close)
            bb = _calculate_bollinger_bands(close)
            pivots = _calculate_pivots(prev_session_high, prev_session_low, prev_session_close)
            zones = _build_confluence_zones(current_price, pivots, {"ma20": ma20, "ma50": ma50, "ma200": ma200})

            # Market Regime Classification (Section 4)
            if current_price > pivots["r1"] and curr_vol > avg_vol_20:
                market_regime = "BULLISH_BREAKOUT"
            elif current_price < pivots["s1"] and curr_vol > avg_vol_20:
                market_regime = "BEARISH_BREAKDOWN"
            elif current_price > pivots["pivot"] and current_price > ma20 and ma20 > ma50:
                market_regime = "BULLISH_TREND"
            elif current_price < pivots["pivot"] and current_price < ma20 and ma20 < ma50:
                market_regime = "BEARISH_TREND"
            elif bb["bandwidth_pct"] > 15:
                market_regime = "HIGH_VOLATILITY"
            elif pivots["s1"] <= current_price <= pivots["r1"]:
                market_regime = "RANGE"
            else:
                market_regime = "NO_CLEAR_SETUP"

            # Confluence Setup Score (0 - 100) (Section 20)
            setup_score = 0
            if current_price > pivots["pivot"]:
                setup_score += 10
            if current_price > ma20:
                setup_score += 15
            if current_price > ma50:
                setup_score += 15
            if current_price > ma200:
                setup_score += 10
            if curr_vol > avg_vol_20:
                setup_score += 15
            if 45 <= rsi <= 65:
                setup_score += 10
            if macd["histogram"] > 0:
                setup_score += 10
            if market_regime in ["BULLISH_TREND", "BULLISH_BREAKOUT"]:
                setup_score += 15

            # Trade Status (Section 21)
            if setup_score >= 80 and market_regime == "BULLISH_BREAKOUT":
                trade_status = "BREAKOUT_CONFIRMED"
            elif setup_score >= 65 and market_regime in ["BULLISH_TREND", "BULLISH_BREAKOUT"]:
                trade_status = "LONG_SETUP"
            elif market_regime == "BEARISH_BREAKDOWN":
                trade_status = "BREAKDOWN_CONFIRMED"
            elif setup_score <= 35 and market_regime == "BEARISH_TREND":
                trade_status = "SHORT_SETUP"
            elif pivots["s1"] <= current_price <= pivots["r1"]:
                trade_status = "WATCH"
            elif setup_score < 50:
                trade_status = "NO_TRADE"
            else:
                trade_status = "WAIT"

            # Extract OHLC Candles history for TradingView Lightweight Chart Engine
            candles = []
            for idx, row in chart_hist.iterrows():
                candles.append({
                    "time": idx.strftime("%Y-%m-%d"),
                    "open": round(float(row["Open"]), 2),
                    "high": round(float(row["High"]), 2),
                    "low": round(float(row["Low"]), 2),
                    "close": round(float(row["Close"]), 2),
                    "volume": int(row["Volume"])
                })

            # TradingView Symbol
            tv_symbol = f"NSE:{clean}" if suffix == ".NS" else (
                f"BSE:{clean}"
            )

            return {
                "symbol": clean,
                "ticker_used": ticker_symbol,
                "tradingview_symbol": tv_symbol,

                "current_price": current_price,
                "prev_close": prev_close,
                "change": change,
                "change_percent": change_pct,
                "volume": curr_vol,
                "avg_volume_20": avg_vol_20,
                "volume_status": volume_status,
                "high_52w": round(float(high.tail(252).max()), 2),
                "low_52w": round(float(low.tail(252).min()), 2),
                "market_regime": market_regime,
                "trade_status": trade_status,
                "setup_score": setup_score,
                "candles": candles,
                "moving_averages": {
                    "ema9": ema9,
                    "ema21": ema21,
                    "ma20": ma20,
                    "ma50": ma50,
                    "ma200": ma200,
                    "ma_signal": "Bullish Alignment" if current_price > ma20 > ma50 else ("Bearish Alignment" if current_price < ma20 < ma50 else "Neutral / Mixed"),
                    "cross_signal": "Golden Cross (MA50 > MA200)" if ma50 > ma200 else "Death Cross (MA50 < MA200)"
                },
                "rsi_14": rsi,
                "macd": macd,
                "bollinger_bands": bb,
                "pivot_points": pivots,
                "confluence_zones": zones,
                "technical_score": setup_score,
                "overall_stance": "Strong Bullish" if setup_score >= 80 else ("Bullish" if setup_score >= 60 else ("Neutral" if setup_score >= 40 else "Bearish")),

            }

        except Exception:
            break

    # Fallback default
    return {
        "symbol": clean,
        "ticker_used": clean,
        "tradingview_symbol": f"NSE:{clean}",
        "current_price": 0.0,
        "change": 0.0,
        "change_percent": 0.0,
        "volume": 0,
        "avg_volume_20": 0,
        "volume_status": "Weak",
        "high_52w": 0.0,
        "low_52w": 0.0,
        "market_regime": "NO_CLEAR_SETUP",
        "trade_status": "DATA_ERROR",
        "setup_score": 0,
        "moving_averages": {"ema9": 0, "ema21": 0, "ma20": 0, "ma50": 0, "ma200": 0, "ma_signal": "N/A", "cross_signal": "N/A"},
        "rsi_14": 50.0,
        "macd": {"macd_line": 0, "signal_line": 0, "histogram": 0, "crossover": "Neutral"},
        "bollinger_bands": {"upper_band": 0, "middle_band": 0, "lower_band": 0, "bandwidth_pct": 0, "percent_b": 0.5},
        "pivot_points": {"pivot": 0, "r1": 0, "r2": 0, "r3": 0, "s1": 0, "s2": 0, "s3": 0, "major_resistance": 0, "resistance": 0, "near_resistance": 0, "support": 0, "strong_support": 0, "major_support": 0},
        "confluence_zones": {"resistance_zones": [], "support_zones": []},
        "technical_score": 0,
        "overall_stance": "Neutral",
        "error": "DATA_ERROR"
    }
