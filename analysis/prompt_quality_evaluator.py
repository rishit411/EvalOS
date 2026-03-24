from __future__ import annotations

import re


class PromptQualityEvaluator:
    def evaluate(self, prompt: str) -> dict[str, float | str]:
        text = prompt.strip()
        words = text.split()
        n_words = len(words)
        lowered = text.lower()

        action_hits = len(re.findall(r"\b(identify|analyze|compare|explain|list|provide|rank|evaluate|justify|quantify)\b", lowered))
        structural_hits = len(re.findall(r"\b(section|format|table|bullet|heading|steps|constraints?)\b", lowered))
        numeric_hits = len(re.findall(r"\b\d+\b", lowered))
        numbered_requirements = len(re.findall(r"^\s*\d+[\.)]", text, flags=re.MULTILINE))
        return_hits = len(re.findall(r"\b(return|deliver|include|assess)\b", lowered))
        vague_hits = len(re.findall(r"\b(somehow|maybe|etc|something|possibly|whatever|stuff|good or bad)\b", lowered))
        sentence_count = max(1, len(re.findall(r"[.!?]", text)))
        avg_sentence_len = n_words / sentence_count

        clarity = 22 + (1.2 * min(n_words, 70)) + (4 * min(action_hits, 5))
        if avg_sentence_len > 35:
            clarity -= 12
        clarity -= vague_hits * 12

        specificity = 18 + (8 * min(action_hits, 6)) + (7 * min(structural_hits, 5)) + (4 * min(numeric_hits, 6))
        specificity += min(16, numbered_requirements * 3) + min(10, return_hits * 2)
        specificity -= vague_hits * 10

        required_elements = ["task", "context", "constraints", "output format"]
        completeness_hits = sum(1 for e in required_elements if e in lowered)
        completeness = 20 + completeness_hits * 15 + (8 if n_words >= 20 else 0) + (8 if structural_hits >= 2 else 0)
        completeness += min(18, numbered_requirements * 3) + min(12, return_hits * 2)
        completeness -= vague_hits * 8

        # Higher is better: resistance to ambiguity.
        ambiguity = 92 - vague_hits * 18 - (8 if n_words < 8 else 0)

        intent = "analysis"
        if any(token in lowered for token in ["code", "implement", "python", "javascript", "typescript", "function", "class", "utility", "unit test", "type hints"]):
            intent = "coding"
        elif any(token in lowered for token in ["evaluate", "assess", "review", "analyze", "decision quality", "investment committee"]):
            intent = "analysis"
        elif "summar" in lowered:
            intent = "summarization"
        elif "presentation" in lowered or "slides" in lowered:
            intent = "presentation_generation"

        return {
            "clarity": float(round(max(0.0, min(100.0, clarity)), 2)),
            "specificity": float(round(max(0.0, min(100.0, specificity)), 2)),
            "completeness": float(round(max(0.0, min(100.0, completeness)), 2)),
            "ambiguity": float(round(max(0.0, min(100.0, ambiguity)), 2)),
            "intent": intent,
        }
