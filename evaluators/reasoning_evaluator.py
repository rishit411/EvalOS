from __future__ import annotations


class ReasoningEvaluator:
    def evaluate(self, output: str, unsupported_claim_count: int = 0) -> float:
        lower = output.lower()
        causal_markers = ["because", "therefore", "however", "thus", "as a result", "consequently", "driven by"]
        contrast_markers = ["however", "but", "although", "while", "yet", "in contrast"]
        tradeoff_markers = ["trade-off", "tradeoff", "upside", "downside", "risk", "mitigation", "assumption"]
        evidence_markers = ["according to", "the evidence", "the analysis", "benchmark", "data", "report"]
        weak_markers = ["amazing", "super high", "obviously", "no risk", "forever", "guaranteed"]
        contradiction_pairs = [("no risk", "risk"), ("always", "however"), ("definitely", "uncertain")]

        causal_hit = sum(marker in lower for marker in causal_markers)
        contrast_hit = sum(marker in lower for marker in contrast_markers)
        tradeoff_hit = sum(marker in lower for marker in tradeoff_markers)
        evidence_hit = sum(marker in lower for marker in evidence_markers)
        weak_hit = sum(marker in lower for marker in weak_markers)
        structure_hit = len([line for line in output.splitlines() if line.strip() and len(line.split()) <= 8])
        contradiction_hit = sum(1 for a, b in contradiction_pairs if a in lower and b in lower)
        paragraph_count = len([p for p in output.split("\n\n") if p.strip()])

        length_bonus = min(16, len(output.split()) * 0.08)
        score = 26 + causal_hit * 6 + contrast_hit * 4 + tradeoff_hit * 4 + evidence_hit * 3 + min(12, structure_hit * 1.2) + min(10, paragraph_count * 1.5) + length_bonus
        score -= min(20, weak_hit * 6)
        score -= min(16, unsupported_claim_count * 3.5)
        score -= contradiction_hit * 8
        return float(round(min(100.0, score), 2))
