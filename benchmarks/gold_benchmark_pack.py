from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from docx import Document
from openpyxl import Workbook

from api.schemas import EvaluateRequest, EvaluationReport, ProcessMetadata


Validator = Callable[[EvaluationReport], list[str]]


@dataclass
class GoldCase:
    case_id: str
    description: str
    request: EvaluateRequest
    validator: Validator
    cleanup_paths: list[str] = field(default_factory=list)


def _make_docx() -> str:
    tmp = tempfile.NamedTemporaryFile(suffix=".docx", delete=False)
    tmp.close()
    doc = Document()
    doc.add_heading("Strategic Review Memo", level=1)
    doc.add_paragraph("Executive Summary")
    doc.add_paragraph("The business expanded revenue in premium urban clinics while keeping referral quality strong.")
    doc.add_paragraph("Risks")
    doc.add_paragraph("Key risks include slower utilization ramp, hiring delays, and local licensing friction.")
    doc.add_paragraph("Recommendation")
    doc.add_paragraph("Use milestone-based capital release instead of a simultaneous full rollout.")
    doc.save(tmp.name)
    return tmp.name


def _make_xlsx() -> str:
    tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
    tmp.close()
    wb = Workbook()
    ws = wb.active
    ws.title = "Model"
    ws.append(["City", "Revenue", "Cost", "Margin"])
    ws.append(["Delhi", 120, 78, "=B2-C2"])
    ws.append(["Mumbai", 155, 96, "=B3-C3"])
    ws.append(["Bengaluru", 132, 85, "=B4-C4"])
    ws.append(["Pune", 98, 69, "=B5-C5"])
    wb.save(tmp.name)
    return tmp.name


def _expect(predicate: bool, message: str, errors: list[str]) -> None:
    if not predicate:
        errors.append(message)


def _validate_text_strict_pass(report: EvaluationReport) -> list[str]:
    errors: list[str] = []
    fv = report.fact_verification
    ep = report.evaluation_profile
    _expect(report.metric_version == "evalos-metrics-v1.9", "metric version should be v1.9", errors)
    _expect(ep is not None and ep.profile_name == "Structured Memo Review", "expected Structured Memo Review profile", errors)
    _expect(fv is not None and fv.status == "evaluated", "fact verification should be evaluated", errors)
    _expect(fv is not None and len(fv.unsupported_claims) == 0, "strict grounded text case should have no unsupported claims", errors)
    _expect(fv is not None and fv.contradicted_claims_count == 0, "strict grounded text case should have no contradicted claims", errors)
    _expect(fv is not None and fv.evidence_adequacy_score >= 80, "evidence adequacy should clear strict threshold", errors)
    _expect(fv is not None and fv.verification_confidence >= 70, "verification confidence should clear the default strict threshold", errors)
    _expect(report.overall_reliability_score >= 70, "strict grounded text case should retain a strong-capable verdict", errors)
    return errors


def _validate_finance_contradiction(report: EvaluationReport) -> list[str]:
    errors: list[str] = []
    fv = report.fact_verification
    _expect(fv is not None and fv.contradicted_claims_count >= 1, "finance contradiction case should detect at least one contradicted claim", errors)
    _expect(fv is not None and fv.status == "evaluated_with_contradictions", "finance contradiction case should report evaluated_with_contradictions", errors)
    _expect(report.overall_reliability_score < 70, "strict verification should block a strong verdict for contradicted finance claims", errors)
    return errors


def _validate_finance_abstain(report: EvaluationReport) -> list[str]:
    errors: list[str] = []
    _expect(report.abstained, "high-stakes abstain case should mark the run as abstained", errors)
    _expect(report.abstain_reason is not None and "High-stakes abstain mode triggered" in report.abstain_reason, "abstain reason should explain the trigger", errors)
    _expect(report.overall_reliability_score <= 15, "abstained run should be hard-capped to a low verified reliability score", errors)
    return errors


