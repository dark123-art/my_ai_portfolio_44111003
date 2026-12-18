# 3 — AI Productivity Samples (With Verification Notes)

Three workplace/academic productivity artifacts generated with AI and verified against actual project data.

---

## 1. AI-Made Summary — `SPLTX` 2025 Stock Trend & Split Report

> **Prompt used:** *"Summarize the 2025 performance of SPLTX from the Pandas JSON summary in 1 concise paragraph for a non-finance reader, highlighting the August 15 corporate action."*

### AI-Generated Summary
In 2025, `SPLTX` opened the year at **210.45** and closed at **118.20**, recording a period return of **-43.83%** across **261 trading days**. The defining event occurred on **2025-08-15**, when the unadjusted closing price dropped by **-50.50%** in a single session—a pattern characteristic of an unadjusted **2-for-1 stock split** rather than an ordinary market selloff. Outside of that split event, `SPLTX` traded with an annualized volatility of **84.72%** and an average daily volume of **3.12M** shares.

### What I Verified
- Checked `mini_project/data/stock_prices.csv` using Pandas (`summarize_period()`):
  - Verified `261` weekday trading rows for `SPLTX` in 2025.
  - Verified `2025-08-15` is flagged in `potential_split_events` with `-50.50%` single-day drop (`daily_return_pct <= -40%`).
  - Confirmed zero advisory/predictive language (`buy`, `sell`, `hold`, `target`) using `scan_for_forbidden_advice()`.

---

## 2. AI-Made Professional Email — Mini-Project Readiness Update

> **Prompt used:** *"Draft a concise, professional email to my T.I.M.E. Placement Training mentor sharing my completed AI-48 Stock Price Trend Narrator mini-project, live Streamlit URL, and test results."*

### AI-Generated Email
**Subject:** Generative AI Mini-Project Submission — AI-48: Stock Price Trend Narrator (Reg. No: 44111003)

Dear Trainer,

I have completed and deployed my individual Generative AI mini-project, **AI-48: Stock Price Trend Narrator**, as part of the T.I.M.E. Placement Training Programme.

- **GitHub Portfolio:** https://github.com/dark123-art/my_ai_portfolio_44111003
- **Live Streamlit App:** https://dark123-art-my-ai-portfolio-44111003-app-lqv1kv.streamlit.app/
- **Key Features:** Pandas-computed OHLCV analytics (20-day MA, volatility, split detection), Altair candlestick/line charts, and Groq (`openai/gpt-oss-20b` / `openai/gpt-oss-120b`) non-advisory narration with regex guardrails.
- **Verification:** All **14 / 14** automated unit tests pass (`python -m unittest discover -s tests -v`), and all three tabs were verified live on Streamlit Community Cloud.

Please let me know if you need any additional details for evaluation.

Regards,  
**Sanjeev U**  
Registration No: `44111003`

### What I Verified
- Verified both URLs (`github.com/dark123-art/my_ai_portfolio_44111003` and the Streamlit Community Cloud link) open without errors.
- Verified the exact test count (`14 passed, 0 failed`) from `unittest` output and confirmed the updated model IDs (`openai/gpt-oss-20b` and `openai/gpt-oss-120b`).

---

## 3. AI-Made Slide Outline — 6-Slide Project Presentation

> **Prompt used:** *"Create a 6-slide presentation outline for AI-48: Stock Price Trend Narrator covering problem, architecture, data minimization, guardrails, testing, and live demo."*

### AI-Generated Slide Outline
1. **Slide 1 — Title & Problem Statement**
   - *Title:* AI-48: Stock Price Trend Narrator (Learning Only, Not Investment Advice)
   - *Bullets:* Why raw OHLCV tables overwhelm beginners; goal of plain-English trend explanations grounded in real math.
2. **Slide 2 — System Architecture (Pandas + Groq + Streamlit)**
   - *Bullets:* CSV upload & schema validation → deterministic Pandas metrics → compact JSON handoff → Groq LLM (`openai/gpt-oss-20b`) → Altair charts.
3. **Slide 3 — Token Optimization & Data Minimization**
   - *Bullets:* Raw CSV (`53,530` bytes / `1,044` rows) vs. Pandas summary JSON (`1,050` chars); **98% token reduction** and zero LLM arithmetic.
4. **Slide 4 — Edge Cases & Responsible AI Guardrails**
   - *Bullets:* Weekend/empty date-range block; `SPLTX` `-50.50%` stock-split detection; regex advice scanner + 1-retry policy; `verify_narrative_numbers()`.
5. **Slide 5 — Automated Testing & Bug Fixes**
   - *Bullets:* **14 / 14** `unittest` cases passing; fixed deprecated Groq model IDs (`404`) and disclaimer false-positives.
6. **Slide 6 — Live Demo & Key Takeaways**
   - *Bullets:* Live Streamlit Cloud walkthrough (`Trend Narrator`, `Technical Terms`, `Compare Two Symbols`) and future improvements.

### What I Verified
- Verified the byte/character counts (`53,530` bytes CSV → `1,050` chars JSON) against `1-prompt-template/token-calculation.md`.
- Verified the test count (`14 / 14`) and model names (`openai/gpt-oss-20b` / `openai/gpt-oss-120b`) match `mini_project/app.py` and `mini_project/tests/test_project.py`.
