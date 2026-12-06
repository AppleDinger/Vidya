"""
Offline Unit & Tracer Verification Suite for Vidya Synthetic QA Generation.

Validates EVAL-01 and EVAL-02 contracts (config defaults, API key gating,
deterministic page-stratified sampling, bibliography filtering, multi-context
lineage, 429/PerDay resilience, JSONL/.meta.json round-trips, idempotency,
atomic persistence, UTF-8/POSIX encoding, and RAGAS projection) completely offline.
"""

import json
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
    sample_chunk_groups,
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
            item = self.responses[self.calls - 1] if self.calls - 1 < len(self.responses) else self.responses[-1]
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


def _make_sample_corpus() -> list[Document]:
    """Builds a multi-page technical Document corpus including a bibliography chunk."""
    docs = []
    chunk_idx = 1
    for page in range(1, 7):
        for offset in range(2):
            docs.append(
                Document(
                    page_content=(
                        f"Section {page}.{offset + 1}: Partially hybrid PQC authentication integrates "
                        f"ML-KEM-768 encapsulation with X25519 ECDHE key exchange on page {page}. "
                        f"Deterministic HKDF transcript binding prevents downgrade attacks across handshakes."
                    ),
                    metadata={
                        "source": "pqc_paper.pdf",
                        "file_name": "pqc_paper.pdf",
                        "page": page,
                        "chunk_index": chunk_idx,
                        "total_chunks": 13,
                    },
                )
            )
            chunk_idx += 1

    # Add a dense bibliography chunk on page 7
    docs.append(
        Document(
            page_content=(
                "[1] NIST FIPS 203 Module-Lattice-Based Key-Encapsulation Mechanism Standard. "
                "[2] NIST FIPS 204 ML-DSA Digital Signature Standard. "
                "[3] RFC 8446 Transport Layer Security Protocol Version 1.3. "
                "[4] Bernstein et al., Post-Quantum Cryptography, Springer 2009. "
                "[5] Schwabe et al., Kyber and Dilithium benchmarks."
            ),
            metadata={
                "source": "pqc_paper.pdf",
                "file_name": "pqc_paper.pdf",
                "page": 7,
                "chunk_index": chunk_idx,
                "total_chunks": 13,
            },
        )
    )
    return docs


def test_config_eval_defaults():
    print("[1/8] Verifying Phase 2 config defaults and EVAL_DATASETS_DIR...")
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
    print("[2/8] Verifying API key gating fails cleanly without Gemini calls...")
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
    print("[3/8] Running single-hop tracer end-to-end and JSONL/.meta.json round-trip...")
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
        assert mock_llm.schema_calls and all(
            call == (GeneratedQAItem, "json_schema") for call in mock_llm.schema_calls
        )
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
    print("[4/8] Verifying to_ragas_records() strips Vidya lineage fields...")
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


def test_stratified_sampling_determinism_and_multicontext():
    print("[5/8] Verifying deterministic page-stratified and multi-context sampling...")
    corpus = _make_sample_corpus()
    run1 = sample_chunk_groups(corpus, num_samples=6, seed=42, min_chunk_chars=150)
    run2 = sample_chunk_groups(corpus, num_samples=6, seed=42, min_chunk_chars=150)

    sig1 = [([int(d.metadata["page"]) for d in grp], [int(d.metadata["chunk_index"]) for d in grp], qt) for grp, qt in run1]
    sig2 = [([int(d.metadata["page"]) for d in grp], [int(d.metadata["chunk_index"]) for d in grp], qt) for grp, qt in run2]
    assert sig1 == sig2, "Repeated sampling with same seed must produce identical groups"
    assert len(run1) == 6, f"Expected 6 groups, got {len(run1)}"

    unique_pages = {pg for pages, _, _ in sig1 for pg in pages}
    assert len(unique_pages) >= 4, f"Expected stratified multi-page spread, got pages {unique_pages}"

    q_types = {qt for _, _, qt in sig1}
    assert "multi_context_reasoning" in q_types, f"Expected multi_context_reasoning group, got {q_types}"
    assert any(qt in q_types for qt in ("single_hop_factual", "technical_definition")), q_types

    multi_groups = [grp for grp, qt in run1 if qt == "multi_context_reasoning"]
    assert any(2 <= len(grp) <= 3 for grp in multi_groups), "Multi-context groups must span 2-3 chunks"
    assert all(7 not in pages for pages, _, _ in sig1), "Bibliography chunk on page 7 should be filtered"
    print("      Stratified determinism and multi-context grouping verified.")


