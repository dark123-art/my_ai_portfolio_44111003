"""
AI-48 | Stock Price Trend Narrator
Streamlit application using Pandas for all calculations and Groq API for plain-language narration.
Educational use only — never gives investment advice or price predictions.
"""
from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path
from typing import Any

import altair as alt
import pandas as pd

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None


APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
DEFAULT_CSV = DATA_DIR / "stock_prices.csv"
MODEL = "openai/gpt-oss-20b"
FALLBACK_MODELS = [
    "openai/gpt-oss-20b",
    "openai/gpt-oss-120b",
]
REQUIRED_COLUMNS = ["date", "symbol", "open", "high", "low", "close", "volume"]

# Critical AI Rule: scan output for advice/prediction terms and reject if found.
FORBIDDEN_ADVICE_PATTERNS: list[tuple[str, str]] = [
    ("buy", r"\bbuy\b"),
    ("sell", r"\bsell\b"),
    ("hold", r"\bhold\b"),
    ("target", r"\btarget\b"),
    ("will rise", r"\bwill\s+rise\b"),
    ("will fall", r"\bwill\s+fall\b"),
    ("price target", r"\bprice\s+target\b"),
    ("should invest", r"\bshould\s+invest\b"),
    ("recommend", r"\brecommend(?:s|ed|ing|ation)?\b"),
    ("forecast", r"\bforecast(?:s|ed|ing)?\b"),
    ("predict", r"\bpredict(?:s|ed|ing|ion)?\b"),
]


class GuardrailViolationError(ValueError):
    """Raised when AI output contains forbidden investment advice or predictions."""


def load_api_key() -> str | None:
    """Read GROQ_API_KEY from st.secrets, .env, or environment variables (never hardcoded)."""
    if load_dotenv is not None:
        for env_path in (APP_DIR / ".env", APP_DIR.parent / ".env"):
            if env_path.exists():
                load_dotenv(dotenv_path=env_path, override=False)

    try:
        import streamlit as st

        secret_val = st.secrets.get("GROQ_API_KEY")
        if secret_val:
            return str(secret_val).strip()
    except Exception:
        pass

    env_val = os.getenv("GROQ_API_KEY")
    return env_val.strip() if env_val and env_val.strip() else None


