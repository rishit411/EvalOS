from __future__ import annotations

import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile

from api.schemas import (
    AsyncEvaluateResponse,
    BenchmarkSummaryResponse,
    CalibrationReport,
    DetailedEvaluateResponse,
    EvaluateRequest,
    EvaluateResponse,
    JobStatusResponse,
    MetricsResponse,
)
from api.schemas import ProcessMetadata
from benchmarks.run_gold_pack import run_suite as run_gold_pack_suite
from benchmarks.validation_suite import run_suite as run_validation_suite
from core.auth import require_admin, require_analyst
from core.evaluation_engine import EvaluationEngine
from core.report_formatter import ReportFormatter
from core.root_cause_analyzer import RootCauseAnalyzer
from core.rewrite_coach import RewriteCoach
from monitoring.job_manager import JobManager
from monitoring.metrics_tracker import MetricsTracker
from core.output_analyzer import OutputAnalyzer
from config import get_settings

router = APIRouter()
engine = EvaluationEngine()
tracker = MetricsTracker(engine.logger)
report_formatter = ReportFormatter()
root_cause_analyzer = RootCauseAnalyzer()
rewrite_coach = RewriteCoach()
job_manager = JobManager()
output_analyzer = OutputAnalyzer()
settings = get_settings()


def _split_items(raw: str) -> list[str]:
    parts = [p.strip() for p in raw.replace("\n", ",").split(",")]
    return [p for p in parts if p]


async def _extract_evidence_sources(
    retrieval_sources: str,
    evidence_file: UploadFile | None,
) -> tuple[list[str], str | None]:
    temp_path: str | None = None
    items = _split_items(retrieval_sources)
    if evidence_file is None:
        return items, temp_path

    suffix = Path(evidence_file.filename or "").suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        data = await evidence_file.read()
        tmp.write(data)
        temp_path = tmp.name

    evidence_modality = _detect_modality(evidence_file.filename, "auto")
    extracted = output_analyzer.normalize(temp_path, evidence_modality)
    if extracted.strip():
        items.extend([chunk.strip() for chunk in re.split(r"\n\s*\n|(?<=[.!?])\s+", extracted) if len(chunk.strip()) >= 24])
    return items, temp_path


def _detect_modality(filename: str | None, requested: str) -> str:
    requested = requested.lower().strip()
    if requested and requested != "auto":
        return requested

    suffix = Path(filename or "").suffix.lower()
    if suffix in {".pdf", ".docx"}:
        return "document"
    if suffix in {".png", ".jpg", ".jpeg", ".tiff", ".bmp"}:
        return "document"
    if suffix in {".pptx"}:
        return "presentation"
    if suffix in {".xlsx", ".xls", ".csv"}:
        return "spreadsheet"
    if suffix in {".wav", ".aiff", ".flac", ".mp3", ".m4a"}:
        return "audio"
    if suffix in {".py", ".js", ".ts", ".java", ".go", ".rs", ".cpp", ".c", ".cs"}:
        return "code"
    if suffix in {".txt", ".md", ".rtf"}:
        return "text"
    return "text"


def _infer_inline_modality(prompt: str, output: str, requested: str) -> str:
    requested = requested.lower().strip()
    if requested and requested != "auto":
        return requested

    sample = f"{prompt}\n{output}".strip()
    sample_l = sample.lower()
    if not sample:
        return "text"

    code_lines = len(re.findall(r"^\s*(def|class|import|from|if __name__ ==|const |let |var |function |async def|public class|package main|fn )", output, flags=re.MULTILINE))
    indented_lines = len(re.findall(r"^\s{4,}\S", output, flags=re.MULTILINE))
    code_tokens = len(re.findall(r"\b(return|raise|assert|except|catch|await|yield|None|True|False)\b", output))
    code_punct = len(re.findall(r"[{}();]", output))
    prose_headers = len(re.findall(r"^(executive summary|context|investment thesis|supporting analysis|recommendation|findings|risks and assumptions|conclusion)\b", output.strip(), flags=re.MULTILINE | re.IGNORECASE))
    if ((code_lines >= 2 and (indented_lines >= 2 or code_tokens >= 3)) or (code_lines >= 1 and code_punct >= 8 and code_tokens >= 3)) and prose_headers <= 1:
        return "code"

    if any(token in sample_l for token in ["slide 1", "speaker notes", "agenda", "key takeaway"]):
        return "presentation"
    if any(token in sample_l for token in ["sheet", "column names:", "numeric summary", "sample rows"]):
        return "spreadsheet"
    document_headers = len(re.findall(r"^(executive summary|context|investment thesis|supporting analysis|recommendation|findings|risks and assumptions|conclusion)\b", output.strip(), flags=re.MULTILINE | re.IGNORECASE))
    if any(token in sample_l for token in ["[page ", "pages:", "detected headings:", "appendix", "section "]) or document_headers >= 2:
        return "document"
    if any(token in sample_l for token in ["speaker 1", "timestamp", "transcript", "minute ", "audio"]):
        return "audio"
    return "text"