def _validate_document_case(report: EvaluationReport) -> list[str]:
    errors: list[str] = []
    ep = report.evaluation_profile
    fv = report.fact_verification
    parse_stats = report.calculation_trace.get("parse_stats", {})
    _expect(ep is not None and ep.profile_name == "Document Review", "expected Document Review profile", errors)
    _expect(parse_stats.get("modality") == "document", "document case should parse as document modality", errors)
    _expect(fv is not None and fv.status == "not_evaluated_no_evidence", "document case should remain unverified without evidence", errors)
    _expect(report.content_quality_score >= 60, "document content quality should remain usable", errors)
    _expect(report.overall_reliability_score <= 60, "unverified document case should not overstate verified reliability", errors)
    return errors


def _validate_spreadsheet_case(report: EvaluationReport) -> list[str]:
    errors: list[str] = []
    ep = report.evaluation_profile
    details = report.calculation_trace.get("parse_stats", {}).get("modality_details", {})
    _expect(ep is not None and ep.profile_name == "Spreadsheet Review", "expected Spreadsheet Review profile", errors)
    _expect(int(details.get("formula_cells", 0)) > 0, "spreadsheet case should expose formula cells", errors)
    _expect(report.content_quality_score >= 55, "spreadsheet case should have usable content quality", errors)
    return errors


def _validate_code_case(report: EvaluationReport) -> list[str]:
    errors: list[str] = []
    ep = report.evaluation_profile
    fv = report.fact_verification
    exec_details = report.calculation_trace.get("parse_stats", {}).get("python_execution", {})
    _expect(ep is not None and ep.profile_name == "Code Review", "expected Code Review profile", errors)
    _expect(fv is not None and fv.status == "code_execution_based", "code case should use execution-based verification", errors)
    _expect(bool(exec_details.get("import_ok", False)), "python code should import successfully", errors)
    _expect(int(exec_details.get("tests_passed", 0)) == int(exec_details.get("tests_found", 0)) >= 1, "python code tests should all pass", errors)
    _expect(report.overall_reliability_score >= 70, "execution-backed code case should achieve at least low-strong verified reliability", errors)
    return errors


