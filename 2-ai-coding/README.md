# 2 — AI Coding: Code, Bug Found, Fix & Explanation

This folder documents AI-assisted coding for **AI-48: Stock Price Trend Narrator** (`mini_project/app.py`), including real bugs discovered during testing, the fixes applied, and how they were verified.

---

## 1. AI-Generated Code (Before Fix)

When scaffolding the Groq API integration and Responsible AI output guardrail in `mini_project/app.py`, the AI initially generated:

```python
MODEL = "llama-3.3-70b-versatile"
FALLBACK_MODELS = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
]

FORBIDDEN_ADVICE_PATTERNS = [
    ("buy", r"\bbuy\b"),
    ("sell", r"\bsell\b"),
    ("hold", r"\bhold\b"),
    ("recommend", r"\brecommend\b"),
    ("predict", r"\bpredict\b"),
]
```

And the initial system prompt told the LLM:
```text
Include a brief disclaimer that this is not investment advice.
```

---

## 2. Bugs Found

### Bug A — Deprecated / Shut-Down Groq Model IDs (`404 model_not_found`)
- **What happened:** On Groq free API keys (after Groq shut down `llama-3.1-8b-instant` and `llama-3.3-70b-versatile` on 16 Aug 2026), calling `client.chat.completions.create(model="llama-3.3-70b-versatile", ...)` raised a `404 model_not_found` error.
- **How I found it:** Running the live Streamlit app against the Groq API key immediately threw `model_not_found` on the first `"Generate Trend Narrative"` click, and the T.I.M.E. portfolio check also flagged that `llama-3.1-8b-instant` / `llama-3.3-70b-versatile` were still listed in `FALLBACK_MODELS`.

### Bug B — Self-Triggering Guardrail on Model-Generated Disclaimers
- **What happened:** Because the prompt asked the model to include a disclaimer, the LLM wrote *"This is not a recommendation to buy or sell"*. Our regex scanner `scan_for_forbidden_advice()` matched `"recommendation"`, `"buy"`, and `"sell"`, causing false-positive `GuardrailViolationError` rejections even on safe educational responses.
- **How I found it:** Running end-to-end tests on `ENERG` and inspecting the rejected LLM response string in the error log revealed that the only matched words were inside the model's own disclaimer sentence.

---

## 3. The Fixes Applied

1. **Updated Groq Model Constants (`mini_project/app.py` lines 27–31):**
   Replaced the shut-down Llama model IDs with active Groq models (`openai/gpt-oss-20b` primary and `openai/gpt-oss-120b` fallback) plus dynamic `client.models.list()` fallback:
   ```python
   MODEL = "openai/gpt-oss-20b"
   FALLBACK_MODELS = [
       "openai/gpt-oss-20b",
       "openai/gpt-oss-120b",
   ]
   ```

2. **Moved Disclaimer to UI & Prohibited Forbidden Words Even in Disclaimers:**
   - Removed the prompt instruction asking the LLM to write a disclaimer (the Streamlit UI already renders a static **"for learning only, not investment advice"** banner).
   - Added an explicit rule in the system prompt forbidding `buy`, `sell`, `hold`, `target`, `recommend`, `forecast`, and `predict` *even inside disclaimers*.

---

## 4. Verification

- **Unit Tests (`python -m unittest discover -s tests -v`):** All **14 / 14** tests in `mini_project/tests/test_project.py` pass, including `test_14_model_not_found_falls_back_cleanly` and guardrail retry/rejection tests.
- **Live Streamlit App Check:** `"Generate Trend Narrative"`, `"Technical Terms Explained"`, and `"Compare Two Symbols"` all return clean, verified narratives with zero guardrail false positives.
