# Test Log — AI-48 Stock Price Trend Narrator

Automated deterministic and mocked-Groq tests were run with `python -m unittest discover -s tests -v`: **13 passed, 0 failed**, plus Streamlit UI smoke testing via `streamlit.testing.v1.AppTest`: **0 exceptions**.

Because no live `GROQ_API_KEY` is stored in the repository/build environment, live Groq API calls could not be executed here and are explicitly marked as **Not run (pending live API key)**.

| Test # | Input / Scenario | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| 1 | Load bundled `data/stock_prices.csv` | >= 250 rows and all 7 required OHLCV columns | 1,044 rows across 4 symbols loaded and validated | Pass (automated) |
| 2 | Upload CSV missing `close` column | Clear validation error naming missing column | `ValueError` raised mentioning `close` | Pass (automated) |
| 3 | Upload empty CSV file | Clear error without crash | `ValueError` raised for empty CSV | Pass (automated) |
| 4 | Upload CSV with `high < low` | Reject invalid OHLC bounds | `ValueError` raised for inconsistent OHLC bounds | Pass (automated) |
| 5 | Compute daily returns and 20-day MA on `TECHX` | Exact Pandas `pct_change()` and `rolling(20).mean()` | Matched expected values to 6 decimal places | Pass (automated) |
| 6 | Edge case: Weekend date range (`2025-05-10` to `2025-05-11`, no trading days) | Empty result handled cleanly with warning; no AI call | Empty DataFrame returned; clear `ValueError`/UI warning shown | Pass (automated) |
| 7 | Edge case: Stock split (`SPLTX` sudden ~50% drop on `2025-08-15`) | Sudden >= 40% drop flagged in `potential_split_events` | Detected `2025-08-15` split event with <= -40% daily return | Pass (automated) |
| 8 | Compare two symbols (`TECHX` vs `FINBK`) over 2025 | Side-by-side table, return correlation, Base-100 chart | Correlation and normalized Base-100 index verified | Pass (automated) |
| 9 | Guardrail scan on output containing `buy`, `sell`, `target`, `will rise` | Output flagged and rejected; benign words like `threshold` allowed | Forbidden terms caught; `threshold` did not false-trigger | Pass (automated) |
| 10 | Guardrail retry + persistent violation (mocked Groq) | Retries once; blocks output if second attempt still has advice words | Retried once on recovery; raised `GuardrailViolationError` on repeat | Pass (automated / mocked Groq) |
| 11 | Data minimization check on trend prompt payload | Only Pandas summary + <= 3 `top_moves` rows sent (< 2,500 chars) | Verified compact JSON payload, full CSV never sent | Pass (automated) |
| 12 | Narrative number verification + Altair Candlestick/Line charts | Numbers cross-checked against stats table; charts valid | Verified match vs mismatch detection and valid Vega-Lite specs | Pass (automated) |
| 13 | Technical terms explanation & symbol comparison (mocked Groq) | Plain-language output returned cleanly without advice words | Output generated and passed guardrail scan | Pass (automated / mocked Groq) |
| 14 | Live end-to-end Groq API run on Streamlit Community Cloud | Real `llama-3.3-70b-versatile` responses for all 3 tabs | Pending live `GROQ_API_KEY` in `.streamlit/secrets.toml` | Not run (pending API key) |

## Prompt Improvement and Re-Test
- **Change made (v1 -> v2):**
  1. Explicitly prohibited the guardrail scanner keywords (`buy`, `sell`, `hold`, `target`, `will rise`, `will fall`, `recommend`, `forecast`, `predict`) *even inside disclaimers*, because the UI already shows the Responsible AI banner and model-written disclaimers like *"not advice to buy or sell"* would otherwise trigger the strict output scanner.
  2. Added an explicit rule instructing the model to describe `potential_split_events` as an unadjusted stock split / corporate action rather than normal market trading.
- **Did it help? (Honest report):**
  - **Deterministic verification:** Verified via `test_07` and `test_10` that split flags are passed cleanly in the compact JSON payload and that the single-retry guardrail recovers when a follow-up response removes forbidden words.
  - **Live LLM re-test:** Pending a live run with a valid `GROQ_API_KEY`; live behavior should be confirmed after adding the key in Streamlit Community Cloud Secrets.
