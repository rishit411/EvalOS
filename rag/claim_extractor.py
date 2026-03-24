from __future__ import annotations

import re

from rag.claim_classifier import ClaimClassifier, TypedClaim


class ClaimExtractor:
    _NON_CLAIM_PATTERNS = [
        r"^\s*#+\s*.*$",  # markdown headings
        r"^\s*\d+[\).\s]*$",  # bare numeric bullets: "1." / "2)"
        r"^\s*[-*]\s*$",  # empty bullet
        r"^\s*(benefits|risks|overview|summary|conclusion)\s*:?\s*$",  # section labels only
        r"^\s*(memorandum|to:|from:|subject:|date:)(?:\s|$).*$",
        r"^\s*(?:\d+[\.)]\s*)?(?:(?:\d+\s+)?key strengths|(?:\d+\s+)?key weaknesses|(?:\d+\s+)?specific improvements|(?:\d+\s+)?strongest takeaways(?:\s+for.*)?|(?:\d+\s+)?gaps(?:\s+or\s+limitations)?(?:\s+in.*)?|who .* best suited for|executive summary|strategic context|business context|strategic thesis|investment thesis|financial analysis|operating and financial analysis|evidence and benchmarking|risk review|assumptions|recommendation assessment|final .* statement)\s*$",
        r"^\s*(workbook|sheet|column names|sample rows|rows:|columns:)\b.*$",
        r"^\s*(document|presentation|audio file|type|pages|paragraphs|slides|estimated duration seconds|heading samples)\b.*$",
        r"^\s*(transcript unavailable from parser)\b.*$",
        r"^\s*(getty images|explore|related|sponsored|advertisement|read more|continue reading)\s*$",
        r"^\s*\[page\s+\d+\]\s*$",
        r"^\s*\[page\s+\d+\s+image\s+\d+\].*$",
        r"^\s*unnamed:\s*\d+.*$",
    ]
    _OPINION_MARKERS = [
        "recommendation is",
        "should ",
        "could ",
        "would ",
        "may ",
        "not established by the evidence",
        "not supported by the evidence",
        "offers a viable path",
        "directionally",
        "board-ready",
        "strategically coherent",
        "first-mover advantage",
        "better-governed",
        "strong institutional decision-making pattern",
        "valuable for",
        "useful for",
        "best suited for",
        "actionable asset",
    ]

    def __init__(self) -> None:
        self.classifier = ClaimClassifier()

    def _looks_like_claim(self, sent: str) -> bool:
        s = sent.strip()
        if len(s) < 12:
            return False
        if len(s) > 420:
            return False
        if any(re.match(p, s, flags=re.IGNORECASE) for p in self._NON_CLAIM_PATTERNS):
            return False
        if "unnamed:" in s.lower() or "column names:" in s.lower():
            return False

        lower = s.lower()
        if any(marker in lower for marker in self._OPINION_MARKERS):
            # Strategic advice/opinion should not be treated as hard-verifiable fact unless strongly anchored.
            if not re.search(r"\d|according to|census|benchmark|data|evidence|report|study|measured|observed", lower):
                return False
        has_fact_marker = any(
            token in lower
            for token in [
                " is ",
                " are ",
                " was ",
                " were ",
                "%", "$", "million", "billion",
                "increased", "decreased", "improved", "declined",
                " can ", " could ", " may ", " will ", " supports ", " reduces ", " affects ",
                "according to",
                "data",
                "benchmark",
                "report",
                "evidence suggests",
                "analysis indicates",
            ]
        ) or bool(re.search(r"\d", s))
        has_subject = bool(
            re.search(
                r"\b([A-Z][a-z]+|tesla|smr|reactor|grid|energy|battery|company|revenue|margin|profit)\b",
                s,
                flags=re.IGNORECASE,
            )
        )
        has_verification_anchor = bool(
            re.search(r"\d|%|\$|million|billion|crore|month|year|quarter|according to|benchmark|data|census|report|study", lower)
        )
        return has_fact_marker and has_subject and has_verification_anchor

    def extract(self, text: str, max_claims: int = 25) -> list[str]:
        return [c.text for c in self.extract_with_types(text, max_claims=max_claims)]

    def extract_with_types(self, text: str, max_claims: int = 25) -> list[TypedClaim]:
        normalized = text.replace("\r", "\n")
        chunks = []
        for block in normalized.split("\n"):
            block = block.strip()
            if not block:
                continue
            # Remove leading bullet tokens to avoid "1." becoming a claim.
            block = re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", block)
            chunks.extend(re.split(r"(?<=[.!?])\s+|;\s+", block))

        sentences = [s.strip() for s in chunks if s.strip()]
        claims: list[TypedClaim] = []
        for sent in sentences:
            if self._looks_like_claim(sent):
                typed = self.classifier.classify(sent)
                if typed.claim_type not in {"structural_marker", "metadata_header", "generation_artifact"}:
                    claims.append(typed)
        # Deduplicate while preserving order.
        seen = set()
        deduped: list[TypedClaim] = []
        for c in claims:
            key = c.text.lower()
            if key in seen:
                continue
            seen.add(key)
            deduped.append(c)
        return deduped[:max_claims]
