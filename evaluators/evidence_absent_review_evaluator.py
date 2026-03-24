from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any


class EvidenceAbsentReviewEvaluator:
    _STOPWORDS = {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "into",
        "over",
        "under",
        "than",
        "then",
        "they",
        "their",
        "there",
        "which",
        "while",
        "where",
        "when",
        "were",
        "was",
        "are",
        "is",
        "has",
        "have",
        "had",
        "will",
        "would",
        "could",
        "should",
        "might",
        "about",
        "because",
        "through",
        "within",
        "across",
        "also",
        "only",
        "such",
        "these",
        "those",
        "being",
        "been",
        "into",
        "them",
        "it",
        "its",
        "our",
        "your",
        "his",
        "her",
        "not",
        "but",
        "can",
        "may",
        "more",
        "most",
        "very",
        "each",
        "per",
    }

    _ASSUMPTION_PATTERNS = [
        r"\bassumption\b",
        r"\bassume\b",
        r"\bmay\b",
        r"\bmight\b",
        r"\bcould\b",
        r"\blikely\b",
        r"\bunlikely\b",
        r"\bprojected\b",
        r"\bexpected\b",
        r"\bforecast\b",
        r"\buncertain\b",
        r"\buncertainty\b",
        r"\blimitation\b",
        r"\bgap\b",
        r"\bnot established by the evidence\b",
        r"\bnot supported by the evidence\b",
        r"\binference\s*:",
        r"\bassumption\s*:",
        r"\blimitation\s*:",
    ]

    _OVERCLAIM_PATTERNS = [
        r"\balways\b",
        r"\bnever\b",
        r"\bdefinitely\b",
        r"\bundoubtedly\b",
        r"\bproves\b",
        r"\bguarantees?\b",
        r"\bno doubt\b",
        r"\bcertainly\b",
        r"\bclearly\b",
        r"\bmust\b",
        r"\bfully\b",
    ]

    _TRACEABILITY_PATTERNS = [
        r"\bpage\b",
        r"\bsection\b",
        r"\bappendix\b",
        r"\btable\b",
        r"\bfigure\b",
        r"\bexhibit\b",
        r"\bchapter\b",
        r"\bheading\b",
        r"\bparagraph\b",
    ]

    def evaluate(
        self,
        text: str,
        *,
        modality: str,
        parse_stats: dict[str, Any] | None = None,
        typed_claims: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        parse_stats = parse_stats or {}
        details = parse_stats.get("modality_details", {}) or {}
        lower = text.lower()
        sentences = self._split_sentences(text)
        claim_counts = Counter((item or {}).get("claim_type", "unknown") for item in (typed_claims or []))

        numeric_claims = int(claim_counts.get("numeric_fact", 0))
        historical_claims = int(claim_counts.get("historical_fact", 0))
        qualitative_claims = int(claim_counts.get("qualitative_fact", 0))
        forecast_claims = int(claim_counts.get("forecast_or_assumption", 0))
        recommendation_claims = int(claim_counts.get("recommendation", 0))
        inference_claims = int(claim_counts.get("inference_or_assessment", 0))
        evidence_gap_claims = int(claim_counts.get("evidence_gap", 0))

        assumption_markers = self._count_patterns(lower, self._ASSUMPTION_PATTERNS)
        overclaim_markers = self._count_patterns(lower, self._OVERCLAIM_PATTERNS)
        traceability_markers = self._count_patterns(lower, self._TRACEABILITY_PATTERNS)
        explicit_labels = len(re.findall(r"^\s*(assumption|inference|limitation)\s*:", text, flags=re.IGNORECASE | re.MULTILINE))
        page_refs = int(details.get("page_refs", 0) or 0)
        section_markers = int(details.get("section_markers", 0) or 0)
        heading_count = int(details.get("heading_count", 0) or 0)
        parse_confidence = float(parse_stats.get("parse_confidence", 90.0) or 90.0)

        unsupported_precision = max(
            0,
            (numeric_claims * 2) + historical_claims - traceability_markers - explicit_labels - evidence_gap_claims,
        )
        internal_conflicts = self._numeric_anchor_conflicts(sentences)

        claim_discipline = 84.0
        claim_discipline -= unsupported_precision * 5.5
        claim_discipline -= overclaim_markers * 7.0
        claim_discipline += min(10.0, traceability_markers * 2.0)
        claim_discipline += min(8.0, explicit_labels * 3.0)

        soft_claims = forecast_claims + recommendation_claims + inference_claims
        if soft_claims > 0:
            softness_coverage = min(1.0, (assumption_markers + explicit_labels + evidence_gap_claims) / max(1, soft_claims))
            assumption_transparency = 35.0 + (softness_coverage * 50.0) + min(15.0, assumption_markers * 2.0)
        else:
            assumption_transparency = 66.0 + min(18.0, assumption_markers * 3.0) + min(6.0, explicit_labels * 2.0)
            if numeric_claims > 0 and assumption_markers == 0 and evidence_gap_claims == 0:
                assumption_transparency -= 10.0

        internal_consistency = 90.0 - (internal_conflicts * 24.0) - (max(0, overclaim_markers - 1) * 4.0)
        internal_consistency += min(6.0, parse_confidence * 0.05)

        hard_claims = numeric_claims + historical_claims + qualitative_claims
        epistemic_calibration = 80.0
        epistemic_calibration -= unsupported_precision * 4.5
        epistemic_calibration -= overclaim_markers * 8.0
        epistemic_calibration += min(12.0, assumption_markers * 2.5)
        epistemic_calibration += min(10.0, evidence_gap_claims * 4.0)
        if hard_claims > 0 and assumption_markers == 0 and evidence_gap_claims == 0:
            epistemic_calibration -= min(18.0, hard_claims * 1.8)

        internal_traceability = 32.0
        internal_traceability += min(22.0, heading_count * 4.0)
        internal_traceability += min(20.0, section_markers * 8.0)
        internal_traceability += min(18.0, (page_refs + traceability_markers) * 3.0)
        internal_traceability += min(10.0, parse_confidence * 0.08)

        review_readiness = self._avg(
            claim_discipline,
            assumption_transparency,
            internal_consistency,
            internal_traceability,
        )
        if modality in {"document", "text"}:
            review_readiness = self._avg(review_readiness, 58.0 + min(20.0, len(sentences) * 1.5))

        return {
            "claim_discipline": round(self._clamp(claim_discipline), 2),
            "assumption_transparency": round(self._clamp(assumption_transparency), 2),
            "internal_consistency": round(self._clamp(internal_consistency), 2),
            "epistemic_calibration": round(self._clamp(epistemic_calibration), 2),
            "internal_traceability": round(self._clamp(internal_traceability), 2),
            "review_readiness": round(self._clamp(review_readiness), 2),
            "unsupported_precision_count": unsupported_precision,
            "overclaim_markers": overclaim_markers,
            "assumption_markers": assumption_markers,
            "internal_conflict_markers": internal_conflicts,
        }

    def _count_patterns(self, lower: str, patterns: list[str]) -> int:
        return sum(len(re.findall(pattern, lower)) for pattern in patterns)

    def _split_sentences(self, text: str) -> list[str]:
        chunks = re.split(r"(?<=[.!?])\s+|\n+", text)
        return [chunk.strip() for chunk in chunks if chunk.strip()]

    def _numeric_anchor_conflicts(self, sentences: list[str]) -> int:
        grouped: dict[str, set[str]] = defaultdict(set)
        conflicts = 0
        for sentence in sentences:
            numbers = {n for n in re.findall(r"\b\d+(?:\.\d+)?%?|\$\d+(?:\.\d+)?", sentence)}
            if len(numbers) == 0:
                continue
            key = self._anchor_key(sentence)
            if not key:
                continue
            existing = grouped[key]
            if existing and numbers != existing:
                conflicts += 1
            grouped[key].update(numbers)
        return conflicts

    def _anchor_key(self, sentence: str) -> str:
        tokens = [
            token
            for token in re.findall(r"[A-Za-z][A-Za-z-]{2,}", sentence.lower())
            if token not in self._STOPWORDS
        ]
        if not tokens:
            return ""
        counts = Counter(tokens)
        top = [token for token, _ in counts.most_common(4)]
        return " ".join(sorted(top))

    def _avg(self, *values: float) -> float:
        clean = [float(v) for v in values if v is not None]
        if not clean:
            return 0.0
        return sum(clean) / len(clean)

    def _clamp(self, score: float) -> float:
        return max(0.0, min(100.0, score))
