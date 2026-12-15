"""Generate synthetic daily OHLCV stock price data for AI-48 Stock Price Trend Narrator."""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent
OUTPUT_CSV = ROOT / "data" / "stock_prices.csv"

SYMBOL_CONFIGS = [
    {
        "symbol": "TECHX",
        "start_price": 145.0,
        "drift": 0.0008,
        "volatility": 0.015,
        "base_volume": 1_850_000,
        "split_date": None,
    },
    {
        "symbol": "FINBK",
        "start_price": 82.0,
        "drift": 0.0002,
        "volatility": 0.011,
        "base_volume": 1_250_000,
        "split_date": None,
    },
    {
        "symbol": "ENERG",
        "start_price": 64.0,
        "drift": -0.0003,
        "volatility": 0.022,
        "base_volume": 2_400_000,
        "split_date": None,
    },
    {
        "symbol": "SPLTX",
        "start_price": 210.0,
        "drift": 0.0007,
        "volatility": 0.013,
        "base_volume": 950_000,
        "split_date": "2025-08-15",
    },
]


def generate_stock_prices(seed: int = 48) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start="2025-01-01", end="2025-12-31")
    rows = []

    for cfg in SYMBOL_CONFIGS:
        price = float(cfg["start_price"])
        split_applied = False
        for dt in dates:
            date_str = dt.strftime("%Y-%m-%d")
            is_split_day = cfg["split_date"] == date_str

            if is_split_day and not split_applied:
                # Simulate a 2-for-1 stock split (sudden ~50% price drop, ~2x share volume).
                price = round(price * 0.50, 2)
                open_price = round(price * (1 + rng.normal(0, 0.003)), 2)
                daily_ret = rng.normal(0.002, 0.008)
                close_price = round(max(1.0, open_price * (1 + daily_ret)), 2)
                split_applied = True
                vol_mult = 2.1
            else:
                gap = rng.normal(0.0, cfg["volatility"] * 0.25)
                open_price = round(max(1.0, price * (1 + gap)), 2)
                daily_ret = rng.normal(cfg["drift"], cfg["volatility"])
                # Inject a couple of notable macro move days for narrative richness.
                if cfg["symbol"] == "TECHX" and date_str == "2025-05-14":
                    daily_ret = 0.068
                elif cfg["symbol"] == "ENERG" and date_str == "2025-09-18":
                    daily_ret = -0.074
                elif cfg["symbol"] == "FINBK" and date_str == "2025-03-19":
                    daily_ret = 0.049
                close_price = round(max(1.0, open_price * (1 + daily_ret)), 2)
                vol_mult = 1.0 + min(1.8, abs(daily_ret) * 25.0)

            wick_up = abs(rng.normal(0.004, 0.004))
            wick_down = abs(rng.normal(0.004, 0.004))
            high_price = round(max(open_price, close_price) * (1 + wick_up), 2)
            low_price = round(max(0.5, min(open_price, close_price) * (1 - wick_down)), 2)

            volume_factor = (2.0 if split_applied else 1.0) * vol_mult * rng.uniform(0.78, 1.32)
            volume = int(round(cfg["base_volume"] * volume_factor))

            rows.append({
                "date": date_str,
                "symbol": cfg["symbol"],
                "open": open_price,
                "high": high_price,
                "low": low_price,
                "close": close_price,
                "volume": volume,
            })
            price = close_price

    df = pd.DataFrame(rows, columns=["date", "symbol", "open", "high", "low", "close", "volume"])
    return df


def main() -> None:
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    df = generate_stock_prices()
    if len(df) < 250:
        raise SystemExit(f"Expected at least 250 rows, got {len(df)}")
    df.to_csv(OUTPUT_CSV, index=False)
    print(f"Generated {len(df)} rows across {df['symbol'].nunique()} symbols -> {OUTPUT_CSV}")


if __name__ == "__main__":
    main()
