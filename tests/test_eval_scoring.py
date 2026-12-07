"""
Offline Unit & Tracer Verification Suite for Vidya Automated RAGAS Scoring.

Validates EVAL-03 and EVAL-04 contracts (config defaults, .gitignore exclusion,
API key pre-flight gating, isolated eval vectorstore metadata, single-turn RAG
inference, RAGAS 0.4.4 metric imports, and atomic JSON/Markdown reporting)
completely offline.
"""

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from langchain_core.documents import Document

# Ensure root directory is on PYTHONPATH
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import src.config as config
import src.eval_scoring as eval_scoring
from src.eval_dataset import QASampleRecord, save_qa_dataset


class _MockRAGChain:
    """Offline stub mimicking build_rag_chain() runnable."""

    def __init__(self, expected_mode_docs=None):
        self.calls = []
        self.expected_mode_docs = expected_mode_docs or [
            Document(
                page_content="ML-KEM-768 is combined with X25519 in the handshake [Page 3].",
                metadata={"page": 3, "chunk_index": 12, "file_name": "sample.pdf", "relevance_score": 0.91},
            )
        ]

    def invoke(self, payload: dict) -> dict:
        self.calls.append(payload)
        return {
            "answer": f"Grounded answer for: {payload['input']} [Page 3].",
            "context": list(self.expected_mode_docs),
        }


class _MockEvaluateResult:
    """Offline stub mimicking ragas.EvaluationResult with .scores list."""

    def __init__(self, scores: list[dict]):
        self.scores = scores


class _MockVectorStore:
    """Offline stub mimicking Chroma vectorstore."""

    pass


def test_config_and_gitignore():
    print("[1/4] Verifying Phase 3 config constants and .gitignore...")
    assert config.EVAL_RESULTS_DIR == config.DATA_DIR / "eval_results"
    assert config.EVAL_CHROMA_DIR == config.DATA_DIR / "eval_chroma_db"
    assert config.DEFAULT_EVAL_MAX_WORKERS == 1
    assert set(config.EVAL_RETRIEVAL_MODES.keys()) == {"dense_only", "hybrid_rrf", "hybrid_reranked"}
    assert config.EVAL_RETRIEVAL_MODES["dense_only"] == {"use_hybrid": False, "use_reranker": False}
    assert config.EVAL_RETRIEVAL_MODES["hybrid_rrf"] == {"use_hybrid": True, "use_reranker": False}
    assert config.EVAL_RETRIEVAL_MODES["hybrid_reranked"] == {"use_hybrid": True, "use_reranker": True}

    gitignore_text = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "data/eval_chroma_db/" in gitignore_text, ".gitignore must exclude data/eval_chroma_db/"
    print("      Phase 3 config constants and .gitignore verified.")


def test_preflight_api_key_gate():
    print("[2/4] Verifying pre-flight API key gating...")
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        dataset_path = tmp_path / "sample_qa.jsonl"
        pdf_path = tmp_path / "sample.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")

        record = QASampleRecord(
            sample_id="qa_001",
            user_input="What hybrid key exchange is used?",
            reference="ML-KEM-768 with X25519 [Page 3].",
            reference_contexts=["ML-KEM-768 is combined with X25519."],
            question_type="single_hop_factual",
            source=str(pdf_path),
            file_name="sample.pdf",
            page=3,
            pages=[3],
            chunk_index=12,
            chunk_indices=[12],
            generation_model="gemini-2.5-flash",
            seed=42,
        )
        save_qa_dataset([record], dataset_path, metadata={"source_pdf": str(pdf_path)})

        with patch.object(eval_scoring, "is_api_key_configured", return_value=False), \
             patch.object(eval_scoring, "build_rag_chain", side_effect=AssertionError("Should not build chain")), \
             patch.object(eval_scoring, "load_pdf", side_effect=AssertionError("Should not load PDF")):
            raised = False
            try:
                eval_scoring.run_evaluation(
                    dataset_path=dataset_path,
                    modes=["dense_only"],
                    output_dir=tmp_path / "results",
                    chroma_dir=tmp_path / "eval_chroma",
                    api_key="",
                )
            except ValueError as exc:
                raised = True
                assert "GEMINI_API_KEY" in str(exc)
            assert raised, "Expected ValueError when API key is missing"

            exit_code = eval_scoring.main(["--dataset", str(dataset_path), "--modes", "dense_only"])
            assert exit_code == 1, f"Expected exit code 1, got {exit_code}"
    print("      Pre-flight API key gate verified.")