def test_low_signal_filtering_and_empty_single_chunk_guards():
    print("[6/8] Verifying bibliography filtering, fallback, and empty/single-chunk guards...")
    assert hasattr(eval_dataset, "_is_low_signal_chunk"), "_is_low_signal_chunk helper must exist"
    is_low_signal = getattr(eval_dataset, "_is_low_signal_chunk")

    short_doc = Document(page_content="Too short.", metadata={"page": 1, "chunk_index": 1})
    bib_doc = Document(
        page_content=(
            "[1] NIST FIPS 203. [2] NIST FIPS 204. [3] RFC 8446. "
            "[4] IEEE S&P 2024. [5] Crypto 2023 proceedings."
        ),
        metadata={"page": 19, "chunk_index": 2},
    )
    good_doc = Document(
        page_content=(
            "Partially hybrid authentication combines post-quantum KEM encapsulation with "
            "classical signature verification so existing PKI roots remain interoperable "
            "during staged enterprise migration."
        ),
        metadata={"page": 3, "chunk_index": 3},
    )
    assert is_low_signal(short_doc, min_chunk_chars=150) is True
    assert is_low_signal(bib_doc, min_chunk_chars=150) is True
    assert is_low_signal(good_doc, min_chunk_chars=150) is False

    # Fallback when all chunks are short
    fallback_groups = sample_chunk_groups([short_doc], num_samples=3, seed=42, min_chunk_chars=150)
    assert len(fallback_groups) == 1, "Single-chunk document must clamp sample count to 1"

    # Error on empty chunks or num_samples <= 0
    for bad_num in (0, -2):
        try:
            sample_chunk_groups([good_doc], num_samples=bad_num, seed=42)
            assert False, f"Expected ValueError for num_samples={bad_num}"
        except ValueError:
            pass

    try:
        sample_chunk_groups([], num_samples=2, seed=42)
        assert False, "Expected ValueError for empty chunks"
    except ValueError:
        pass

    # Missing PDF -> FileNotFoundError; 0-chunk PDF -> ValueError
    try:
        generate_eval_dataset("nonexistent_missing_file.pdf", num_samples=2, llm=_MockStructuredLLM())
        assert False, "Expected FileNotFoundError for missing PDF"
    except FileNotFoundError:
        pass

    with tempfile.TemporaryDirectory() as tmp_dir:
        empty_pdf = Path(tmp_dir) / "empty.pdf"
        empty_pdf.write_bytes(b"%PDF-1.4\n")
        with patch.object(
            eval_dataset,
            "load_pdf",
            return_value=[Document(page_content="   \n  ", metadata={"page": 1})],
        ):
            try:
                generate_eval_dataset(empty_pdf, num_samples=2, llm=_MockStructuredLLM())
                assert False, "Expected ValueError when PDF yields 0 text chunks"
            except ValueError:
                pass
    print("      Low-signal filtering and empty/single-chunk guards verified.")


