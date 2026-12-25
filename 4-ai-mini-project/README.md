# 4 — Individual AI Mini-Project: Stock Price Trend Narrator (AI-48)

> **Note:** The runnable mini-project code and Streamlit Cloud deployment files live in [`../mini_project/`](../mini_project/README.md) (delegated from the root [`../app.py`](../app.py)). This folder indexes all required mini-project evidence for the portfolio checklist.

- **Student:** Sanjeev U (`44111003`)
- **Allotted Project:** **AI-48: Stock Price Trend Narrator**
- **Live Streamlit App:** https://dark123-art-my-ai-portfolio-44111003-app-lqv1kv.streamlit.app/

## Required Evidence Checklist

| Element | Location | Summary |
| --- | --- | --- |
| **Problem** | [`mini_project/README.md`](../mini_project/README.md#1-problem-and-dataset-source) | Beginners struggle to interpret raw OHLCV stock CSVs and technical indicators without getting unsafe buy/sell advice. |
| **Solution & Prompts** | [`mini_project/app.py`](../mini_project/app.py), [`mini_project/prompts/prompts.md`](../mini_project/prompts/prompts.md) | Validates CSV & computes all metrics in **Pandas**, sends a compact JSON summary (`1,050` chars) to **Groq** (`openai/gpt-oss-20b` / `openai/gpt-oss-120b`), and scans output for forbidden advice words. |
| **Working Demo** | [`app.py`](../app.py) / [Live App](https://dark123-art-my-ai-portfolio-44111003-app-lqv1kv.streamlit.app/) | Interactive Streamlit app with `Trend Narrator & Stats`, `Technical Terms Explained`, and `Compare Two Symbols`. |
| **Testing** | [`mini_project/tests/test_project.py`](../mini_project/tests/test_project.py), [`mini_project/test-log.md`](../mini_project/test-log.md) | **16 passed, 0 failed** (`unittest`), plus Streamlit `AppTest` and live cloud verification. |
| **Improvement & Re-Test** | [`mini_project/README.md`](../mini_project/README.md#5-improvement-and-re-test) | Prohibited advice words even inside disclaimers, added `potential_split_events` handling, and switched to `openai/gpt-oss-20b` / `openai/gpt-oss-120b`. |
| **Responsible AI** | [`mini_project/README.md`](../mini_project/README.md#6-responsible-ai-checks) | Educational-only banner, regex advice blocker, numeric cross-check (`verify_narrative_numbers()`), and `.env` / `st.secrets` key hygiene. |
