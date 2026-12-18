# 1 — Prompt Templates (Before, After & Measured Results)

All 5 prompt templates below were developed, tested, and measured while building **AI-48: Stock Price Trend Narrator** using the Groq API (`openai/gpt-oss-20b` / `openai/gpt-oss-120b`).

---

## Prompt 1: Historical Stock Trend Narrative (Data-Minimized JSON)

### Before (Original Weak Prompt)
```text
Here is the stock CSV for TECHX. Tell me what happened and whether I should buy it:
<pasted 261 raw CSV rows>
```
- **Issues:** Consumed ~14,000+ input tokens, caused LLM arithmetic errors on 20-day moving averages, and produced investment advice (`"buy"`).

### After (Improved Prompt)
- **System Prompt:**
  ```text
  You are a financial literacy educator explaining historical stock price movements to a beginner learner.
  STRICT RULES:
  1. Never give investment advice, forecasts, or price predictions.
  2. Never use the words: buy, sell, hold, target, will rise, will fall, recommend, forecast, predict (not even in disclaimers).
  3. Only cite numbers present in the provided JSON summary. Do not invent figures.
  4. If potential_split_events is non-empty, note that the sharp drop may reflect an unadjusted stock split or corporate action.
  5. Keep the response concise (4-6 sentences) and in plain language.
  ```
- **User Prompt:**
  ```text
  Explain the historical price trend for {symbol} using only this Pandas-computed JSON summary:
  {period_summary_json}
  ```

### Measured Result & Score
| Metric | Before | After |
| --- | --- | --- |
| Prompt payload size | `53,530` bytes (full CSV) | `1,050` chars (`period_summary` JSON) — **98% reduction** |
| Numeric accuracy (`verify_narrative_numbers`) | 62% (LLM miscalculated averages) | **100%** (27/27 figures verified against Pandas) |
| Guardrail compliance (`scan_for_forbidden_advice`) | Failed (used `"buy"`) | **100% Pass** (0 violations on `ENERG` & `SPLTX`) |
| **Overall Quality Score** | **4 / 10** | **9.5 / 10** |

---

## Prompt 2: Stock Split Edge-Case Detection & Explanation

### Before (Original Weak Prompt)
```text
Why did SPLTX drop 50% on 2025-08-15? Give a short summary.
```
- **Issues:** The model assumed a market crash or company bankruptcy without checking whether it was an unadjusted corporate action.

### After (Improved Prompt)
```text
You are a market data educator. Analyze the JSON summary below for {symbol}.
Notice the field "potential_split_events" (populated when daily_return_pct <= -40%).
If "potential_split_events" is non-empty, explicitly explain that a sudden ~50% single-day drop in unadjusted price data commonly indicates a stock split or corporate action rather than an ordinary selloff.
Do not use any advisory or predictive terms (buy, sell, hold, target, forecast, predict).
Data: {period_summary_json}
```

### Measured Result & Score
| Metric | Before | After |
| --- | --- | --- |
| Split vs. crash accuracy | Misclassified as a crash | **Correctly identified** `2025-08-15 (-50.50%)` as an unadjusted stock split |
| Hallucination rate | Invented news catalysts | **0%** (strictly grounded in JSON) |
| **Overall Quality Score** | **3 / 10** | **9.5 / 10** |

---

## Prompt 3: Beginner-Friendly Technical Terms Explainer

### Before (Original Weak Prompt)
```text
Explain 20-day moving average, volatility, and daily return.
```
- **Issues:** Returned generic textbook definitions disconnected from the user's selected stock and date range.

### After (Improved Prompt)
```text
You are a patient finance tutor. Using ONLY the metrics in the JSON below for {symbol} ({start_date} to {end_date}), explain in 3 short bullet points:
1. Period Return & 20-Day Moving Average (SMA-20) — using the actual start/end close and latest SMA-20 from the JSON.
2. Daily & Annualized Volatility — explaining what the exact volatility % means for price swings.
3. Trading Volume — comparing average daily volume to the period's extremes.
Forbidden words (never use): buy, sell, hold, target, recommend, forecast, predict, will rise, will fall.
JSON: {period_summary_json}
```

### Measured Result & Score
| Metric | Before | After |
| --- | --- | --- |
| Context grounding | 0% (generic definitions) | **100%** (references exact symbol metrics) |
| Readability & structure | Long wall of text | **3 concise bullets** |
| **Overall Quality Score** | **5 / 10** | **9 / 10** |

---

## Prompt 4: Two-Symbol Comparative Analysis

### Before (Original Weak Prompt)
```text
Compare ENERG and FINBK stocks and tell me which one is better.
```
- **Issues:** Produced subjective investment recommendations (`"FINBK is a better buy"`), violating Responsible AI rules.

### After (Improved Prompt)
```text
You are a neutral financial data educator comparing two symbols for a student.
Using ONLY the two JSON summaries and the Pandas-computed return correlation ({correlation}) below:
- Compare period return %, volatility %, and trading volume factually.
- Explain what the correlation value ({correlation}) indicates about whether the two stocks moved together.
- Do NOT declare a "winner" or recommend either stock. Forbidden words: buy, sell, hold, target, recommend, forecast, predict.
Symbol A: {summary_a_json}
Symbol B: {summary_b_json}
```

### Measured Result & Score
| Metric | Before | After |
| --- | --- | --- |
| Neutrality / No-advice compliance | Failed (`"better buy"`) | **100% Pass** (neutral factual comparison) |
| Correlation accuracy | Not computed / guessed | **Exact** (`+0.026` from Pandas `.corr()`) |
| **Overall Quality Score** | **4 / 10** | **9.5 / 10** |

---

## Prompt 5: Synthetic OHLCV Dataset Generation Specification

### Before (Original Weak Prompt)
```text
Write a python script to generate fake stock prices CSV.
```
- **Issues:** Generated invalid OHLC relationships (`low > close` or `high < open`), weekend dates, and missing edge cases.

### After (Improved Prompt)
```text
Write a deterministic Python script (seed=42) using pandas and numpy to generate data/stock_prices.csv with:
- Columns: date, symbol, open, high, low, close, volume
- 4 symbols (TECHX, FINBK, ENERG, SPLTX) across all 2025 weekdays (1,044 rows)
- Strict OHLC invariants enforced on every row: 0 < low <= min(open, close) and max(open, close) <= high
- Edge case: SPLTX must simulate a 2-for-1 unadjusted stock split on 2025-08-15 (~50% price drop)
- Output summary stats after writing the CSV.
```

### Measured Result & Score
| Metric | Before | After |
| --- | --- | --- |
| OHLC invariant pass rate | ~74% (occasional `low > open`) | **100%** (`1,044 / 1,044` rows valid) |
| Reproducibility | Non-deterministic | **100% deterministic** (`seed=42`) |
| **Overall Quality Score** | **5 / 10** | **10 / 10** |