def test_tracer_end_to_end_single_mode():
    print("[3/4] Verifying end-to-end single-mode scoring tracer...")
    fake_secret = "AIzaSyFakeSecretValueForTesting12345"
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        dataset_path = tmp_path / "sample_qa.jsonl"
        pdf_path = tmp_path / "sample.pdf"
        pdf_path.write_bytes(b"%PDF-1.4 dummy")
        chroma_dir = tmp_path / "eval_chroma"
        results_dir = tmp_path / "eval_results"

        records = [
            QASampleRecord(
                sample_id="qa_001",
                user_input="What hybrid key exchange is used?",
                reference="ML-KEM-768 with X25519 [Page 3].",
                reference_contexts=["ML-KEM-768 is combined with X25519."],
                question_type="single_hop_factual",
                source=str(pdf_path),
                file_name="sample.pdf",
                page=3,
                pages=[3],
                chunk_index=12,
                chunk_indices=[12],
                generation_model="gemini-2.5-flash",
                seed=42,
            ),
            QASampleRecord(
                sample_id="qa_002",
                user_input="Why is hybrid authentication used?",
                reference="It preserves classical security alongside post-quantum security [Page 4].",
                reference_contexts=["Hybrid authentication preserves classical and PQ security."],
                question_type="technical_definition",
                source=str(pdf_path),
                file_name="sample.pdf",
                page=4,
                pages=[4],
                chunk_index=15,
                chunk_indices=[15],
                generation_model="gemini-2.5-flash",
                seed=42,
            ),
        ]
        save_qa_dataset(records, dataset_path, metadata={"source_pdf": str(pdf_path)})

        mock_chain = _MockRAGChain()
        mock_vs = _MockVectorStore()
        mock_scores = [
            {"faithfulness": 0.95, "answer_relevancy": 0.90, "context_recall": 1.0, "context_precision": 0.85},
            {"faithfulness": float("nan"), "answer_relevancy": 0.88, "context_recall": 0.75, "context_precision": 0.80},
        ]

        with patch.object(eval_scoring, "is_api_key_configured", return_value=True), \
             patch.object(eval_scoring, "load_pdf", return_value=[Document(page_content="text", metadata={"page": 3})]), \
             patch.object(eval_scoring, "chunk_documents", return_value=[Document(page_content="chunk", metadata={"page": 3, "chunk_index": 1})]), \
             patch.object(eval_scoring, "create_or_update_vectorstore", return_value=mock_vs), \
             patch.object(eval_scoring, "get_vectorstore", return_value=mock_vs), \
             patch.object(eval_scoring, "build_rag_chain", return_value=mock_chain), \
             patch.object(eval_scoring, "get_llm", return_value=object()), \
             patch.object(eval_scoring, "get_embeddings", return_value=object()), \
             patch.object(eval_scoring, "LangchainLLMWrapper", side_effect=lambda llm: llm), \
             patch.object(eval_scoring, "LangchainEmbeddingsWrapper", side_effect=lambda emb: emb), \
             patch.object(eval_scoring, "ragas_evaluate", return_value=_MockEvaluateResult(mock_scores)):
            report, json_path, md_path = eval_scoring.run_evaluation(
                dataset_path=dataset_path,
                modes=["dense_only"],
                output_dir=results_dir,
                chroma_dir=chroma_dir,
                api_key=fake_secret,
            )

        assert (chroma_dir / ".eval_index_meta.json").exists(), "Expected .eval_index_meta.json in chroma_dir"
        assert json_path.exists() and md_path.exists()
        assert len(mock_chain.calls) == 2
        assert all(call["chat_history"] == [] for call in mock_chain.calls), "Must invoke in single-turn mode"

        json_text = json_path.read_text(encoding="utf-8")
        md_text = md_path.read_text(encoding="utf-8")
        assert fake_secret not in json_text, "API key leaked into JSON report"
        assert fake_secret not in md_text, "API key leaked into Markdown report"

        parsed = json.loads(json_text)
        assert parsed["modes_evaluated"] == ["dense_only"]
        dense_summary = parsed["summaries"]["dense_only"]
        assert dense_summary["metrics"]["faithfulness"]["valid_count"] == 1
        assert dense_summary["metrics"]["faithfulness"]["failed_count"] == 1
        assert dense_summary["samples"][1]["faithfulness"] is None
        assert report.summaries["dense_only"].metrics["context_recall"].mean == 0.875
    print("      End-to-end single-mode scoring tracer verified.")


def test_ragas_imports_and_metric_names():
    print("[4/4] Verifying ragas.metrics imports and metric names...")
    from ragas.metrics import AnswerRelevancy, ContextPrecision, ContextRecall, Faithfulness

    names = [
        Faithfulness().name,
        AnswerRelevancy().name,
        ContextRecall().name,
        ContextPrecision().name,
    ]
    assert names == ["faithfulness", "answer_relevancy", "context_recall", "context_precision"], f"Unexpected metric names: {names}"
    print("      RAGAS 0.4.4 metric imports and names verified.")


if __name__ == "__main__":
    print("========================================")
    print("Running Vidya Evaluation Scoring Tests")
    print("========================================")
    try:
        test_config_and_gitignore()
        test_preflight_api_key_gate()
        test_tracer_end_to_end_single_mode()
        test_ragas_imports_and_metric_names()
        print("\nAll evaluation scoring tests passed successfully!")
    except Exception as exc:
        print(f"\nEvaluation scoring test failed: {exc}")
        sys.exit(1)