def test_resilient_invocation_retry_and_perday_model_fallback():
    print("[7/8] Verifying 429/503 retry backoff and PerDay model rotation...")
    assert hasattr(eval_dataset, "_invoke_structured_with_resilience"), (
        "_invoke_structured_with_resilience helper must exist"
    )
    invoke_resilient = getattr(eval_dataset, "_invoke_structured_with_resilience")

    # Scenario A: Transient 429 then 503 then success on primary model
    transient_llm = _MockStructuredLLM(
        responses=[
            RuntimeError("429 RESOURCE_EXHAUSTED: rate limit per minute"),
            RuntimeError("503 UNAVAILABLE: backend overloaded"),
            GeneratedQAItem(
                user_input="How is hybrid key derivation performed?",
                reference="HKDF combines X25519 and ML-KEM-768 shared secrets [Page 2].",
                question_type="single_hop_factual",
            ),
        ]
    )
    sleep_calls = []
    with patch.object(eval_dataset, "get_llm", return_value=transient_llm):
        item, used_model = invoke_resilient(
            prompt="test prompt",
            model_name=config.AVAILABLE_LLM_MODELS[0],
            api_key="dummy-key",
            max_retries=3,
            sleep_fn=sleep_calls.append,
        )
    assert used_model == config.AVAILABLE_LLM_MODELS[0]
    assert "HKDF" in item.reference
    assert len(sleep_calls) == 2 and all(delay > 0 for delay in sleep_calls)

    # Scenario B: Daily quota error rotates immediately to fallback model without 60s sleep
    primary_llm = _MockStructuredLLM(
        responses=[RuntimeError("429 RESOURCE_EXHAUSTED: GenerateRequestsPerDayPerProjectPerModel-FreeTier")]
    )
    fallback_llm = _MockStructuredLLM(
        responses=[
            GeneratedQAItem(
                user_input="What fallback model succeeded?",
                reference="Fallback model produced grounded answer [Page 3].",
                question_type="technical_definition",
            )
        ]
    )
    created_models = []
    fallback_sleeps = []

    def _fake_get_llm(model_name, temperature=0.0, api_key=None):
        assert temperature == 0.0
        created_models.append(model_name)
        return primary_llm if model_name == config.AVAILABLE_LLM_MODELS[0] else fallback_llm

    with patch.object(eval_dataset, "get_llm", side_effect=_fake_get_llm):
        item2, used_model2 = invoke_resilient(
            prompt="test prompt",
            model_name=config.AVAILABLE_LLM_MODELS[0],
            api_key="dummy-key",
            max_retries=3,
            sleep_fn=fallback_sleeps.append,
        )
    assert created_models[:2] == config.AVAILABLE_LLM_MODELS[:2]
    assert used_model2 == config.AVAILABLE_LLM_MODELS[1]
    assert fallback_sleeps == [], "PerDay quota errors must rotate immediately without sleeping"
    assert "Fallback model" in item2.reference
    print("      429/503 retry and PerDay model fallback verified.")