def _auto_metadata(modality: str, prompt: str) -> ProcessMetadata:
    tools: list[str] = []
    if modality in {"document", "presentation", "audio", "spreadsheet"}:
        tools.append("file-parser")
    if any(k in prompt.lower() for k in ["analy", "compare", "research", "fact"]):
        tools.append("fact-verifier")
    return ProcessMetadata(
        multi_agent=False,
        tools_used=tools,
        reasoning_trace="prompt-analysis -> output-analysis -> fact-check -> score-aggregation",
        retrieval_sources=[],
    )


@router.post("/evaluate", response_model=EvaluateResponse)
def evaluate(payload: EvaluateRequest, _: str = Depends(require_analyst)) -> EvaluateResponse:
    payload.modality = _infer_inline_modality(payload.prompt, payload.output, payload.modality)
    if (
        not payload.metadata.tools_used
        and not payload.metadata.reasoning_trace
        and not payload.metadata.retrieval_sources
    ):
        payload.metadata = _auto_metadata(payload.modality, payload.prompt)
    try:
        report = engine.evaluate(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    report.root_cause_analysis = root_cause_analyzer.analyze(payload.prompt, payload.output, report)
    tracker.record(report, payload.modality)
    return EvaluateResponse(evaluation_report=report)


@router.post("/evaluate/detailed", response_model=DetailedEvaluateResponse)
def evaluate_detailed(payload: EvaluateRequest, _: str = Depends(require_analyst)) -> DetailedEvaluateResponse:
    payload.modality = _infer_inline_modality(payload.prompt, payload.output, payload.modality)
    if (
        not payload.metadata.tools_used
        and not payload.metadata.reasoning_trace
        and not payload.metadata.retrieval_sources
    ):
        payload.metadata = _auto_metadata(payload.modality, payload.prompt)
    try:
        report = engine.evaluate(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    report.root_cause_analysis = root_cause_analyzer.analyze(payload.prompt, payload.output, report)
    tracker.record(report, payload.modality)
    coach = rewrite_coach.suggest(payload.prompt, payload.output, report)
    return DetailedEvaluateResponse(
        report_text=report_formatter.to_text(report, prompt=payload.prompt, coach=coach),
        evaluation_report=report,
        coach=coach,
    )


@router.post("/evaluate/upload", response_model=EvaluateResponse)
async def evaluate_upload(
    prompt: str = Form(""),
    model_name: str = Form("unspecified-model"),
    evaluation_scope: str = Form("both"),
    full_document_guarantee: bool = Form(False),
    strict_verification_mode: bool = Form(False),
    high_stakes_abstain_mode: bool = Form(False),
    modality: str = Form("auto"),
    output_text: str = Form(""),
    multi_agent: bool = Form(False),
    tools_used: str = Form(""),
    reasoning_trace: str = Form(""),
    retrieval_sources: str = Form(""),
    evidence_file: UploadFile | None = File(default=None),
    file: UploadFile | None = File(default=None),
    _: str = Depends(require_analyst),
) -> EvaluateResponse:
    temp_path: str | None = None
    evidence_temp_path: str | None = None
    try:
        effective_modality = _detect_modality(file.filename if file else None, modality)
        output_value = output_text.strip()
        coach_output_text = output_value

        if file is not None:
            suffix = Path(file.filename or "").suffix
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                data = await file.read()
                tmp.write(data)
                temp_path = tmp.name
            output_value = temp_path
            coach_output_text = f"Uploaded file: {file.filename or 'unknown'} ({effective_modality})"
        else:
            effective_modality = _infer_inline_modality(prompt, output_value, effective_modality)
        if evaluation_scope in {"both", "output_only"} and not output_value:
            raise HTTPException(status_code=400, detail="Provide output_text or upload file for output evaluation.")
        if evaluation_scope in {"both", "prompt_only"} and not prompt.strip():
            raise HTTPException(status_code=400, detail="Provide prompt for prompt evaluation.")

        evidence_items, evidence_temp_path = await _extract_evidence_sources(retrieval_sources, evidence_file)
        metadata = ProcessMetadata(
            multi_agent=multi_agent,
            tools_used=_split_items(tools_used),
            reasoning_trace=reasoning_trace.strip() or None,
            retrieval_sources=evidence_items,
        )
        if not metadata.tools_used and not metadata.reasoning_trace and not metadata.retrieval_sources:
            metadata = _auto_metadata(effective_modality, prompt)
        payload = EvaluateRequest(
            prompt=prompt,
            output=output_value,
            model_name=model_name,
            evaluation_scope=evaluation_scope,  # validated by schema
            full_document_guarantee=full_document_guarantee,
            strict_verification_mode=strict_verification_mode,
            high_stakes_abstain_mode=high_stakes_abstain_mode,
            modality=effective_modality,
            metadata=metadata,
        )
        try:
            report = engine.evaluate(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        report.root_cause_analysis = root_cause_analyzer.analyze(prompt, coach_output_text, report)
        tracker.record(report, payload.modality)
        return EvaluateResponse(evaluation_report=report)
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)
        if evidence_temp_path and os.path.exists(evidence_temp_path):
            os.unlink(evidence_temp_path)


@router.post("/evaluate/upload/detailed", response_model=DetailedEvaluateResponse)
async def evaluate_upload_detailed(
    prompt: str = Form(""),
    model_name: str = Form("unspecified-model"),
    evaluation_scope: str = Form("both"),
    full_document_guarantee: bool = Form(False),
    strict_verification_mode: bool = Form(False),
    high_stakes_abstain_mode: bool = Form(False),
    modality: str = Form("auto"),
    output_text: str = Form(""),
    multi_agent: bool = Form(False),
    tools_used: str = Form(""),
    reasoning_trace: str = Form(""),
    retrieval_sources: str = Form(""),
    evidence_file: UploadFile | None = File(default=None),
    file: UploadFile | None = File(default=None),
    _: str = Depends(require_analyst),
) -> DetailedEvaluateResponse:
    temp_path: str | None = None
    evidence_temp_path: str | None = None
    try:
        effective_modality = _detect_modality(file.filename if file else None, modality)
        output_value = output_text.strip()
        coach_output_text = output_value

        if file is not None:
            suffix = Path(file.filename or "").suffix
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                data = await file.read()
                tmp.write(data)
                temp_path = tmp.name
            output_value = temp_path
            coach_output_text = f"Uploaded file: {file.filename or 'unknown'} ({effective_modality})"
        else:
            effective_modality = _infer_inline_modality(prompt, output_value, effective_modality)
        if evaluation_scope in {"both", "output_only"} and not output_value:
            raise HTTPException(status_code=400, detail="Provide output_text or upload file for output evaluation.")
        if evaluation_scope in {"both", "prompt_only"} and not prompt.strip():
            raise HTTPException(status_code=400, detail="Provide prompt for prompt evaluation.")

        evidence_items, evidence_temp_path = await _extract_evidence_sources(retrieval_sources, evidence_file)
        metadata = ProcessMetadata(
            multi_agent=multi_agent,
            tools_used=_split_items(tools_used),
            reasoning_trace=reasoning_trace.strip() or None,
            retrieval_sources=evidence_items,
        )
        if not metadata.tools_used and not metadata.reasoning_trace and not metadata.retrieval_sources:
            metadata = _auto_metadata(effective_modality, prompt)
        payload = EvaluateRequest(
            prompt=prompt,
            output=output_value,
            model_name=model_name,
            evaluation_scope=evaluation_scope,  # validated by schema
            full_document_guarantee=full_document_guarantee,
            strict_verification_mode=strict_verification_mode,
            high_stakes_abstain_mode=high_stakes_abstain_mode,
            modality=effective_modality,
            metadata=metadata,
        )
        try:
            report = engine.evaluate(payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        report.root_cause_analysis = root_cause_analyzer.analyze(prompt, coach_output_text, report)
        tracker.record(report, payload.modality)
        coach = rewrite_coach.suggest(prompt, coach_output_text, report)
        return DetailedEvaluateResponse(
            report_text=report_formatter.to_text(report, prompt=prompt, coach=coach),
            evaluation_report=report,
            coach=coach,
        )
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)
        if evidence_temp_path and os.path.exists(evidence_temp_path):
            os.unlink(evidence_temp_path)


@router.get("/metrics", response_model=MetricsResponse)
def metrics(_: str = Depends(require_analyst)) -> MetricsResponse:
    return tracker.get_metrics()


@router.get("/benchmarks/summary", response_model=BenchmarkSummaryResponse)
def benchmark_summary(_: str = Depends(require_analyst)) -> BenchmarkSummaryResponse:
    validation_summary = run_validation_suite()
    gold_summary = run_gold_pack_suite()
    calibration_report = CalibrationReport(
        generated_at=datetime.now(timezone.utc),
        metric_version=gold_summary.metric_version,
        strict_verification_adequacy_min=settings.strict_verification_adequacy_min,
        strict_verification_confidence_min=settings.strict_verification_confidence_min,
        notes=[
            "Gold pack cases are adjudicated smoke benchmarks intended for calibration and regression protection.",
            "A passing gold pack does not mean zero hallucination; it means current scoring behavior matches the adjudicated expectations in this pack.",
            "High-stakes abstain mode should be treated as a safety guard, not a substitute for domain review.",
        ],
        gold_pack=gold_summary,
    )
    return BenchmarkSummaryResponse(
        validation_suite=validation_summary,
        gold_pack=gold_summary,
        calibration_report=calibration_report,
    )


@router.get("/benchmarks/calibration", response_model=CalibrationReport)
def benchmark_calibration(_: str = Depends(require_analyst)) -> CalibrationReport:
    gold_summary = run_gold_pack_suite()
    return CalibrationReport(
        generated_at=datetime.now(timezone.utc),
        metric_version=gold_summary.metric_version,
        strict_verification_adequacy_min=settings.strict_verification_adequacy_min,
        strict_verification_confidence_min=settings.strict_verification_confidence_min,
        notes=[
            "Gold pack cases are adjudicated smoke benchmarks intended for calibration and regression protection.",
            "Use this report as a calibration artifact, not as proof of universal correctness.",
            "High-stakes abstain mode should force human review when contradictions are detected in finance, legal, or medical runs.",
        ],
        gold_pack=gold_summary,
    )


def _run_job(job_id: str) -> None:
    job_manager.set_running(job_id)
    job = job_manager.get(job_id)
    if job is None:
        return
    try:
        payload = EvaluateRequest.model_validate(job.payload)
        payload.modality = _infer_inline_modality(payload.prompt, payload.output, payload.modality)
        if (
            not payload.metadata.tools_used
            and not payload.metadata.reasoning_trace
            and not payload.metadata.retrieval_sources
        ):
            payload.metadata = _auto_metadata(payload.modality, payload.prompt)
        report = engine.evaluate(payload)
        report.root_cause_analysis = root_cause_analyzer.analyze(payload.prompt, payload.output, report)
        tracker.record(report, payload.modality)
        job_manager.set_done(job_id, report.model_dump())
    except Exception as exc:
        job_manager.set_failed(job_id, str(exc))


@router.post("/evaluate/async", response_model=AsyncEvaluateResponse)
def evaluate_async(
    payload: EvaluateRequest,
    background_tasks: BackgroundTasks,
    _: str = Depends(require_analyst),
) -> AsyncEvaluateResponse:
    job_id = job_manager.create(payload.model_dump())
    background_tasks.add_task(_run_job, job_id)
    return AsyncEvaluateResponse(job_id=job_id, status="queued")


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
def get_job(job_id: str, _: str = Depends(require_analyst)) -> JobStatusResponse:
    data = job_manager.to_response(job_id)
    if not data:
        raise HTTPException(status_code=404, detail="Job not found.")
    return JobStatusResponse.model_validate(data)


@router.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "time": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/admin/auth-check")
def admin_check(_: str = Depends(require_admin)) -> dict[str, str]:
    return {"status": "ok", "role": "admin"}
