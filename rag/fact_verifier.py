from __future__ import annotations

from rag.fact_retriever import EvidenceHit
from utils.helpers import EmbeddingBackend, cosine_similarity
from config import get_settings
import re


class FactVerifier:
    def __init__(self) -> None:
        self.embedder = EmbeddingBackend(get_settings().model_name)

    _SOFT_CLAIM_TYPES = {
        "forecast_or_assumption",
        "recommendation",
        "inference_or_assessment",
        "evidence_gap",
        "structural_marker",
        "metadata_header",
        "generation_artifact",
    }

    def _lexical_overlap(self, claim: str, evidence: str) -> float:
        stop = {"the", "and", "for", "with", "this", "that", "from", "were", "was", "are", "is"}
        c = {t for t in re.findall(r"\w+", claim.lower()) if len(t) > 3 and t not in stop}
        e = {t for t in re.findall(r"\w+", evidence.lower()) if len(t) > 3 and t not in stop}
        if not c:
            return 0.0
        return len(c & e) / len(c)

    def verify(
        self,
        hits: list[EvidenceHit],
        threshold: float = 0.56,
        domain: str = "general",
    ) -> dict[str, float | list[str]]:
        unsupported: list[str] = []
        contradicted: list[str] = []
        covered = 0
        verifiable_claims = 0
        direct_support_count = 0
        partial_support_count = 0
        claim_type_breakdown: dict[str, int] = {}
        evidence_type_breakdown: dict[str, int] = {}
        support_trace: list[dict[str, object]] = []

        for hit in hits:
            if len(hit.claim.strip()) < 12:
                continue
            claim_type = getattr(hit, "claim_type", "qualitative_fact")
            if claim_type in self._SOFT_CLAIM_TYPES:
                support_trace.append(
                    {
                        "claim": hit.claim,
                        "claim_type": claim_type,
                        "support_level": "not_scored_soft_claim",
                        "evidence_type": "not_applicable",
                        "best_semantic_similarity": 0.0,
                        "best_lexical_overlap": 0.0,
                    }
                )
                continue

            verifiable_claims += 1
            claim_type_breakdown[claim_type] = claim_type_breakdown.get(claim_type, 0) + 1
            if not hit.evidence:
                unsupported.append(hit.claim)
                support_trace.append(
                    {
                        "claim": hit.claim,
                        "claim_type": claim_type,
                        "support_level": "unsupported",
                        "evidence_type": "none",
                        "best_semantic_similarity": 0.0,
                        "best_lexical_overlap": 0.0,
                    }
                )
                continue
            vectors = self.embedder.encode([hit.claim] + hit.evidence)
            claim_vec = vectors[0]
            evidence_vecs = vectors[1:]
            best = max(cosine_similarity(claim_vec, e) for e in evidence_vecs)
            lex_best = max(self._lexical_overlap(hit.claim, ev) for ev in hit.evidence)
            numeric_supported = self._numeric_alignment(hit.claim, hit.evidence)
            dynamic_threshold = threshold
            if len(hit.claim.split()) >= 18:
                dynamic_threshold = 0.53
            support_level = "unsupported"
            evidence_type = "adjacent_context"
            if numeric_supported:
                covered += 1
                direct_support_count += 1
                support_level = "direct_support"
                evidence_type = "numeric_support"
            elif self._numeric_contradiction(hit.claim, hit.evidence, best, lex_best, dynamic_threshold):
                contradicted.append(hit.claim)
                support_level = "contradicted"
                evidence_type = "contradiction"
            elif self._domain_specific_contradiction(domain, hit.claim, hit.evidence, best, lex_best, dynamic_threshold):
                contradicted.append(hit.claim)
                support_level = "contradicted"
                evidence_type = "contradiction"
            elif best >= dynamic_threshold or lex_best >= 0.32:
                covered += 1
                support_level = "direct_support" if (best >= dynamic_threshold + 0.08 or lex_best >= 0.5) else "partial_support"
                evidence_type = "documented_reference" if lex_best >= 0.32 else "semantic_context"
                if support_level == "direct_support":
                    direct_support_count += 1
                else:
                    partial_support_count += 1
            else:
                unsupported.append(hit.claim)
            evidence_type_breakdown[evidence_type] = evidence_type_breakdown.get(evidence_type, 0) + 1
            support_trace.append(
                {
                    "claim": hit.claim,
                    "claim_type": claim_type,
                    "support_level": support_level,
                    "evidence_type": evidence_type,
                    "best_semantic_similarity": round(best, 4),
                    "best_lexical_overlap": round(lex_best, 4),
                }
            )

        total = verifiable_claims
        if total == 0:
            return {
                "fact_accuracy_score": 85.0,
                "unsupported_claims": [],
                "contradicted_claims": [],
                "contradicted_claims_count": 0,
                "evidence_coverage": 0.0,
                "evidence_adequacy_score": 85.0,
                "verifiable_claims": 0,
                "supported_claims": 0,
                "verification_confidence": 70.0,
                "claim_type_breakdown": {},
                "evidence_type_breakdown": {},
                "support_trace": [],
            }

        coverage = round(100.0 * covered / total, 2)
        contradiction_penalty = min(35.0, (len(contradicted) / total) * 100.0 * 1.4)
        support_quality = (
            (direct_support_count + (0.6 * partial_support_count)) / total
        ) * 100.0
        adequacy = min(100.0, max(0.0, (0.75 * support_quality) + (0.25 * max(0.0, 100.0 - contradiction_penalty))))
        sample_size_score = min(100.0, float(total) * 20.0)
        verification_confidence = min(
            100.0,
            max(5.0, (0.6 * adequacy) + (0.2 * coverage) + (0.2 * sample_size_score)),
        )
        if len(contradicted) == 0 and not unsupported and total > 0:
            verification_confidence = max(
                verification_confidence,
                min(95.0, (0.9 * adequacy) + 10.0),
            )
        # Accuracy remains coverage-led, but contradictions are treated as stronger evidence of error.
        accuracy = max(0.0, coverage - contradiction_penalty)
        return {
            "fact_accuracy_score": round(accuracy, 2),
            "unsupported_claims": unsupported,
            "contradicted_claims": contradicted,
            "contradicted_claims_count": len(contradicted),
            "evidence_coverage": coverage,
            "evidence_adequacy_score": round(adequacy, 2),
            "verifiable_claims": total,
            "supported_claims": covered,
            "verification_confidence": round(verification_confidence, 2),
            "claim_type_breakdown": claim_type_breakdown,
            "evidence_type_breakdown": evidence_type_breakdown,
            "support_trace": support_trace[:25],
        }

    def _numeric_alignment(self, claim: str, evidence_list: list[str]) -> bool:
        claim_nums = set(re.findall(r"\b\d+(?:\.\d+)?%?|\$\d+(?:\.\d+)?\b", claim))
        if not claim_nums:
            return False
        for evidence in evidence_list:
            evidence_nums = set(re.findall(r"\b\d+(?:\.\d+)?%?|\$\d+(?:\.\d+)?\b", evidence))
            overlap = claim_nums & evidence_nums
            if not overlap:
                continue
            if len(claim_nums) == 1:
                return True
            required_overlap = max(2, int(len(claim_nums) * 0.6 + 0.999))
            if len(overlap) >= min(len(claim_nums), required_overlap):
                return True
        return False

    def _numeric_contradiction(
        self,
        claim: str,
        evidence_list: list[str],
        best_semantic_similarity: float,
        best_lexical_overlap: float,
        dynamic_threshold: float,
    ) -> bool:
        claim_nums = set(re.findall(r"\b\d+(?:\.\d+)?%?|\$\d+(?:\.\d+)?\b", claim))
        if not claim_nums:
            return False

        evidence_numeric_sets = [
            set(re.findall(r"\b\d+(?:\.\d+)?%?|\$\d+(?:\.\d+)?\b", evidence))
            for evidence in evidence_list
        ]
        evidence_numeric_sets = [nums for nums in evidence_numeric_sets if nums]
        if not evidence_numeric_sets:
            return False
        if any(claim_nums & nums for nums in evidence_numeric_sets):
            return False

        # Treat numeric mismatch as a contradiction only when the evidence is otherwise
        # a strong semantic/lexical match to the same statement.
        return best_semantic_similarity >= max(0.5, dynamic_threshold - 0.02) or best_lexical_overlap >= 0.28

    def _domain_specific_contradiction(
        self,
        domain: str,
        claim: str,
        evidence_list: list[str],
        best_semantic_similarity: float,
        best_lexical_overlap: float,
        dynamic_threshold: float,
    ) -> bool:
        strong_match = (
            best_semantic_similarity >= max(0.52, dynamic_threshold - 0.01)
            or best_lexical_overlap >= 0.3
        )
        if not strong_match:
            return False

        normalized_domain = domain.lower().strip()
        if normalized_domain in {"finance", "legal", "healthcare", "medical"}:
            claim_dates = self._extract_dates(claim)
            if claim_dates:
                for evidence in evidence_list:
                    evidence_dates = self._extract_dates(evidence)
                    if evidence_dates and claim_dates.isdisjoint(evidence_dates):
                        return True

        if normalized_domain == "finance":
            claim_units = self._extract_finance_units(claim)
            claim_entities = self._extract_entities(claim)
            for evidence in evidence_list:
                evidence_units = self._extract_finance_units(evidence)
                if claim_units and evidence_units and claim_units.isdisjoint(evidence_units):
                    return True
                if self._single_entity_mismatch(claim_entities, self._extract_entities(evidence)):
                    return True

        if normalized_domain == "legal":
            claim_refs = self._extract_legal_refs(claim)
            claim_entities = self._extract_legal_entities(claim)
            for evidence in evidence_list:
                evidence_refs = self._extract_legal_refs(evidence)
                if claim_refs and evidence_refs and claim_refs.isdisjoint(evidence_refs):
                    return True
                if self._single_entity_mismatch(claim_entities, self._extract_legal_entities(evidence)):
                    return True

        if normalized_domain in {"healthcare", "medical"}:
            claim_units = self._extract_medical_units(claim)
            claim_entities = self._extract_medical_entities(claim)
            claim_ages = self._extract_age_markers(claim)
            for evidence in evidence_list:
                evidence_units = self._extract_medical_units(evidence)
                evidence_ages = self._extract_age_markers(evidence)
                if claim_units and evidence_units and claim_units.isdisjoint(evidence_units):
                    return True
                if claim_ages and evidence_ages and claim_ages.isdisjoint(evidence_ages):
                    return True
                if self._single_entity_mismatch(claim_entities, self._extract_medical_entities(evidence)):
                    return True

        return False

    def _extract_dates(self, text: str) -> set[str]:
        patterns = re.findall(
            r"\b(?:q[1-4]\s+\d{4}|fy\s*\d{2,4}|\d{4}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2},?\s+\d{4})\b",
            text.lower(),
        )
        return {p.strip() for p in patterns}

    def _extract_finance_units(self, text: str) -> set[str]:
        return {
            token.strip()
            for token in re.findall(
                r"\b(?:usd|inr|eur|gbp|cad|aud|yen|rupees?|dollars?|crore|lakh|million|billion|bps|basis points?|points?)\b|\$|₹|€|£",
                text.lower(),
            )
            if token.strip()
        }

    def _extract_legal_refs(self, text: str) -> set[str]:
        return {
            token.strip()
            for token in re.findall(
                r"\b(?:section|article|clause|rule|statute|act)\s+[a-z0-9().-]+\b",
                text.lower(),
            )
            if token.strip()
        }

    def _extract_medical_units(self, text: str) -> set[str]:
        return {
            token.strip()
            for token in re.findall(
                r"\b\d+(?:\.\d+)?\s*(?:mg/kg|mcg|mg|g|kg|ml|l|mmhg|mmol/l|mmol|iu|units?|bpm|days?|weeks?|months?)\b",
                text.lower(),
            )
            if token.strip()
        }

    def _extract_age_markers(self, text: str) -> set[str]:
        return {
            token.strip()
            for token in re.findall(r"\b\d{1,3}\s*(?:year|years|yo|y/o)\b", text.lower())
            if token.strip()
        }

    def _extract_entities(self, text: str) -> set[str]:
        candidates = re.findall(r"\b[A-Z][A-Za-z]+(?:\s+[A-Z][A-Za-z]+){0,2}\b|\b[A-Z]{2,6}\b", text)
        return {c.strip().lower() for c in candidates if len(c.strip()) >= 2}

    def _extract_legal_entities(self, text: str) -> set[str]:
        patterns = re.findall(
            r"\b(?:supreme court|high court|district court|federal court|appellate court|california|delaware|new york|india|eu)\b",
            text.lower(),
        )
        return set(patterns) | self._extract_entities(text)

    def _extract_medical_entities(self, text: str) -> set[str]:
        patterns = re.findall(
            r"\b(?:diabetes|hypertension|asthma|cancer|stroke|insulin|metformin|aspirin|ibuprofen|acetaminophen|amoxicillin)\b",
            text.lower(),
        )
        return set(patterns) | self._extract_entities(text)

    def _single_entity_mismatch(self, claim_entities: set[str], evidence_entities: set[str]) -> bool:
        if not claim_entities or not evidence_entities:
            return False
        claim_filtered = {e for e in claim_entities if len(e) > 2}
        evidence_filtered = {e for e in evidence_entities if len(e) > 2}
        if not claim_filtered or not evidence_filtered:
            return False
        if len(claim_filtered) == 1 and len(evidence_filtered) == 1:
            return claim_filtered != evidence_filtered
        return False
