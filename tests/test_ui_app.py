"""
Offline Unit & AppTest Verification Suite for Vidya Editorial Precision UI.

Validates UI-01 through UI-07 contracts (light-mode theme config, Editorial
Precision CSS tokens, zero-friction PQC baseline hydration, credential redaction
& actionable error formatting, HTML-escaped XSS-safe chunk cards, 1-click
presets, paired parameter sync, and two-step reset confirmation) completely
offline without requiring GEMINI_API_KEY.
"""

from contextlib import contextmanager
import os
import subprocess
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


@contextmanager
def _offline_env_patch():
    """Context manager clearing cloud/API keys so AppTest runs 100% offline."""
    import src.config as cfg
    import src.storage as stg

    with (
        patch.dict(
            os.environ,
            {
                "GEMINI_API_KEY": "",
                "GOOGLE_API_KEY": "",
                "SUPABASE_URL": "",
                "SUPABASE_SERVICE_ROLE_KEY": "",
                "QDRANT_URL": "",
                "QDRANT_API_KEY": "",
            },
            clear=False,
        ),
        patch.object(cfg, "SUPABASE_URL", ""),
        patch.object(cfg, "SUPABASE_SERVICE_ROLE_KEY", ""),
        patch.object(cfg, "QDRANT_URL", ""),
        patch.object(cfg, "QDRANT_API_KEY", ""),
        patch.object(stg, "SUPABASE_URL", ""),
        patch.object(stg, "SUPABASE_SERVICE_ROLE_KEY", ""),
    ):
        yield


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
            'initial_sidebar_state="expanded"',
            "inchat_pdf_uploader_",
            "is_ingesting",
            "https://github.com/AppleDinger/Vidya",
            "InputInstructions",
            "vidya-topbar-anchor",
            "show_sources_panel",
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
            self.assertEqual(at.session_state["active_view"], "auth")

            guest_btns = [b for b in at.button if b.key == "btn_guest_demo"]
            self.assertTrue(guest_btns, "Expected Continue as Guest (Demo) button on Auth page")
            guest_btns[0].click().run()
            self.assertFalse(at.exception)
            self.assertEqual(at.session_state["active_view"], "workspace")
            self.assertEqual(len(at.chat_message), 0, "Auth -> Guest should enter a fresh blank chat")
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

            # Sidebar is completely hidden on homepage (no sidebar auth or control panel)
            self.assertEqual([b for b in at.button if b.key == "btn_toggle_control_panel"], [])
            self.assertEqual([b for b in at.button if b.key == "btn_sb_signin"], [])

            # Enter workspace via demo launch, then open Control Panel in sidebar
            [b for b in at.button if b.key == "btn_launch_demo"][0].click().run()
            self.assertFalse(at.exception)
            cp_btns = [b for b in at.button if b.key == "btn_toggle_control_panel"]
            self.assertTrue(cp_btns, "Expected Control Panel toggle button in workspace")
            cp_btns[0].click().run()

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

            launch_btns = [b for b in at.button if b.key == "btn_launch_demo"]
            launch_btns[0].click().run()

            cp_btns = [b for b in at.button if b.key == "btn_toggle_control_panel"]
            self.assertTrue(cp_btns, "Expected Control Panel toggle button")
            cp_btns[0].click().run()

            reset_btns = [b for b in at.button if "Reset Chat & Knowledge Base" in b.label]
            self.assertTrue(reset_btns, "Expected Reset Chat & Knowledge Base button")
            reset_btns[0].click().run()

            confirm_btns = [b for b in at.button if "Confirm Reset" in b.label]
            self.assertTrue(confirm_btns, "Expected inline Confirm Reset button")
            confirm_btns[0].click().run()

            all_markdown = "\n".join(m.value for m in at.markdown)
            self.assertIn("Knowledge Base Cleared", all_markdown)
            self.assertNotIn("Partially_Hybrid_PQC_Auth_qa.jsonl", all_markdown)

    def test_physical_page_index_and_auto_title_generation(self):
        """Verify load_pdf ignores /PageLabels and generate_chat_title produces concise titles."""
        from langchain_core.documents import Document
        from src.chain import generate_chat_title
        from src.ingestion import load_pdf

        fake_pages = [
            Document(page_content="Page A", metadata={"page": 240, "page_label": "241"}),
            Document(page_content="Page B", metadata={"page": 241, "page_label": "242"}),
        ]
        with patch("src.ingestion.PyPDFLoader") as mock_loader_cls, patch("pathlib.Path.exists", return_value=True):
            mock_loader_cls.return_value.load.return_value = fake_pages
            loaded = load_pdf("dummy.pdf")

        self.assertEqual([d.metadata["page"] for d in loaded], [1, 2])
        self.assertNotIn("page_label", loaded[0].metadata)

        with patch("src.chain.get_active_api_key", return_value=""):
            title = generate_chat_title("How does ML-KEM hybrid handshake work in TLS 1.3?")
        self.assertTrue(title.startswith("How does ML-KEM hybrid handshake"))

    def test_apptest_guest_demo_and_multichat_crud(self):
        """AUTH-02 / CHAT-01: Home -> Auth -> Guest Demo -> New Chat, switch, Account & Settings, logout."""
        with _offline_env_patch(), patch("src.config.GEMINI_API_KEY", ""):
            at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
            at.run()
            self.assertFalse(at.exception)

            at.button(key="btn_enter_workspace").click().run()
            self.assertEqual(at.session_state["active_view"], "auth")

            guest_btns = [b for b in at.button if b.key == "btn_guest_demo"]
            self.assertTrue(guest_btns, "Expected Continue as Guest (Demo) button on Auth page")
            guest_btns[0].click().run()
            self.assertFalse(at.exception)

            self.assertEqual(at.session_state["active_view"], "workspace")
            self.assertEqual(at.session_state["current_user"]["role"], "guest")
            self.assertEqual(at.session_state["active_doc_ids"], [], "Fresh chat starts with blank sources")
            self.assertTrue(at.session_state["_session_jwt"])
            fresh_chat_id = at.session_state["active_chat_id"]

            # Empty active_doc_ids short-circuits chat_input to insufficient-context fallback
            at.chat_input[0].set_value("What is Kyber?").run()
            self.assertFalse(at.exception)
            self.assertEqual(
                at.session_state["messages"][-1]["content"],
                "I cannot find this information in the uploaded document(s).",
            )

            # Switch to pre-seeded PQC Research Demo chat
            repo = at.session_state["_in_memory_repo"]
            all_chats = repo.list_user_chats(at.session_state["current_user"]["id"])
            seeded_chat = next(c for c in all_chats if c["id"] != fresh_chat_id)
            at.button(key=f"btn_select_chat_{seeded_chat['id']}").click().run()
            self.assertFalse(at.exception)
            self.assertEqual(at.session_state["active_chat_id"], seeded_chat["id"])
            self.assertTrue(at.session_state["active_doc_ids"])

            # Open Account & Settings page from Workspace topbar and toggle Dark Mode
            at.button(key="btn_account_settings").click().run()
            self.assertEqual(at.session_state["active_view"], "account")
            at.toggle(key="toggle_dark_mode").set_value(True).run()
            self.assertEqual(at.session_state["ui_theme"], "dark")

            # Sign out from Account page
            at.button(key="btn_account_sign_out").click().run()
            self.assertFalse(at.exception)
            self.assertIsNone(at.session_state["current_user"])
            self.assertIsNone(at.session_state["_session_jwt"])
            self.assertEqual(at.session_state["active_view"], "home")

    def test_apptest_sidebar_sign_out_lands_home_and_ui_fixes(self):
        """Verify sidebar sign-out returns to home, summary moved to methodology, and dropdown-only selects."""
        app_source = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn("position: fixed;", app_source)
        self.assertIn("bottom: 26px !important;", app_source)
        self.assertIn("filter_mode=None", app_source)
        self.assertIn("vidya-home-cta-anchor", app_source)
        self.assertIn("font-size: 22px;", app_source)
        self.assertNotIn("[Docs / SRS]", app_source)
        self.assertIn('[data-testid="stMainBlockContainer"]', app_source)
        self.assertIn("auth_signin_form", app_source)
        self.assertIn("auth_signup_form", app_source)
        self.assertIn("Vidya_logo.svg", app_source)
        self.assertIn("Sample Grounded Query", app_source)
        self.assertIn("Source Chunks", app_source)
        self.assertIn("#6366F1", app_source)

        with _offline_env_patch(), patch("src.config.GEMINI_API_KEY", ""):
            at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
            at.run()
            at.button(key="btn_enter_workspace").click().run()
            at.button(key="btn_guest_demo").click().run()
            self.assertEqual(at.session_state["active_view"], "workspace")

            # Sidebar sign-out must land on Homepage, not PQC baseline workspace
            at.button(key="btn_sign_out").click().run()
            self.assertFalse(at.exception)
            self.assertIsNone(at.session_state["current_user"])
            self.assertEqual(at.session_state["active_view"], "home")

            # Clicking Sample Query opens baseline workspace with that question
            at.button(key="btn_sample_query").click().run()
            self.assertFalse(at.exception)
            self.assertEqual(at.session_state["active_view"], "workspace")
            self.assertIn("How does FlashRank rerank", at.session_state["messages"][0]["content"])
            self.assertIn("[Page 4]", at.session_state["messages"][1]["content"])

            # Return home and click Source Chunks -> opens baseline workspace with expanded sources
            at.button(key="btn_back_home").click().run()
            at.button(key="btn_sample_chunks").click().run()
            self.assertFalse(at.exception)
            self.assertEqual(at.session_state["active_view"], "workspace")
            self.assertTrue(at.session_state["expand_sources_default"])
            self.assertIn("How does FlashRank rerank", at.session_state["messages"][0]["content"])

    def test_apptest_email_not_found_signup_instead_and_pdf_removal(self):
        """Auth Sign-In unknown email -> Sign Up Instead pre-fills email; Account Remove PDF works."""
        with _offline_env_patch(), patch("src.config.GEMINI_API_KEY", ""):
            at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
            at.run()
            at.button(key="btn_enter_workspace").click().run()
            self.assertEqual(at.session_state["active_view"], "auth")

            # Unknown email sign-in should offer Sign Up Instead (no Load Baseline Example / Technical Error Details)
            at.text_input(key="auth_signin_email").set_value("newuser@example.com")
            at.text_input(key="auth_signin_password").set_value("secret123")
            at.button(key="btn_auth_signin").click().run()
            self.assertFalse(at.exception)

            all_markdown = "\n".join(m.value for m in at.markdown)
            self.assertNotIn("Technical Error Details", all_markdown)
            signup_instead = [b for b in at.button if b.key == "btn_signup_instead"]
            self.assertTrue(signup_instead, "Expected Sign Up Instead button for unknown email")
            signup_instead[0].click().run()

            self.assertEqual(at.session_state["auth_tab_mode"], "Sign Up")
            self.assertEqual(at.session_state["auth_signup_email"], "newuser@example.com")

            # Create account and verify Sources panel is open by default & no DB chat row created yet
            at.text_input(key="auth_signup_password").set_value("secret123")
            at.button(key="btn_auth_signup").click().run()
            self.assertEqual(at.session_state["active_view"], "workspace")
            self.assertTrue(at.session_state["show_sources_panel"])
            repo = at.session_state["_in_memory_repo"]
            uid = at.session_state["current_user"]["id"]
            self.assertIsNone(at.session_state["active_chat_id"])
            self.assertEqual(repo.list_user_chats(uid), [])

            # Signing in initializes a chat row only when the user enters a message
            at.chat_input[0].set_value("Hello Vidya").run()
            self.assertIsNotNone(at.session_state["active_chat_id"])
            self.assertEqual(len(repo.list_user_chats(uid)), 1)

            # Seed a user PDF and remove it via Sources Library + verify Account Remove also works
            doc = repo.upload_pdf_document(uid, "removable.pdf", b"%PDF-1.4 test", role="user", page_count=1, chunk_count=1)
            at.button(key="btn_back_home").click().run()
            at.button(key="btn_enter_workspace").click().run()
            lib_remove_btns = [b for b in at.button if b.key == f"btn_lib_remove_doc_{doc['id']}"]
            self.assertTrue(lib_remove_btns, "Expected Remove button inside Sources Library")
            lib_remove_btns[0].click().run()
            self.assertEqual(repo.list_user_documents(uid), [])

            doc2 = repo.upload_pdf_document(uid, "removable2.pdf", b"%PDF-1.4 test2", role="user", page_count=1, chunk_count=1)
            at.button(key="btn_account_settings").click().run()
            remove_btns = [b for b in at.button if b.key == f"btn_remove_pdf_{doc2['id']}"]
            self.assertTrue(remove_btns, "Expected Remove PDF button in Account Settings")
            remove_btns[0].click().run()
            self.assertEqual(repo.list_user_documents(uid), [])

    def test_topbar_removal_and_greyed_loading_overlay_css(self):
        """Verify Streamlit topbar & running icon are hidden and replaced by greyed-out loading overlay."""
        app_source = (PROJECT_ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn('[data-testid="stStatusWidget"]', app_source)
        self.assertIn('[data-testid="stToolbarActions"]', app_source)
        self.assertIn('[data-testid="stApp"][data-test-script-state="running"]::before', app_source)
        self.assertIn("uploader_nonce", app_source)

    def test_apptest_cross_chat_sources_attach_and_five_doc_cap(self):
        """CHAT-02: PDF Library UI removed; new chats start blank and SHA-256 dedup + 5-PDF cap hold."""
        from src.auth import QuotaExceededError

        with _offline_env_patch(), patch("src.config.GEMINI_API_KEY", ""):
            at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
            at.run()

            at.button(key="btn_enter_workspace").click().run()
            at.button(key="btn_guest_demo").click().run()
            self.assertFalse(at.exception)

            # PDF Library attach/detach buttons must not appear in UI
            self.assertEqual([b for b in at.button if b.key and b.key.startswith("btn_attach_doc_")], [])

            user_id = at.session_state["current_user"]["id"]
            chat_id = at.session_state["active_chat_id"]
            repo = at.session_state["_in_memory_repo"]

            # Identical PDF bytes deduplicate silently by SHA-256
            doc1 = repo.upload_pdf_document(user_id=user_id, file_name="dup.pdf", pdf_bytes=b"%PDF-1.4 same", role="user")
            doc1_dup = repo.upload_pdf_document(user_id=user_id, file_name="dup_copy.pdf", pdf_bytes=b"%PDF-1.4 same", role="user")
            self.assertTrue(doc1_dup["deduplicated"])
            self.assertEqual(doc1["id"], doc1_dup["id"])

            # Attaching 5 docs succeeds; 6th raises QuotaExceededError
            for idx in range(5):
                row = repo.upload_pdf_document(
                    user_id=user_id,
                    file_name=f"paper_{idx}.pdf",
                    pdf_bytes=f"%PDF-1.4 sample-{idx}".encode("utf-8"),
                    role="user",
                )
                repo.attach_document_to_chat(chat_id, row["id"], user_id)

            sixth = repo.upload_pdf_document(user_id=user_id, file_name="paper_6.pdf", pdf_bytes=b"%PDF-1.4 sample-6", role="user")
            with self.assertRaises(QuotaExceededError):
                repo.attach_document_to_chat(chat_id, sixth["id"], user_id)

    def test_apptest_background_upload_push_toasts_auto_dismiss(self):
        """Background upload errors, completions, and cancellations emit auto-dismissing push toasts without persistent banners."""
        import streamlit as st
        from src.ingestion import BackgroundUploadJob, BackgroundUploadManager

        st.cache_resource.clear()
        isolated_mgr = BackgroundUploadManager()
        with (
            _offline_env_patch(),
            patch("src.config.GEMINI_API_KEY", ""),
            patch("src.ingestion.BackgroundUploadManager", return_value=isolated_mgr),
        ):
            at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=15)
            at.run()
            at.button(key="btn_enter_workspace").click().run()
            at.button(key="btn_guest_demo").click().run()
            self.assertFalse(at.exception)

            user_id = at.session_state["current_user"]["id"]
            chat_id = at.session_state["active_chat_id"]

            # 1. Failed background job -> emits redacted error toast and auto-dismisses (no persistent st.error / Dismiss)
            failed_job = BackgroundUploadJob(
                job_id="job-fail-1",
                user_id=user_id,
                target_chat_id=chat_id,
                target_chat_title="Chat 3",
                file_names=["PANGU.pdf"],
                status="failed",
                stage="Failed",
                error="Failed with key AIzaSySecretKey1234567890",
            )
            isolated_mgr._jobs[failed_job.job_id] = failed_job
            at.run()
            self.assertFalse(at.exception)
            self.assertFalse(any("Background upload failed" in e.value for e in at.error))
            self.assertEqual([b for b in at.button if b.key and b.key.startswith("btn_dismiss_bg_")], [])
            self.assertEqual(len(at.toast), 1)
            self.assertIn("Background upload failed (PANGU.pdf → Chat 3)", at.toast[0].value)
            self.assertIn("[REDACTED_CREDENTIAL]", at.toast[0].value)
            self.assertNotIn("AIzaSySecretKey1234567890", at.toast[0].value)
            self.assertEqual(isolated_mgr.list_user_jobs(user_id), [])

            # Subsequent rerun must NOT repeat the notification
            at.run()
            self.assertEqual(len(at.toast), 0)
            self.assertFalse(any("Background upload failed" in e.value for e in at.error))

            # 2. Completed active-chat job -> syncs docs, reruns cleanly, emits completion toast once, and auto-dismisses
            repo = at.session_state["_in_memory_repo"]
            uploaded = repo.upload_pdf_document(
                user_id=user_id,
                file_name="PANGU.pdf",
                pdf_bytes=b"%PDF-1.4\npangu-ok",
                role="user",
                page_count=19,
                chunk_count=123,
            )
            repo.attach_document_to_chat(chat_id, uploaded["id"], user_id)
            completed_job = BackgroundUploadJob(
                job_id="job-ok-1",
                user_id=user_id,
                target_chat_id=chat_id,
                target_chat_title="Chat 3",
                file_names=["PANGU.pdf"],
                status="completed",
                stage="Completed",
                progress=1.0,
                total_pages=19,
                total_chunks=123,
                created_doc_ids=[uploaded["id"]],
                attached_doc_ids=[uploaded["id"]],
            )
            isolated_mgr._jobs[completed_job.job_id] = completed_job
            at.run()
            self.assertFalse(at.exception)
            self.assertFalse(any("Background upload finished" in s.value for s in at.success))
            self.assertEqual(len(at.toast), 1)
            self.assertIn("Background upload finished: PANGU.pdf → Chat 3", at.toast[0].value)
            self.assertIn(uploaded["id"], at.session_state["active_doc_ids"])
            self.assertEqual(isolated_mgr.list_user_jobs(user_id), [])

            # Next rerun has zero toasts
            at.run()
            self.assertEqual(len(at.toast), 0)

            # 3. Cancelled job -> emits info toast once and auto-dismisses
            cancelled_job = BackgroundUploadJob(
                job_id="job-cancel-1",
                user_id=user_id,
                target_chat_id=chat_id,
                target_chat_title="Chat 3",
                file_names=["PANGU.pdf"],
                status="cancelled",
                stage="Cancelled",
            )
            isolated_mgr._jobs[cancelled_job.job_id] = cancelled_job
            at.run()
            self.assertFalse(at.exception)
            self.assertFalse(any("Cancelled background upload" in i.value for i in at.info))
            self.assertEqual(len(at.toast), 1)
            self.assertIn("Cancelled background upload: PANGU.pdf → Chat 3", at.toast[0].value)
            self.assertEqual(isolated_mgr.list_user_jobs(user_id), [])
        st.cache_resource.clear()

    def test_stale_sys_modules_triggers_clean_reload_on_app_startup(self):
        """Hot-reloaded app.py recovers cleanly when src.* in sys.modules is stale."""
        script = (
            "import os, sys, types\n"
            "from streamlit.testing.v1 import AppTest\n"
            "for k in ('GEMINI_API_KEY', 'GOOGLE_API_KEY', 'SUPABASE_URL', "
            "'SUPABASE_SERVICE_ROLE_KEY', 'QDRANT_URL', 'QDRANT_API_KEY'):\n"
            "    os.environ[k] = ''\n"
            "import src, src.config, src.auth, src.storage, src.chain\n"
            "stale = types.ModuleType('src.ingestion')\n"
            "stale.chunk_documents = lambda docs, **kw: docs\n"
            "sys.modules['src.ingestion'] = stale\n"
            "src.ingestion = stale\n"
            "at = AppTest.from_file('app.py').run()\n"
            "assert not at.exception, f'Unexpected exception: {at.exception}'\n"
            "ing = sys.modules['src.ingestion']\n"
            "assert hasattr(ing, 'sanitize_metadata')\n"
            "assert hasattr(ing, 'sanitize_text')\n"
            "assert getattr(ing, '_VIDYA_MOD_MTIME', None) is not None\n"
            "ing._VIDYA_MOD_MTIME = 0.0\n"
            "at.run()\n"
            "assert not at.exception, f'Unexpected mtime-reload exception: {at.exception}'\n"
            "assert getattr(sys.modules['src.ingestion'], '_VIDYA_MOD_MTIME', 0.0) > 0.0\n"
        )
        proc = subprocess.run(
            [sys.executable, "-c", script],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            proc.returncode,
            0,
            msg=f"stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