def test_idempotency_atomic_write_utf8_and_secret_hygiene():
    print("[8/8] Verifying idempotency, atomic writes, UTF-8 encoding, and zero secret leakage...")
    secret_sentinel = "AIzaSyFAKE_TEST_SECRET_VALUE_999"
    utf8_text = (
        "Vidya (विद्या) evaluates post-quantum ML-KEM-768 keys — ensuring café-grade UTF-8 "
        "fidelity across multi-page citations and preserving exact non-ASCII symbols like α, β, γ "
        "without corrupting JSONL serialization on Windows."
    )
    utf8_pages = [
        Document(
            page_content=utf8_text,
            metadata={"source": "utf8_spec.pdf", "file_name": "utf8_spec.pdf", "page": 1},
        )
    ]

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        fake_pdf = tmp_path / "utf8_spec.pdf"
        fake_pdf.write_bytes(b"%PDF-1.4\n")
        out_jsonl = tmp_path / "utf8_spec_qa.jsonl"

        llm1 = _MockStructuredLLM(
            responses=[
                GeneratedQAItem(
                    user_input="What non-ASCII symbols appear in Vidya (विद्या)?",
                    reference="Vidya (विद्या) preserves α, β, γ symbols [Page 1].",
                    question_type="single_hop_factual",
                )
            ]
        )
        llm2 = _MockStructuredLLM(
            responses=[
                GeneratedQAItem(
                    user_input="What non-ASCII symbols appear in Vidya (विद्या)?",
                    reference="Vidya (विद्या) preserves α, β, γ symbols [Page 1].",
                    question_type="single_hop_factual",
                )
            ]
        )

        with patch.object(eval_dataset, "load_pdf", return_value=utf8_pages):
            rec1, meta1 = generate_eval_dataset(
                fake_pdf, num_samples=1, seed=42, request_delay_seconds=0.0, api_key=secret_sentinel, llm=llm1
            )
            save_qa_dataset(rec1, out_jsonl, metadata={**meta1, "api_key": secret_sentinel})
            first_bytes = out_jsonl.read_text(encoding="utf-8")

            rec2, meta2 = generate_eval_dataset(
                fake_pdf, num_samples=1, seed=42, request_delay_seconds=0.0, api_key=secret_sentinel, llm=llm2
            )
            save_qa_dataset(rec2, out_jsonl, metadata={**meta2, "GEMINI_API_KEY": secret_sentinel})
            second_bytes = out_jsonl.read_text(encoding="utf-8")

        assert first_bytes == second_bytes, "Repeated deterministic runs must overwrite idempotently"
        assert len(second_bytes.splitlines()) == 1, "Idempotent overwrite must not duplicate lines"
        assert "विद्या" in second_bytes and "α, β, γ" in second_bytes
        meta_raw = out_jsonl.with_suffix(".meta.json").read_text(encoding="utf-8")
        assert secret_sentinel not in second_bytes and secret_sentinel not in meta_raw
        assert "GEMINI_API_KEY" not in meta_raw

        # Empty LLM output must be rejected
        empty_output_llm = _MockStructuredLLM(
            responses=[
                GeneratedQAItem(
                    user_input="   ",
                    reference="Non-empty [Page 1].",
                    question_type="single_hop_factual",
                )
            ]
        )
        with patch.object(eval_dataset, "load_pdf", return_value=utf8_pages):
            try:
                generate_eval_dataset(
                    fake_pdf, num_samples=1, seed=42, request_delay_seconds=0.0, llm=empty_output_llm
                )
                assert False, "Expected ValueError on blank LLM user_input"
            except ValueError:
                pass

        # Atomic write failure must leave original file intact and no .tmp files behind
        with patch.object(eval_dataset.os, "replace", side_effect=OSError("simulated disk error")):
            try:
                save_qa_dataset(rec1, out_jsonl, metadata=meta1)
                assert False, "Expected OSError during simulated atomic replace failure"
            except OSError:
                pass
        assert out_jsonl.read_text(encoding="utf-8") == second_bytes
        leftover_tmps = [p for p in tmp_path.iterdir() if p.suffix == ".tmp"]
        assert not leftover_tmps, f"Temporary files leaked after failed write: {leftover_tmps}"
    print("      Idempotency, atomic save, UTF-8 encoding, and secret hygiene verified.")


