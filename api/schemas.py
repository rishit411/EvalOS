from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ProcessMetadata(BaseModel):
    multi_agent: bool = False
    tools_used: list[str] = Field(default_factory=list)
    reasoning_trace: str | None = None
    retrieval_sources: list[str] = Field(default_factory=list)


class EvaluateRequest(BaseModel):
    prompt: str = ""
    output: str = ""
    model_name: str = "unspecified-model"
    evaluation_scope: Literal["both", "prompt_only", "output_only"] = "both"
    modality: str = "text"
    full_document_guarantee: bool = False
    strict_verification_mode: bool = False
    high_stakes_abstain_mode: bool = False
    metadata: ProcessMetadata = Field(default_factory=ProcessMetadata)


class PromptEvaluation(BaseModel):
    clarity: float
    specificity: float
    completeness: float
    ambiguity: float
    complexity: float
    intent: str
    quality_score: float
    difficulty_index: float


class OutputEvaluation(BaseModel):
    correctness: float
    reasoning_quality: float
    relevance: float
    completeness: float
    insight_depth: float
    structure_quality: float
    hallucination_risk: float
    safety_compliance: float


class ProcessEvaluation(BaseModel):
    tool_usage_accuracy: float
    agent_coordination: float
    data_retrieval_correctness: float
    reasoning_trace_consistency: float


class FactVerification(BaseModel):
    fact_accuracy_score: float
    unsupported_claims: list[str]
    evidence_coverage: float
    verifiable_claims: int = 0
    supported_claims: int = 0
    contradicted_claims: list[str] = Field(default_factory=list)
    contradicted_claims_count: int = 0
    evidence_adequacy_score: float = 0.0
    verification_confidence: float = 0.0
    evaluated: bool = True
    status: str | None = None
    claim_type_breakdown: dict[str, int] = Field(default_factory=dict)
    evidence_type_breakdown: dict[str, int] = Field(default_factory=dict)
    support_trace: list[dict[str, Any]] = Field(default_factory=list)


class RubricCriterionResult(BaseModel):
    criterion: str
    score: float
    evidence: str


class RubricEvaluation(BaseModel):
    method: str
    score: float
    criteria: list[RubricCriterionResult]


class AssertionResult(BaseModel):
    assertion: str
    passed: bool
    evidence: str


class AssertionEvaluation(BaseModel):
    method: str
    score: float
    passed_count: int
    total_count: int
    failed_assertions: list[str]
    assertions: list[AssertionResult]


class ReliabilityVector(BaseModel):
    correctness: float
    reasoning: float
    completeness: float
    depth: float
    relevance: float
    structure: float
    safety: float


class EvaluationDimension(BaseModel):
    key: str
    label: str
    score: float
    evidence: str
    source: str


class EvaluationProfile(BaseModel):
    profile_name: str
    modality: str
    explanation: str
    primary_dimensions: list[EvaluationDimension] = Field(default_factory=list)
    secondary_dimensions: list[EvaluationDimension] = Field(default_factory=list)


class RootCauseAnalysis(BaseModel):
    summary: str = ""
    prompt_root_causes: list[str] = Field(default_factory=list)
    output_root_causes: list[str] = Field(default_factory=list)
    missed_requirements: list[str] = Field(default_factory=list)
    prompt_improvements: list[str] = Field(default_factory=list)
    output_improvements: list[str] = Field(default_factory=list)
    evidence_actions: list[str] = Field(default_factory=list)


class EvaluationReport(BaseModel):
    request_id: str
    created_at: datetime
    evaluation_scope: Literal["both", "prompt_only", "output_only"]
    prompt_evaluation: PromptEvaluation | None
    output_evaluation: OutputEvaluation | None
    process_evaluation: ProcessEvaluation | None
    fact_verification: FactVerification | None
    rubric_evaluation: RubricEvaluation | None
    assertion_evaluation: AssertionEvaluation | None
    reliability_vector: ReliabilityVector | None
    evaluation_profile: EvaluationProfile | None = None
    content_quality_score: float = 0.0
    verified_reliability_score: float = 0.0
    factual_verification_status: str | None = None
    overall_reliability_score: float
    abstained: bool = False
    abstain_reason: str | None = None
    selected_metrics: list[str]
    task_profile: dict[str, Any]
    findings: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    root_cause_analysis: RootCauseAnalysis | None = None
    methodology: dict[str, Any] = Field(default_factory=dict)
    calculation_trace: dict[str, Any] = Field(default_factory=dict)
    metric_version: str = "evalos-metrics-v1.9"
    score_uncertainty: dict[str, float] = Field(default_factory=dict)


class EvaluateResponse(BaseModel):
    evaluation_report: EvaluationReport


class DetailedEvaluateResponse(BaseModel):
    report_text: str
    evaluation_report: EvaluationReport
    coach: dict[str, Any] | None = None


class MetricsResponse(BaseModel):
    total_evaluations: int
    average_overall_score: float
    average_prompt_quality: float
    average_hallucination_risk: float
    modality_breakdown: dict[str, int]
    p50_overall_score: float = 0.0
    p90_overall_score: float = 0.0
    parse_confidence_avg: float = 0.0


class AsyncEvaluateResponse(BaseModel):
    job_id: str
    status: str


class JobStatusResponse(BaseModel):
    job_id: str
    status: str
    created_at: datetime
    completed_at: datetime | None = None
    error: str | None = None
    evaluation_report: EvaluationReport | None = None


class BenchmarkCaseResult(BaseModel):
    case_id: str
    description: str
    passed: bool
    errors: list[str] = Field(default_factory=list)
    overall_reliability_score: float | None = None
    content_quality_score: float | None = None
    verified_reliability_score: float | None = None
    fact_accuracy_score: float | None = None
    hallucination_risk: float | None = None
    profile_name: str | None = None
    domain: str | None = None
    modality: str | None = None
    abstained: bool = False
    abstain_reason: str | None = None


class BenchmarkSummary(BaseModel):
    suite_name: str
    generated_at: datetime
    passed: int
    total: int
    failed: int
    metric_version: str
    average_overall_score: float = 0.0
    average_content_quality: float = 0.0
    average_fact_accuracy: float = 0.0
    average_hallucination_risk: float = 0.0
    cases: list[BenchmarkCaseResult] = Field(default_factory=list)
    failures: list[str] = Field(default_factory=list)


class CalibrationReport(BaseModel):
    generated_at: datetime
    metric_version: str
    strict_verification_adequacy_min: float
    strict_verification_confidence_min: float
    notes: list[str] = Field(default_factory=list)
    gold_pack: BenchmarkSummary


class BenchmarkSummaryResponse(BaseModel):
    validation_suite: BenchmarkSummary
    gold_pack: BenchmarkSummary
    calibration_report: CalibrationReport
