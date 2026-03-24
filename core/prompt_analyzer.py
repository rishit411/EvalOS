from __future__ import annotations

from analysis.complexity_estimator import ComplexityEstimator
from analysis.prompt_quality_evaluator import PromptQualityEvaluator


class PromptAnalyzer:
    def __init__(self) -> None:
        self.quality = PromptQualityEvaluator()
        self.complexity = ComplexityEstimator()

    def analyze(self, prompt: str) -> dict[str, float | str]:
        q = self.quality.evaluate(prompt)
        complexity = self.complexity.estimate(prompt)

        quality_score = round((q["clarity"] + q["specificity"] + q["completeness"] + q["ambiguity"]) / 4, 2)
        difficulty_index = round((complexity * 0.6 + (100 - q["clarity"]) * 0.4), 2)

        return {
            "clarity": q["clarity"],
            "specificity": q["specificity"],
            "completeness": q["completeness"],
            "ambiguity": q["ambiguity"],
            "complexity": round(complexity, 2),
            "intent": q["intent"],
            "quality_score": quality_score,
            "difficulty_index": difficulty_index,
        }