def test_multicontext_proximity_never_bridges_bibliography_gaps():
    print("[9/9] Verifying multi-context proximity and bibliography-gap guard (WR-01/WR-02)...")
    # Section A (chunks 1, 2) -> filtered bibliography (chunks 3..10) -> Section B (chunks 11, 12)
    section_a1 = Document(
        page_content=(
            "Partially hybrid key exchange binds ML-KEM-768 shared secrets with ECDSA "
            "ephemeral parameters in initial vehicular handshake packets on page one."
        ),
        metadata={"page": 1, "chunk_index": 1, "source": "doc.pdf", "file_name": "doc.pdf"},
    )
    section_a2 = Document(
        page_content=(
            "Funding acknowledgements and classical signature fallback rules precede the "
            "bibliography list at the end of the main protocol specification section."
        ),
        metadata={"page": 2, "chunk_index": 2, "source": "doc.pdf", "file_name": "doc.pdf"},
    )
    bib_chunks = [
        Document(
            page_content=(
                f"[{i}] Reference entry {i}: NIST FIPS 203. [{i+10}] IEEE 1609.2. "
                f"[{i+20}] RFC 8446. [{i+30}] Crypto Proceedings."
            ),
            metadata={"page": 3, "chunk_index": i, "source": "doc.pdf", "file_name": "doc.pdf"},
        )
        for i in range(3, 11)
    ]
    section_b1 = Document(
        page_content=(
            "Appendix A defines formal digital signature experiments Expt_eUF and "
            "oracle query bounds for existential unforgeability security proofs."
        ),
        metadata={"page": 4, "chunk_index": 11, "source": "doc.pdf", "file_name": "doc.pdf"},
    )
    section_b2 = Document(
        page_content=(
            "Appendix A additionally specifies second pre-image resistance bounds for "
            "truncated cryptographic hash functions used across certificate digests."
        ),
        metadata={"page": 4, "chunk_index": 12, "source": "doc.pdf", "file_name": "doc.pdf"},
    )

    corpus = [section_a1, section_a2, *bib_chunks, section_b1, section_b2]
    groups = sample_chunk_groups(corpus, num_samples=4, seed=42, min_chunk_chars=120)
    for grp, qt in groups:
        if qt == "multi_context_reasoning":
            indices = [int(doc.metadata["chunk_index"]) for doc in grp]
            max_gap = max(b - a for a, b in zip(indices, indices[1:]))
            assert max_gap <= 2, f"Multi-context group bridged gap: {indices}"
            assert not (set(indices) & {1, 2} and set(indices) & {11, 12}), (
                f"Multi-context group mixed Section A and Appendix B across bibliography: {indices}"
            )

    # Isolated chunks separated by large chunk_index gaps on both sides must fall back to single_hop_factual
    isolated_corpus = [
        Document(page_content=section_a1.page_content, metadata={"page": 1, "chunk_index": 1}),
        Document(page_content=section_b1.page_content, metadata={"page": 5, "chunk_index": 20}),
        Document(page_content=section_b2.page_content, metadata={"page": 9, "chunk_index": 40}),
    ]
    isolated_groups = sample_chunk_groups(isolated_corpus, num_samples=3, seed=42, min_chunk_chars=120)
    assert len(isolated_groups) == 3
    assert all(qt != "multi_context_reasoning" and len(grp) == 1 for grp, qt in isolated_groups), (
        f"Expected single-chunk fallback for isolated chunks, got {isolated_groups}"
    )

    # Chunks without chunk_index metadata must not collide in seen_positions (WR-01)
    no_idx_docs = [
        Document(page_content=section_a1.page_content, metadata={"page": 1}),
        Document(page_content=section_a2.page_content, metadata={"page": 2}),
        Document(page_content=section_b1.page_content, metadata={"page": 3}),
    ]
    no_idx_groups = sample_chunk_groups(no_idx_docs, num_samples=3, seed=42, min_chunk_chars=120)
    assert len(no_idx_groups) == 3, f"Expected 3 groups without chunk_index collision, got {len(no_idx_groups)}"
    print("      Multi-context proximity and bibliography-gap guard verified.")


if __name__ == "__main__":
    print("========================================")
    print("Running Vidya Evaluation Dataset Tests")
    print("========================================")
    try:
        test_config_eval_defaults()
        test_missing_api_key_raises_without_llm()
        test_single_hop_tracer_end_to_end_and_jsonl_roundtrip()
        test_ragas_projection_strips_extra_fields()
        test_stratified_sampling_determinism_and_multicontext()
        test_low_signal_filtering_and_empty_single_chunk_guards()
        test_resilient_invocation_retry_and_perday_model_fallback()
        test_idempotency_atomic_write_utf8_and_secret_hygiene()
        test_multicontext_proximity_never_bridges_bibliography_gaps()
        print("\nAll evaluation dataset tests passed successfully!")
    except Exception as exc:
        print(f"\nEvaluation dataset test failed: {exc}")
        sys.exit(1)
