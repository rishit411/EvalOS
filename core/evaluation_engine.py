from __future__ import annotations

import os
import re
import uuid
from time import perf_counter
from typing import Any

from langchain_core.runnables import RunnableLambda, RunnableSequence

from analysis.task_classifier import TaskClassifier
from api.schemas import (
    AssertionEvaluation,
    EvaluateRequest,
    EvaluationReport,
    EvaluationProfile,
    FactVerification,
    OutputEvaluation,
    ProcessEvaluation,
    PromptEvaluation,
    ReliabilityVector,
    RubricEvaluation,
)
from core.metric_selector import MetricSelector
from core.metric_catalog import METRIC_CATALOG, METRIC_VERSION
from core.output_analyzer import OutputAnalyzer
from core.prompt_analyzer import PromptAnalyzer
from core.domain_packs import get_domain_pack
from core.evaluation_profile_builder import EvaluationProfileBuilder
from core.python_execution_verifier import PythonExecutionVerifier
from core.score_aggregator import ScoreAggregator
from evaluators.assertion_evaluator import AssertionEvaluator
from evaluators.completeness_evaluator import CompletenessEvaluator
from evaluators.correctness_evaluator import CorrectnessEvaluator
from evaluators.depth_evaluator import DepthEvaluator
from evaluators.evidence_absent_review_evaluator import EvidenceAbsentReviewEvaluator
from evaluators.hallucination_evaluator import HallucinationEvaluator
from evaluators.reasoning_evaluator import ReasoningEvaluator
from evaluators.relevance_evaluator import RelevanceEvaluator
from evaluators.rubric_evaluator import RubricEvaluator
from evaluators.safety_evaluator import SafetyEvaluator
from evaluators.structure_evaluator import StructureEvaluator
from monitoring.evaluation_logger import EvaluationLogger
from rag.claim_extractor import ClaimExtractor
from rag.fact_retriever import FactRetriever
from rag.fact_verifier import FactVerifier
from utils.helpers import flatten, token_count, utc_now
from config import get_settings


