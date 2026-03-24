from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.schemas import EvaluateRequest
from core.evaluation_engine import EvaluationEngine


def run(file_path: str) -> int:
    engine = EvaluationEngine()
    path = Path(file_path)
    if not path.exists():
        print(f"Benchmark file not found: {file_path}")
        return 1

    total = 0
    passed = 0
    failures: list[str] = []

    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        total += 1
        row = json.loads(line)
        req = EvaluateRequest(
            prompt=row.get("prompt", ""),
            output=row.get("output", ""),
            model_name="benchmark-runner",
            evaluation_scope=row.get("scope", "both"),
            modality=row.get("modality", "text"),
        )
        report = engine.evaluate(req)
        min_overall = float(row.get("min_overall", 0))
        max_hall = float(row.get("max_hallucination_risk", 100))
        hall = report.output_evaluation.hallucination_risk if report.output_evaluation else 0.0
        ok = report.overall_reliability_score >= min_overall and hall <= max_hall
        if ok:
            passed += 1
        else:
            failures.append(
                f"{row.get('id','unknown')}: overall={report.overall_reliability_score} (min {min_overall}), hall={hall} (max {max_hall})"
            )

    print(f"Benchmark: passed {passed}/{total}")
    if failures:
        print("Failures:")
        for item in failures:
            print(f"- {item}")
        return 2
    return 0


if __name__ == "__main__":
    import sys

    default = "benchmarks/sample_goldens.jsonl"
    fp = sys.argv[1] if len(sys.argv) > 1 else default
    raise SystemExit(run(fp))
