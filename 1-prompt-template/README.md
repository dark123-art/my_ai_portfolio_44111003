# 1 — Prompt Template: Hallucination Log & Token Budget

Prompt engineering exercises applied to **AI-48: Stock Price Trend Narrator**:

- [`hallucination-log.md`](hallucination-log.md) — Risks of LLM numeric fabrication and investment-advice drift, plus the deterministic Pandas + regex guardrails used in `mini_project/app.py`.
- [`token-calculation.md`](token-calculation.md) — Data-minimization comparison between raw CSV (`53,530` bytes / `1,044` rows) and the Pandas-aggregated JSON prompt (`1,050` characters).
