# Stock Price Trend Narrator (AI-48)

**Live Streamlit App:** https://dark123-art-my-ai-portfolio-44111003-app-lqv1kv.streamlit.app/

Generative AI Mini-Project **AI-48** for the T.I.M.E. Placement Training Programme.

> **Responsible AI Notice:** This application is **for learning only, not investment advice**. It describes historical stock price trends in plain language and strictly rejects any `buy`, `sell`, `hold`, `target`, `will rise`, or price-prediction output.

---

## 1. Problem and Dataset Source
Learners studying stock charts often see raw OHLCV numbers (`open`, `high`, `low`, `close`, `volume`) and technical indicators without knowing how to read the story behind trends, volatility, and sharp moves. **Stock Price Trend Narrator** lets learners upload a daily stock CSV (or explore the bundled sample dataset), inspects all numbers strictly in **Pandas**, renders interactive Candlestick / Line charts with a 20-day moving average, and uses **Groq** to write clear, non-advisory explanations.

- **Bundled sample CSV:** `data/stock_prices.csv` (**1,044 rows** across 4 synthetic symbols covering 2025 trading weekdays — well above the 250-row minimum).
- **Source:** Deterministically generated synthetic OHLCV data via `generate_data.py` (`TECHX`, `FINBK`, `ENERG`, and `SPLTX`, where `SPLTX` includes a simulated 2-for-1 stock split on `2025-08-15` to demonstrate the sudden 50% drop edge case).
- **Required CSV columns:** `date`, `symbol`, `open`, `high`, `low`, `close`, `volume`.

---

## 2. AI Workflow and Prompts
1. **Upload & Validate (Pandas):** `st.file_uploader` accepts a CSV and previews it with `st.dataframe`. `validate_stock_dataframe()` verifies all 7 required columns, valid dates, positive prices, non-negative volume, OHLC bounds (`low <= open, close <= high`), and unique `(symbol, date)` pairs.
2. **Quantitative Analysis (Pandas only):** `compute_symbol_metrics()` and `summarize_period()` compute daily returns (`pct_change() * 100`), 20-day moving average (`rolling(20).mean()`), daily & annualized volatility, average volume, biggest single-day gain/drop, top 3 absolute moves, and potential stock-split flags (`daily_return_pct <= -40%`). The LLM never computes math.
3. **Edge-Case Handling:**
   - **No trading days in date range:** Displays a clear warning (e.g., weekends/out-of-range dates) without calling Groq.
   - **Stock split (sudden ~50% drop):** Flags `potential_split_events` in the UI and passes the flag to Groq so the drop is explained factually as an unadjusted split rather than a normal selloff.
4. **Data Minimization:** Only the compact Pandas summary JSON and at most 3 `top_moves` rows are sent to Groq — the full CSV is never pasted into any prompt.
5. **Groq Narration & Guardrail:** Generates (a) **Trend Narrative**, (b) **Technical Terms Explanation**, and (c) **Two-Symbol Comparison**. Every response is scanned by `scan_for_forbidden_advice()`. If forbidden words appear, it retries once; if still violated, `GuardrailViolationError` blocks display.
6. **Number Verification & Visualization:** `verify_narrative_numbers()` cross-checks numeric figures in the narrative against the Pandas summary table, alongside Altair Candlestick/Line + 20-day MA + Volume charts.

All exact system prompts and payload schemas are documented in [`prompts/prompts.md`](prompts/prompts.md).

---

## 3. Model Name Used
- **`openai/gpt-oss-20b`** via the official **Groq API** (`groq` Python SDK), with automatic fallback to `openai/gpt-oss-120b` / available account chat models if a model ID is unavailable.

---

## 4. Test Results (Pass / Fail)
Automated tests were executed using:
```bash
python -m unittest discover -s tests -v
```
- **Deterministic & Mocked-Groq Unit Tests (`tests/test_project.py`):** **16 passed, 0 failed** (covering dataset validation, missing columns, empty CSV, OHLC bounds, Pandas returns & 20-day MA, weekend no-trading-days edge case, 50% stock-split detection, two-symbol comparison & correlation, forbidden-word guardrail scanning & single retry/rejection, data minimization, number verification, Altair chart specs, 404 model fallback, flexible stand-in AI response shapes, and `AppTest` stand-in server UI verification).
- **Streamlit UI Smoke Test (`streamlit.testing.v1.AppTest`):** **Passed (0 exceptions)**.
- **Live Streamlit Community Cloud End-to-End Tests:** **Passed** on `https://dark123-art-my-ai-portfolio-44111003-app-lqv1kv.streamlit.app/` across `Trend Narrator & Stats` (`ENERG` and `SPLTX` stock split), `Technical Terms Explained`, and `Compare Two Symbols` (`ENERG` vs `FINBK`). Full details are recorded in [`test-log.md`](test-log.md).

---

## 5. Improvement and Re-Test
- **Prompt & Model Changes:**
  1. Explicitly prohibited the forbidden scanner terms (`buy`, `sell`, `hold`, `target`, `will rise`, `will fall`, `recommend`, `forecast`, `predict`) *even inside disclaimers*, because the UI already displays a prominent educational disclaimer and model-generated disclaimers containing phrases like *"not advice to buy or sell"* would trip the strict output scanner.
  2. Added an explicit instruction for `potential_split_events` so sudden ~50% drops are explained as possible unadjusted stock splits rather than ordinary market declines.
  3. Switched primary model from `llama-3.3-70b-versatile` (which returned `404 model_not_found` on the live Groq key) to `openai/gpt-oss-20b` with automatic fallback.
- **Re-Test Result (Honest Report):**
  - **Helped cleanly:** After redeploying, live testing on all three tabs succeeded without errors. Both `ENERG` and `SPLTX` narratives passed the Responsible AI check with `27` numeric figures verified against Pandas stats, and `SPLTX`'s `2025-08-15` `-50.50%` drop was accurately described as resembling an unadjusted stock split.

---

## 6. Responsible AI Checks
- Prominent **"for learning only, not investment advice"** banner and footer notice in `app.py`.
- Automated regex output scanner (`scan_for_forbidden_advice`) rejecting `buy`, `sell`, `hold`, `target`, `will rise`, `will fall`, `price target`, `should invest`, `recommend`, `forecast`, and `predict`.
- Automated cross-check (`verify_narrative_numbers`) verifying figures mentioned in the narrative against Pandas summary statistics.
- Zero hardcoded API keys (`GROQ_API_KEY` read only from `st.secrets` or `.env`; `.env` and `.streamlit/secrets.toml` excluded via `.gitignore`).
- Clear notice instructing users never to upload personal or confidential data.

---

## 7. Run Locally & Deploy to Streamlit Community Cloud

### Local Setup
```bash
python -m venv venv
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
Copy `.env.example` to `.env` (or create `.streamlit/secrets.toml`) and add your Groq API key:
```toml
GROQ_API_KEY = "your_groq_api_key_here"
```
Run the app:
```bash
streamlit run app.py
```

### Live App Link
- **Status:** Deployed on Streamlit Community Cloud (`dark123-art/my_ai_portfolio_44111003`, branch `main`, `app.py`).
- **Live app link:** https://dark123-art-my-ai-portfolio-44111003-app-lqv1kv.streamlit.app/