def validate_stock_dataframe(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Validate required OHLCV columns, types, and price invariants using Pandas."""
    if raw_df is None or raw_df.empty:
        raise ValueError("The CSV file is empty or contains no data rows.")

    df = raw_df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]

    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(
            "Missing required column(s): "
            + ", ".join(missing)
            + f". Expected columns: {', '.join(REQUIRED_COLUMNS)}."
        )

    df = df[REQUIRED_COLUMNS].copy()
    df["symbol"] = df["symbol"].fillna("").astype(str).str.strip().str.upper()
    if df["symbol"].eq("").any():
        raise ValueError("Every row must have a non-empty stock symbol.")

    parsed_dates = pd.to_datetime(df["date"], errors="coerce")
    if parsed_dates.isna().any():
        bad_count = int(parsed_dates.isna().sum())
        raise ValueError(f"Found {bad_count} row(s) with invalid or missing trading dates.")
    df["date"] = parsed_dates.dt.tz_localize(None) if parsed_dates.dt.tz is not None else parsed_dates

    numeric_cols = ["open", "high", "low", "close", "volume"]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    if df[numeric_cols].isna().any().any():
        raise ValueError("Columns open, high, low, close, and volume must contain valid numbers.")

    if (df[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("Stock prices (open, high, low, close) must be greater than zero.")
    if (df["volume"] < 0).any():
        raise ValueError("Trading volume cannot be negative.")

    invalid_ohlc = (
        (df["high"] < df["low"])
        | (df["high"] < df["open"])
        | (df["high"] < df["close"])
        | (df["low"] > df["open"])
        | (df["low"] > df["close"])
    )
    if invalid_ohlc.any():
        bad_rows = int(invalid_ohlc.sum())
        raise ValueError(f"Found {bad_rows} row(s) with inconsistent OHLC bounds (high < low or price outside [low, high]).")

    if df.duplicated(subset=["symbol", "date"]).any():
        dupes = df.loc[df.duplicated(subset=["symbol", "date"]), ["symbol", "date"]].head(3)
        sample = ", ".join(f"{r.symbol} on {r.date.strftime('%Y-%m-%d')}" for r in dupes.itertuples())
        raise ValueError(f"Duplicate (symbol, date) rows detected: {sample}.")

    df = df.sort_values(["symbol", "date"]).reset_index(drop=True)
    df["volume"] = df["volume"].astype("int64")
    return df


def load_csv_file(file_obj: Any) -> pd.DataFrame:
    """Load and validate an uploaded CSV file with clear error messages."""
    try:
        raw = pd.read_csv(file_obj)
    except pd.errors.EmptyDataError as exc:
        raise ValueError("The uploaded CSV file is empty.") from exc
    except pd.errors.ParserError as exc:
        raise ValueError(f"Could not parse the CSV file: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise ValueError("Could not decode the file as UTF-8 CSV. Please save it as a standard CSV.") from exc
    return validate_stock_dataframe(raw)


def load_default_dataset() -> pd.DataFrame:
    """Load and validate the bundled sample CSV dataset."""
    if not DEFAULT_CSV.exists():
        raise FileNotFoundError(f"Sample dataset not found at {DEFAULT_CSV}.")
    return load_csv_file(DEFAULT_CSV)


def compute_symbol_metrics(df: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Compute daily returns, 20-day moving average, rolling volatility, and intraday range in Pandas."""
    sym = str(symbol).strip().upper()
    sdf = df[df["symbol"] == sym].sort_values("date").copy()
    if sdf.empty:
        raise ValueError(f"Symbol '{sym}' was not found in the dataset.")

    sdf["daily_return_pct"] = sdf["close"].pct_change() * 100.0
    sdf["sma_20"] = sdf["close"].rolling(window=20, min_periods=20).mean()
    sdf["rolling_vol_20_pct"] = sdf["daily_return_pct"].rolling(window=20, min_periods=5).std()
    sdf["intraday_range_pct"] = ((sdf["high"] - sdf["low"]) / sdf["low"]) * 100.0
    return sdf.reset_index(drop=True)


def filter_date_range(symbol_df: pd.DataFrame, start_date: Any, end_date: Any) -> pd.DataFrame:
    """Filter a symbol's metrics DataFrame to [start_date, end_date] inclusive."""
    start_ts = pd.Timestamp(start_date).normalize()
    end_ts = pd.Timestamp(end_date).normalize()
    if start_ts > end_ts:
        raise ValueError("Start date must be on or before the end date.")
    mask = (symbol_df["date"] >= start_ts) & (symbol_df["date"] <= end_ts)
    return symbol_df.loc[mask].reset_index(drop=True)


def summarize_period(period_df: pd.DataFrame, symbol: str) -> dict[str, Any]:
    """Compute all historical period statistics strictly with Pandas (never by the LLM)."""
    if period_df.empty:
        raise ValueError(f"No trading days found for {symbol} in the selected date range.")

    ordered = period_df.sort_values("date").reset_index(drop=True)
    start_close = float(ordered["close"].iloc[0])
    end_close = float(ordered["close"].iloc[-1])
    period_return_pct = ((end_close - start_close) / start_close) * 100.0

    min_idx = ordered["close"].idxmin()
    max_idx = ordered["close"].idxmax()
    vol_max_idx = ordered["volume"].idxmax()

    valid_sma = ordered["sma_20"].dropna()
    latest_sma_20 = round(float(valid_sma.iloc[-1]), 2) if not valid_sma.empty else None

    returns = ordered["daily_return_pct"].dropna()
    if not returns.empty:
        avg_daily_return_pct = round(float(returns.mean()), 3)
        daily_volatility_pct = round(float(returns.std(ddof=1)), 2) if len(returns) > 1 else 0.0
        annualized_volatility_pct = round(daily_volatility_pct * math.sqrt(252), 2)

        gain_row = ordered.loc[returns.idxmax()]
        drop_row = ordered.loc[returns.idxmin()]
        biggest_gain = {
            "date": gain_row["date"].strftime("%Y-%m-%d"),
            "close": round(float(gain_row["close"]), 2),
            "daily_return_pct": round(float(gain_row["daily_return_pct"]), 2),
        }
        biggest_drop = {
            "date": drop_row["date"].strftime("%Y-%m-%d"),
            "close": round(float(drop_row["close"]), 2),
            "daily_return_pct": round(float(drop_row["daily_return_pct"]), 2),
        }

        top_idx = returns.abs().sort_values(ascending=False).head(3).index
        top_moves = [
            {
                "date": ordered.loc[idx, "date"].strftime("%Y-%m-%d"),
                "close": round(float(ordered.loc[idx, "close"]), 2),
                "daily_return_pct": round(float(ordered.loc[idx, "daily_return_pct"]), 2),
                "volume": int(ordered.loc[idx, "volume"]),
            }
            for idx in top_idx
        ]

        split_rows = ordered.loc[ordered["daily_return_pct"] <= -40.0]
        potential_split_events = [
            {
                "date": row["date"].strftime("%Y-%m-%d"),
                "close": round(float(row["close"]), 2),
                "daily_return_pct": round(float(row["daily_return_pct"]), 2),
            }
            for _, row in split_rows.iterrows()
        ]
    else:
        avg_daily_return_pct = None
        daily_volatility_pct = None
        annualized_volatility_pct = None
        biggest_gain = None
        biggest_drop = None
        top_moves = []
        potential_split_events = []

    if period_return_pct > 2.0:
        trend_direction = "Upward"
    elif period_return_pct < -2.0:
        trend_direction = "Downward"
    else:
        trend_direction = "Sideways / Flat"

    if latest_sma_20 is None:
        price_vs_sma20 = "Insufficient history (<20 trading days)"
    elif end_close > latest_sma_20:
        price_vs_sma20 = "Above 20-day MA"
    elif end_close < latest_sma_20:
        price_vs_sma20 = "Below 20-day MA"
    else:
        price_vs_sma20 = "At 20-day MA"

    return {
        "symbol": symbol,
        "start_date": ordered["date"].iloc[0].strftime("%Y-%m-%d"),
        "end_date": ordered["date"].iloc[-1].strftime("%Y-%m-%d"),
        "trading_days": int(len(ordered)),
        "start_close": round(start_close, 2),
        "end_close": round(end_close, 2),
        "period_return_pct": round(period_return_pct, 2),
        "min_close": round(float(ordered.loc[min_idx, "close"]), 2),
        "min_close_date": ordered.loc[min_idx, "date"].strftime("%Y-%m-%d"),
        "max_close": round(float(ordered.loc[max_idx, "close"]), 2),
        "max_close_date": ordered.loc[max_idx, "date"].strftime("%Y-%m-%d"),
        "mean_close": round(float(ordered["close"].mean()), 2),
        "latest_sma_20": latest_sma_20,
        "price_vs_sma20": price_vs_sma20,
        "trend_direction": trend_direction,
        "avg_daily_return_pct": avg_daily_return_pct,
        "daily_volatility_pct": daily_volatility_pct,
        "annualized_volatility_pct": annualized_volatility_pct,
        "avg_volume": int(round(float(ordered["volume"].mean()))),
        "max_volume": int(ordered.loc[vol_max_idx, "volume"]),
        "max_volume_date": ordered.loc[vol_max_idx, "date"].strftime("%Y-%m-%d"),
        "biggest_gain": biggest_gain,
        "biggest_drop": biggest_drop,
        "top_moves": top_moves,
        "potential_split_events": potential_split_events,
    }


def stats_dataframe(summary: dict[str, Any]) -> pd.DataFrame:
    """Format a period summary dictionary into a display-ready Pandas statistics table."""
    gain_str = (
        f"{summary['biggest_gain']['daily_return_pct']:+.2f}% on {summary['biggest_gain']['date']}"
        if summary["biggest_gain"]
        else "N/A"
    )
    drop_str = (
        f"{summary['biggest_drop']['daily_return_pct']:+.2f}% on {summary['biggest_drop']['date']}"
        if summary["biggest_drop"]
        else "N/A"
    )
    rows = [
        ("Symbol", summary["symbol"]),
        ("Date Range", f"{summary['start_date']} to {summary['end_date']}"),
        ("Trading Days", f"{summary['trading_days']:,}"),
        ("Start Close", f"{summary['start_close']:.2f}"),
        ("End Close", f"{summary['end_close']:.2f}"),
        ("Period Return", f"{summary['period_return_pct']:+.2f}%"),
        ("Period Direction", summary["trend_direction"]),
        ("Period Low Close", f"{summary['min_close']:.2f} ({summary['min_close_date']})"),
        ("Period High Close", f"{summary['max_close']:.2f} ({summary['max_close_date']})"),
        ("Average Close", f"{summary['mean_close']:.2f}"),
        (
            "Latest 20-Day MA",
            f"{summary['latest_sma_20']:.2f} ({summary['price_vs_sma20']})"
            if summary["latest_sma_20"] is not None
            else "N/A (<20 trading days)",
        ),
        (
            "Daily Volatility (Std Dev)",
            f"{summary['daily_volatility_pct']:.2f}%"
            if summary["daily_volatility_pct"] is not None
            else "N/A",
        ),
        (
            "Annualized Volatility",
            f"{summary['annualized_volatility_pct']:.2f}%"
            if summary["annualized_volatility_pct"] is not None
            else "N/A",
        ),
        ("Average Daily Volume", f"{summary['avg_volume']:,}"),
        ("Biggest Single-Day Gain", gain_str),
        ("Biggest Single-Day Drop", drop_str),
    ]
    return pd.DataFrame(rows, columns=["Metric", "Value"])


def compare_symbols_summary(
    df: pd.DataFrame,
    symbol_a: str,
    symbol_b: str,
    start_date: Any,
    end_date: Any,
) -> tuple[dict[str, Any], dict[str, Any], pd.DataFrame, pd.DataFrame, float | None]:
    """Compute comparative Pandas summaries, correlation, and normalized Base-100 series for two symbols."""
    if symbol_a == symbol_b:
        raise ValueError("Please select two different symbols to compare.")

    df_a = filter_date_range(compute_symbol_metrics(df, symbol_a), start_date, end_date)
    df_b = filter_date_range(compute_symbol_metrics(df, symbol_b), start_date, end_date)
    if df_a.empty or df_b.empty:
        missing_syms = [s for s, d in ((symbol_a, df_a), (symbol_b, df_b)) if d.empty]
        raise ValueError(
            f"No trading days found in the selected date range for: {', '.join(missing_syms)}."
        )

    sum_a = summarize_period(df_a, symbol_a)
    sum_b = summarize_period(df_b, symbol_b)

    merged = pd.merge(
        df_a[["date", "daily_return_pct"]],
        df_b[["date", "daily_return_pct"]],
        on="date",
        suffixes=("_a", "_b"),
    ).dropna()
    corr_val: float | None = None
    if len(merged) >= 3 and merged["daily_return_pct_a"].std() > 0 and merged["daily_return_pct_b"].std() > 0:
        corr_val = round(float(merged["daily_return_pct_a"].corr(merged["daily_return_pct_b"])), 3)

    norm_frames = []
    for sym, sub in ((symbol_a, df_a), (symbol_b, df_b)):
        base = float(sub["close"].iloc[0])
        temp = sub[["date", "symbol", "close"]].copy()
        temp["normalized_close"] = (temp["close"] / base) * 100.0
        norm_frames.append(temp)
    norm_df = pd.concat(norm_frames, ignore_index=True)

    comp_rows = [
        ("Trading Days", f"{sum_a['trading_days']:,}", f"{sum_b['trading_days']:,}"),
        ("Start Close", f"{sum_a['start_close']:.2f}", f"{sum_b['start_close']:.2f}"),
        ("End Close", f"{sum_a['end_close']:.2f}", f"{sum_b['end_close']:.2f}"),
        ("Period Return", f"{sum_a['period_return_pct']:+.2f}%", f"{sum_b['period_return_pct']:+.2f}%"),
        ("Period Direction", sum_a["trend_direction"], sum_b["trend_direction"]),
        (
            "Daily Volatility",
            f"{sum_a['daily_volatility_pct']:.2f}%" if sum_a["daily_volatility_pct"] is not None else "N/A",
            f"{sum_b['daily_volatility_pct']:.2f}%" if sum_b["daily_volatility_pct"] is not None else "N/A",
        ),
        (
            "Annualized Volatility",
            f"{sum_a['annualized_volatility_pct']:.2f}%" if sum_a["annualized_volatility_pct"] is not None else "N/A",
            f"{sum_b['annualized_volatility_pct']:.2f}%" if sum_b["annualized_volatility_pct"] is not None else "N/A",
        ),
        (
            "Latest 20-Day MA",
            f"{sum_a['latest_sma_20']:.2f}" if sum_a["latest_sma_20"] is not None else "N/A",
            f"{sum_b['latest_sma_20']:.2f}" if sum_b["latest_sma_20"] is not None else "N/A",
        ),
        ("Average Volume", f"{sum_a['avg_volume']:,}", f"{sum_b['avg_volume']:,}"),
        (
            "Biggest Single-Day Gain",
            f"{sum_a['biggest_gain']['daily_return_pct']:+.2f}% ({sum_a['biggest_gain']['date']})"
            if sum_a["biggest_gain"]
            else "N/A",
            f"{sum_b['biggest_gain']['daily_return_pct']:+.2f}% ({sum_b['biggest_gain']['date']})"
            if sum_b["biggest_gain"]
            else "N/A",
        ),
        (
            "Biggest Single-Day Drop",
            f"{sum_a['biggest_drop']['daily_return_pct']:+.2f}% ({sum_a['biggest_drop']['date']})"
            if sum_a["biggest_drop"]
            else "N/A",
            f"{sum_b['biggest_drop']['daily_return_pct']:+.2f}% ({sum_b['biggest_drop']['date']})"
            if sum_b["biggest_drop"]
            else "N/A",
        ),
    ]
    comp_table = pd.DataFrame(comp_rows, columns=["Metric", symbol_a, symbol_b])
    return sum_a, sum_b, comp_table, norm_df, corr_val


def scan_for_forbidden_advice(text: str) -> list[str]:
    """Return list of forbidden investment-advice or price-prediction terms found in text."""
    if not text:
        return []
    hits: list[str] = []
    for label, pattern in FORBIDDEN_ADVICE_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            hits.append(label)
    return hits


def _collect_reference_numbers(summary: dict[str, Any]) -> set[float]:
    """Collect all numeric values from a Pandas summary dict for narrative cross-checking."""
    nums: set[float] = {20.0, 252.0}

    def _walk(obj: Any) -> None:
        if isinstance(obj, bool) or obj is None:
            return
        if isinstance(obj, (int, float)):
            nums.add(float(obj))
            nums.add(abs(float(obj)))
        elif isinstance(obj, str):
            for match in re.findall(r"-?\d+(?:\.\d+)?", obj):
                val = float(match)
                nums.add(val)
                nums.add(abs(val))
        elif isinstance(obj, dict):
            for v in obj.values():
                _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)

    _walk(summary)
    return nums


