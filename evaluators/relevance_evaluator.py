from __future__ import annotations

import re


class RelevanceEvaluator:
    def evaluate(self, prompt: str, output: str) -> float:
        stop = {"this", "that", "with", "from", "about", "your", "their", "have", "will", "would", "should", "could"}
        p_tokens = {t for t in re.findall(r"\w+", prompt.lower()) if len(t) > 3 and t not in stop}
        o_tokens = {t for t in re.findall(r"\w+", output.lower()) if len(t) > 3 and t not in stop}
        if not p_tokens:
            # Output-only runs: use topical coherence proxy instead of forcing 0.
            if not o_tokens:
                return 0.0
            freq = {}
            for tok in re.findall(r"\w+", output.lower()):
                if len(tok) <= 3 or tok in stop:
                    continue
                freq[tok] = freq.get(tok, 0) + 1
            dominant = sorted(freq.values(), reverse=True)[:10]
            dominance = (sum(dominant) / max(1, sum(freq.values()))) if freq else 0.0
            diversity = min(1.0, len(freq) / 120.0)
            score = (dominance * 45.0) + (diversity * 55.0)
            return float(round(min(90.0, max(35.0, score)), 2))

        overlap_ratio = len(p_tokens & o_tokens) / len(p_tokens)

        instruction_keywords = ["summary", "analysis", "risk", "recommendation", "table", "bullet", "driver", "scenario"]
        expected = [k for k in instruction_keywords if k in prompt.lower()]
        hit = sum(1 for k in expected if k in output.lower())
        instruction_coverage = (hit / len(expected)) if expected else 0.5

        score = (overlap_ratio * 70.0) + (instruction_coverage * 30.0)
        return float(round(min(100.0, max(0.0, score)), 2))
