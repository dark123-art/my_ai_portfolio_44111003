# Test Log — AI-48 Stock Price Trend Narrator

- **Automated unit tests (`python -m unittest discover -s tests -v`):** **16 passed, 0 failed**.
- **Streamlit UI smoke test (`streamlit.testing.v1.AppTest`):** **0 exceptions**.
- **Live Streamlit Community Cloud verification (`https://dark123-art-my-ai-portfolio-44111003-app-lqv1kv.streamlit.app/`):** Verified end-to-end across all three tabs and the `SPLTX` stock-split edge case.

| Test # | Input / Scenario | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| 1 | Load bundled `data/stock_prices.csv` (automated + live UI) | >= 250 rows and all 7 required OHLCV columns | 1,044 rows across 4 symbols loaded and rendered on live app | Pass |
| 2 | Upload CSV missing `close` column | Clear validation error naming missing column | `ValueError` raised mentioning `close` | Pass (automated) |
| 3 | Upload empty CSV file | Clear error without crash | `ValueError` raised for empty CSV | Pass (automated) |
| 4 | Upload CSV with `high < low` | Reject invalid OHLC bounds | `ValueError` raised for inconsistent OHLC bounds | Pass (automated) |
| 5 | Compute daily returns and 20-day MA on `TECHX` | Exact Pandas `pct_change()` and `rolling(20).mean()` | Matched expected values to 6 decimal places | Pass (automated) |
| 6 | Edge case: Weekend date range (`2025-05-10` to `2025-05-11`, no trading days) | Empty result handled cleanly with warning; no AI call | Empty DataFrame returned; clear `ValueError`/UI warning shown | Pass (automated) |
| 7 | Edge case: Stock split (`SPLTX` sudden ~50% drop on `2025-08-15`) | Sudden >= 40% drop flagged in UI & explained factually by Groq | Live banner (`2025-08-15`, `-50.50%`) + Groq explained unadjusted split; 27 figures verified | Pass (automated + live) |
| 8 | Compare two symbols (`ENERG` vs `FINBK`, `2025-01-01` to `2025-12-31`) | Side-by-side table, correlation, Base-100 chart, AI comparison | Live table, correlation (`+0.026`), Base-100 chart, and Groq narrative passed guardrail | Pass (automated + live) |
| 9 | Guardrail scan on output containing `buy`, `sell`, `target`, `will rise` | Output flagged and rejected; benign words like `threshold` allowed | Forbidden terms caught; `threshold` did not false-trigger | Pass (automated) |
| 10 | Guardrail retry + persistent violation (mocked Groq) | Retries once; blocks output if second attempt still has advice words | Retried once on recovery; raised `GuardrailViolationError` on repeat | Pass (automated) |
| 11 | Data minimization check on trend prompt payload | Only Pandas summary + <= 3 `top_moves` rows sent (< 2,500 chars) | Verified compact JSON payload; full CSV never sent | Pass (automated) |
| 12 | Live Trend Narrative (`ENERG`, `2025-01-01` to `2025-12-31`) | Plain-language summary matching Pandas stats and passing guardrail | Narrative generated; 27 numeric figures verified against Pandas stats | Pass (live) |
| 13 | Live Technical Terms Explained (`20-Day Moving Average`, `Volatility`) | Plain-language explanations grounded in `ENERG` Pandas figures | Generated cleanly with `$34.08` MA, `2.29%` daily / `36.35%` annualized vol; no advice | Pass (live) |
| 14 | Model fallback when initial Groq model ID returns 404 `model_not_found` | Fall back to `openai/gpt-oss-20b` / available account model | Live `llama-3.3-70b-versatile` 404 caught; switching default to `openai/gpt-oss-20b` + fallback resolved all live tabs | Pass (automated + live) |
| 15 | Stand-in AI non-standard response shapes (`choices[0].text`, block-list `content`, top-level `output_text` / `reply`) | Extract reply text cleanly without crashing | All 4 non-standard shapes parsed and returned narrative text | Pass (automated) |
| 16 | `AppTest` end-to-end click on `Generate Trend Narrative` against local stand-in AI HTTP server | Request sent and stand-in AI reply rendered visibly on page with zero errors | Stand-in reply confirmed in rendered Markdown with 0 exceptions/errors | Pass (automated) |

## Prompt Improvement and Re-Test
- **Change made (v1 -> v2):**
  1. Explicitly prohibited the guardrail scanner keywords (`buy`, `sell`, `hold`, `target`, `will rise`, `will fall`, `recommend`, `forecast`, `predict`) *even inside disclaimers*, because the UI already displays the educational notice and model-generated disclaimers such as *"not advice to buy or sell"* would trip the strict output scanner.
  2. Added an explicit instruction for `potential_split_events` so sudden ~50% drops are explained as possible unadjusted stock splits rather than ordinary market declines.
  3. Updated primary Groq model to `openai/gpt-oss-20b` with automatic 404 `model_not_found` fallback after initial live testing returned `404` for `llama-3.3-70b-versatile`.
- **Did it help? (Honest report):**
  - **Yes.** On the live deployed app, all three Groq workflows (`Trend Narrator & Stats`, `Technical Terms Explained`, and `Compare Two Symbols`) passed the no-advice guardrail on the first response with zero false-positive disclaimer rejections, `27` numeric figures verified against Pandas stats for both `ENERG` and `SPLTX`, and `SPLTX`'s `2025-08-15` `-50.50%` drop was accurately described as resembling an unadjusted stock split.
