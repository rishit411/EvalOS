from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from sqlalchemy import JSON, Column, Float, Integer, String, create_engine, func
from sqlalchemy.orm import declarative_base, sessionmaker

from config import get_settings

try:
    import redis
except Exception:  # pragma: no cover
    redis = None

Base = declarative_base()


class EvaluationRecord(Base):
    __tablename__ = "evaluations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    request_id = Column(String(64), unique=True, index=True, nullable=False)
    created_at = Column(String(64), nullable=False)
    model_name = Column(String(128), nullable=False)
    modality = Column(String(32), nullable=False)
    overall_score = Column(Float, nullable=False)
    prompt_quality = Column(Float, nullable=False)
    hallucination_risk = Column(Float, nullable=False)
    report_json = Column(JSON, nullable=False)


@dataclass
class LoggerStats:
    total: int
    avg_overall: float
    avg_prompt_quality: float
    avg_hallucination_risk: float
    p50_overall: float
    p90_overall: float
    parse_confidence_avg: float


class EvaluationLogger:
    def __init__(self) -> None:
        settings = get_settings()
        self.engine = create_engine(settings.database_url, future=True)
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)

        self.redis_client = None
        self.cache: dict[str, str] = {}
        if redis is not None:
            try:
                self.redis_client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
                self.redis_client.ping()
            except Exception:
                self.redis_client = None

    def log_report(self, report: dict[str, Any], model_name: str, modality: str) -> None:
        prompt_quality = 0.0
        if isinstance(report.get("prompt_evaluation"), dict):
            prompt_quality = float(report["prompt_evaluation"].get("quality_score", 0.0))

        hallucination_risk = 0.0
        if isinstance(report.get("output_evaluation"), dict):
            hallucination_risk = float(report["output_evaluation"].get("hallucination_risk", 0.0))

        rec = EvaluationRecord(
            request_id=report["request_id"],
            created_at=report["created_at"],
            model_name=model_name,
            modality=modality,
            overall_score=report["overall_reliability_score"],
            prompt_quality=prompt_quality,
            hallucination_risk=hallucination_risk,
            report_json=report,
        )
        with self.SessionLocal() as db:
            db.add(rec)
            db.commit()

        payload = json.dumps(report)
        if self.redis_client is not None:
            self.redis_client.setex(f"eval:{report['request_id']}", 3600, payload)
        else:
            self.cache[report["request_id"]] = payload

    def aggregate(self) -> LoggerStats:
        with self.SessionLocal() as db:
            total = db.query(func.count(EvaluationRecord.id)).scalar() or 0
            avg_overall = db.query(func.avg(EvaluationRecord.overall_score)).scalar() or 0.0
            avg_prompt_quality = db.query(func.avg(EvaluationRecord.prompt_quality)).scalar() or 0.0
            avg_hall = db.query(func.avg(EvaluationRecord.hallucination_risk)).scalar() or 0.0
            scores = [float(v) for (v,) in db.query(EvaluationRecord.overall_score).all()]
            parse_confs: list[float] = []
            for (report_json,) in db.query(EvaluationRecord.report_json).all():
                if isinstance(report_json, dict):
                    parse_stats = report_json.get("calculation_trace", {}).get("parse_stats", {})
                    parse_val = parse_stats.get("parse_confidence")
                    if isinstance(parse_val, (int, float)):
                        parse_confs.append(float(parse_val))

        scores.sort()
        p50 = 0.0
        p90 = 0.0
        if scores:
            p50 = scores[min(len(scores) - 1, int(0.50 * (len(scores) - 1)))]
            p90 = scores[min(len(scores) - 1, int(0.90 * (len(scores) - 1)))]
        parse_avg = (sum(parse_confs) / len(parse_confs)) if parse_confs else 0.0

        return LoggerStats(
            total=int(total),
            avg_overall=round(float(avg_overall), 2),
            avg_prompt_quality=round(float(avg_prompt_quality), 2),
            avg_hallucination_risk=round(float(avg_hall), 2),
            p50_overall=round(float(p50), 2),
            p90_overall=round(float(p90), 2),
            parse_confidence_avg=round(float(parse_avg), 2),
        )
