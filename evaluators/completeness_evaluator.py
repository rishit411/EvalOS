from __future__ import annotations

import re


class CompletenessEvaluator:
    def evaluate(self, prompt: str, output: str) -> float:
        if not prompt.strip():
            output_len = len(output.split())
            # Output-only runs: reward adequate analytical length without prompt-ratio dependency.
            if output_len < 40:
                base = 32.0 + output_len * 0.6
            elif output_len < 180:
                base = 58.0 + (output_len - 40) * 0.18
            else:
                base = 84.0
            section_hits = len(re.findall(r"\b(summary|analysis|risk|recommendation|conclusion|finding)\b", output.lower()))
            base += min(10.0, section_hits * 2.0)
            return float(round(min(100.0, max(0.0, base)), 2))

        prompt_len = max(1, len(prompt.split()))
        output_len = len(output.split())
        ratio = output_len / prompt_len

        if ratio < 0.4:
            score = 20.0 + 35.0 * ratio
        elif ratio < 1.4:
            score = 38.0 + (ratio - 0.4) * 35.0
        elif ratio < 2.2:
            score = 72.0 + (ratio - 1.4) * 15.0
        else:
            score = 82.0

        required_headers = len(re.findall(r"\b(summary|analysis|risk|recommendation|driver|conclusion)\b", prompt.lower()))
        output_headers = len(re.findall(r"\b(summary|analysis|risk|recommendation|driver|conclusion)\b", output.lower()))
        if required_headers > 0:
            score += min(12.0, (output_headers / required_headers) * 12.0)

        if output_len < 25:
            score -= 12.0
        return float(round(min(100.0, max(0.0, score)), 2))