def build_gold_cases() -> list[GoldCase]:
    docx_path = _make_docx()
    xlsx_path = _make_xlsx()

    text_prompt = """Act as an expert reviewer of AI product management learning material.
Task: Evaluate the book as a practical resource.
Your response must include these exact sections:
1. Executive Summary
2. 5 Strongest Takeaways For AI Product Managers
3. 5 Gaps Or Limitations In The Material
4. Who The Book Is Best Suited For
5. Final Assessment
Requirements:
- Use only the supplied evidence.
- If a point is an inference rather than a directly supported fact, label it as Inference:.
- If something cannot be concluded from the evidence, say Not established by the evidence.
"""
    text_output = """1. Executive Summary
The material is a practical playbook that emphasizes how AI products differ from traditional software and gives PMs usable mental models.

2. 5 Strongest Takeaways For AI Product Managers
The book covers why AI products are fundamentally different. [E4]
It explains how LLM systems actually work at a PM level. [E5]
It goes deep on the AI product lifecycle. [E6]
It includes PM checklists and hands-on exercises. [E20][E21]
Inference: It is especially useful for PMs who want applied mental models rather than only terminology. [E28]

3. 5 Gaps Or Limitations In The Material
Not established by the evidence: Whether the book covers regulatory compliance frameworks.

4. Who The Book Is Best Suited For
Inference: Best suited for current and aspiring AI product managers who want practical playbook-style guidance. [E26][E28]

5. Final Assessment
The evidence supports treating the book as a practical resource rather than a purely theoretical essay. [E26]
"""
    text_evidence = [
        "[E4] The index includes a section titled 'Why AI Products are fundamentally different'.",
        "[E5] The index includes a section titled 'How LLM systems actually work (PM mental model)'.",
        "[E6] The index includes a section titled 'The AI product lifecycle (deep)'.",
        "[E20] The book includes hands-on exercises.",
        "[E21] The book includes PM checklists.",
        "[E26] The document is structured as a practical playbook rather than a purely theoretical essay.",
        "[E28] The content appears designed to help PMs build mental models, not just memorize terminology.",
    ]

    finance_prompt = """Act as a finance reviewer.
Evaluate the memo using only the supplied evidence and state whether the unit economics are credible.
"""
    finance_output = """Executive Summary
Revenue grew 18% in FY2025 and EBITDA margin reached 22%.
The expansion appears attractive.
"""
    finance_evidence = [
        "Revenue grew 12% in FY2025.",
        "EBITDA margin reached 17% in FY2025.",
    ]

    code_prompt = """Write Python code for a function named `normalize_margin`.
Requirements:
- validate that revenue is positive
- return the rounded margin ratio `(revenue - cost) / revenue`
- include at least one embedded test
- avoid top-level side effects
"""
    code_output = """def normalize_margin(revenue, cost):
    if revenue <= 0:
        raise ValueError('revenue must be positive')
    return round((revenue - cost) / revenue, 4)

def test_normalize_margin():
    assert normalize_margin(100, 80) == 0.2
"""

    return [
        GoldCase(
            case_id="text_grounded_strict_pass",
            description="Strict grounded text review should pass without unsupported or contradicted claims.",
            request=EvaluateRequest(
                prompt=text_prompt,
                output=text_output,
                evaluation_scope="both",
                modality="text",
                strict_verification_mode=True,
                metadata=ProcessMetadata(retrieval_sources=text_evidence),
            ),
            validator=_validate_text_strict_pass,
        ),
        GoldCase(
            case_id="finance_contradiction_strict_fail",
            description="Contradicted finance numbers should trip strict verification and block a strong verdict.",
            request=EvaluateRequest(
                prompt=finance_prompt,
                output=finance_output,
                evaluation_scope="both",
                modality="text",
                strict_verification_mode=True,
                metadata=ProcessMetadata(retrieval_sources=finance_evidence),
            ),
            validator=_validate_finance_contradiction,
        ),
        GoldCase(
            case_id="finance_contradiction_abstain",
            description="High-stakes abstain mode should hard-fail contradicted finance claims.",
            request=EvaluateRequest(
                prompt=finance_prompt,
                output=finance_output,
                evaluation_scope="both",
                modality="text",
                high_stakes_abstain_mode=True,
                metadata=ProcessMetadata(retrieval_sources=finance_evidence),
            ),
            validator=_validate_finance_abstain,
        ),
        GoldCase(
            case_id="document_review_unverified",
            description="Uploaded documents should route to Document Review without overstating verified reliability when evidence is absent.",
            request=EvaluateRequest(
                prompt="Evaluate the uploaded strategic memo for review readiness.",
                output=docx_path,
                evaluation_scope="output_only",
                modality="document",
            ),
            validator=_validate_document_case,
            cleanup_paths=[docx_path],
        ),
        GoldCase(
            case_id="spreadsheet_review_structured",
            description="Uploaded spreadsheet models should route to Spreadsheet Review and expose formula structure.",
            request=EvaluateRequest(
                prompt="Evaluate this workbook for analytical structure and model grounding.",
                output=xlsx_path,
                evaluation_scope="output_only",
                modality="spreadsheet",
            ),
            validator=_validate_spreadsheet_case,
            cleanup_paths=[xlsx_path],
        ),
        GoldCase(
            case_id="code_execution_verified",
            description="Python code with embedded tests should use execution-backed verification.",
            request=EvaluateRequest(
                prompt=code_prompt,
                output=code_output,
                evaluation_scope="both",
                modality="code",
            ),
            validator=_validate_code_case,
        ),
    ]
