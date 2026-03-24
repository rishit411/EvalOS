from __future__ import annotations

from collections import Counter

from api.schemas import MetricsResponse
from monitoring.evaluation_logger import EvaluationLogger


class MetricsTracker:
    def __init__(self, logger: EvaluationLogger) -> None:
        self.logger = logger
        self._modalities = Counter()

    def record(self, report, modality: str) -> None:
        self._modalities[modality] += 1

    def get_metrics(self) -> MetricsResponse:
        agg = self.logger.aggregate()
        return MetricsResponse(
            total_evaluations=agg.total,
            average_overall_score=agg.avg_overall,
            average_prompt_quality=agg.avg_prompt_quality,
            average_hallucination_risk=agg.avg_hallucination_risk,
            modality_breakdown=dict(self._modalities),
            p50_overall_score=agg.p50_overall,
            p90_overall_score=agg.p90_overall,
            parse_confidence_avg=agg.parse_confidence_avg,
        )
