"""
Offline Unit & Tracer Verification Suite for Vidya Synthetic QA Generation.

Validates EVAL-01 and EVAL-02 contracts (config defaults, API key gating,
deterministic sampling, mocked structured generation, JSONL/.meta.json
round-trips, and RAGAS projection) completely offline without Gemini calls.
"""

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from langchain_core.documents import Document

# Ensure root directory is on PYTHONPATH
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import src.config as config
import src.eval_dataset as eval_dataset
from src.eval_dataset import (
    GeneratedQAItem,
    QASampleRecord,
    generate_eval_dataset,
    load_qa_dataset,
    save_qa_dataset,
    to_ragas_records,
)


class _MockStructuredRunnable:
    """Mock runnable returned by `_MockStructuredLLM.with_structured_output`."""

    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.prompts = []
        self.calls = 0

    def invoke(self, prompt: str) -> GeneratedQAItem:
        self.prompts.append(prompt)
        self.calls += 1
        if self.responses:
            item = self.responses[(self.calls - 1) % len(self.responses)]
            if isinstance(item, Exception):
                raise item
            return item
        q_type = "single_hop_factual" if self.calls % 2 == 1 else "technical_definition"
        return GeneratedQAItem(
            user_input=f"What mechanism is described in sample {self.calls}?",
            reference=f"The excerpt specifies ML-KEM-768 key encapsulation [Page {self.calls}].",
            question_type=q_type,
        )


class _MockStructuredLLM:
    """Offline stub mimicking ChatGoogleGenerativeAI.with_structured_output()."""

    def __init__(self, responses=None):
        self.runnable = _MockStructuredRunnable(responses=responses)
        self.schema_calls = []

    def with_structured_output(self, schema, method="json_schema"):
        self.schema_calls.append((schema, method))
        return self.runnable


def test_config_eval_defaults():
    print("[1/4] Verifying Phase 2 config defaults and EVAL_DATASETS_DIR...")
    assert config.EVAL_DATASETS_DIR == config.DATA_DIR / "eval_datasets"
    assert config.EVAL_DATASETS_DIR.exists()
    assert config.DEFAULT_TEMPERATURE == 0.0
    assert config.DEFAULT_EVAL_NUM_SAMPLES == 12
    assert config.DEFAULT_EVAL_SEED == 42
    assert config.DEFAULT_EVAL_MIN_CHUNK_CHARS == 150
    assert config.DEFAULT_EVAL_REQUEST_DELAY_SECONDS == 6.5
    assert config.DEFAULT_EVAL_MAX_RETRIES == 3
    assert config.DEFAULT_EVAL_SCHEMA_VERSION == "1.0"
    print("      Phase 2 config constants verified.")


def test_missing_api_key_raises_without_llm():
    print("[2/4] Verifying API key gating fails cleanly without Gemini calls...")
    with patch.object(eval_dataset, "is_api_key_configured", return_value=False):
        with patch.object(eval_dataset, "get_llm") as mock_get_llm:
            raised = False
            try:
                generate_eval_dataset(
                    pdf_path="assets/Partially_Hybrid_PQC_Auth.pdf",
                    num_samples=2,
                    api_key=None,
                    llm=None,
                )
            except ValueError as exc:
                raised = True
                assert "GEMINI_API_KEY" in str(exc) or "GOOGLE_API_KEY" in str(exc)
            assert raised, "Expected ValueError when API key is not configured"
            assert not mock_get_llm.called, "get_llm must not be called when API key is missing"
    print("      Missing API key gated cleanly before LLM instantiation.")