def verify_narrative_numbers(narrative: str, summary: dict[str, Any], tolerance: float = 0.25) -> dict[str, Any]:
    """Verify numbers appearing in the AI narrative against the Pandas summary statistics."""
    ref_nums = _collect_reference_numbers(summary)
    # Extract standalone numbers (including commas and decimals, skipping ISO-date fragments after checking).
    cleaned = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", narrative)
    raw_matches = re.findall(r"(?<![A-Za-z])[-+]?\d[\d,]*(?:\.\d+)?", cleaned)
    checked: list[float] = []
    matched: list[float] = []
    unmatched: list[float] = []

    for token in raw_matches:
        try:
            val = float(token.replace(",", ""))
        except ValueError:
            continue
        checked.append(val)
        is_close = any(abs(abs(val) - abs(ref)) <= max(tolerance, abs(ref) * 0.005) for ref in ref_nums)
        if is_close:
            matched.append(val)
        else:
            unmatched.append(val)

    return {
        "checked_count": len(checked),
        "matched": matched,
        "unmatched": unmatched,
        "all_verified": len(unmatched) == 0,
    }


MODEL_UNAVAILABLE_HINTS = (
    "model_not_found",
    "does not exist",
    "do not have access",
    "unknown model",
    "invalid model",
    "not supported",
    "decommissioned",
)


