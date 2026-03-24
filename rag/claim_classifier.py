from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class TypedClaim:
    text: str
    claim_type: str
    verification_anchor: str


class ClaimClassifier:
    def classify(self, claim: str) -> TypedClaim:
        cleaned = claim.strip()
        lower = cleaned.lower()
        claim_type = "qualitative_fact"
        anchor = "textual"

        if re.match(r"^\s*(getty images|explore|related|sponsored|advertisement|read more|continue reading)\b", lower):
            claim_type = "generation_artifact"
            anchor = "artifact_noise"
        elif re.match(r"^\s*(memorandum|to:|from:|subject:|date:)(?:\s|$)", lower):
            claim_type = "metadata_header"
            anchor = "header"
        elif re.match(r"^\s*(not established by the evidence|not supported by the evidence|not demonstrated by the evidence|evidence does not establish)\b", lower):
            claim_type = "evidence_gap"
            anchor = "explicit_limitation"
        elif re.match(
            r"^\s*(?:\d+[\.)]\s*)?(?:(?:\d+\s+)?key strengths|(?:\d+\s+)?key weaknesses|(?:\d+\s+)?specific improvements|(?:\d+\s+)?strongest takeaways(?:\s+for.*)?|(?:\d+\s+)?gaps(?:\s+or\s+limitations)?(?:\s+in.*)?|who .* best suited for|executive summary|strategic context|business context|strategic thesis|investment thesis|financial analysis|operating and financial analysis|evidence and benchmarking|risk review|assumptions|recommendation assessment|final .* statement)\s*$",
            lower,
        ):
            claim_type = "structural_marker"
            anchor = "section_title"
        elif re.match(r"^\s*inference\s*:", lower):
            claim_type = "inference_or_assessment"
            anchor = "explicit_inference"
        elif re.search(r"\b(should|recommend|approve|reject|prioritize|defer)\b", lower):
            claim_type = "recommendation"
            anchor = "policy_judgment"
        elif re.search(r"\b(assume|assumption|if|could|may|might|expected|projected|forecast|target)\b", lower):
            claim_type = "forecast_or_assumption"
            anchor = "scenario"
        elif re.search(
            r"\b(performing well|viable path|aligns with|strongly support|supports testing|strategically coherent|directionally|board-ready|board ready|ready for approval|sound approach|credible path|logical phased execution|particularly valuable|valuable for|useful for|best suited for|actionable asset|supports active practitioners|rapid upskilling)\b",
            lower,
        ):
            claim_type = "inference_or_assessment"
            anchor = "interpretive_judgment"
        elif re.search(r"\b(compared with|versus|vs\.?|higher than|lower than|outpaces|underperforms)\b", lower):
            claim_type = "comparative_claim"
            anchor = "comparative"
        elif re.search(r"\b\d+(?:\.\d+)?%|\$\d+(?:\.\d+)?|\b\d+(?:\.\d+)?\s*(million|billion|crore|months?|years?|quarters?)\b", lower):
            claim_type = "numeric_fact"
            anchor = "numeric"
        elif re.search(r"\b(last year|last quarter|historically|previously|over the last|in \d{4}|during)\b", lower):
            claim_type = "historical_fact"
            anchor = "historical"

        return TypedClaim(text=claim, claim_type=claim_type, verification_anchor=anchor)
