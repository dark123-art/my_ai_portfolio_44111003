# Strict JSON Formatting for Pandas → Groq Handoff

Passing raw CSV rows directly into an LLM causes token bloat and arithmetic errors. Instead, `mini_project/app.py` computes all metrics in **Pandas** (`summarize_period()`) and serializes a strict, typed JSON object (`period_summary`) before calling Groq.

## Why Strict JSON Is Used
1. **Zero LLM Math:** `start_close`, `end_close`, `period_return_pct`, `latest_sma_20`, `daily_volatility_pct`, and `annualized_volatility_pct` arrive pre-computed as floats.
2. **Bounded Context:** `top_moves` is capped at **3 rows** with only `date`, `close`, `daily_return_pct`, and `volume`.
3. **Explicit Edge-Case Flags:** `potential_split_events` surfaces any single-day drop `<= -40.0%` cleanly so the model does not misread a stock split.
4. **Verifiable Grounding:** `verify_narrative_numbers()` walks this exact JSON structure to check that numbers cited in the AI narrative match the Pandas statistics table.

See [`sample_summary_payload.json`](sample_summary_payload.json) for a real `TECHX` payload (`1,050` characters) generated from `mini_project/data/stock_prices.csv`.
