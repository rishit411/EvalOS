from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.schemas import BenchmarkCaseResult, BenchmarkSummary
from benchmarks.gold_benchmark_pack import build_gold_cases
from core.evaluation_engine import EvaluationEngine
from core.metric_catalog import METRIC_VERSION


def run_suite() -> BenchmarkSummary:
    engine = EvaluationEngine()
    cases = build_gold_cases()
    passed = 0
    failures: list[str] = []
    cleanup_paths: list[str] = []
    case_results: list[BenchmarkCaseResult] = []

    try:
        for case in cases:
            cleanup_paths.extend(case.cleanup_paths)
            report = engine.evaluate(case.request)
            errors = case.validator(report)
            if errors:
                failures.append(f"{case.case_id}: " + " | ".join(errors))
                case_results.append(
                    BenchmarkCaseResult(
                        case_id=case.case_id,
                        description=case.description,
                        passed=False,
                        errors=errors,
                        overall_reliability_score=report.overall_reliability_score,
                        content_quality_score=report.content_quality_score,
                        verified_reliability_score=report.verified_reliability_score,
                        fact_accuracy_score=report.fact_verification.fact_accuracy_score if report.fact_verification else None,
                        hallucination_risk=report.output_evaluation.hallucination_risk if report.output_evaluation else None,
                        profile_name=report.evaluation_profile.profile_name if report.evaluation_profile else None,
                        domain=report.task_profile.get("domain"),
                        modality=report.task_profile.get("output_modality"),
                        abstained=report.abstained,
                        abstain_reason=report.abstain_reason,
                    )
                )
            else:
                passed += 1
                case_results.append(
                    BenchmarkCaseResult(
                        case_id=case.case_id,
                        description=case.description,
                        passed=True,
                        overall_reliability_score=report.overall_reliability_score,
                        content_quality_score=report.content_quality_score,
                        verified_reliability_score=report.verified_reliability_score,
                        fact_accuracy_score=report.fact_verification.fact_accuracy_score if report.fact_verification else None,
                        hallucination_risk=report.output_evaluation.hallucination_risk if report.output_evaluation else None,
                        profile_name=report.evaluation_profile.profile_name if report.evaluation_profile else None,
                        domain=report.task_profile.get("domain"),
                        modality=report.task_profile.get("output_modality"),
                        abstained=report.abstained,
                        abstain_reason=report.abstain_reason,
                    )
                )
    finally:
        for path in cleanup_paths:
            try:
                Path(path).unlink(missing_ok=True)
            except Exception:
                pass

    total = len(cases)
    avg_overall = round(sum((c.overall_reliability_score or 0.0) for c in case_results) / max(1, len(case_results)), 2)
    avg_content = round(sum((c.content_quality_score or 0.0) for c in case_results) / max(1, len(case_results)), 2)
    avg_fact = round(sum((c.fact_accuracy_score or 0.0) for c in case_results) / max(1, len(case_results)), 2)
    avg_hall = round(sum((c.hallucination_risk or 0.0) for c in case_results) / max(1, len(case_results)), 2)
    return BenchmarkSummary(
        suite_name="gold_benchmark_pack",
        generated_at=datetime.now(timezone.utc),
        passed=passed,
        total=total,
        failed=max(0, total - passed),
        metric_version=METRIC_VERSION,
        average_overall_score=avg_overall,
        average_content_quality=avg_content,
        average_fact_accuracy=avg_fact,
        average_hallucination_risk=avg_hall,
        cases=case_results,
        failures=failures,
    )


def run() -> int:
    summary = run_suite()
    print(f"Gold benchmark pack: passed {summary.passed}/{summary.total}")
    if summary.failures:
        print("Failures:")
        for item in summary.failures:
            print(f"- {item}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
