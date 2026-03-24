from __future__ import annotations


class HallucinationEvaluator:
    def evaluate(
        self,
        unsupported_claims: list[str],
        total_claims: int,
        contradicted_claims_count: int = 0,
        evidence_adequacy_score: float = 100.0,
    ) -> tuple[float, float]:
        if total_claims <= 0:
            # No verifiable claims: uncertain, but do not force a high hallucination score.
            return 20.0, 80.0
        weighted_issue_count = len(unsupported_claims) + (1.5 * max(0, contradicted_claims_count))
        ratio = weighted_issue_count / total_claims
        hallucination_probability = ratio * 100.0
        if evidence_adequacy_score < 70:
            hallucination_probability += (70.0 - evidence_adequacy_score) * 0.25
        hallucination_probability = float(round(min(100.0, hallucination_probability), 2))
        fact_accuracy = float(round(max(0.0, 100.0 - hallucination_probability), 2))
        return hallucination_probability, fact_accuracy