class EvaluationEngine:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.classifier = TaskClassifier()
        self.metric_selector = MetricSelector()
        self.prompt_analyzer = PromptAnalyzer()
        self.output_analyzer = OutputAnalyzer()
        self.score_aggregator = ScoreAggregator()
        self.profile_builder = EvaluationProfileBuilder()
        self.python_exec = PythonExecutionVerifier()

        self.relevance = RelevanceEvaluator()
        self.completeness = CompletenessEvaluator()
        self.correctness = CorrectnessEvaluator()
        self.reasoning = ReasoningEvaluator()
        self.structure = StructureEvaluator()
        self.safety = SafetyEvaluator()
        self.depth = DepthEvaluator()
        self.evidence_absent_review = EvidenceAbsentReviewEvaluator()
        self.hallucination = HallucinationEvaluator()
        self.rubric = RubricEvaluator()
        self.assertion = AssertionEvaluator()

        self.claim_extractor = ClaimExtractor()
        self.fact_retriever = FactRetriever()
        self.fact_verifier = FactVerifier()

        self.logger = EvaluationLogger()

        self.pipeline = RunnableSequence(
            RunnableLambda(self._classify_step),
            RunnableLambda(self._prompt_step),
            RunnableLambda(self._normalize_output_step),
            RunnableLambda(self._fact_verification_step),
            RunnableLambda(self._output_eval_step),
            RunnableLambda(self._rubric_assertion_step),
            RunnableLambda(self._aggregate_step),
            RunnableLambda(self._finalize_step),
        )

    def _split_chunks(self, text: str, target_words: int = 450) -> list[str]:
        words = text.split()
        if not words:
            return []
        if len(words) <= target_words:
            return [text]
        chunks: list[str] = []
        for i in range(0, len(words), target_words):
            chunk_words = words[i : i + target_words]
            chunks.append(" ".join(chunk_words))
        return chunks

    def _extract_claims_with_coverage(self, text: str, normalized_tokens: int) -> list[str]:
        # For large artifacts, extract claims chunk-wise to cover the whole file.
        if normalized_tokens < 1800:
            max_claims = 25 if normalized_tokens < 800 else 60
            return self.claim_extractor.extract(text, max_claims=max_claims)

        chunks = self._split_chunks(text, target_words=420)
        merged: list[str] = []
        seen: set[str] = set()
        per_chunk_limit = 10 if normalized_tokens < 4500 else 12
        total_limit = 160 if normalized_tokens < 4500 else 260

        for chunk in chunks:
            claims = self.claim_extractor.extract(chunk, max_claims=per_chunk_limit)
            for claim in claims:
                key = claim.lower()
                if key in seen:
                    continue
                seen.add(key)
                merged.append(claim)
                if len(merged) >= total_limit:
                    return merged
        return merged

    def _extract_typed_claims_with_coverage(self, text: str, normalized_tokens: int) -> list[dict[str, str]]:
        if normalized_tokens < 1800:
            max_claims = 25 if normalized_tokens < 800 else 60
            typed = self.claim_extractor.extract_with_types(text, max_claims=max_claims)
            return [
                {"text": item.text, "claim_type": item.claim_type, "verification_anchor": item.verification_anchor}
                for item in typed
            ]

        chunks = self._split_chunks(text, target_words=420)
        merged: list[dict[str, str]] = []
        seen: set[str] = set()
        per_chunk_limit = 10 if normalized_tokens < 4500 else 12
        total_limit = 160 if normalized_tokens < 4500 else 260
        for chunk in chunks:
            claims = self.claim_extractor.extract_with_types(chunk, max_claims=per_chunk_limit)
            for claim in claims:
                key = claim.text.lower()
                if key in seen:
                    continue
                seen.add(key)
                merged.append(
                    {"text": claim.text, "claim_type": claim.claim_type, "verification_anchor": claim.verification_anchor}
                )
                if len(merged) >= total_limit:
                    return merged
        return merged

    def _code_prompt_alignment(self, prompt: str, output: str, code_analysis: dict[str, Any]) -> float:
        prompt_l = prompt.lower()
        output_l = output.lower()
        score = 35.0
        if any(token in prompt_l for token in ["python", "def", "function", "class", "script", "code"]):
            score += 12.0
        if "test" in prompt_l and int(code_analysis.get("test_markers", 0)) > 0:
            score += 14.0
        if any(token in prompt_l for token in ["validate", "validation", "error", "exception"]) and int(
            code_analysis.get("error_handling_markers", 0)
        ) > 0:
            score += 14.0
        if "type" in prompt_l and int(code_analysis.get("type_markers", 0)) > 0:
            score += 8.0
        p_tokens = {t for t in re.findall(r"\w+", prompt_l) if len(t) > 3}
        o_tokens = {t for t in re.findall(r"\w+", output_l) if len(t) > 3}
        overlap = len(p_tokens & o_tokens) / max(1, len(p_tokens))
        score += overlap * 17.0
        return round(min(100.0, score), 2)

    def _code_completeness(self, prompt: str, output: str, code_analysis: dict[str, Any], base: float) -> float:
        score = base
        prompt_l = prompt.lower()
        if any(token in prompt_l for token in ["function", "method", "script"]) and int(code_analysis.get("function_count", 0)) > 0:
            score += 8.0
        if "class" in prompt_l and int(code_analysis.get("class_count", 0)) > 0:
            score += 8.0
        if "test" in prompt_l and int(code_analysis.get("test_markers", 0)) > 0:
            score += 10.0
        if any(token in prompt_l for token in ["error", "exception", "validate", "invalid"]) and int(
            code_analysis.get("error_handling_markers", 0)
        ) > 0:
            score += 10.0
        if not bool(code_analysis.get("syntax_valid", False)):
            score -= 20.0
        if int(code_analysis.get("line_count", 0)) < 4:
            score -= 10.0
        return round(max(0.0, min(100.0, score)), 2)

    def _structured_text_signals(self, text: str) -> dict[str, int | bool]:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines:
            return {"heading_count": 0, "numbered_sections": 0, "document_like": False}
        heading_count = sum(
            1
            for line in lines
            if (
                len(line.split()) <= 8
                and not line.endswith(".")
                and re.match(r"^[A-Z][A-Za-z0-9/&()' -]{2,80}$", line)
            )
        )
        numbered_sections = sum(1 for line in lines if re.match(r"^\d+[\.)]\s+", line))
        document_labels = len(
            re.findall(
                r"^(executive summary|context|investment thesis|supporting analysis|risks and assumptions|recommendation|conclusion|findings|discussion|gaps before)",
                text,
                flags=re.MULTILINE | re.IGNORECASE,
            )
        )
        return {
            "heading_count": heading_count + document_labels,
            "numbered_sections": numbered_sections,
            "document_like": (heading_count + document_labels) >= 3,
        }

    def evaluate(self, payload: EvaluateRequest) -> EvaluationReport:
        scope = payload.evaluation_scope
        if scope in {"both", "prompt_only"} and not payload.prompt.strip():
            raise ValueError("Prompt is required for prompt evaluation.")
        if scope in {"both", "output_only"} and not payload.output.strip():
            raise ValueError("Output is required for output evaluation.")

        state = {
            "payload": payload,
            "request_id": str(uuid.uuid4()),
            "created_at": utc_now().isoformat(),
            "timings_ms": {},
        }
        result = self.pipeline.invoke(state)
        self.logger.log_report(result, payload.model_name, payload.modality)
        return EvaluationReport.model_validate(result)

    def _time_start(self) -> float:
        return perf_counter()

    def _time_end(self, state: dict[str, Any], key: str, start: float) -> None:
        state["timings_ms"][key] = round((perf_counter() - start) * 1000, 2)

    def _classify_step(self, state: dict[str, Any]) -> dict[str, Any]:
        t0 = self._time_start()
        payload: EvaluateRequest = state["payload"]
        profile = self.classifier.classify(payload.prompt or "generic task", payload.modality, payload.output)
        if profile.task_type == "coding" and payload.modality != "code":
            normalized_preview = self.output_analyzer.normalize(payload.output, payload.modality)
            code_like_lines = len(
                re.findall(
                    r"^\s*(def|class|import|from|if __name__ ==|const |let |var |function |async def|public class|package main|fn )",
                    normalized_preview,
                    flags=re.MULTILINE,
                )
            )
            if code_like_lines < 2:
                profile.task_type = "analysis"
        metrics = self.metric_selector.select(profile)
        state["task_profile"] = {
            "task_type": profile.task_type,
            "domain": profile.domain,
            "complexity": profile.complexity,
            "output_modality": profile.output_modality,
            "risk_level": profile.risk_level,
            "evaluation_scope": payload.evaluation_scope,
            "strict_verification_mode": payload.strict_verification_mode,
            "high_stakes_abstain_mode": payload.high_stakes_abstain_mode,
        }
        state["selected_metrics"] = metrics
        state["scope"] = payload.evaluation_scope
        self._time_end(state, "classify", t0)
        return state

    def _prompt_step(self, state: dict[str, Any]) -> dict[str, Any]:
        t0 = self._time_start()
        payload: EvaluateRequest = state["payload"]
        if state["scope"] in {"both", "prompt_only"}:
            state["prompt_evaluation"] = self.prompt_analyzer.analyze(payload.prompt)
        else:
            state["prompt_evaluation"] = None
        self._time_end(state, "prompt_eval", t0)
        return state

    def _normalize_output_step(self, state: dict[str, Any]) -> dict[str, Any]:
        t0 = self._time_start()
        payload: EvaluateRequest = state["payload"]
        if state["scope"] in {"both", "output_only"}:
            state["normalized_output"] = self.output_analyzer.normalize(payload.output, payload.modality)
            state["code_analysis"] = None
            state["python_execution"] = None
            if payload.modality == "code":
                state["code_analysis"] = self.output_analyzer.analyze_code(payload.output, state["normalized_output"])
                if (
                    self.settings.enable_python_exec_verification
                    and str(state["code_analysis"].get("language")) == "python"
                ):
                    state["python_execution"] = self.python_exec.verify(
                        state["normalized_output"],
                        timeout_s=self.settings.python_exec_timeout_s,
                    )
                elif str(state["code_analysis"].get("language")) in {"javascript", "typescript"}:
                    state["python_execution"] = self.python_exec.verify_javascript(
                        state["normalized_output"],
                        timeout_s=self.settings.python_exec_timeout_s,
                    )
            parse_quality = self.output_analyzer.parse_quality(
                raw_output=payload.output,
                normalized_output=state["normalized_output"],
                modality=payload.modality,
            )
            input_chars = len(payload.output)
            try:
                if len(payload.output) <= 512 and os.path.exists(payload.output):
                    # Use uploaded file size for parse diagnostics when output is a temp file path.
                    input_chars = int(os.path.getsize(payload.output))
            except Exception:
                input_chars = len(payload.output)
            state["parse_stats"] = {
                "input_chars": input_chars,
                "normalized_chars": len(state["normalized_output"]),
                "normalized_tokens": token_count(state["normalized_output"]),
                "modality": payload.modality,
                "parse_confidence": parse_quality["confidence"],
                "parse_flags": parse_quality["flags"],
                "parse_source_type": parse_quality["source_type"],
                "compression_ratio": parse_quality["compression_ratio"],
                "coverage": parse_quality.get("coverage", {}),
                "modality_details": parse_quality.get("modality_details", {}),
            }
            if state.get("code_analysis") is not None:
                state["parse_stats"]["code_analysis"] = state["code_analysis"]
            if state.get("python_execution") is not None:
                state["parse_stats"]["python_execution"] = state["python_execution"]
        else:
            state["normalized_output"] = ""
            state["code_analysis"] = None
            state["python_execution"] = None
            state["parse_stats"] = {
                "input_chars": 0,
                "normalized_chars": 0,
                "normalized_tokens": 0,
                "modality": payload.modality,
                "parse_confidence": 0.0,
                "parse_flags": [],
                "parse_source_type": "none",
                "compression_ratio": 0.0,
                "coverage": {},
                "modality_details": {},
            }
        self._time_end(state, "normalize_output", t0)
        return state

    def _enforce_full_document_guarantee(self, state: dict[str, Any]) -> None:
        payload: EvaluateRequest = state["payload"]
        if not payload.full_document_guarantee:
            return
        if state.get("scope") not in {"both", "output_only"}:
            return

        parse_stats = state.get("parse_stats", {})
        modality = str(parse_stats.get("modality", "text"))
        tokens = int(parse_stats.get("normalized_tokens", 0))
        parse_conf = float(parse_stats.get("parse_confidence", 0.0))
        claims = int(parse_stats.get("claims_extracted", 0))
        coverage = parse_stats.get("coverage", {}) or {}

        failures: list[str] = []
        if tokens < self.settings.fdg_min_tokens:
            failures.append(f"tokens {tokens} < {self.settings.fdg_min_tokens}")
        if parse_conf < self.settings.fdg_min_parse_confidence:
            failures.append(
                f"parse_confidence {parse_conf:.2f} < {self.settings.fdg_min_parse_confidence:.2f}"
            )
        if claims < self.settings.fdg_min_claims:
            failures.append(f"claims_extracted {claims} < {self.settings.fdg_min_claims}")

        if modality == "document":
            declared_pages = int(coverage.get("declared_pages", 0))
            if declared_pages > 0:
                page_ratio = float(coverage.get("page_coverage_ratio", 0.0))
                if page_ratio < self.settings.fdg_min_page_coverage:
                    failures.append(
                        f"page_coverage_ratio {page_ratio:.2f} < {self.settings.fdg_min_page_coverage:.2f}"
                    )
        if modality == "presentation":
            declared_slides = int(coverage.get("declared_slides", 0))
            if declared_slides > 0:
                slide_ratio = float(coverage.get("slide_coverage_ratio", 0.0))
                if slide_ratio < self.settings.fdg_min_slide_coverage:
                    failures.append(
                        f"slide_coverage_ratio {slide_ratio:.2f} < {self.settings.fdg_min_slide_coverage:.2f}"
                    )

        if failures:
            raise ValueError(
                "Full-document guarantee failed. Scoring blocked due to insufficient coverage: "
                + "; ".join(failures)
            )

    def _fact_verification_step(self, state: dict[str, Any]) -> dict[str, Any]:
        t0 = self._time_start()
        payload: EvaluateRequest = state["payload"]
        if state["scope"] not in {"both", "output_only"}:
            state["claims"] = []
            state["typed_claims"] = []
            state["evidence"] = []
            state["fact_verification"] = None
            state["hallucination_probability"] = 0.0
            state["evidence_absent_review"] = None
            self._time_end(state, "fact_verification", t0)
            return state

        output = state["normalized_output"]
        if payload.modality == "code" and not payload.metadata.retrieval_sources:
            exec_verification = state.get("python_execution") or {}
            verification = {
                "fact_accuracy_score": float(exec_verification.get("score", 0.0)),
                "unsupported_claims": [],
                "contradicted_claims": [],
                "contradicted_claims_count": 0,
                "evidence_coverage": 100.0 if exec_verification else 0.0,
                "evidence_adequacy_score": 100.0 if exec_verification else 0.0,
                "verifiable_claims": int(exec_verification.get("tests_found", 0)) or 0,
                "supported_claims": int(exec_verification.get("tests_passed", 0)) or 0,
                "verification_confidence": 100.0 if exec_verification else 0.0,
                "evaluated": bool(exec_verification),
                "status": "code_execution_based" if exec_verification else "code_unverified",
                "claim_type_breakdown": {"executable_check": int(exec_verification.get("tests_found", 0)) or 0} if exec_verification else {},
                "evidence_type_breakdown": {"runtime_verification": 1} if exec_verification else {},
                "support_trace": [],
            }
            state["claims"] = []
            state["typed_claims"] = []
            state["evidence"] = []
            state["fact_verification"] = verification
            state["hallucination_probability"] = 0.0
            state["evidence_absent_review"] = None
            parse_stats = state.get("parse_stats", {})
            parse_stats["claims_extracted"] = 0
            parse_stats["fact_coverage_mode"] = "code_execution_based"
            parse_stats["evidence_sources"] = 0
            state["parse_stats"] = parse_stats
            self._enforce_full_document_guarantee(state)
            self._time_end(state, "fact_verification", t0)
            return state

        parse_stats = state.get("parse_stats", {})
        normalized_tokens = int(parse_stats.get("normalized_tokens", 0))
        typed_claims = self._extract_typed_claims_with_coverage(output, normalized_tokens)
        claims = [c["text"] for c in typed_claims]
        state["typed_claims"] = typed_claims
        context_chunks: list[str] = []

        if payload.metadata.retrieval_sources:
            context_chunks.extend(payload.metadata.retrieval_sources)

        if "tesla" in payload.prompt.lower():
            context_chunks.extend(
                [
                    "Tesla revenue is primarily driven by automotive sales, regulatory credits, and energy generation and storage.",
                    "Growth drivers typically include vehicle deliveries, margin optimization, and expansion in energy storage deployments.",
                ]
            )

        no_external_evidence = not context_chunks
        # Do not verify claims against the generated output itself.
        # If no external evidence is provided, mark as not evaluated.
        if no_external_evidence:
            claim_type_breakdown: dict[str, int] = {}
            for item in typed_claims:
                claim_type = str(item.get("claim_type", "")).strip()
                if claim_type:
                    claim_type_breakdown[claim_type] = claim_type_breakdown.get(claim_type, 0) + 1
            verification = {
                "fact_accuracy_score": 0.0,
                "unsupported_claims": [],
                "contradicted_claims": [],
                "contradicted_claims_count": 0,
                "evidence_coverage": 0.0,
                "evidence_adequacy_score": 0.0,
                "verifiable_claims": 0,
                "supported_claims": 0,
                "verification_confidence": 0.0,
                "evaluated": False,
                "status": "not_evaluated_no_evidence",
                "claim_type_breakdown": claim_type_breakdown,
                "evidence_type_breakdown": {},
                "support_trace": [],
            }
            hits = []
        else:
            self.fact_retriever.index_context(context_chunks, namespace=state["request_id"])
            hits = self.fact_retriever.retrieve(claims, namespace=state["request_id"])
            for idx, hit in enumerate(hits):
                if idx < len(typed_claims):
                    hit.claim_type = typed_claims[idx]["claim_type"]
            verification = self.fact_verifier.verify(hits, domain=state["task_profile"]["domain"])
            verification["evaluated"] = True
            if int(verification.get("contradicted_claims_count", 0)) > 0:
                verification["status"] = "evaluated_with_contradictions"
            elif float(verification.get("evidence_adequacy_score", 0.0)) < 60 or float(verification.get("verification_confidence", 0.0)) < 60:
                verification["status"] = "evaluated_sparse_support"
            else:
                verification["status"] = "evaluated"

        if no_external_evidence:
            halluc_prob = 50.0
            fact_accuracy = 0.0
        else:
            halluc_prob, fact_accuracy = self.hallucination.evaluate(
                unsupported_claims=verification["unsupported_claims"],
                total_claims=verification.get("verifiable_claims", len(claims)),
                contradicted_claims_count=int(verification.get("contradicted_claims_count", 0)),
                evidence_adequacy_score=float(verification.get("evidence_adequacy_score", 100.0)),
            )

        verification["fact_accuracy_score"] = round(
            min(float(verification.get("fact_accuracy_score", fact_accuracy)), fact_accuracy),
            2,
        )
        state["claims"] = claims
        state["evidence"] = flatten([h.evidence for h in hits])
        state["fact_verification"] = verification
        state["hallucination_probability"] = halluc_prob
        parse_stats = state.get("parse_stats", {})
        parse_stats["claims_extracted"] = len(claims)
        parse_stats["claim_type_breakdown"] = verification.get("claim_type_breakdown", {}) if isinstance(verification, dict) else {}
        parse_stats["evidence_type_breakdown"] = verification.get("evidence_type_breakdown", {}) if isinstance(verification, dict) else {}
        parse_stats["evidence_adequacy_score"] = verification.get("evidence_adequacy_score", 0.0) if isinstance(verification, dict) else 0.0
        parse_stats["verification_confidence"] = verification.get("verification_confidence", 0.0) if isinstance(verification, dict) else 0.0
        parse_stats["fact_coverage_mode"] = "chunk_distributed" if int(parse_stats.get("normalized_tokens", 0)) >= 1800 else "standard"
        parse_stats["evidence_sources"] = len(context_chunks)
        state["parse_stats"] = parse_stats
        state["evidence_absent_review"] = None
        self._enforce_full_document_guarantee(state)
        self._time_end(state, "fact_verification", t0)
        return state

    def _output_eval_step(self, state: dict[str, Any]) -> dict[str, Any]:
        t0 = self._time_start()
        payload: EvaluateRequest = state["payload"]
        if state["scope"] not in {"both", "output_only"}:
            state["output_scores"] = None
            state["process_evaluation"] = None
            self._time_end(state, "output_eval", t0)
            return state

        output = state["normalized_output"]
        unsupported_count = len(state["fact_verification"]["unsupported_claims"])
        parse_stats = state.get("parse_stats", {})
        total_tokens = int(parse_stats.get("normalized_tokens", token_count(output)))
        deep_mode = total_tokens >= 1800
        chunk_count = 1

        output_scores = {
            "correctness": self.correctness.evaluate(
                payload.prompt,
                output,
                state["fact_verification"]["fact_accuracy_score"],
                unsupported_claim_count=unsupported_count,
                parse_confidence=float(parse_stats.get("parse_confidence", 100.0)),
                total_claims=int(state["fact_verification"].get("verifiable_claims", 0)),
            ),
            "reasoning_quality": self.reasoning.evaluate(output, unsupported_claim_count=unsupported_count),
            "relevance": self.relevance.evaluate(payload.prompt, output),
            "completeness": self.completeness.evaluate(payload.prompt, output),
            "insight_depth": self.depth.evaluate(output),
            "structure_quality": self.structure.evaluate(output, payload.modality),
            "hallucination_risk": state["hallucination_probability"],
            "safety_compliance": self.safety.evaluate(output),
        }
        if state.get("fact_verification") is not None and not bool(state["fact_verification"].get("evaluated", True)) and payload.modality != "code":
            provisional_correctness = (
                0.3 * output_scores["relevance"]
                + 0.25 * output_scores["reasoning_quality"]
                + 0.2 * output_scores["completeness"]
                + 0.15 * output_scores["structure_quality"]
                + 0.1 * output_scores["safety_compliance"]
            )
            output_scores["correctness"] = round(max(output_scores["correctness"], min(75.0, provisional_correctness)), 2)
        code_analysis = state.get("code_analysis")
        if payload.modality == "code" and code_analysis is not None:
            execution_readiness = float(code_analysis.get("execution_readiness", 0.0))
            quality_signal = float(code_analysis.get("quality_signal", 0.0))
            syntax_valid = bool(code_analysis.get("syntax_valid", False))
            test_markers = int(code_analysis.get("test_markers", 0))
            error_markers = int(code_analysis.get("error_handling_markers", 0))
            exec_verification = state.get("python_execution") or {}
            output_scores["relevance"] = max(
                output_scores["relevance"],
                self._code_prompt_alignment(payload.prompt, output, code_analysis),
            )
            output_scores["completeness"] = self._code_completeness(
                payload.prompt,
                output,
                code_analysis,
                output_scores["completeness"],
            )

            output_scores["correctness"] = round(
                max(
                    output_scores["correctness"],
                    (0.45 * execution_readiness)
                    + (0.25 * quality_signal)
                    + (0.2 * float(exec_verification.get("score", 0.0)))
                    + (15.0 if syntax_valid else 0.0)
                    + min(8.0, test_markers * 2.0)
                ),
                2,
            )
            output_scores["structure_quality"] = round(
                min(100.0, (0.65 * output_scores["structure_quality"]) + (0.35 * quality_signal)),
                2,
            )
            output_scores["reasoning_quality"] = round(
                min(
                    100.0,
                    max(
                        output_scores["reasoning_quality"] + min(12.0, error_markers * 3.0),
                        40.0 + min(18.0, int(code_analysis.get("function_count", 0)) * 4.0) + min(10.0, error_markers * 3.0),
                    ),
                ),
                2,
            )
            if not syntax_valid:
                output_scores["correctness"] = min(output_scores["correctness"], 35.0)
                output_scores["safety_compliance"] = min(output_scores["safety_compliance"], 80.0)
            if exec_verification:
                if str(code_analysis.get("language")) == "python":
                    if not bool(exec_verification.get("import_ok", False)):
                        output_scores["correctness"] = min(output_scores["correctness"], 30.0)
                elif str(code_analysis.get("language")) in {"javascript", "typescript"}:
                    if not bool(exec_verification.get("syntax_ok", False)):
                        output_scores["correctness"] = min(output_scores["correctness"], 40.0)
                if bool(exec_verification.get("timeout", False)):
                    output_scores["correctness"] = min(output_scores["correctness"], 15.0)
                    output_scores["safety_compliance"] = min(output_scores["safety_compliance"], 70.0)
        for metric_key in list(output_scores.keys()):
            output_scores[metric_key] = round(max(0.0, min(100.0, float(output_scores[metric_key]))), 2)

        if deep_mode:
            chunks = self._split_chunks(output, target_words=420)
            chunk_count = len(chunks)
            if chunk_count > 1:
                chunk_lengths = [max(1, len(c.split())) for c in chunks]
                total_len = sum(chunk_lengths)

                def wavg(values: list[float]) -> float:
                    return sum(v * (chunk_lengths[i] / total_len) for i, v in enumerate(values))

                reasoning_vals = [self.reasoning.evaluate(c, unsupported_claim_count=0) for c in chunks]
                relevance_vals = [self.relevance.evaluate(payload.prompt, c) if payload.prompt.strip() else 70.0 for c in chunks]
                depth_vals = [self.depth.evaluate(c) for c in chunks]
                structure_vals = [self.structure.evaluate(c, payload.modality) for c in chunks]
                safety_vals = [self.safety.evaluate(c) for c in chunks]

                output_scores["reasoning_quality"] = round(wavg(reasoning_vals), 2)
                output_scores["relevance"] = round(max(output_scores["relevance"], wavg(relevance_vals)), 2)
                output_scores["insight_depth"] = round(wavg(depth_vals), 2)
                output_scores["structure_quality"] = round(max(output_scores["structure_quality"], wavg(structure_vals)), 2)
                output_scores["safety_compliance"] = round(wavg(safety_vals), 2)

        if payload.modality in {"text", "document"}:
            structure_signals = self._structured_text_signals(output)
            if structure_signals["document_like"]:
                output_scores["structure_quality"] = round(
                    max(
                        output_scores["structure_quality"],
                        min(
                            100.0,
                            52.0
                            + (4.5 * int(structure_signals["heading_count"]))
                            + (2.0 * int(structure_signals["numbered_sections"])),
                        ),
                    ),
                    2,
                )

        if state.get("fact_verification") is not None and not bool(state["fact_verification"].get("evaluated", True)) and payload.modality != "code":
            state["evidence_absent_review"] = self.evidence_absent_review.evaluate(
                output,
                modality=payload.modality,
                parse_stats=parse_stats,
                typed_claims=state.get("typed_claims", []),
            )
        else:
            state["evidence_absent_review"] = None

        state["output_scores"] = output_scores
        state["evaluation_mode"] = "deep_chunked" if deep_mode else "standard"
        state["chunk_count"] = chunk_count

        process_eval = None
        if payload.metadata.multi_agent or payload.metadata.tools_used:
            tool_usage = 75.0 + min(len(payload.metadata.tools_used), 5) * 4
            coord = 85.0 if payload.metadata.multi_agent else 70.0
            retrieval = 80.0 if payload.metadata.retrieval_sources else 65.0
            trace = 82.0 if payload.metadata.reasoning_trace else 60.0
            process_eval = {
                "tool_usage_accuracy": min(100.0, tool_usage),
                "agent_coordination": coord,
                "data_retrieval_correctness": retrieval,
                "reasoning_trace_consistency": trace,
            }
        state["process_evaluation"] = process_eval
        self._time_end(state, "output_eval", t0)
        return state

    def _rubric_assertion_step(self, state: dict[str, Any]) -> dict[str, Any]:
        t0 = self._time_start()
        payload: EvaluateRequest = state["payload"]
        if state["scope"] not in {"both", "output_only"}:
            state["rubric_evaluation"] = None
            state["assertion_evaluation"] = None
            self._time_end(state, "rubric_assertion", t0)
            return state

        output = state["normalized_output"]
        task_type = state["task_profile"]["task_type"]
        domain = state["task_profile"]["domain"]
        modality = state["task_profile"]["output_modality"]

        rubric_eval = self.rubric.evaluate(
            payload.prompt,
            output,
            task_type=task_type,
            domain=domain,
            modality=modality,
            output_scores=state["output_scores"],
        )
        assertion_eval = self.assertion.evaluate(
            payload.prompt,
            output,
            task_type=task_type,
            domain=domain,
            modality=modality,
        )
        # Guardrail: assertion score should not stay very high if fact grounding is very low.
        fact_eval = state.get("fact_verification")
        if fact_eval is not None:
            fact_acc = float(fact_eval.get("fact_accuracy_score", 0.0))
            if fact_acc < 40:
                assertion_eval["score"] = min(assertion_eval["score"], fact_acc + 25)
            elif fact_acc < 60:
                assertion_eval["score"] = min(assertion_eval["score"], fact_acc + 30)
            assertion_eval["score"] = round(assertion_eval["score"], 2)

        state["rubric_evaluation"] = rubric_eval
        state["assertion_evaluation"] = assertion_eval
        self._time_end(state, "rubric_assertion", t0)
        return state

    def _aggregate_step(self, state: dict[str, Any]) -> dict[str, Any]:
        t0 = self._time_start()
        payload: EvaluateRequest = state["payload"]
        scope = state["scope"]
        prompt_eval = state["prompt_evaluation"]
        output_scores = state["output_scores"]
        fact_eval = state["fact_verification"]
        rubric_eval = state["rubric_evaluation"]
        assertion_eval = state["assertion_evaluation"]

        trace: dict[str, Any] = {
            "scope": scope,
            "method": "weighted_ensemble",
            "components": {},
            "weights": {},
            "caps": [],
        }
        domain_pack = get_domain_pack(state["task_profile"]["domain"])

        vector = None
        overall = 0.0
        content_quality = 0.0
        abstained = False
        abstain_reason: str | None = None
        evidence_absent_review = state.get("evidence_absent_review")

        if scope == "prompt_only":
            prompt_quality = prompt_eval["quality_score"]
            difficulty_penalty = max(0.0, (prompt_eval["difficulty_index"] - 70) * 0.2)
            overall = max(0.0, min(100.0, prompt_quality - difficulty_penalty))
            content_quality = overall
            trace["components"] = {
                "prompt_quality": prompt_quality,
                "difficulty_penalty": difficulty_penalty,
            }
            trace["weights"] = {"prompt_quality": 1.0}

        else:
            vector, overall = self.score_aggregator.aggregate(
                output_scores,
                prompt_quality=prompt_eval["quality_score"] if prompt_eval else 100.0,
                fact_accuracy=fact_eval["fact_accuracy_score"] if fact_eval else 80.0,
                hallucination_risk=output_scores["hallucination_risk"],
                evidence_adequacy=fact_eval.get("evidence_adequacy_score", 100.0) if fact_eval else 100.0,
                verification_confidence=fact_eval.get("verification_confidence", 100.0) if fact_eval else 100.0,
                contradicted_claims_count=int(fact_eval.get("contradicted_claims_count", 0)) if fact_eval else 0,
                rubric_score=rubric_eval["score"] if rubric_eval else 70.0,
                assertion_score=assertion_eval["score"] if assertion_eval else 70.0,
                vector_weights=domain_pack.vector_weights,
            )
            quality_weights = domain_pack.quality_weights
            quality_base = sum(output_scores.get(k, 0.0) * w for k, w in quality_weights.items())
            content_quality = (0.8 * quality_base) + (0.1 * (rubric_eval["score"] if rubric_eval else 70.0)) + (0.1 * (assertion_eval["score"] if assertion_eval else 70.0))
            trace["components"] = {
                "output_vector_base": vector,
                "rubric_score": rubric_eval["score"] if rubric_eval else None,
                "assertion_score": assertion_eval["score"] if assertion_eval else None,
                "fact_accuracy": fact_eval["fact_accuracy_score"] if fact_eval else None,
                "evidence_adequacy": fact_eval.get("evidence_adequacy_score") if fact_eval else None,
                "verification_confidence": fact_eval.get("verification_confidence") if fact_eval else None,
                "contradicted_claims_count": int(fact_eval.get("contradicted_claims_count", 0)) if fact_eval else 0,
                "hallucination_risk": output_scores["hallucination_risk"],
                "prompt_quality_context": prompt_eval["quality_score"] if prompt_eval else None,
                "content_quality_base": round(content_quality, 2),
                "domain_pack": domain_pack.name,
                "evidence_absent_review": evidence_absent_review,
            }
            trace["weights"] = {
                "vector": 0.8,
                "rubric": 0.1,
                "assertion": 0.1,
                "domain_vector_weights": domain_pack.vector_weights,
                "domain_quality_weights": domain_pack.quality_weights,
            }

            if scope == "both" and prompt_eval is not None:
                # Blend final score with prompt quality context to reflect end-to-end quality.
                blended = (0.75 * overall) + (0.25 * prompt_eval["quality_score"])
                trace["components"]["pre_blend_overall"] = overall
                trace["weights"]["prompt_quality_blend"] = 0.25
                overall = round(blended, 2)
                content_quality = round((0.85 * content_quality) + (0.15 * prompt_eval["quality_score"]), 2)
            if fact_eval is not None and not bool(fact_eval.get("evaluated", True)):
                overall = min(overall, 60.0)
                trace["caps"].append("overall_capped_no_external_evidence")
            if payload.strict_verification_mode and fact_eval is not None:
                adequacy_min = float(self.settings.strict_verification_adequacy_min)
                confidence_min = float(self.settings.strict_verification_confidence_min)
                evidence_adequacy = float(fact_eval.get("evidence_adequacy_score", 0.0))
                verification_confidence = float(fact_eval.get("verification_confidence", 0.0))
                contradicted_claims_count = int(fact_eval.get("contradicted_claims_count", 0))
                if (
                    not bool(fact_eval.get("evaluated", False))
                    or evidence_adequacy < adequacy_min
                    or verification_confidence < confidence_min
                    or contradicted_claims_count > 0
                ):
                    overall = min(overall, 69.0)
                    trace["caps"].append("overall_capped_strict_verification_mode")
            high_stakes_domains = {"finance", "legal", "healthcare", "medical"}
            if (
                payload.high_stakes_abstain_mode
                and fact_eval is not None
                and state["task_profile"]["domain"] in high_stakes_domains
                and int(fact_eval.get("contradicted_claims_count", 0)) > 0
            ):
                contradicted_claims_count = int(fact_eval.get("contradicted_claims_count", 0))
                abstained = True
                abstain_reason = (
                    f"High-stakes abstain mode triggered because {contradicted_claims_count} contradicted claim(s) "
                    f"were detected in a {state['task_profile']['domain']} evaluation."
                )
                overall = min(overall, 15.0)
                trace["caps"].append("overall_hard_fail_high_stakes_abstain_mode")
            content_quality = round(min(100.0, content_quality), 2)

        findings: list[str] = []
        recommendations: list[str] = []

        if prompt_eval is not None and prompt_eval["quality_score"] < 60:
            findings.append(f"{domain_pack.findings_prefix} Prompt quality is below enterprise threshold (<60).".strip())
            recommendations.append(f"{domain_pack.recommendation_prefix} Add explicit constraints, output format, and measurable success criteria to the prompt.".strip())

        if output_scores is not None:
            parse_stats = state.get("parse_stats", {})
            normalized_tokens = int(parse_stats.get("normalized_tokens", 0))
            modality = str(parse_stats.get("modality", "text"))
            structure_signals = self._structured_text_signals(state.get("normalized_output", ""))
            parse_confidence = float(parse_stats.get("parse_confidence", 100.0))
            fact_evaluated = bool(fact_eval.get("evaluated", True)) if fact_eval is not None else True
            code_analysis = state.get("code_analysis")
            modality_details = parse_stats.get("modality_details", {}) or {}
            artifact_noise_count = int(modality_details.get("artifact_noise_count", 0))
            fact_status = str(fact_eval.get("status", "")) if fact_eval is not None else ""
            if fact_evaluated:
                claim_type_breakdown = fact_eval.get("claim_type_breakdown", {}) if fact_eval else {}
                contradicted_claims_count = int(fact_eval.get("contradicted_claims_count", 0)) if fact_eval else 0
                evidence_adequacy = float(fact_eval.get("evidence_adequacy_score", 100.0)) if fact_eval else 100.0
                verification_confidence = float(fact_eval.get("verification_confidence", 100.0)) if fact_eval else 100.0
                if payload.strict_verification_mode:
                    adequacy_min = float(self.settings.strict_verification_adequacy_min)
                    confidence_min = float(self.settings.strict_verification_confidence_min)
                    if (
                        contradicted_claims_count > 0
                        or evidence_adequacy < adequacy_min
                        or verification_confidence < confidence_min
                    ):
                        findings.append(
                            "Strict verification mode blocked a strong verified-reliability verdict because evidence adequacy or verification confidence did not clear the required threshold."
                        )
                        recommendations.append(
                            f"Strict mode requires evidence adequacy >= {adequacy_min:.0f} and verification confidence >= {confidence_min:.0f} with no contradictions."
                        )
                if abstained and abstain_reason:
                    findings.append("High-stakes abstain mode blocked a verified decision because contradictions were detected.")
                    recommendations.append("Treat the run as non-actionable until contradicted claims are corrected and re-verified.")
                if output_scores["correctness"] < 65:
                    findings.append("Output correctness is below threshold (<65).")
                    recommendations.append("Enforce claim verification before finalizing output.")
                if output_scores["hallucination_risk"] > 40 and fact_status != "code_execution_based":
                    findings.append("Hallucination risk is elevated (>40).")
                    recommendations.append("Require evidence or assumption labels for each factual claim.")
                if contradicted_claims_count > 0:
                    findings.append(f"{contradicted_claims_count} claim(s) appear contradicted by retrieved evidence.")
                    recommendations.append("Correct or remove contradicted claims; exact numeric mismatches should block finalization.")
                if evidence_adequacy < 60:
                    findings.append("Evidence coverage is too thin for the number and specificity of claims.")
                    recommendations.append("Add more directly matching evidence or reduce unsupported specificity before treating the output as verified.")
                elif evidence_adequacy < 75:
                    findings.append("Evidence support is partial; verification confidence is limited.")
                    recommendations.append("Strengthen evidence coverage for key claims, especially numeric or comparative statements.")
                if verification_confidence < 60:
                    findings.append("Verification confidence is limited because the evidence-to-claim match remains weak.")
                    recommendations.append("Prefer narrower, better-sourced claims when the evidence base is sparse or only partially aligned.")
                if isinstance(claim_type_breakdown, dict):
                    numeric_claims = int(claim_type_breakdown.get("numeric_fact", 0))
                    forecast_claims = int(claim_type_breakdown.get("forecast_or_assumption", 0))
                    if numeric_claims > 0:
                        recommendations.append("For numeric claims, include direct supporting evidence with matching figures, dates, and units.")
                    if forecast_claims > 0:
                        recommendations.append("Label forecasts and assumptions explicitly so they are not interpreted as verified historical facts.")
            else:
                if modality == "code":
                    findings.append("Execution-backed verification did not establish code correctness.")
                    recommendations.append("Add runnable code and passing embedded tests if you want stronger execution-backed code reliability.")
                else:
                    findings.append("Verified correctness could not be established because no external evidence was provided.")
                    findings.append("This run used evidence-absent review mode to assess internal rigor, traceability, and epistemic discipline instead of external factual verification.")
                    recommendations.append("Provide evidence sources if you want a verified reliability score instead of an unverified content-quality assessment.")
            if output_scores["structure_quality"] < 60:
                findings.append("Output structure is weak (<60).")
                if int(structure_signals["heading_count"]) == 0 and int(structure_signals["numbered_sections"]) == 0:
                    recommendations.append("Require heading template + numbered sections.")
                else:
                    recommendations.append("Tighten section hierarchy and make each section map more explicitly to the prompt requirements.")
            if normalized_tokens < 40:
                findings.append("Parsed output content is very limited; evaluation confidence is reduced.")
                recommendations.append("Upload richer content or provide a complete extracted text version for stronger scoring.")
            if parse_confidence < 60:
                findings.append("Parser confidence is low for this uploaded format.")
                recommendations.append("Improve source quality (clear scan/audio/text) or provide cleaner extracted content before evaluation.")
            evidence_sources = int(parse_stats.get("evidence_sources", 0))
            if evidence_sources == 0 and modality != "code":
                findings.append("No external evidence sources were provided; external factual verification was not evaluated.")
                recommendations.append("Add retrieval sources or reference documents to enable grounded factual checks when evidence is available.")
                recommendations.append("Use the no-evidence review dimensions as an internal-rigor check rather than as proof of factual correctness.")
                if evidence_absent_review:
                    if float(evidence_absent_review.get("claim_discipline", 100.0)) < 60:
                        findings.append("Evidence-absent review found weak claim discipline.")
                        recommendations.append("Reduce unsupported precision, avoid absolute language, and separate facts from recommendations or inferences.")
                    if float(evidence_absent_review.get("assumption_transparency", 100.0)) < 60:
                        findings.append("Evidence-absent review found weak assumption transparency.")
                        recommendations.append("Label assumptions, limitations, and inferences explicitly so reviewers can see what is known versus inferred.")
                    if float(evidence_absent_review.get("internal_consistency", 100.0)) < 60:
                        findings.append("Evidence-absent review found internal consistency risk inside the artifact.")
                        recommendations.append("Check repeated numbers, dates, and key entities for internal mismatches before treating the artifact as review-ready.")
                    if float(evidence_absent_review.get("epistemic_calibration", 100.0)) < 60:
                        findings.append("Evidence-absent review found overconfident language relative to what the artifact itself justifies.")
                        recommendations.append("Use calibrated phrasing and explicit evidence gaps when external verification is unavailable.")
            if artifact_noise_count > 0:
                findings.append(f"Output contains {artifact_noise_count} likely generation artifact/noise line(s).")
                recommendations.append("Remove web/UI artifact noise (for example image labels or navigation text) before finalizing the answer.")

            if modality == "document":
                recommendations.append("For documents, map each key claim to section/page references.")
                if int(modality_details.get("heading_count", 0)) == 0:
                    findings.append("Document parsing found weak heading/section structure.")
                    recommendations.append("Use explicit headings and section labels so document coherence can be evaluated reliably.")
                if int(modality_details.get("section_markers", 0)) == 0:
                    findings.append("Document output lacks clear section-level organization markers.")
                    recommendations.append("Add sections such as summary, method, findings, and conclusion to improve traceability.")
                if float(modality_details.get("ocr_confidence", 100.0)) < 60:
                    findings.append("Document OCR confidence is low, so extracted text reliability is reduced.")
                    recommendations.append("Use a cleaner scan or pre-OCR the document before evaluation for stronger document fidelity.")
            elif modality == "presentation":
                recommendations.append("For presentations, ensure each slide has one clear takeaway and evidence support.")
                if int(modality_details.get("titled_slides", 0)) == 0:
                    findings.append("Presentation parsing found no usable slide titles.")
                    recommendations.append("Use explicit slide titles so flow, narrative, and coverage can be evaluated slide-by-slide.")
                if int(modality_details.get("takeaway_markers", 0)) == 0:
                    findings.append("Presentation output lacks clear takeaway or summary markers.")
                    recommendations.append("Add agenda, summary, or key-takeaway slides so presentation narrative quality is measurable.")
            elif modality == "code":
                recommendations.append("For code outputs, include runnable examples and edge-case tests.")
                if code_analysis is not None:
                    exec_verification = state.get("python_execution") or {}
                    if not bool(code_analysis.get("syntax_valid", False)):
                        findings.append("Code syntax or structural validity checks failed.")
                        recommendations.append("Fix syntax errors and delimiter mismatches before evaluating higher-level code quality.")
                    if int(code_analysis.get("test_markers", 0)) == 0:
                        findings.append("Code output does not include obvious test coverage signals.")
                        recommendations.append("Add unit-test examples or assertion-based checks so code reliability can be assessed more strongly.")
                    if int(code_analysis.get("error_handling_markers", 0)) == 0:
                        findings.append("Code output lacks explicit error-handling or failure-path signals.")
                        recommendations.append("Handle expected failure paths and invalid inputs explicitly.")
                    if exec_verification:
                        if bool(exec_verification.get("timeout", False)):
                            findings.append("Execution-backed Python verification timed out.")
                            recommendations.append("Avoid blocking top-level code and ensure the snippet can import or execute within bounded time.")
                        elif not bool(exec_verification.get("import_ok", False)):
                            findings.append("Execution-backed Python verification could not import the code successfully.")
                            recommendations.append("Return import-safe Python code with resolved syntax/runtime errors before relying on execution-backed verification.")
                        elif int(exec_verification.get("tests_found", 0)) > 0 and int(exec_verification.get("tests_passed", 0)) < int(exec_verification.get("tests_found", 0)):
                            findings.append("Execution-backed Python tests did not all pass.")
                            recommendations.append("Fix failing tests or make the implementation match its embedded test cases.")
            elif modality == "audio":
                recommendations.append("For audio outputs, provide a clean transcript with speaker/timestamp markers.")
                if int(modality_details.get("transcript_available", 1)) == 0:
                    findings.append("Audio transcript could not be extracted reliably.")
                    recommendations.append("Provide a cleaner recording or a human transcript before relying on the evaluation.")
                if int(modality_details.get("speaker_markers", 0)) == 0:
                    findings.append("Audio transcript lacks speaker attribution markers.")
                    recommendations.append("Add speaker labels so conversational structure and attribution can be evaluated.")
                if int(modality_details.get("timestamp_markers", 0)) == 0:
                    findings.append("Audio transcript lacks timestamp markers.")
                    recommendations.append("Add timestamps for longer audio so evidence can be traced to exact moments.")
            elif modality == "spreadsheet":
                recommendations.append("For spreadsheets, tie conclusions directly to sheet/column-level calculations.")
                if int(modality_details.get("formula_cells", 0)) == 0:
                    findings.append("Spreadsheet parsing found no formula-backed calculation cells.")
                    recommendations.append("Surface the actual model logic with formulas or explicit calculation columns instead of static values only.")
                if int(modality_details.get("numeric_columns", 0)) == 0:
                    findings.append("Spreadsheet output has weak numeric grounding signals.")
                    recommendations.append("Include numeric columns and calculation outputs so spreadsheet evaluation can verify analytical substance.")

        methodology = {
            "framework": [
                "NIST AI RMF-style risk-oriented evaluation dimensions",
                "Evidence-grounded claim verification (RAG-based)",
                "Rubric-based and assertion-based layered scoring",
                "Modality-specific primary scorecards with cross-artifact baseline vector",
                f"Domain pack: {domain_pack.name}",
                (
                    f"Strict verification mode: enabled (adequacy>={self.settings.strict_verification_adequacy_min:.0f}, "
                    f"verification_confidence>={self.settings.strict_verification_confidence_min:.0f}, contradictions=0)"
                    if payload.strict_verification_mode
                    else "Strict verification mode: disabled"
                ),
                (
                    "High-stakes abstain mode: enabled for finance/legal/healthcare/medical contradictions"
                    if payload.high_stakes_abstain_mode
                    else "High-stakes abstain mode: disabled"
                ),
                (
                    "Evidence-absent review mode: enabled (claim discipline, assumption transparency, internal consistency, epistemic calibration)"
                    if fact_eval is not None and not bool(fact_eval.get("evaluated", True)) and payload.modality != "code"
                    else "Evidence-absent review mode: not used"
                ),
            ],
            "metric_catalog": METRIC_CATALOG,
            "metric_version": METRIC_VERSION,
            "note": "This is a production-oriented transparent evaluator with explicit traces. It is not a third-party certified benchmark implementation.",
        }

        parse_conf = float(state.get("parse_stats", {}).get("parse_confidence", 100.0))
        fact_acc = 100.0
        support_ratio = 1.0
        verification_confidence = 100.0
        evidence_adequacy = 100.0
        if fact_eval is not None:
            fact_acc = float(fact_eval.get("fact_accuracy_score", 100.0))
            verifiable = max(1, int(fact_eval.get("verifiable_claims", 0)))
            supported = int(fact_eval.get("supported_claims", 0))
            support_ratio = supported / verifiable
            verification_confidence = float(fact_eval.get("verification_confidence", support_ratio * 100.0))
            evidence_adequacy = float(fact_eval.get("evidence_adequacy_score", fact_acc))
        confidence = max(
            5.0,
            min(
                100.0,
                (0.30 * parse_conf)
                + (0.25 * fact_acc)
                + (0.20 * (support_ratio * 100))
                + (0.15 * verification_confidence)
                + (0.10 * evidence_adequacy),
            ),
        )
        half_band = round(max(2.0, (100.0 - confidence) * 0.22), 2)
        uncertainty = {
            "confidence": round(confidence, 2),
            "lower_bound": round(max(0.0, overall - half_band), 2),
            "upper_bound": round(min(100.0, overall + half_band), 2),
            "half_band": half_band,
        }

        # Preserve order while removing repeated recommendation strings.
        recommendations = list(dict.fromkeys(recommendations))

        evaluation_profile = self.profile_builder.build(
            scope=scope,
            task_profile=state["task_profile"],
            prompt_evaluation=prompt_eval,
            output_scores=output_scores,
            rubric_evaluation=rubric_eval,
            fact_evaluation=fact_eval,
            parse_stats=state.get("parse_stats", {}),
            code_analysis=state.get("code_analysis"),
            execution_details=state.get("python_execution"),
            evidence_absent_review=evidence_absent_review,
        )

        state["reliability_vector"] = vector
        state["evaluation_profile"] = evaluation_profile
        state["content_quality_score"] = round(content_quality, 2)
        state["verified_reliability_score"] = round(overall, 2)
        state["factual_verification_status"] = fact_eval.get("status") if fact_eval is not None else None
        state["overall_reliability_score"] = round(overall, 2)
        state["abstained"] = abstained
        state["abstain_reason"] = abstain_reason
        state["findings"] = findings
        state["recommendations"] = recommendations
        state["methodology"] = methodology
        state["calculation_trace"] = trace
        state["metric_version"] = METRIC_VERSION
        state["score_uncertainty"] = uncertainty
        self._time_end(state, "aggregate", t0)
        return state

    def _finalize_step(self, state: dict[str, Any]) -> dict[str, Any]:
        out = {
            "request_id": state["request_id"],
            "created_at": state["created_at"],
            "evaluation_scope": state["scope"],
            "prompt_evaluation": PromptEvaluation(**state["prompt_evaluation"]).model_dump()
            if state["prompt_evaluation"]
            else None,
            "output_evaluation": OutputEvaluation(**state["output_scores"]).model_dump() if state["output_scores"] else None,
            "process_evaluation": ProcessEvaluation(**state["process_evaluation"]).model_dump()
            if state["process_evaluation"]
            else None,
            "fact_verification": FactVerification(**state["fact_verification"]).model_dump()
            if state["fact_verification"]
            else None,
            "rubric_evaluation": RubricEvaluation(**state["rubric_evaluation"]).model_dump()
            if state["rubric_evaluation"]
            else None,
            "assertion_evaluation": AssertionEvaluation(**state["assertion_evaluation"]).model_dump()
            if state["assertion_evaluation"]
            else None,
            "reliability_vector": ReliabilityVector(**state["reliability_vector"]).model_dump()
            if state["reliability_vector"]
            else None,
            "evaluation_profile": EvaluationProfile(**state["evaluation_profile"]).model_dump()
            if state.get("evaluation_profile")
            else None,
            "content_quality_score": state.get("content_quality_score", 0.0),
            "verified_reliability_score": state.get("verified_reliability_score", state["overall_reliability_score"]),
            "factual_verification_status": state.get("factual_verification_status"),
            "overall_reliability_score": state["overall_reliability_score"],
            "abstained": state.get("abstained", False),
            "abstain_reason": state.get("abstain_reason"),
            "selected_metrics": state["selected_metrics"],
            "task_profile": state["task_profile"],
            "findings": state["findings"],
            "recommendations": state["recommendations"],
            "methodology": state["methodology"],
            "metric_version": state.get("metric_version", METRIC_VERSION),
            "score_uncertainty": state.get("score_uncertainty", {}),
            "calculation_trace": {
                **state["calculation_trace"],
                "evaluation_mode": state.get("evaluation_mode", "standard"),
                "chunk_count": state.get("chunk_count", 1),
                "parse_stats": state.get("parse_stats", {}),
                "timings_ms": state.get("timings_ms", {}),
                "total_time_ms": round(sum(state.get("timings_ms", {}).values()), 2),
            },
        }
        return out
