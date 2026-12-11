"""
Offline Unit & AppTest Verification Suite for Vidya Editorial Precision UI.

Validates UI-01 through UI-07 contracts (light-mode theme config, Editorial
Precision CSS tokens, zero-friction PQC baseline hydration, credential redaction
& actionable error formatting, HTML-escaped XSS-safe chunk cards, 1-click
presets, paired parameter sync, and two-step reset confirmation) completely
offline without requiring GEMINI_API_KEY.
"""

import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

try:
    import tomllib
except ImportError:  # pragma: no cover
    import tomli as tomllib  # type: ignore

from streamlit.testing.v1 import AppTest

# Ensure root directory is on PYTHONPATH
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _offline_env_patch():
    """Context manager clearing API keys so AppTest runs 100% offline."""
    return patch.dict(
        os.environ,
        {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""},
        clear=False,
    )


class TestUIApp(unittest.TestCase):
    """Offline verification suite for Vidya's Editorial Precision UI."""

    def test_streamlit_theme_config(self):
        """UI-01 / UI-07: .streamlit/config.toml enforces Light Mode Default."""
        config_path = PROJECT_ROOT / ".streamlit" / "config.toml"
        self.assertTrue(config_path.exists(), f"Missing theme config: {config_path}")

        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
        theme = data.get("theme", {})
        self.assertEqual(theme.get("base"), "light")
        self.assertEqual(theme.get("primaryColor"), "#1D4ED8")
        self.assertEqual(theme.get("backgroundColor"), "#F9FAFB")
        self.assertEqual(theme.get("secondaryBackgroundColor"), "#F3F4F6")
        self.assertEqual(theme.get("textColor"), "#111827")

    def test_editorial_precision_css_contract(self):
        """UI-01 / UI-07: app.py implements Editorial Precision CSS, collapsed sidebar & NotebookLM framing."""
        app_source = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")

        required_tokens = [
            "Inter",
            "JetBrains Mono",
            "tabular-nums",
            "::-webkit-scrollbar",
            "#1D4ED8",
            "48px",
            "11px",
            "[VIDYA]",
            "temp=0.0",
            'initial_sidebar_state="collapsed"',
            "inchat_pdf_uploader",
            "is_ingesting",
        ]
        for token in required_tokens:
            self.assertIn(token, app_source, f"Missing required UI token: {token}")

        prohibited_patterns = [
            "backdrop-filter",
            "-webkit-text-fill-color: transparent",
            "border-radius: 9999px",
            ".hero-card",
            ".hero-title",
        ]
        for pattern in prohibited_patterns:
            self.assertNotIn(pattern, app_source, f"Prohibited legacy pattern found: {pattern}")

    def test_apptest_initial_baseline_load(self):
        """UI-02 / UI-07: Initial load renders Homepage showcase, then transitions to streamlined Workspace."""
        with _offline_env_patch(), patch("src.config.GEMINI_API_KEY", ""):
            at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
            at.run()

            self.assertFalse(at.exception, f"AppTest raised exception: {at.exception}")
            self.assertEqual(at.session_state["active_view"], "home")

            all_markdown = "\n".join(m.value for m in at.markdown)
            self.assertIn("[VIDYA]", all_markdown)
            self.assertIn("Deterministic Citation-Grounded RAG", all_markdown)
            self.assertEqual(len(at.chat_input), 0, "Chat input should not render on Homepage view")

            enter_btns = [b for b in at.button if b.key == "btn_enter_workspace"]
            self.assertTrue(enter_btns, "Expected Enter Workspace button on Homepage")
            enter_btns[0].click().run()
            self.assertFalse(at.exception)
            self.assertEqual(at.session_state["active_view"], "workspace")
            self.assertEqual(len(at.chat_message), 0, "Enter Workspace should open a blank workspace")
            self.assertEqual(len(at.chat_input), 1, "Expected chat_input in Workspace view")

            all_metrics = "\n".join(f"{m.label}:{m.value}" for m in at.metric)
            baseline_markers = ("0.9722", "97.2%", "0.8794", "0.9545", "0.7955")
            self.assertTrue(
                any(marker in all_metrics for marker in baseline_markers),
                f"Expected PQC baseline metrics in Eval Metrics drawer, got metrics={all_metrics!r}",
            )

    def test_credential_redaction_and_error_formatting(self):
        """UI-06 / T-05-02: Credentials are redacted and errors use {What} — {Why}."""
        import app as vidya_app

        raw = (
            "HTTP 429 for GEMINI_API_KEY=AIzaSyFakeKey1234567890abcdef "
            "and GOOGLE_API_KEY=AIzaSyAnotherFakeKey9876543210"
        )
        redacted = vidya_app.redact_credentials(raw)
        self.assertNotIn("AIzaSy", redacted)
        self.assertIn("[REDACTED_CREDENTIAL]", redacted)

        headline, detail = vidya_app.format_actionable_error(
            "Answer generation failed",
            RuntimeError("429 RESOURCE_EXHAUSTED key=AIzaSyFakeKey1234567890abcdef"),
        )
        self.assertIn("—", headline)
        self.assertTrue(headline.endswith("."))
        self.assertNotIn("AIzaSy", headline)
        self.assertNotIn("AIzaSy", detail)
        self.assertIn("[REDACTED_CREDENTIAL]", detail)

    def test_html_escaping_xss_guard(self):
        """UI-06 / T-05-01: Untrusted PDF text & filenames are HTML-escaped."""
        import app as vidya_app

        malicious_doc = SimpleNamespace(
            page_content='<script>alert(1)</script> PQC lattice key exchange',
            metadata={
                "file_name": '<img src=x onerror=alert(1)>.pdf',
                "page": 3,
                "chunk_index": 1,
                "total_chunks": 4,
                "relevance_score": 0.9123,
            },
        )

        captured_html = []
        mock_st = MagicMock()
        mock_st.expander.return_value.__enter__ = MagicMock(return_value=None)
        mock_st.expander.return_value.__exit__ = MagicMock(return_value=False)

        def _capture_markdown(body, **kwargs):
            captured_html.append((body, kwargs))

        mock_st.markdown.side_effect = _capture_markdown

        with patch.object(vidya_app, "st", mock_st):
            vidya_app.render_source_chunks([malicious_doc])

        self.assertTrue(captured_html, "render_source_chunks did not call st.markdown")
        rendered_body, kwargs = captured_html[0]
        self.assertTrue(kwargs.get("unsafe_allow_html"))
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", rendered_body)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;.pdf", rendered_body)
        self.assertNotIn("<script>", rendered_body)
        self.assertNotIn("<img ", rendered_body)

    def test_apptest_presets(self):
        """UI-03: Homepage demo launch, Workspace Eval Metrics presets & Home navigation."""
        with _offline_env_patch(), patch("src.config.GEMINI_API_KEY", ""):
            at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
            at.run()
            self.assertFalse(at.exception)

            launch_btns = [b for b in at.button if b.key == "btn_launch_demo"]
            self.assertTrue(launch_btns, "Expected Launch PQC Baseline Demo button on Homepage")
            launch_btns[0].click().run()
            self.assertEqual(at.session_state["active_view"], "workspace")
            self.assertEqual(len(at.chat_message), 2, "Launch PQC Baseline Demo should hydrate baseline Q&A")

            preset_b = [b for b in at.button if "Preset B" in b.label]
            self.assertTrue(preset_b, "Expected Preset B button in Eval Metrics drawer")
            preset_b[0].click().run()
            self.assertFalse(at.exception)
            all_markdown = "\n".join(m.value for m in at.markdown)
            self.assertIn("Out-of-Scope", all_markdown)

            preset_c = [b for b in at.button if "Preset C" in b.label]
            self.assertTrue(preset_c, "Expected Preset C button in Eval Metrics drawer")
            preset_c[0].click().run()
            self.assertFalse(at.exception)
            self.assertTrue(at.session_state["methodology_expanded"])

            preset_a = [b for b in at.button if "Preset A" in b.label]
            self.assertTrue(preset_a, "Expected Preset A button in Eval Metrics drawer")
            preset_a[0].click().run()
            self.assertFalse(at.exception)
            self.assertFalse(at.session_state["methodology_expanded"])

            back_btns = [b for b in at.button if b.key == "btn_back_home"]
            self.assertTrue(back_btns, "Expected Home button in Workspace")
            back_btns[0].click().run()
            self.assertEqual(at.session_state["active_view"], "home")

    def test_apptest_paired_params_and_reset(self):
        """UI-04: Paired slider/number_input sync, Share URL safety & Reset to Default (Plan 05-02)."""
        import app as vidya_app
        from src.config import (
            DEFAULT_CHUNK_OVERLAP,
            DEFAULT_CHUNK_SIZE,
            DEFAULT_DENSE_WEIGHT,
            DEFAULT_RETRIEVAL_K,
        )

        with _offline_env_patch(), patch("src.config.GEMINI_API_KEY", ""):
            at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
            at.run()
            self.assertFalse(at.exception)

            # Verify paired number_input -> slider sync & chunk_overlap clamping
            cs_num = [n for n in at.number_input if n.key == "param_chunk_size_num"]
            co_num = [n for n in at.number_input if n.key == "param_chunk_overlap_num"]
            self.assertTrue(cs_num and co_num, "Expected paired number_input widgets")
            co_num[0].set_value(350).run()
            cs_num[0].set_value(400).run()
            self.assertEqual(at.session_state["param_chunk_size_slider"], 400)
            self.assertLessEqual(at.session_state["param_chunk_overlap_slider"], 350)

            # Verify Reset to Default restores DEFAULT_* constants
            reset_btns = [b for b in at.button if "Reset to Default" in b.label]
            self.assertTrue(reset_btns, "Expected [Reset to Default] button")
            reset_btns[0].click().run()
            self.assertFalse(at.exception)
            self.assertEqual(at.session_state["param_chunk_size_slider"], DEFAULT_CHUNK_SIZE)
            self.assertEqual(at.session_state["param_chunk_overlap_slider"], DEFAULT_CHUNK_OVERLAP)
            self.assertEqual(at.session_state["param_retrieval_k_slider"], DEFAULT_RETRIEVAL_K)
            self.assertEqual(at.session_state["param_dense_weight_slider"], DEFAULT_DENSE_WEIGHT)

            # Verify shareable query params exclude secrets (T-05-04)
            qp = vidya_app.build_shareable_query_params(
                chunk_size=1200,
                chunk_overlap=150,
                retrieval_k=5,
                dense_weight=0.6,
                use_hybrid=True,
                use_reranker=True,
                llm_model="gemini-2.5-flash",
            )
            self.assertEqual(set(qp.keys()), {"chunk_size", "chunk_overlap", "k", "dense_weight", "hybrid", "rerank", "llm"})
            self.assertNotIn("user_api_key", qp)

    def test_apptest_two_step_reset_and_empty_state(self):
        """UI-05: Two-step Reset Chat & Knowledge Base renders empty state in Workspace."""
        with _offline_env_patch(), patch("src.config.GEMINI_API_KEY", ""):
            at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
            at.run()
            self.assertFalse(at.exception)

            enter_btns = [b for b in at.button if b.key == "btn_enter_workspace"]
            enter_btns[0].click().run()

            reset_btns = [b for b in at.button if "Reset Chat & Knowledge Base" in b.label]
            self.assertTrue(reset_btns, "Expected Reset Chat & Knowledge Base button")
            reset_btns[0].click().run()

            confirm_btns = [b for b in at.button if "Confirm Reset" in b.label]
            self.assertTrue(confirm_btns, "Expected inline Confirm Reset button")
            confirm_btns[0].click().run()

            all_markdown = "\n".join(m.value for m in at.markdown)
            self.assertIn("Knowledge Base Cleared", all_markdown)

    def test_apptest_guest_demo_and_multichat_crud(self):
        """AUTH-02 / CHAT-01: Guest Demo login, sidebar + New Chat, empty-doc short-circuit, switch & logout."""
        with _offline_env_patch(), patch("src.config.GEMINI_API_KEY", ""):
            at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
            at.run()
            self.assertFalse(at.exception)

            guest_btns = [b for b in at.button if b.key == "btn_guest_demo"]
            self.assertTrue(guest_btns, "Expected Continue as Guest (Demo) button on Homepage")
            guest_btns[0].click().run()
            self.assertFalse(at.exception)

            self.assertEqual(at.session_state["active_view"], "workspace")
            self.assertEqual(at.session_state["current_user"]["role"], "guest")
            self.assertTrue(at.session_state["active_doc_ids"], "Guest Demo should load seeded PQC document")
            self.assertTrue(at.session_state["_session_jwt"])
            seeded_chat_id = at.session_state["active_chat_id"]

            # Create a second chat via sidebar + New Chat
            new_chat_btns = [b for b in at.button if b.key == "btn_new_chat"]
            self.assertTrue(new_chat_btns, "Expected + New Chat button in sidebar")
            new_chat_btns[0].click().run()
            self.assertFalse(at.exception)
            second_chat_id = at.session_state["active_chat_id"]
            self.assertNotEqual(second_chat_id, seeded_chat_id)
            self.assertEqual(at.session_state["active_doc_ids"], [])

            # Empty active_doc_ids short-circuits chat_input to insufficient-context fallback
            at.chat_input[0].set_value("What is Kyber?").run()
            self.assertFalse(at.exception)
            self.assertEqual(
                at.session_state["messages"][-1]["content"],
                "I cannot find this information in the uploaded document(s).",
            )

            # Switch back to seeded chat
            switch_btns = [b for b in at.button if b.key == f"btn_select_chat_{seeded_chat_id}"]
            self.assertTrue(switch_btns)
            switch_btns[0].click().run()
            self.assertFalse(at.exception)
            self.assertEqual(at.session_state["active_chat_id"], seeded_chat_id)
            self.assertTrue(at.session_state["active_doc_ids"])

            # End Guest session
            signout_btns = [b for b in at.button if b.key == "btn_sign_out"]
            self.assertTrue(signout_btns)
            signout_btns[0].click().run()
            self.assertFalse(at.exception)
            self.assertIsNone(at.session_state["current_user"])
            self.assertIsNone(at.session_state["_session_jwt"])

    def test_apptest_cross_chat_sources_attach_and_five_doc_cap(self):
        """CHAT-02: + Sources attaches existing library PDFs across chats and enforces 5-PDF/chat cap."""
        with _offline_env_patch(), patch("src.config.GEMINI_API_KEY", ""):
            at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
            at.run()

            guest_btns = [b for b in at.button if b.key == "btn_guest_demo"]
            guest_btns[0].click().run()
            self.assertFalse(at.exception)

            user_id = at.session_state["current_user"]["id"]
            repo = at.session_state["_in_memory_repo"]

            # Seed 6 distinct library documents directly in repo (simulating user's library)
            extra_doc_ids = []
            for idx in range(6):
                row = repo.upload_pdf_document(
                    user_id=user_id,
                    file_name=f"paper_{idx}.pdf",
                    pdf_bytes=f"%PDF-1.4 sample-{idx}".encode("utf-8"),
                    role="user",
                    page_count=2,
                    chunk_count=3,
                )
                extra_doc_ids.append(row["id"])

            # Create a fresh chat and attach 5 documents via + Sources Attach buttons
            new_chat_btns = [b for b in at.button if b.key == "btn_new_chat"]
            new_chat_btns[0].click().run()
            self.assertFalse(at.exception)

            for doc_id in extra_doc_ids[:5]:
                attach_btns = [b for b in at.button if b.key == f"btn_attach_doc_{doc_id}"]
                self.assertTrue(attach_btns, f"Expected Attach button for {doc_id}")
                attach_btns[0].click().run()
                self.assertFalse(at.exception)

            self.assertEqual(len(at.session_state["active_doc_ids"]), 5)

            # Attempting to attach a 6th PDF should be rejected and keep count at 5
            sixth_btns = [b for b in at.button if b.key == f"btn_attach_doc_{extra_doc_ids[5]}"]
            self.assertTrue(sixth_btns)
            sixth_btns[0].click().run()
            self.assertFalse(at.exception)
            self.assertEqual(len(at.session_state["active_doc_ids"]), 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
