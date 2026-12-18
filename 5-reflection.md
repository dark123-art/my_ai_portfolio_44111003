# 5 — Reflection: Generative AI Module (`44111003`)

**Student Name:** Sanjeev U  
**Course:** Full Stack Development & Generative AI Module (T.I.M.E. Placement Training Programme)  
**Mini-Project:** AI-48: Stock Price Trend Narrator

---

## 1. What AI Did Well
- **Rapid Prototyping & Boilerplate:** AI accelerated building the Streamlit UI, Altair candlestick/line charts, and deterministic synthetic OHLCV dataset generator (`generate_data.py`) with strict OHLC invariants.
- **Plain-Language Financial Explanations:** When given a clean, structured Pandas JSON summary, the LLM translated metrics like 20-day moving averages, annualized volatility, and correlation into clear explanations for beginners.
- **Test Case Generation:** AI helped structure 14 `unittest` cases covering edge cases (weekend empty date ranges, missing CSV columns, stock-split detection, and mocked Groq fallback).

## 2. Where AI Failed
- **Arithmetic & Raw Data Handling:** When raw CSV rows were passed directly, the LLM miscalculated averages and consumed excessive tokens (`53,530` bytes).
- **Deprecated Model IDs:** Relying on AI-suggested model names (`llama-3.3-70b-versatile` and `llama-3.1-8b-instant`) caused `404 model_not_found` failures after Groq retired those models for free API keys.
- **Disclaimer Self-Triggering:** Without explicit negative constraints, the model added its own *"not advice to buy or sell"* disclaimer, which tripped the strict regex guardrail scanner.
- **Overconfident Narratives on Splits:** Without an explicit `potential_split_events` flag, the model interpreted a `-50.50%` unadjusted stock-split drop as an ordinary market crash.

## 3. What I Learned
- **Compute Deterministically, Narrate Probabilistically:** Never ask an LLM to do math that Pandas can compute 100% accurately. Send minimal, pre-aggregated JSON instead of raw tables.
- **Guardrails Need Both Prompt + Code Layers:** Prompt rules alone are not guarantees—automated regex output scanning (`scan_for_forbidden_advice`) and numeric cross-checking (`verify_narrative_numbers`) are essential.
- **Always Verify Model Availability & Outputs:** External APIs and model catalogs change; fallback handling and human verification of summaries, emails, and code are mandatory.

## 4. What I Will Do Differently Next Time
- Design **strict JSON schemas** and **data-minimization boundaries** before writing the first prompt.
- Write **mocked + live integration tests** early so API/model deprecations and guardrail false-positives are caught immediately.
- Maintain clear **before/after prompt logs** and **verification notes** from day one rather than documenting them at the end.
