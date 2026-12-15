# Token Calculation & Data Minimization — AI-48

The **AI-48** assignment prohibits pasting the full CSV into an LLM prompt:
> *"Send only the rows and columns a prompt needs; never paste the whole CSV into a prompt."*

## Measured Payload Comparison (`mini_project/data/stock_prices.csv`)

| Payload Strategy | Rows Sent | Columns / Fields Sent | Measured Size | Rough Token Estimate (~4 chars/token) |
|---|---|---|---|---|
| **Full CSV (Disallowed)** | `1,044` rows (`4` symbols × `261` days) | `date, symbol, open, high, low, close, volume` | `53,530` bytes | ~`13,380` tokens |
| **Single-Symbol Filtered CSV (Still excessive)** | `261` rows (`TECHX`) | All `7` OHLCV columns | ~`13,380` bytes | ~`3,345` tokens |
| **Pandas Summary JSON (Used in `app.py`)** | At most `3` `top_moves` rows + `potential_split_events` | Summary metrics + `date, close, daily_return_pct, volume` on top 3 moves | `1,050` chars | ~`263` tokens |

## Key Takeaways
1. **~98% reduction** in prompt payload size compared to sending the full dataset (`53,530` bytes -> `1,050` characters).
2. **Higher accuracy:** Because Groq (`openai/gpt-oss-20b`) never has to scan 261+ raw OHLCV rows or compute averages itself, token usage stays minimal and numeric accuracy stays grounded in Pandas.
3. **Automated enforcement:** `test_11_data_minimization_never_sends_full_csv` asserts `len(top_moves) <= 3` and `len(payload) < 2500`.
