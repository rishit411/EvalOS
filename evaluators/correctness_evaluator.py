from __future__ import annotations

import re


class CorrectnessEvaluator:
    def evaluate(
        self,
        prompt: str,
        output: str,
        fact_accuracy_score: float,
        unsupported_claim_count: int = 0,
        parse_confidence: float = 100.0,
        total_claims: int = 0,
    ) -> float:
        contradiction_patterns = [r"\b(always|never)\b", r"\b100%\b", r"\bno risk\b", r"\bforever\b"]
        hedge_patterns = [r"\bmaybe\b", r"\bprobably\b", r"\bseems\b", r"\betc\b", r"\bwhatever\b"]
        penalty = sum(6 for p in contradiction_patterns if re.search(p, output.lower()))
        penalty += sum(3 for p in hedge_patterns if re.search(p, output.lower()))
        # If parsing confidence is low or claim volume is tiny, avoid over-penalizing unsupported counts.
        support_penalty_scale = 1.0
        if parse_confidence < 70:
            support_penalty_scale = 0.6
        if total_claims < 4:
            support_penalty_scale = min(support_penalty_scale, 0.5)
        penalty += min(30, unsupported_claim_count * 8 * support_penalty_scale)

        base = 0.7 * fact_accuracy_score + 25.0
        if "cannot" in output.lower() and "analyze" in prompt.lower():
            penalty += 10
        score = min(100.0, max(0.0, base - penalty))
        # Guardrail: low parser confidence should not force correctness to near-zero by itself.
        if parse_confidence < 60 and score < 20:
            score = 20.0
        return float(round(score, 2))
