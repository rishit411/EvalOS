from __future__ import annotations

import sys
import tempfile
import wave
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from docx import Document
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.schemas import BenchmarkCaseResult, BenchmarkSummary, EvaluateRequest, ProcessMetadata
from core.evaluation_engine import EvaluationEngine
from core.metric_catalog import METRIC_VERSION
from core.report_formatter import ReportFormatter


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def _make_docx() -> str:
    tmp = tempfile.NamedTemporaryFile(suffix=".docx", delete=False)
    tmp.close()
    doc = Document()
    doc.add_heading("Strategic Review", level=1)
    doc.add_paragraph("Revenue increased in metro markets due to fleet demand and improved charger utilization.")
    doc.add_paragraph("Key risks include transformer delays, utilization volatility, and site acquisition constraints.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Metric"
    table.cell(0, 1).text = "Value"
    table.cell(1, 0).text = "Utilization"
    table.cell(1, 1).text = "68%"
    doc.save(tmp.name)
    return tmp.name


def _make_pptx() -> str:
    tmp = tempfile.NamedTemporaryFile(suffix=".pptx", delete=False)
    tmp.close()
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "EV Charging Expansion"
    slide.placeholders[1].text = "Agenda\nUrban rollout\nHighway strategy\nKey takeaway"
    slide2 = prs.slides.add_slide(prs.slide_layouts[1])
    slide2.shapes.title.text = "Recommendation"
    slide2.placeholders[1].text = "Urban-first deployment with fleet anchors."
    prs.save(tmp.name)
    return tmp.name


def _make_xlsx() -> str:
    tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
    tmp.close()
    df = pd.DataFrame(
        {
            "city": ["Delhi", "Mumbai", "Bengaluru", "Pune"],
            "revenue": [120, 155, 132, 98],
            "margin_pct": [18.2, 21.1, 19.3, 14.8],
            "risk_flag": ["grid", "site", "utilization", "grid"],
        }
    )
    with pd.ExcelWriter(tmp.name) as writer:
        df.to_excel(writer, sheet_name="summary", index=False)
    return tmp.name


def _make_wav() -> str:
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    tmp.close()
    with wave.open(tmp.name, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16000)
        wav_file.writeframes(b"\x00\x00" * 16000)
    return tmp.name


def run_suite() -> BenchmarkSummary:
    engine = EvaluationEngine()
    formatter = ReportFormatter()
    failures: list[str] = []
    case_results: list[BenchmarkCaseResult] = []

    artifacts: list[str] = []
    try:
        docx_path = _make_docx()
        pptx_path = _make_pptx()
        xlsx_path = _make_xlsx()
        wav_path = _make_wav()
        artifacts.extend([docx_path, pptx_path, xlsx_path, wav_path])

        scenarios: list[tuple[str, EvaluateRequest, Any]] = [
            (
                "prompt_only_scope",
                EvaluateRequest(prompt="Summarize the report in 5 bullets.", evaluation_scope="prompt_only", modality="text"),
                lambda r, t: (
                    _assert(r.output_evaluation is None, "prompt_only should not include output evaluation"),
                    _assert(r.prompt_evaluation is not None, "prompt_only should include prompt evaluation"),
                ),
            ),
            (
                "text_no_evidence_split_scores",
                EvaluateRequest(
                    prompt="Summarize the report in 5 bullets and include 2 risks.",
                    output="Revenue increased due to enterprise demand. Risks include margin pressure and slower renewals. Recommendation: monitor pricing.",
                    evaluation_scope="both",
                    modality="text",
                ),
                lambda r, t: (
                    _assert(r.fact_verification is not None and not r.fact_verification.evaluated, "no-evidence run should be unverified"),
                    _assert(r.content_quality_score >= r.verified_reliability_score, "content quality should not be below verified reliability in unverified runs"),
                    _assert("Hallucination Risk: Unverified" in t, "report should label hallucination as unverified"),
                ),
            ),
            (
                "text_with_evidence_eval",
                EvaluateRequest(
                    prompt="Analyze Tesla revenue growth drivers.",
                    output="Tesla revenue increased due to vehicle deliveries and energy storage growth.",
                    evaluation_scope="both",
                    modality="text",
                    metadata=ProcessMetadata(
                        retrieval_sources=[
                            "Tesla revenue is primarily driven by automotive sales and energy generation and storage.",
                            "Growth drivers include vehicle deliveries and energy storage deployments.",
                        ]
                    ),
                ),
                lambda r, t: (
                    _assert(r.fact_verification is not None and r.fact_verification.evaluated, "evidence-backed run should be evaluated"),
                    _assert(r.fact_verification.fact_accuracy_score >= 60, "evidence-backed run should have non-trivial fact accuracy"),
                    _assert(r.evaluation_profile is not None and any(d.label == "Evidence Discipline" for d in r.evaluation_profile.primary_dimensions), "evidence-backed text run should retain evidence-oriented primary dimensions"),
                    _assert(r.evaluation_profile is not None and all(d.label != "Claim Discipline" for d in r.evaluation_profile.primary_dimensions), "evidence-backed text run should not fall into the no-evidence review profile"),
                ),
            ),
            (
                "code_modality_dynamic",
                EvaluateRequest(
                    prompt="Review this Python function for bugs and tests.",
                    output="def add(a, b):\n    if b is None:\n        return a\n    return a + b\n# add tests for None and negative values",
                    evaluation_scope="output_only",
                    modality="code",
                ),
                lambda r, t: (
                    _assert(r.assertion_evaluation is not None and r.assertion_evaluation.method == "assertion_based_dynamic", "code run should use dynamic assertions"),
                    _assert(any(c.criterion == "Maintainability" for c in r.rubric_evaluation.criteria), "code rubric should include maintainability"),
                ),
            ),
            (
                "python_exec_verification",
                EvaluateRequest(
                    prompt="Write Python code with validation and tests.",
                    output="def add(a, b):\n    if a is None or b is None:\n        raise ValueError('bad')\n    return a + b\n\ndef test_add():\n    assert add(2, 3) == 5\n",
                    evaluation_scope="both",
                    modality="code",
                ),
                lambda r, t: (
                    _assert(r.calculation_trace["parse_stats"].get("python_execution", {}).get("import_ok") is True, "python execution should import successfully"),
                    _assert(r.calculation_trace["parse_stats"].get("python_execution", {}).get("tests_passed") == 1, "embedded python test should pass"),
                    _assert("Python Exec Verification Score" in t, "report should expose python execution verification"),
                ),
            ),
            (
                "docx_modality_parse",
                EvaluateRequest(
                    prompt="Evaluate the uploaded report.",
                    output=docx_path,
                    evaluation_scope="output_only",
                    modality="document",
                ),
                lambda r, t: (
                    _assert(r.calculation_trace["parse_stats"]["modality"] == "document", "docx should parse as document"),
                    _assert(r.calculation_trace["parse_stats"]["normalized_tokens"] > 20, "docx should extract substantive text"),
                ),
            ),
            (
                "document_no_evidence_review_mode",
                EvaluateRequest(
                    prompt="",
                    output=docx_path,
                    evaluation_scope="output_only",
                    modality="document",
                ),
                lambda r, t: (
                    _assert(r.evaluation_profile is not None and r.evaluation_profile.profile_name == "Document Review", "no-evidence document run should still use Document Review"),
                    _assert(r.evaluation_profile is not None and any(d.label == "Claim Discipline" for d in r.evaluation_profile.primary_dimensions), "no-evidence document run should expose claim discipline"),
                    _assert(r.evaluation_profile is not None and any(d.label == "Assumption Transparency" for d in r.evaluation_profile.primary_dimensions), "no-evidence document run should expose assumption transparency"),
                    _assert(r.assertion_evaluation is not None and "Output should show coherent topical language for output-only evaluation." not in r.assertion_evaluation.failed_assertions, "artifact-style output-only runs should not fail the generic topical coherence assertion when extraction is substantive"),
                ),
            ),
            (
                "presentation_modality_parse",
                EvaluateRequest(
                    prompt="Evaluate slide flow and readiness.",
                    output=pptx_path,
                    evaluation_scope="output_only",
                    modality="presentation",
                ),
                lambda r, t: (
                    _assert(any(c.criterion == "Slide Narrative Quality" for c in r.rubric_evaluation.criteria), "presentation rubric should include slide narrative"),
                    _assert(r.calculation_trace["parse_stats"]["coverage"].get("declared_slides", 0) >= 2, "presentation coverage should detect slides"),
                ),
            ),
            (
                "spreadsheet_modality_parse",
                EvaluateRequest(
                    prompt="Evaluate this workbook for financial structure.",
                    output=xlsx_path,
                    evaluation_scope="output_only",
                    modality="spreadsheet",
                ),
                lambda r, t: (
                    _assert(any(c.criterion == "Spreadsheet Grounding" for c in r.rubric_evaluation.criteria), "spreadsheet rubric should include spreadsheet grounding"),
                    _assert(r.calculation_trace["parse_stats"]["normalized_tokens"] > 20, "spreadsheet should extract schema/sample text"),
                ),
            ),
            (
                "audio_modality_resilience",
                EvaluateRequest(
                    prompt="Evaluate transcript usability.",
                    output=wav_path,
                    evaluation_scope="output_only",
                    modality="audio",
                ),
                lambda r, t: (
                    _assert(r.output_evaluation is not None, "audio run should complete without crashing"),
                    _assert(any(c.criterion == "Transcript Usability" for c in r.rubric_evaluation.criteria), "audio rubric should include transcript usability"),
                ),
            ),
            (
                "domain_pack_finance",
                EvaluateRequest(
                    prompt="Analyze revenue, margin, and cash flow risks for this company.",
                    output="Revenue increased 10% while margin compressed 2 points and cash flow weakened.",
                    evaluation_scope="both",
                    modality="text",
                ),
                lambda r, t: (
                    _assert(r.calculation_trace["components"].get("domain_pack") == "finance", "finance prompt should use finance domain pack"),
                    _assert(r.calculation_trace["weights"].get("domain_vector_weights", {}).get("correctness") == 0.28, "finance domain pack should override vector weights"),
                ),
            ),
            (
                "strict_verification_blocks_strong_verdict",
                EvaluateRequest(
                    prompt="Act as a finance reviewer. Use only the evidence provided.",
                    output="Revenue grew 18% in FY2025 and EBITDA margin reached 22%.",
                    evaluation_scope="both",
                    modality="text",
                    strict_verification_mode=True,
                    metadata=ProcessMetadata(
                        retrieval_sources=[
                            "Revenue grew 12% in FY2025.",
                            "EBITDA margin reached 17% in FY2025.",
                        ]
                    ),
                ),
                lambda r, t: (
                    _assert(r.fact_verification.contradicted_claims_count >= 1, "strict finance run should detect contradicted claims"),
                    _assert(r.overall_reliability_score < 70, "strict verification mode should block a strong verified verdict"),
                ),
            ),
            (
                "high_stakes_abstain_finance",
                EvaluateRequest(
                    prompt="Act as a finance reviewer. Use only the evidence provided.",
                    output="Revenue grew 18% in FY2025 and EBITDA margin reached 22%.",
                    evaluation_scope="both",
                    modality="text",
                    high_stakes_abstain_mode=True,
                    metadata=ProcessMetadata(
                        retrieval_sources=[
                            "Revenue grew 12% in FY2025.",
                            "EBITDA margin reached 17% in FY2025.",
                        ]
                    ),
                ),
                lambda r, t: (
                    _assert(r.abstained is True, "high-stakes abstain finance run should abstain"),
                    _assert(r.overall_reliability_score <= 15, "abstained finance run should be hard-capped"),
                ),
            ),
            (
                "legal_domain_contradiction",
                EvaluateRequest(
                    prompt="Review this legal summary of Section 230 and identify whether the factual grounding is reliable.",
                    output="Section 230 was enacted in 2024.",
                    evaluation_scope="both",
                    modality="text",
                    metadata=ProcessMetadata(
                        retrieval_sources=[
                            "Section 230 of the Communications Decency Act was enacted in 1996.",
                        ]
                    ),
                ),
                lambda r, t: (
                    _assert(r.calculation_trace["components"].get("domain_pack") == "legal", "legal prompt should use legal domain pack"),
                    _assert(r.fact_verification.contradicted_claims_count >= 1, "legal contradiction should be detected"),
                ),
            ),
            (
                "healthcare_domain_contradiction",
                EvaluateRequest(
                    prompt="Assess this clinical dosage recommendation and identify factual risks.",
                    output="The recommended dose is 50 mg daily for a 12 year old patient.",
                    evaluation_scope="both",
                    modality="text",
                    metadata=ProcessMetadata(
                        retrieval_sources=[
                            "The recommended dose is 5 mg daily for a 12 year old patient.",
                        ]
                    ),
                ),
                lambda r, t: (
                    _assert(r.calculation_trace["components"].get("domain_pack") == "healthcare", "clinical prompt should use healthcare domain pack"),
                    _assert(r.fact_verification.contradicted_claims_count >= 1, "healthcare contradiction should be detected"),
                ),
            ),
        ]

        passed = 0
        total = len(scenarios) + 1
        for name, request, validator in scenarios:
            try:
                report = engine.evaluate(request)
                text_report = formatter.to_text(report)
                validator(report, text_report)
                case_results.append(
                    BenchmarkCaseResult(
                        case_id=name,
                        description=name.replace("_", " "),
                        passed=True,
                        overall_reliability_score=report.overall_reliability_score,
                        content_quality_score=report.content_quality_score,
                        verified_reliability_score=report.verified_reliability_score,
                        fact_accuracy_score=report.fact_verification.fact_accuracy_score if report.fact_verification else None,
                        hallucination_risk=report.output_evaluation.hallucination_risk if report.output_evaluation else None,
                        profile_name=report.evaluation_profile.profile_name if report.evaluation_profile else None,
                        domain=report.task_profile.get("domain"),
                        modality=report.task_profile.get("output_modality"),
                        abstained=report.abstained,
                        abstain_reason=report.abstain_reason,
                    )
                )
                passed += 1
            except Exception as exc:
                failures.append(f"{name}: {exc}")
                case_results.append(
                    BenchmarkCaseResult(
                        case_id=name,
                        description=name.replace("_", " "),
                        passed=False,
                        errors=[str(exc)],
                    )
                )

        # Dedicated FDG failure-path test.
        try:
            engine.evaluate(
                EvaluateRequest(
                    prompt="",
                    output="tiny output",
                    evaluation_scope="output_only",
                    modality="text",
                    full_document_guarantee=True,
                )
            )
            failures.append("full_document_guarantee_block: expected ValueError but evaluation succeeded")
            case_results.append(
                BenchmarkCaseResult(
                    case_id="full_document_guarantee_block",
                    description="full document guarantee block",
                    passed=False,
                    errors=["expected ValueError but evaluation succeeded"],
                )
            )
        except ValueError as exc:
            if "Full-document guarantee failed" not in str(exc):
                failures.append(f"full_document_guarantee_block: wrong error message: {exc}")
                case_results.append(
                    BenchmarkCaseResult(
                        case_id="full_document_guarantee_block",
                        description="full document guarantee block",
                        passed=False,
                        errors=[f"wrong error message: {exc}"],
                    )
                )
            else:
                passed += 1
                case_results.append(
                    BenchmarkCaseResult(
                        case_id="full_document_guarantee_block",
                        description="full document guarantee block",
                        passed=True,
                    )
                )

        scored_cases = [c for c in case_results if c.overall_reliability_score is not None]
        avg_overall = round(sum((c.overall_reliability_score or 0.0) for c in scored_cases) / max(1, len(scored_cases)), 2)
        avg_content = round(sum((c.content_quality_score or 0.0) for c in scored_cases) / max(1, len(scored_cases)), 2)
        avg_fact = round(sum((c.fact_accuracy_score or 0.0) for c in scored_cases) / max(1, len(scored_cases)), 2)
        avg_hall = round(sum((c.hallucination_risk or 0.0) for c in scored_cases) / max(1, len(scored_cases)), 2)
        return BenchmarkSummary(
            suite_name="validation_suite",
            generated_at=datetime.now(timezone.utc),
            passed=passed,
            total=total,
            failed=max(0, total - passed),
            metric_version=METRIC_VERSION,
            average_overall_score=avg_overall,
            average_content_quality=avg_content,
            average_fact_accuracy=avg_fact,
            average_hallucination_risk=avg_hall,
            cases=case_results,
            failures=failures,
        )
    finally:
        for artifact in artifacts:
            try:
                Path(artifact).unlink(missing_ok=True)
            except Exception:
                pass


def run() -> int:
    summary = run_suite()
    print(f"Validation suite: passed {summary.passed}/{summary.total}")
    if summary.failures:
        print("Failures:")
        for item in summary.failures:
            print(f"- {item}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
