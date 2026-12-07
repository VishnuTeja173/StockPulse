"""Shared technical indicators (pandas). One implementation for TA, trading and the screener."""
from typing import Dict

import numpy as np
import pandas as pd


def sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(window=period).mean()


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def wilder_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """RSI exactly as Wilder defined it: the first average is the simple mean of `period` changes,
    then avg = (prev * (period - 1) + current) / period. NaN until `period` changes exist."""
    closes = series.astype(float).to_numpy()
    out = np.full(len(closes), np.nan)
    if len(closes) <= period:
        return pd.Series(out, index=series.index)
    delta = np.diff(closes)
    gains, losses = np.clip(delta, 0, None), np.clip(-delta, 0, None)
    avg_gain, avg_loss = gains[:period].mean(), losses[:period].mean()

    def value(g: float, lo: float) -> float:
        if lo == 0:
            return 100.0 if g > 0 else 50.0
        return 100 - 100 / (1 + g / lo)

    out[period] = value(avg_gain, avg_loss)
    for i in range(period, len(delta)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        out[i + 1] = value(avg_gain, avg_loss)
    return pd.Series(out, index=series.index)


def last_rsi(series: pd.Series, period: int = 14, default: float = 50.0) -> float:
    if len(series) <= period:
        return default
    value = wilder_rsi(series, period).iloc[-1]
    return round(float(value), 2) if pd.notna(value) else default


def true_range(frame: pd.DataFrame) -> pd.Series:
    high, low, close = frame["High"].astype(float), frame["Low"].astype(float), frame["Close"].astype(float)
    prev_close = close.shift(1)
    ranges = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1)
    return ranges.max(axis=1)


def atr(frame: pd.DataFrame, period: int = 14) -> pd.Series:
    """Average true range with Wilder smoothing."""
    return true_range(frame).ewm(alpha=1 / period, adjust=False, min_periods=1).mean()


def session_vwap(frame: pd.DataFrame) -> pd.Series:
    typical = (frame["High"].astype(float) + frame["Low"].astype(float) + frame["Close"].astype(float)) / 3
    volume = frame["Volume"].fillna(0).astype(float)
    cumulative = volume.cumsum().replace(0, np.nan)
    return (typical * volume).cumsum() / cumulative


def macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> Dict[str, float]:
    macd_line = ema(series, fast) - ema(series, slow)
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    histogram = macd_line - signal_line
    return {
        "macd_line": round(float(macd_line.iloc[-1]), 2),
        "signal_line": round(float(signal_line.iloc[-1]), 2),
        "histogram": round(float(histogram.iloc[-1]), 2),
        "crossover": "Bullish" if macd_line.iloc[-1] > signal_line.iloc[-1] else "Bearish",
    }


def bollinger(series: pd.Series, period: int = 20, std_dev: float = 2) -> Dict[str, float]:
    mid = sma(series, period)
    std = series.rolling(window=period).std()
    upper, lower = mid + std * std_dev, mid - std * std_dev
    price, up, low, middle = series.iloc[-1], upper.iloc[-1], lower.iloc[-1], mid.iloc[-1]
    width = up - low
    return {
        "upper_band": round(float(up), 2),
        "middle_band": round(float(middle), 2),
        "lower_band": round(float(low), 2),
        "bandwidth_pct": round(float(width / middle * 100), 2) if middle else 0.0,
        "percent_b": round(float((price - low) / width), 2) if width else 0.5,
    }
