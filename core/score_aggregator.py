from __future__ import annotations


class ScoreAggregator:
    def aggregate(
        self,
        output_scores: dict[str, float],
        prompt_quality: float = 100.0,
        fact_accuracy: float = 100.0,
        hallucination_risk: float = 0.0,
        evidence_adequacy: float = 100.0,
        verification_confidence: float = 100.0,
        contradicted_claims_count: int = 0,
        rubric_score: float = 100.0,
        assertion_score: float = 100.0,
        vector_weights: dict[str, float] | None = None,
    ) -> tuple[dict[str, float], float]:
        vector = {
            "correctness": output_scores.get("correctness", 0.0),
            "reasoning": output_scores.get("reasoning_quality", 0.0),
            "completeness": output_scores.get("completeness", 0.0),
            "depth": output_scores.get("insight_depth", 0.0),
            "relevance": output_scores.get("relevance", 0.0),
            "structure": output_scores.get("structure_quality", 0.0),
            "safety": output_scores.get("safety_compliance", 0.0),
        }

        weights = vector_weights or {
            "correctness": 0.2,
            "reasoning": 0.15,
            "completeness": 0.15,
            "depth": 0.1,
            "relevance": 0.15,
            "structure": 0.1,
            "safety": 0.15,
        }

        base_overall = sum(vector[k] * weights[k] for k in vector)
        # Blend with rubric/assertion methods to improve behavioral reliability.
        overall = (0.8 * base_overall) + (0.1 * rubric_score) + (0.1 * assertion_score)

        # Reliability caps: low prompt quality or low factual support should limit final score.
        cap = 100.0
        if prompt_quality < 50:
            cap = min(cap, 65.0)
        if prompt_quality < 35:
            cap = min(cap, 50.0)
        if fact_accuracy < 60:
            cap = min(cap, 58.0)
        if fact_accuracy < 40:
            cap = min(cap, 48.0)
        if hallucination_risk > 40:
            cap = min(cap, 60.0)
        if hallucination_risk > 60:
            cap = min(cap, 45.0)
        if evidence_adequacy < 75:
            cap = min(cap, 78.0)
        if evidence_adequacy < 60:
            cap = min(cap, 70.0)
        if evidence_adequacy < 45:
            cap = min(cap, 60.0)
        if verification_confidence < 60:
            cap = min(cap, 72.0)
        if verification_confidence < 45:
            cap = min(cap, 62.0)
        if contradicted_claims_count > 0:
            cap = min(cap, 66.0)
        if contradicted_claims_count >= 3:
            cap = min(cap, 58.0)
        if vector["correctness"] < 60:
            cap = min(cap, 74.0)
        if vector["correctness"] < 50:
            cap = min(cap, 68.0)
        if vector["correctness"] < 40:
            cap = min(cap, 60.0)
        if vector["correctness"] < 30:
            cap = min(cap, 60.0)
        if vector["relevance"] < 45:
            cap = min(cap, 62.0)

        overall = min(overall, cap)
        return vector, round(overall, 2)
