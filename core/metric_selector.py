from __future__ import annotations

from analysis.task_classifier import TaskProfile


class MetricSelector:
    BASE_METRICS = {
        "text": [
            "argument_quality",
            "evidence_discipline",
            "coverage",
            "structural_clarity",
            "fact_verification",
            "safety_compliance",
        ],
        "agent": [
            "argument_quality",
            "evidence_discipline",
            "coverage",
            "structural_clarity",
            "fact_verification",
            "safety_compliance",
        ],
        "document": [
            "section_coherence",
            "traceability",
            "decision_readiness",
            "grounding_strength",
            "page_coverage",
        ],
        "presentation": [
            "narrative_flow",
            "audience_readiness",
            "information_hierarchy",
            "slide_evidence_density",
            "slide_coverage",
        ],
        "spreadsheet": [
            "data_integrity",
            "formula_grounding",
            "assumption_transparency",
            "decision_utility",
            "tabular_clarity",
        ],
        "code": [
            "execution_correctness",
            "reliability_safeguards",
            "maintainability",
            "implementation_coverage",
            "syntax_validity",
        ],
        "audio": [
            "transcript_fidelity",
            "attribution_coverage",
            "claim_grounding",
            "review_utility",
            "transcript_usability",
        ],
    }

    def select(self, profile: TaskProfile) -> list[str]:
        metrics = list(self.BASE_METRICS.get(profile.output_modality, self.BASE_METRICS["text"]))
        if profile.task_type in {"analysis", "research"}:
            metrics.extend(["reasoning_quality", "fact_verification"])
        if profile.task_type == "summarization":
            metrics.extend(["coverage_fidelity", "concision_quality"])
        if profile.task_type == "creative_writing":
            metrics.extend(["originality_voice", "narrative_consistency"])
        if profile.task_type == "coding":
            metrics.extend(["runtime_or_syntax_verification", "code_quality"])
        if profile.risk_level in {"medium", "high"}:
            metrics.append("risk_sensitive_review")
        return sorted(set(metrics))
