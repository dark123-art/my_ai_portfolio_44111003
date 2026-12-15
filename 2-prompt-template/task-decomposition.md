# Task Decomposition Prompts — AI-48 Stock Price Trend Narrator

## Step 1 — Synthetic Dataset Design (`stock_prices.csv`)
> Generate a deterministic Python script (`generate_data.py`) that builds `data/stock_prices.csv` with at least 250 daily rows across multiple stock symbols (`TECHX`, `FINBK`, `ENERG`, `SPLTX`) and exact columns `date, symbol, open, high, low, close, volume`. Enforce valid OHLC bounds (`low <= open, close <= high`), positive prices, non-negative volume, and include a simulated 2-for-1 stock split (sudden ~50% single-day drop) on `SPLTX` (`2025-08-15`) for edge-case testing.

## Step 2 — CSV Validation & Pandas Analytics
> Build pure Pandas functions to:
> 1. Validate uploaded CSVs for required columns, empty files, invalid dates, non-positive prices, OHLC bounds, and duplicate `(symbol, date)` pairs.
> 2. Compute `daily_return_pct`, `sma_20` (20-day moving average), daily & annualized volatility, average volume, biggest single-day gain/drop, top 3 absolute moves, and `potential_split_events` (`daily_return_pct <= -40%`).
> 3. Support comparing two symbols over the same date range with daily return correlation and a normalized Base-100 index.

## Step 3 — Data-Minimized Groq Prompts & Critical No-Advice Guardrail
> Build Groq API integration (`openai/gpt-oss-20b`, reading `GROQ_API_KEY` from `st.secrets` or `.env`) for three learner features:
> 1. Plain-language **Trend Narrative** for a selected date range.
> 2. **Technical Terms Explained** (`20-Day Moving Average`, `Volatility`, `Daily Returns`, `Trading Volume`) grounded in the stock's actual numbers.
> 3. **Compare Two Symbols** over the same period.
>
> Send only the Pandas-computed JSON summary (never the full CSV). Scan every AI response for forbidden advice/prediction words (`buy`, `sell`, `hold`, `target`, `will rise`, `will fall`, `recommend`, `forecast`, `predict`), retry once on violation, and block output if still present.

## Step 4 — Prompt Refinement & Honest Re-Test
> **Prompt refinement (v1 -> v2):** Explicitly instruct the model never to use forbidden scanner words *even inside disclaimers* (since the Streamlit UI displays the educational disclaimer), and instruct it to describe `potential_split_events` factually as an unadjusted stock split or corporate action. Re-test on unit tests and the live Streamlit app.
