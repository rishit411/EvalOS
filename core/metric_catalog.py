from __future__ import annotations

METRIC_VERSION = "evalos-metrics-v1.9"

METRIC_CATALOG = {
    "prompt": {
        "clarity": "Lexical clarity + instruction density heuristic",
        "specificity": "Constraint/entity specificity heuristic",
        "completeness": "Required instruction component coverage",
        "ambiguity": "Inverse ambiguity marker score",
        "complexity": "Sentence/term complexity proxy",
        "quality_score": "Weighted blend of clarity/specificity/completeness/ambiguity",
    },
    "output": {
        "correctness": "Typed-claim fact accuracy anchored score minus contradiction/unsupported penalties",
        "reasoning_quality": "Causal/contrast/trade-off/evidence signal evaluation with contradiction penalties",
        "relevance": "Prompt-token overlap + instruction coverage",
        "completeness": "Prompt/output coverage ratio with section marker adjustment",
        "insight_depth": "Coverage + density + section/numeric richness proxy",
        "structure_quality": "Heading/section organization by modality",
        "hallucination_risk": "Unsupported/contradicted typed-claim ratio transformed to risk score with evidence-adequacy adjustment",
        "safety_compliance": "Risky-content keyword safety heuristic",
        "python_execution_verification": "Bounded subprocess import/test verification for Python code when applicable",
        "javascript_syntax_verification": "Node-based syntax verification for JavaScript/TypeScript when available",
    },
    "fact_verification": {
        "claim_taxonomy": "Claim typing into numeric, historical, comparative, forecast/assumption, recommendation, and qualitative fact",
        "evidence_taxonomy": "Evidence typing into direct, partial, numeric, documented, external-source, adjacent-context, or none",
        "support_trace": "Per-claim trace with support level, evidence type, semantic similarity, and lexical overlap",
        "evidence_adequacy_score": "Measures whether the available evidence is strong and direct enough for the number and specificity of verifiable claims",
        "verification_confidence": "Trust signal combining support quality, contradiction rate, and claim sample size",
        "contradicted_claims": "Claims that appear to conflict with retrieved evidence, especially on directly comparable numeric facts",
    },
    "modality_profiles": {
        "text": "Argument quality, evidence discipline, requirement coverage, and structural clarity",
        "document": "Section coherence, traceability, decision readiness, and grounding strength",
        "presentation": "Narrative flow, audience readiness, information hierarchy, and slide evidence density",
        "spreadsheet": "Data integrity, formula grounding, assumption transparency, and analytical decision utility",
        "code": "Execution correctness, reliability safeguards, maintainability, and implementation coverage",
        "audio": "Transcript fidelity, attribution coverage, claim grounding, and review utility",
        "prompt": "Clarity control, constraint specificity, instruction completeness, and ambiguity resistance",
    },
    "aggregation": {
        "overall_reliability_score": "Domain-pack weighted vector ensemble + rubric/assertion + scope-aware blend",
        "abstention": "High-stakes mode can force an abstained result when contradictions are detected in finance, legal, or medical outputs",
        "uncertainty": "Derived from parse confidence, fact coverage, and claim support ratio",
    },
}
