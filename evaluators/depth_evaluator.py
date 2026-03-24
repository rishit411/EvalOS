from __future__ import annotations


class DepthEvaluator:
    def evaluate(self, output: str) -> float:
        words = output.split()
        if not words:
            return 0.0
        unique_ratio = len(set(w.lower() for w in words)) / len(words)
        paragraph_count = len([p for p in output.split("\n\n") if p.strip()])
        numeric_density = len([w for w in words if any(ch.isdigit() for ch in w)]) / max(1, len(words))
        section_count = len(
            [
                line for line in output.splitlines()
                if line.strip() and len(line.strip().split()) <= 8 and not line.strip().endswith(".")
            ]
        )
        score = 24 + min(34, len(words) * 0.12) + unique_ratio * 16 + min(12, paragraph_count * 1.4) + min(8, section_count * 1.2) + min(10, numeric_density * 160)
        return float(round(min(100.0, score), 2))
