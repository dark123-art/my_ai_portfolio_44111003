import io
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import (  # noqa: E402
    GuardrailViolationError,
    build_comparison_chart,
    build_price_chart,
    build_trend_narrative_prompt,
    compare_symbols_summary,
    compute_symbol_metrics,
    explain_technical_terms,
    filter_date_range,
    generate_comparison_narrative,
    generate_trend_narrative,
    load_csv_file,
    load_default_dataset,
    scan_for_forbidden_advice,
    stats_dataframe,
    summarize_period,
    validate_stock_dataframe,
    verify_narrative_numbers,
)


class _FakeCompletions:
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        next_item = self._responses.pop(0)
        if isinstance(next_item, Exception):
            raise next_item
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=next_item))]
        )


class _FakeGroqClient:
    def __init__(self, responses):
        self.chat = SimpleNamespace(completions=_FakeCompletions(responses))


class StockNarratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = load_default_dataset()

    def test_01_sample_dataset_minimum_250_rows_and_columns(self):
        self.assertGreaterEqual(len(self.df), 250)
        self.assertEqual(
            list(self.df.columns),
            ["date", "symbol", "open", "high", "low", "close", "volume"],
        )
        self.assertGreaterEqual(self.df["symbol"].nunique(), 2)

    def test_02_missing_required_column_rejected(self):
        bad_df = self.df.drop(columns=["close"]).head(10)
        with self.assertRaises(ValueError) as ctx:
            validate_stock_dataframe(bad_df)
        self.assertIn("close", str(ctx.exception).lower())

    def test_03_empty_csv_rejected(self):
        empty_buf = io.StringIO("")
        with self.assertRaises(ValueError):
            load_csv_file(empty_buf)

    def test_04_invalid_ohlc_bounds_rejected(self):
        bad = self.df.head(5).copy()
        bad.loc[0, "high"] = bad.loc[0, "low"] - 1.0
        with self.assertRaises(ValueError):
            validate_stock_dataframe(bad)

    def test_05_pandas_metrics_daily_return_and_sma20(self):
        tech = compute_symbol_metrics(self.df, "TECHX")
        self.assertTrue(pd.isna(tech["daily_return_pct"].iloc[0]))
        expected_ret = ((tech["close"].iloc[1] - tech["close"].iloc[0]) / tech["close"].iloc[0]) * 100.0
        self.assertAlmostEqual(tech["daily_return_pct"].iloc[1], expected_ret, places=4)
        self.assertTrue(tech["sma_20"].iloc[:19].isna().all())
        self.assertAlmostEqual(tech["sma_20"].iloc[19], tech["close"].iloc[:20].mean(), places=6)

    def test_06_edge_case_no_trading_days_in_weekend_range(self):
        tech = compute_symbol_metrics(self.df, "TECHX")
        # 2025-05-10 (Saturday) to 2025-05-11 (Sunday) has zero trading days.
        weekend = filter_date_range(tech, "2025-05-10", "2025-05-11")
        self.assertTrue(weekend.empty)
        with self.assertRaises(ValueError):
            summarize_period(weekend, "TECHX")

    def test_07_edge_case_stock_split_sudden_50_percent_drop_detected(self):
        splt = compute_symbol_metrics(self.df, "SPLTX")
        period = filter_date_range(splt, "2025-08-01", "2025-08-31")
        summary = summarize_period(period, "SPLTX")
        self.assertTrue(len(summary["potential_split_events"]) >= 1)
        split_event = summary["potential_split_events"][0]
        self.assertEqual(split_event["date"], "2025-08-15")
        self.assertLessEqual(split_event["daily_return_pct"], -40.0)

    def test_08_compare_two_symbols_computes_stats_and_correlation(self):
        sum_a, sum_b, comp_table, norm_df, corr = compare_symbols_summary(
            self.df, "TECHX", "FINBK", "2025-01-01", "2025-12-31"
        )
        self.assertEqual(sum_a["symbol"], "TECHX")
        self.assertEqual(sum_b["symbol"], "FINBK")
        self.assertIn("TECHX", comp_table.columns)
        self.assertIn("FINBK", comp_table.columns)
        self.assertIsNotNone(corr)
        self.assertTrue(-1.0 <= corr <= 1.0)
        # First point of each symbol in normalized chart must be 100.0
        first_vals = norm_df.groupby("symbol")["normalized_close"].first()
        self.assertAlmostEqual(first_vals["TECHX"], 100.0, places=4)
        self.assertAlmostEqual(first_vals["FINBK"], 100.0, places=4)

    def test_09_guardrail_scans_forbidden_advice_words(self):
        self.assertEqual(scan_for_forbidden_advice("TECHX rose 12.4% with moderate volatility."), [])
        hits = scan_for_forbidden_advice("You should buy now because the target is 200 and it will rise.")
        self.assertIn("buy", hits)
        self.assertIn("target", hits)
        self.assertIn("will rise", hits)
        self.assertIn("sell", scan_for_forbidden_advice("Consider whether to sell shares."))
        # Words like "threshold" or "shareholders" should not falsely trigger "hold"
        self.assertEqual(scan_for_forbidden_advice("Volatility crossed a higher threshold."), [])

    def test_10_guardrail_retries_once_and_rejects_persistent_advice(self):
        tech = compute_symbol_metrics(self.df, "TECHX")
        summary = summarize_period(filter_date_range(tech, "2025-01-01", "2025-06-30"), "TECHX")

        # Attempt 1 violates ("buy"), Attempt 2 complies -> succeeds after retry
        recovering_client = _FakeGroqClient([
            "You should buy TECHX after its strong gain.",
            f"TECHX moved from {summary['start_close']} to {summary['end_close']} ({summary['period_return_pct']}%).",
        ])
        text = generate_trend_narrative(recovering_client, summary)
        self.assertIn("TECHX", text)
        self.assertEqual(len(recovering_client.chat.completions.calls), 2)

        # Both attempts violate -> raises GuardrailViolationError (never shown)
        failing_client = _FakeGroqClient([
            "We recommend you sell immediately.",
            "Our price target says it will rise soon.",
        ])
        with self.assertRaises(GuardrailViolationError):
            generate_trend_narrative(failing_client, summary)

    def test_11_data_minimization_never_sends_full_csv(self):
        tech = compute_symbol_metrics(self.df, "TECHX")
        summary = summarize_period(tech, "TECHX")
        _, payload = build_trend_narrative_prompt(summary)
        parsed = json.loads(payload)
        self.assertLessEqual(len(parsed["period_summary"]["top_moves"]), 3)
        self.assertLess(len(payload), 2500)

    def test_12_narrative_number_verification_and_charts(self):
        tech = compute_symbol_metrics(self.df, "TECHX")
        period = filter_date_range(tech, "2025-01-01", "2025-03-31")
        summary = summarize_period(period, "TECHX")
        tbl = stats_dataframe(summary)
        self.assertEqual(list(tbl.columns), ["Metric", "Value"])

        fake_narrative = (
            f"From 2025-01-01 to 2025-03-31, TECHX closed at {summary['end_close']:.2f} "
            f"with a {summary['period_return_pct']:.2f}% period return and "
            f"{summary['daily_volatility_pct']:.2f}% daily volatility."
        )
        check = verify_narrative_numbers(fake_narrative, summary)
        self.assertTrue(check["all_verified"])

        bad_check = verify_narrative_numbers("TECHX surged 999.99% on Tuesday.", summary)
        self.assertFalse(bad_check["all_verified"])

        # Charts render valid Altair specs
        self.assertIn("vconcat", build_price_chart(period, "Candlestick").to_dict())
        self.assertIn("vconcat", build_price_chart(period, "Line").to_dict())
        _, _, _, norm_df, _ = compare_symbols_summary(self.df, "TECHX", "ENERG", "2025-01-01", "2025-03-31")
        self.assertIn("mark", build_comparison_chart(norm_df).to_dict())

    def test_13_explain_terms_and_compare_with_mocked_groq(self):
        tech = compute_symbol_metrics(self.df, "TECHX")
        summary = summarize_period(tech, "TECHX")
        client = _FakeGroqClient([
            f"A 20-day moving average smooths prices; TECHX's latest 20-day MA is {summary['latest_sma_20']}.",
            "TECHX had lower daily volatility than ENERG over the selected dates.",
        ])
        terms_out = explain_technical_terms(client, summary, ["20-Day Moving Average", "Volatility"])
        self.assertIn("moving average", terms_out.lower())
        sum_a, sum_b, _, _, corr = compare_symbols_summary(self.df, "TECHX", "ENERG", "2025-01-01", "2025-12-31")
        cmp_out = generate_comparison_narrative(client, sum_a, sum_b, corr)
        self.assertIn("ENERG", cmp_out)

    def test_14_model_not_found_falls_back_cleanly(self):
        tech = compute_symbol_metrics(self.df, "TECHX")
        summary = summarize_period(tech, "TECHX")
        client = _FakeGroqClient([
            RuntimeError("Error code: 404 - {'error': {'code': 'model_not_found', 'message': 'does not exist'}}"),
            f"TECHX ended at {summary['end_close']} with {summary['daily_volatility_pct']}% daily volatility.",
        ])
        out = generate_trend_narrative(client, summary)
        self.assertIn("TECHX", out)
        self.assertEqual(len(client.chat.completions.calls), 2)

    def test_15_extracts_standin_ai_response_shapes(self):
        tech = compute_symbol_metrics(self.df, "TECHX")
        summary = summarize_period(tech, "TECHX")

        raw_responses = [
            SimpleNamespace(choices=[SimpleNamespace(text=f"Legacy choice text for {summary['symbol']}.")]),
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content=[{"type": "text", "text": f"Block list summary for {summary['symbol']}."}]
                        )
                    )
                ]
            ),
            {"output_text": f"Top-level output_text for {summary['symbol']}."},
            {"reply": f"Top-level reply for {summary['symbol']}."},
        ]

        class _RawCompletions:
            def __init__(self, item):
                self._item = item

            def create(self, **kwargs):
                return self._item

        for raw in raw_responses:
            client = SimpleNamespace(chat=SimpleNamespace(completions=_RawCompletions(raw)))
            out = generate_trend_narrative(client, summary)
            self.assertIn(summary["symbol"], out)

    def test_16_apptest_standin_ai_server_displays_narrative(self):
        sentinel = "STANDIN_AI_OK ENERG moved cleanly over the selected period."

        class _Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                if length:
                    self.rfile.read(length)
                body = json.dumps({"choices": [{"message": {"role": "assistant", "content": sentinel}}]}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format, *args):
                return

        server = HTTPServer(("127.0.0.1", 0), _Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            with patch.dict(
                os.environ,
                {
                    "GROQ_API_KEY": "standin-test-key",
                    "GROQ_BASE_URL": f"http://127.0.0.1:{port}",
                    "NO_PROXY": "127.0.0.1,localhost",
                    "no_proxy": "127.0.0.1,localhost",
                    "HTTP_PROXY": "",
                    "HTTPS_PROXY": "",
                    "http_proxy": "",
                    "https_proxy": "",
                },
            ):
                at = AppTest.from_file(str(ROOT.parent / "app.py"), default_timeout=15).run()
                self.assertFalse(at.exception)
                gen_btn = next(b for b in at.button if b.label == "Generate Trend Narrative")
                gen_btn.click().run()
                self.assertFalse(at.exception)
                self.assertFalse(at.error)
                rendered = "\n".join(m.value for m in at.markdown)
                self.assertIn(sentinel, rendered)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
