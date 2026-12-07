"""Compatibility wrappers over app.market.data_provider (the single market-data gateway)."""
from app.market import data_provider


def get_stock_info(symbol: str) -> dict:
    """Latest quote; tries NSE then BSE. Never raises (price 0 when unavailable)."""
    return data_provider.quote(symbol)


def get_stock_chart(symbol: str, period: str = "3M") -> dict:
    """OHLCV candles with MA20/50/200 and EMA9/21 for lightweight-charts."""
    return data_provider.chart(symbol, period)