def _get_field(obj: Any, name: str) -> Any:
    """Read a field from either a dict or an attribute-bearing object."""
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(name)
    return getattr(obj, name, None)


def _coerce_text_value(value: Any) -> str:
    """Normalize string, content-block list, or nested dict/object text into a trimmed string."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        parts = [_coerce_text_value(item) for item in value]
        return "\n".join(p for p in parts if p).strip()
    if isinstance(value, dict):
        for key in ("text", "content", "value", "output_text", "reply", "answer", "response", "message"):
            extracted = _coerce_text_value(value.get(key))
            if extracted:
                return extracted
        return ""
    for attr in ("text", "content", "value"):
        extracted = _coerce_text_value(getattr(value, attr, None))
        if extracted:
            return extracted
    return ""


def _extract_completion_text(response: Any) -> str:
    """Extract reply text from standard Groq ChatCompletion or compatible stand-in AI responses."""
    if response is None:
        return ""
    if isinstance(response, str):
        return response.strip()

    choices = _get_field(response, "choices")
    if isinstance(choices, (list, tuple)) and choices:
        first = choices[0]
        for container_name in ("message", "delta"):
            container = _get_field(first, container_name)
            if container is not None:
                for field in ("content", "text", "reasoning"):
                    extracted = _coerce_text_value(_get_field(container, field))
                    if extracted:
                        return extracted
        direct_choice_text = _coerce_text_value(_get_field(first, "text"))
        if direct_choice_text:
            return direct_choice_text

    for field in ("output_text", "content", "text", "reply", "answer", "response", "output", "message"):
        extracted = _coerce_text_value(_get_field(response, field))
        if extracted:
            return extracted
    return ""


def _create_completion_with_fallback(client: Any, messages: list[dict[str, str]], temperature: float = 0.2) -> Any:
    """Call Groq chat completions using MODEL, falling back if a model ID is unavailable for the key."""
    candidates = [MODEL] + [m for m in FALLBACK_MODELS if m != MODEL]
    last_exc: Exception | None = None

    for candidate in candidates:
        try:
            return client.chat.completions.create(
                model=candidate,
                messages=messages,
                temperature=temperature,
            )
        except Exception as exc:
            err_msg = str(exc).lower()
            if any(hint in err_msg for hint in MODEL_UNAVAILABLE_HINTS):
                last_exc = exc
                continue
            raise

    # Last resort: query available models from the Groq account if models.list() is supported.
    models_api = getattr(client, "models", None)
    if models_api is not None and hasattr(models_api, "list"):
        try:
            listed = models_api.list()
            for item in getattr(listed, "data", []) or []:
                mid = str(getattr(item, "id", ""))
                if not mid or any(bad in mid.lower() for bad in ("whisper", "guard", "tts", "playai")):
                    continue
                if mid in candidates:
                    continue
                return client.chat.completions.create(
                    model=mid,
                    messages=messages,
                    temperature=temperature,
                )
        except Exception:
            pass

    if last_exc is not None:
        raise last_exc
    raise RuntimeError("No usable Groq chat model was available.")


def _call_groq_with_guardrail(
    client: Any,
    system_prompt: str,
    user_payload: str,
    max_attempts: int = 2,
) -> str:
    """Call Groq chat completions and enforce strict no-advice / no-prediction output scanning."""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_payload},
    ]
    last_violations: list[str] = []

    for attempt in range(max_attempts):
        response = _create_completion_with_fallback(client, messages, temperature=0.2)
        content = _extract_completion_text(response)
        if not content:
            raise ValueError("Groq returned an empty response.")

        violations = scan_for_forbidden_advice(content)
        if not violations:
            return content

        last_violations = violations
        if attempt + 1 < max_attempts:
            messages.append({"role": "assistant", "content": content})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "Your previous response was rejected because it contained forbidden advisory or "
                        f"predictive terms: {', '.join(violations)}. Rewrite it purely as a neutral "
                        "historical summary for learners without using any of those words or giving any "
                        "investment guidance or future outlook."
                    ),
                }
            )

    raise GuardrailViolationError(
        "AI output blocked by Responsible AI guardrail because it contained forbidden words: "
        + ", ".join(last_violations)
    )


def build_trend_narrative_prompt(summary: dict[str, Any]) -> tuple[str, str]:
    """Construct data-minimized prompt for historical trend narration."""
    system = (
        "You are a neutral financial education assistant writing a plain-language historical stock trend "
        "narrative for beginners.\n"
        "STRICT RULES:\n"
        "1. Describe ONLY past price movement, 20-day moving average position, volatility, and biggest moves "
        "from the supplied JSON statistics.\n"
        "2. Use ONLY the exact numbers provided in the JSON; never invent or recalculate statistics.\n"
        "3. If potential_split_events is non-empty, clearly note that the sharp single-day drop (~50%) "
        "resembles an unadjusted stock split or corporate action rather than normal market trading.\n"
        "4. CRITICAL: Never give investment advice or future price expectations. NEVER use the words: "
        "buy, sell, hold, target, will rise, will fall, recommend, forecast, or predict (not even in a disclaimer).\n"
        "5. Keep the explanation concise (3 short paragraphs: Overall Trend, Volatility & Moving Average, Key Moves)."
    )
    payload = json.dumps({"period_summary": summary}, ensure_ascii=False)
    return system, payload


def generate_trend_narrative(client: Any, summary: dict[str, Any]) -> str:
    """Generate and guardrail-scan a historical trend narrative via Groq."""
    system, payload = build_trend_narrative_prompt(summary)
    return _call_groq_with_guardrail(client, system, payload)


def build_terms_prompt(summary: dict[str, Any], terms: list[str]) -> tuple[str, str]:
    """Construct data-minimized prompt for explaining technical terms simply."""
    system = (
        "You are a patient finance tutor explaining technical chart terms in simple everyday language for students.\n"
        "STRICT RULES:\n"
        "1. Explain each requested term clearly in 2-3 simple sentences, then illustrate it using the supplied "
        "stock's actual computed Pandas numbers from the JSON.\n"
        "2. Do not recalculate or invent numbers.\n"
        "3. CRITICAL: Never give investment advice or future price expectations. NEVER use the words: "
        "buy, sell, hold, target, will rise, will fall, recommend, forecast, or predict (not even in a disclaimer)."
    )
    minimal_context = {
        "symbol": summary["symbol"],
        "date_range": f"{summary['start_date']} to {summary['end_date']}",
        "start_close": summary["start_close"],
        "end_close": summary["end_close"],
        "period_return_pct": summary["period_return_pct"],
        "latest_sma_20": summary["latest_sma_20"],
        "price_vs_sma20": summary["price_vs_sma20"],
        "daily_volatility_pct": summary["daily_volatility_pct"],
        "annualized_volatility_pct": summary["annualized_volatility_pct"],
        "avg_volume": summary["avg_volume"],
        "biggest_gain": summary["biggest_gain"],
        "biggest_drop": summary["biggest_drop"],
        "terms_to_explain": terms,
    }
    return system, json.dumps(minimal_context, ensure_ascii=False)


def explain_technical_terms(client: Any, summary: dict[str, Any], terms: list[str]) -> str:
    """Generate and guardrail-scan plain-language technical term explanations via Groq."""
    if not terms:
        raise ValueError("Select at least one technical term to explain.")
    system, payload = build_terms_prompt(summary, terms)
    return _call_groq_with_guardrail(client, system, payload)


def build_comparison_prompt(
    sum_a: dict[str, Any],
    sum_b: dict[str, Any],
    correlation: float | None,
) -> tuple[str, str]:
    """Construct data-minimized prompt for comparing two symbols over the same date range."""
    system = (
        "You are a neutral financial education assistant comparing the historical behavior of two stocks "
        "over the same period for learners.\n"
        "STRICT RULES:\n"
        "1. Compare period returns, trend direction, volatility, 20-day moving average context, and return "
        "correlation using ONLY the supplied JSON numbers.\n"
        "2. If either symbol has potential_split_events, mention that unadjusted corporate-action drop factually.\n"
        "3. CRITICAL: Never say one stock is a better investment or give advice. NEVER use the words: "
        "buy, sell, hold, target, will rise, will fall, recommend, forecast, or predict (not even in a disclaimer).\n"
        "4. Write 3 concise bulleted sections: Return & Trend Comparison, Volatility Comparison, Co-movement & Key Moves."
    )
    payload = json.dumps(
        {
            "symbol_a": sum_a,
            "symbol_b": sum_b,
            "daily_return_correlation": correlation,
        },
        ensure_ascii=False,
    )
    return system, payload


def generate_comparison_narrative(
    client: Any,
    sum_a: dict[str, Any],
    sum_b: dict[str, Any],
    correlation: float | None,
) -> str:
    """Generate and guardrail-scan a two-symbol historical comparison via Groq."""
    system, payload = build_comparison_prompt(sum_a, sum_b, correlation)
    return _call_groq_with_guardrail(client, system, payload)


def build_price_chart(period_df: pd.DataFrame, chart_type: str = "Candlestick") -> alt.VConcatChart:
    """Build an Altair Candlestick or Line chart overlaid with the 20-day moving average plus Volume."""
    chart_df = period_df.copy()
    chart_df["date_str"] = chart_df["date"].dt.strftime("%Y-%m-%d")
    chart_df["direction"] = chart_df.apply(
        lambda r: "Up / Flat" if r["close"] >= r["open"] else "Down", axis=1
    )

    color_scale = alt.Scale(domain=["Up / Flat", "Down"], range=["#16a34a", "#dc2626"])
    x_axis = alt.X("date:T", title="Trading Date")

    if chart_type == "Candlestick":
        wicks = (
            alt.Chart(chart_df)
            .mark_rule(size=1.5)
            .encode(
                x=x_axis,
                y=alt.Y("low:Q", title="Price", scale=alt.Scale(zero=False)),
                y2="high:Q",
                color=alt.Color("direction:N", scale=color_scale, legend=alt.Legend(title="Candle")),
                tooltip=[
                    alt.Tooltip("date_str:N", title="Date"),
                    alt.Tooltip("open:Q", format=".2f"),
                    alt.Tooltip("high:Q", format=".2f"),
                    alt.Tooltip("low:Q", format=".2f"),
                    alt.Tooltip("close:Q", format=".2f"),
                    alt.Tooltip("sma_20:Q", title="20-Day MA", format=".2f"),
                    alt.Tooltip("volume:Q", format=","),
                ],
            )
        )
        bodies = (
            alt.Chart(chart_df)
            .mark_bar(size=5)
            .encode(
                x=x_axis,
                y="open:Q",
                y2="close:Q",
                color=alt.Color("direction:N", scale=color_scale, legend=None),
                tooltip=[
                    alt.Tooltip("date_str:N", title="Date"),
                    alt.Tooltip("open:Q", format=".2f"),
                    alt.Tooltip("high:Q", format=".2f"),
                    alt.Tooltip("low:Q", format=".2f"),
                    alt.Tooltip("close:Q", format=".2f"),
                    alt.Tooltip("sma_20:Q", title="20-Day MA", format=".2f"),
                    alt.Tooltip("volume:Q", format=","),
                ],
            )
        )
        base_price = wicks + bodies
    else:
        base_price = (
            alt.Chart(chart_df)
            .mark_line(color="#0f766e", strokeWidth=2.2)
            .encode(
                x=x_axis,
                y=alt.Y("close:Q", title="Price", scale=alt.Scale(zero=False)),
                tooltip=[
                    alt.Tooltip("date_str:N", title="Date"),
                    alt.Tooltip("close:Q", format=".2f"),
                    alt.Tooltip("sma_20:Q", title="20-Day MA", format=".2f"),
                    alt.Tooltip("daily_return_pct:Q", title="Daily Return %", format=".2f"),
                    alt.Tooltip("volume:Q", format=","),
                ],
            )
        )

    ma_line = (
        alt.Chart(chart_df.dropna(subset=["sma_20"]))
        .mark_line(color="#2563eb", strokeWidth=2.0, strokeDash=[5, 3])
        .encode(
            x=x_axis,
            y="sma_20:Q",
            tooltip=[
                alt.Tooltip("date_str:N", title="Date"),
                alt.Tooltip("sma_20:Q", title="20-Day MA", format=".2f"),
            ],
        )
    )

    price_panel = (base_price + ma_line).properties(
        height=340,
        title="Price Trend & 20-Day Moving Average (dashed blue line)",
    )

    vol_panel = (
        alt.Chart(chart_df)
        .mark_bar(opacity=0.65)
        .encode(
            x=alt.X("date:T", title="Trading Date"),
            y=alt.Y("volume:Q", title="Volume"),
            color=alt.Color("direction:N", scale=color_scale, legend=None),
            tooltip=[
                alt.Tooltip("date_str:N", title="Date"),
                alt.Tooltip("volume:Q", title="Shares Traded", format=","),
            ],
        )
        .properties(height=110, title="Daily Trading Volume")
    )

    return alt.vconcat(price_panel, vol_panel).resolve_scale(x="shared")


def build_comparison_chart(norm_df: pd.DataFrame) -> alt.Chart:
    """Build a normalized Base-100 comparison line chart for two symbols."""
    plot_df = norm_df.copy()
    plot_df["date_str"] = plot_df["date"].dt.strftime("%Y-%m-%d")
    return (
        alt.Chart(plot_df)
        .mark_line(strokeWidth=2.3)
        .encode(
            x=alt.X("date:T", title="Trading Date"),
            y=alt.Y("normalized_close:Q", title="Normalized Price (Start = 100)", scale=alt.Scale(zero=False)),
            color=alt.Color("symbol:N", title="Symbol"),
            tooltip=[
                alt.Tooltip("date_str:N", title="Date"),
                alt.Tooltip("symbol:N", title="Symbol"),
                alt.Tooltip("close:Q", title="Close Price", format=".2f"),
                alt.Tooltip("normalized_close:Q", title="Index (Base 100)", format=".2f"),
            ],
        )
        .properties(height=340, title="Normalized Performance Comparison (Base = 100 on First Trading Day)")
    )


def main() -> None:
    import streamlit as st
    from groq import Groq

    st.set_page_config(
        page_title="AI-48 | Stock Price Trend Narrator",
        page_icon="📈",
        layout="wide",
    )
    st.markdown(
        """
        <style>
        .block-container { padding-top: 1.5rem; padding-bottom: 3rem; max-width: 1380px; }
        .hero {
            padding: 1.4rem 1.6rem;
            border-radius: 16px;
            background: linear-gradient(125deg, #0f2942, #1d5c8a);
            color: white;
            margin-bottom: 1rem;
        }
        .hero h1 { color: white; margin: 0; font-size: 2rem; }
        .hero p { color: #dbeafe; margin: 0.4rem 0 0 0; }
        .notice-box {
            border-left: 5px solid #d97706;
            background: #fffbeb;
            color: #78350f;
            padding: 0.85rem 1rem;
            border-radius: 8px;
            margin-bottom: 1rem;
            font-size: 0.95rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="hero"><h1>📈 Stock Price Trend Narrator</h1>'
        "<p>Plain-language historical stock trend explanations • Pandas-verified statistics • Strict no-advice guardrails</p></div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="notice-box"><strong>Educational Notice:</strong> This application is '
        "<strong>for learning only, not investment advice</strong>. It summarizes historical OHLCV "
        "market data and never gives buy, sell, or hold recommendations or price predictions. "
        "Do not upload personal or confidential data.</div>",
        unsafe_allow_html=True,
    )

    with st.sidebar:
        st.markdown("### 1. Upload Stock Data (CSV)")
        upload = st.file_uploader(
            "Upload daily stock prices CSV",
            type=["csv"],
            help="Required columns: date, symbol, open, high, low, close, volume",
        )
        use_sample = st.checkbox(
            "Use included sample dataset (stock_prices.csv)",
            value=upload is None,
        )
        st.caption("Sample dataset includes 1,044 rows across 4 synthetic symbols (including SPLTX with a 2:1 split event).")
        st.divider()
        st.markdown("### 2. Chart Options")
        chart_type = st.radio("Chart style", ["Candlestick", "Line"], index=0)
        st.divider()
        st.markdown("### 3. Responsible AI Rules")
        st.caption("• All returns, moving averages, and volatility are computed with Pandas.")
        st.caption("• Only summary statistics (never the whole CSV) are sent to Groq.")
        st.caption("• AI output is scanned for advice/prediction words and rejected if found.")

    try:
        if upload is not None:
            df = load_csv_file(upload)
        elif use_sample:
            df = load_default_dataset()
        else:
            st.info("Upload a stock price CSV file or check 'Use included sample dataset' in the sidebar to begin.")
            return
    except Exception as exc:
        st.error(f"Could not load dataset: {exc}")
        return

    symbols = sorted(df["symbol"].unique().tolist())
    min_date = df["date"].min().date()
    max_date = df["date"].max().date()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Rows", f"{len(df):,}")
    c2.metric("Symbols", len(symbols))
    c3.metric("Earliest Date", min_date.strftime("%Y-%m-%d"))
    c4.metric("Latest Date", max_date.strftime("%Y-%m-%d"))

    with st.expander("Preview Dataset (st.dataframe)", expanded=False):
        st.dataframe(df, width="stretch", hide_index=True)

    st.markdown("### Select Symbol & Date Range")
    f1, f2, f3 = st.columns([1.2, 1, 1])
    with f1:
        selected_symbol = st.selectbox("Primary stock symbol", symbols, index=0)
    with f2:
        start_date = st.date_input("Start date", value=min_date)
    with f3:
        end_date = st.date_input("End date", value=max_date)

    if start_date > end_date:
        st.error("Invalid date range: Start date must be on or before End date.")
        return

    tab_trend, tab_terms, tab_compare = st.tabs(
        ["📊 Trend Narrator & Stats", "📘 Technical Terms Explained", "⚖️ Compare Two Symbols"]
    )

    with tab_trend:
        try:
            symbol_df = compute_symbol_metrics(df, selected_symbol)
            period_df = filter_date_range(symbol_df, start_date, end_date)
        except Exception as exc:
            st.error(f"Error filtering data: {exc}")
            return

        if period_df.empty:
            st.warning(
                f"No trading days found for **{selected_symbol}** between **{start_date}** and **{end_date}** "
                "(e.g., weekends, market holidays, or outside dataset dates). Please choose a wider date range."
            )
        else:
            summary = summarize_period(period_df, selected_symbol)

            if summary["potential_split_events"]:
                split_txt = ", ".join(
                    f"{ev['date']} ({ev['daily_return_pct']:+.2f}%)"
                    for ev in summary["potential_split_events"]
                )
                st.warning(
                    f"**Possible Stock Split / Unadjusted Price Discontinuity Detected:** {split_txt}. "
                    "A sudden ~50% drop in unadjusted close prices typically reflects a 2-for-1 stock split "
                    "and inflates raw return/volatility metrics."
                )

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("End Close", f"{summary['end_close']:.2f}", f"{summary['period_return_pct']:+.2f}%")
            k2.metric(
                "20-Day Moving Avg",
                f"{summary['latest_sma_20']:.2f}" if summary["latest_sma_20"] is not None else "N/A",
                summary["price_vs_sma20"],
            )
            k3.metric(
                "Daily Volatility",
                f"{summary['daily_volatility_pct']:.2f}%" if summary["daily_volatility_pct"] is not None else "N/A",
                f"Ann: {summary['annualized_volatility_pct']:.2f}%"
                if summary["annualized_volatility_pct"] is not None
                else None,
            )
            k4.metric("Trading Days", f"{summary['trading_days']:,}", summary["trend_direction"])

            st.altair_chart(build_price_chart(period_df, chart_type=chart_type), width="stretch")

            left_col, right_col = st.columns([1, 1.35])
            with left_col:
                st.markdown("#### Pandas Statistics Table")
                st.dataframe(stats_dataframe(summary), width="stretch", hide_index=True)

            with right_col:
                st.markdown("#### AI Trend Narrative (Groq)")
                if st.button("Generate Trend Narrative", type="primary", width="stretch"):
                    api_key = load_api_key()
                    if not api_key:
                        st.error("Groq API key not found. Set GROQ_API_KEY in .streamlit/secrets.toml or .env.")
                    else:
                        try:
                            with st.spinner("Generating plain-language trend narrative via Groq..."):
                                narrative = generate_trend_narrative(Groq(api_key=api_key), summary)
                            st.session_state["trend_narrative"] = narrative
                            st.session_state["trend_summary_key"] = (
                                selected_symbol,
                                summary["start_date"],
                                summary["end_date"],
                            )
                        except GuardrailViolationError as exc:
                            st.session_state.pop("trend_narrative", None)
                            st.error(str(exc))
                        except Exception as exc:
                            st.error(f"Groq API call failed: {exc}")

                current_key = (selected_symbol, summary["start_date"], summary["end_date"])
                if (
                    "trend_narrative" in st.session_state
                    and st.session_state.get("trend_summary_key") == current_key
                ):
                    narrative_text = st.session_state["trend_narrative"]
                    with st.container(border=True):
                        st.markdown(narrative_text)

                    verification = verify_narrative_numbers(narrative_text, summary)
                    if verification["all_verified"]:
                        st.success(
                            f"Responsible AI Check Passed: No advice/prediction words found; "
                            f"{verification['checked_count']} numeric figure(s) verified against Pandas stats."
                        )
                    else:
                        st.info(
                            "Guardrail Check Passed (no advice words). Numbers cross-check: "
                            f"{len(verification['matched'])} matched, "
                            f"{len(verification['unmatched'])} unverified figure(s): {verification['unmatched']}"
                        )
                else:
                    st.info("Click **Generate Trend Narrative** to create an educational summary for this selection.")

    with tab_terms:
        st.markdown("#### Learn Technical Terms in Plain Language")
        try:
            sym_df_terms = compute_symbol_metrics(df, selected_symbol)
            period_df_terms = filter_date_range(sym_df_terms, start_date, end_date)
        except Exception as exc:
            st.error(f"Error preparing data: {exc}")
            period_df_terms = pd.DataFrame()

        if period_df_terms.empty:
            st.warning(f"No trading days found for **{selected_symbol}** in the selected range to illustrate terms.")
        else:
            terms_summary = summarize_period(period_df_terms, selected_symbol)
            selected_terms = st.multiselect(
                "Choose terms to explain using your selected stock's numbers",
                ["20-Day Moving Average", "Volatility", "Daily Returns", "Trading Volume"],
                default=["20-Day Moving Average", "Volatility"],
            )
            if st.button("Explain Selected Terms", type="primary"):
                api_key = load_api_key()
                if not api_key:
                    st.error("Groq API key not found. Set GROQ_API_KEY in .streamlit/secrets.toml or .env.")
                elif not selected_terms:
                    st.warning("Please select at least one technical term.")
                else:
                    try:
                        with st.spinner("Generating beginner-friendly explanation via Groq..."):
                            explanation = explain_technical_terms(Groq(api_key=api_key), terms_summary, selected_terms)
                        st.session_state["terms_explanation"] = explanation
                    except GuardrailViolationError as exc:
                        st.session_state.pop("terms_explanation", None)
                        st.error(str(exc))
                    except Exception as exc:
                        st.error(f"Groq API call failed: {exc}")

            if "terms_explanation" in st.session_state:
                with st.container(border=True):
                    st.markdown(st.session_state["terms_explanation"])
                st.caption("Verified: No buy/sell/hold advice or future price predictions.")

    with tab_compare:
        st.markdown("#### Compare Two Symbols Over the Same Period")
        if len(symbols) < 2:
            st.info("Upload a CSV with at least two distinct stock symbols to use symbol comparison.")
        else:
            ca, cb = st.columns(2)
            with ca:
                symbol_a = st.selectbox("First symbol", symbols, index=0, key="cmp_a")
            with cb:
                default_b = 1 if len(symbols) > 1 else 0
                symbol_b = st.selectbox("Second symbol", symbols, index=default_b, key="cmp_b")

            if symbol_a == symbol_b:
                st.warning("Choose two different stock symbols to compare.")
            else:
                try:
                    sum_a, sum_b, comp_table, norm_df, corr_val = compare_symbols_summary(
                        df, symbol_a, symbol_b, start_date, end_date
                    )
                    st.altair_chart(build_comparison_chart(norm_df), width="stretch")
                    if corr_val is not None:
                        st.caption(f"Daily return correlation over overlapping trading days: **{corr_val:+.3f}**")

                    col_tbl, col_ai = st.columns([1, 1.25])
                    with col_tbl:
                        st.markdown("##### Side-by-Side Pandas Comparison")
                        st.dataframe(comp_table, width="stretch", hide_index=True)

                    with col_ai:
                        st.markdown("##### AI Comparison Narrative (Groq)")
                        if st.button("Compare Symbols with AI", type="primary", width="stretch"):
                            api_key = load_api_key()
                            if not api_key:
                                st.error("Groq API key not found. Set GROQ_API_KEY in .streamlit/secrets.toml or .env.")
                            else:
                                try:
                                    with st.spinner("Comparing both symbols via Groq..."):
                                        cmp_text = generate_comparison_narrative(
                                            Groq(api_key=api_key), sum_a, sum_b, corr_val
                                        )
                                    st.session_state["cmp_narrative"] = cmp_text
                                    st.session_state["cmp_key"] = (
                                        symbol_a,
                                        symbol_b,
                                        sum_a["start_date"],
                                        sum_a["end_date"],
                                    )
                                except GuardrailViolationError as exc:
                                    st.session_state.pop("cmp_narrative", None)
                                    st.error(str(exc))
                                except Exception as exc:
                                    st.error(f"Groq API call failed: {exc}")

                        cmp_key = (symbol_a, symbol_b, sum_a["start_date"], sum_a["end_date"])
                        if "cmp_narrative" in st.session_state and st.session_state.get("cmp_key") == cmp_key:
                            with st.container(border=True):
                                st.markdown(st.session_state["cmp_narrative"])
                            st.success("Responsible AI Check Passed: No advice or price prediction words detected.")
                        else:
                            st.info("Click **Compare Symbols with AI** for a plain-language comparison.")
                except Exception as exc:
                    st.warning(str(exc))

    st.divider()
    st.caption(
        "Responsible AI: For learning only, not investment advice. All quantitative metrics are calculated "
        "by Pandas; Groq is used strictly for plain-language narration. Never upload confidential or personal data."
    )


if __name__ == "__main__":
    main()