def test_single_hop_tracer_end_to_end_and_jsonl_roundtrip():
    print("[3/4] Running single-hop tracer end-to-end and JSONL/.meta.json round-trip...")
    mock_pages = [
        Document(
            page_content=(
                "ML-KEM-768 provides post-quantum IND-CCA2 key encapsulation within the "
                "partially hybrid TLS 1.3 handshake architecture. Its public key and ciphertext "
                "sizes balance security level 3 with low handshake latency across constrained links."
            ),
            metadata={"source": "pqc_spec.pdf", "file_name": "pqc_spec.pdf", "page": 1},
        ),
        Document(
            page_content=(
                "Traditional X25519 ECDHE key exchange is combined with ML-KEM-768 using "
                "HKDF-Extract and HKDF-Expand to derive the hybrid shared secret schedule "
                "while keeping legacy certificate authentication paths intact."
            ),
            metadata={"source": "pqc_spec.pdf", "file_name": "pqc_spec.pdf", "page": 2},
        ),
    ]

    mock_llm = _MockStructuredLLM()
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        fake_pdf = tmp_path / "pqc_spec.pdf"
        fake_pdf.write_bytes(b"%PDF-1.4\n")
        out_jsonl = tmp_path / "pqc_spec_qa.jsonl"

        with patch.object(eval_dataset, "load_pdf", return_value=mock_pages):
            records, meta = generate_eval_dataset(
                pdf_path=fake_pdf,
                num_samples=2,
                seed=42,
                request_delay_seconds=0.0,
                llm=mock_llm,
            )

        assert len(records) == 2, f"Expected 2 records, got {len(records)}"
        assert mock_llm.schema_calls == [(GeneratedQAItem, "json_schema")]
        assert all(isinstance(r, QASampleRecord) for r in records)
        assert records[0].source == "pqc_spec.pdf"
        assert records[0].file_name == "pqc_spec.pdf"
        assert records[0].page >= 1 and all(pg >= 1 for r in records for pg in r.pages)
        assert records[0].chunk_index >= 1 and all(ci >= 1 for r in records for ci in r.chunk_indices)
        assert records[0].reference_contexts[0] in [p.page_content for p in mock_pages]

        saved_jsonl, saved_meta = save_qa_dataset(records, out_jsonl, metadata=meta)
        assert saved_jsonl.exists() and saved_meta.exists()

        reloaded = load_qa_dataset(saved_jsonl)
        assert reloaded == records

        loaded_meta = json.loads(saved_meta.read_text(encoding="utf-8"))
        assert loaded_meta["schema_version"] == config.DEFAULT_EVAL_SCHEMA_VERSION
        assert loaded_meta["seed"] == 42
        assert loaded_meta["num_samples"] == 2
        assert loaded_meta["file_name"] == "pqc_spec.pdf"
        assert "\\" not in loaded_meta["source_pdf"]
        assert "\\" not in loaded_meta["output_jsonl"]
    print("      Tracer end-to-end generation and round-trip verified.")


def test_ragas_projection_strips_extra_fields():
    print("[4/4] Verifying to_ragas_records() strips Vidya lineage fields...")
    sample = QASampleRecord(
        sample_id="doc-q001",
        user_input="What is ML-KEM-768?",
        reference="ML-KEM-768 is a post-quantum KEM [Page 1].",
        reference_contexts=["ML-KEM-768 is a post-quantum KEM."],
        question_type="technical_definition",
        source="doc.pdf",
        file_name="doc.pdf",
        page=1,
        pages=[1],
        chunk_index=1,
        chunk_indices=[1],
        generation_model="gemini-2.5-flash",
        seed=42,
    )
    projected = to_ragas_records([sample])
    assert len(projected) == 1
    assert set(projected[0].keys()) == {"user_input", "reference", "reference_contexts"}
    assert projected[0]["user_input"] == sample.user_input
    assert projected[0]["reference"] == sample.reference
    assert projected[0]["reference_contexts"] == sample.reference_contexts
    print("      RAGAS projection fields verified.")


if __name__ == "__main__":
    print("========================================")
    print("Running Vidya Evaluation Dataset Tests")
    print("========================================")
    try:
        test_config_eval_defaults()
        test_missing_api_key_raises_without_llm()
        test_single_hop_tracer_end_to_end_and_jsonl_roundtrip()
        test_ragas_projection_strips_extra_fields()
        print("\nAll evaluation dataset tests passed successfully!")
    except Exception as exc:
        print(f"\nEvaluation dataset test failed: {exc}")
        sys.exit(1)
