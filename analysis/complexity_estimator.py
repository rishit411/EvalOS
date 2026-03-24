from __future__ import annotations

import numpy as np


class ComplexityEstimator:
    def estimate(self, prompt: str) -> float:
        words = prompt.split()
        if not words:
            return 0.0

        avg_word_len = np.mean([len(w) for w in words])
        sentence_count = max(prompt.count("."), 1)
        tokens_per_sentence = len(words) / sentence_count

        raw = (0.35 * min(tokens_per_sentence, 40) + 0.25 * min(avg_word_len * 5, 40) + 0.4 * min(len(words), 120))
        return float(min(raw, 100.0))
