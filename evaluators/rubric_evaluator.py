from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable


@dataclass
class RubricItem:
    criterion: str
    score: float
    evidence: str


@dataclass
class RubricCriterion:
    criterion: str
    scorer: Callable[[str, str, dict[str, float]], tuple[float, str]]


class RubricEvaluator:
    def evaluate(
        self,
        prompt: str,
        output: str,
        task_type: str,
        domain: str,
        modality: str,
        output_scores: dict[str, float],
        custom_rubrics: list[str] | None = None,
    ) -> dict[str, object]:
        criteria = self._select_criteria(
            prompt=prompt,
            task_type=task_type,
            domain=domain,
            modality=modality,
        )

        items: list[RubricItem] = []
        for rubric in criteria:
            score, evidence = rubric.scorer(prompt, output, output_scores)
            items.append(RubricItem(rubric.criterion, round(score, 2), evidence))

        if custom_rubrics:
            output_l = output.lower()
            for rubric in custom_rubrics[:5]:
                tokens = [t for t in re.findall(r"\w+", rubric.lower()) if len(t) > 3]
                overlap = sum(1 for t in tokens if t in output_l) / len(tokens) if tokens else 0.0
                items.append(
                    RubricItem(
                        f"Custom: {rubric}",
                        round(overlap * 100, 2),
                        "Token-overlap proxy score for custom rubric.",
                    )
                )

        factual_grounding = max(0.0, 100.0 - output_scores.get("hallucination_risk", 0.0))
        overall = round(sum(i.score for i in items) / len(items), 2) if items else 0.0
        if factual_grounding < 40:
            overall = min(overall, factual_grounding + 20)
        elif factual_grounding < 60:
            overall = min(overall, factual_grounding + 25)
        overall = round(overall, 2)

        return {
            "method": "rubric_based_dynamic",
            "score": overall,
            "criteria": [
                {
                    "criterion": i.criterion,
                    "score": i.score,
                    "evidence": i.evidence,
                }
                for i in items
            ],
        }

    def _select_criteria(self, prompt: str, task_type: str, domain: str, modality: str) -> list[RubricCriterion]:
        has_prompt = bool(prompt.strip())
        criteria: list[RubricCriterion] = []

        if has_prompt:
            criteria.append(RubricCriterion("Instruction Adherence", self._score_instruction_adherence))
        else:
            criteria.append(RubricCriterion("Topical Coherence", self._score_topical_coherence))

        criteria.append(RubricCriterion("Structure & Organization", self._score_structure))

        if task_type in {"analysis", "research", "summarization", "presentation_generation"}:
            criteria.append(RubricCriterion("Reasoning Quality", self._score_reasoning))

        if task_type in {"analysis", "research"}:
            criteria.append(RubricCriterion("Evidence Use", self._score_evidence_use))
            criteria.append(RubricCriterion("Factual Grounding", self._score_factual_grounding))

        if task_type == "summarization":
            criteria.append(RubricCriterion("Coverage Fidelity", self._score_coverage_fidelity))
            criteria.append(RubricCriterion("Concision Quality", self._score_concision))

        if task_type == "coding":
            criteria.append(RubricCriterion("Code Correctness Signals", self._score_code_signals))
            criteria.append(RubricCriterion("Maintainability", self._score_code_maintainability))

        if task_type == "creative_writing":
            criteria.append(RubricCriterion("Originality & Voice", self._score_creative_quality))
            criteria.append(RubricCriterion("Narrative Consistency", self._score_topical_coherence))

        if task_type == "presentation_generation":
            criteria.append(RubricCriterion("Audience Readiness", self._score_presentation_audience_fit))

        if domain == "finance":
            criteria.append(RubricCriterion("Financial Specificity", self._score_financial_specificity))
        elif domain == "software":
            criteria.append(RubricCriterion("Technical Specificity", self._score_technical_specificity))
        elif domain in {"healthcare", "legal"}:
            criteria.append(RubricCriterion("Risk Sensitivity", self._score_risk_sensitivity))

        if modality == "spreadsheet":
            criteria.append(RubricCriterion("Spreadsheet Grounding", self._score_spreadsheet_grounding))
        elif modality == "document":
            criteria.append(RubricCriterion("Document Coherence", self._score_document_coherence))
        elif modality == "presentation":
            criteria.append(RubricCriterion("Slide Narrative Quality", self._score_slide_narrative))
        elif modality == "code":
            criteria.append(RubricCriterion("Executable Structure", self._score_code_signals))
        elif modality == "audio":
            criteria.append(RubricCriterion("Transcript Usability", self._score_transcript_usability))

        criteria.append(RubricCriterion("Insight Depth", self._score_depth))
        return criteria

    def _score_instruction_adherence(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        prompt_l = prompt.lower()
        output_l = output.lower()
        if any(token in prompt_l for token in ["code", "python", "javascript", "typescript", "function", "class", "script"]):
            checks = {
                "tests": ("test" in prompt_l, bool(re.search(r"\b(test|assert|pytest|unittest|jest|spec)\b", output_l))),
                "validation": (
                    any(tok in prompt_l for tok in ["validate", "validation", "error", "exception"]),
                    bool(re.search(r"\b(try|except|catch|raise|throw|assert|valueerror|error)\b", output_l)),
                ),
                "function_or_class": (
                    any(tok in prompt_l for tok in ["function", "method", "class", "code", "script"]),
                    bool(re.search(r"\b(def|class|function|const|let|var|return|import)\b", output_l)),
                ),
            }
            expected = [name for name, (needed, _) in checks.items() if needed]
            hit = sum(1 for name, (_, satisfied) in checks.items() if satisfied and name in expected)
            score = 100.0 * hit / len(expected) if expected else 75.0
            return score, f"Code-instruction adherence matched {hit}/{len(expected) if expected else 0} requested implementation markers."
        instruction_tokens = [
            "summary",
            "analysis",
            "risks",
            "recommendation",
            "comparison",
            "roadmap",
            "table",
            "heading",
            "bullet",
            "timeline",
            "code",
        ]
        expected = [t for t in instruction_tokens if t in prompt_l]
        hit = sum(1 for t in expected if t in output_l)
        score = 100.0 * hit / len(expected) if expected else 70.0
        return score, f"Matched {hit}/{len(expected) if expected else 0} prompt-derived instruction markers."

    def _score_topical_coherence(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        tokens = [t for t in re.findall(r"\w+", output.lower()) if len(t) > 3]
        freq: dict[str, int] = {}
        for token in tokens:
            freq[token] = freq.get(token, 0) + 1
        dominant = sorted(freq.values(), reverse=True)[:12]
        dominance = (sum(dominant) / max(1, len(tokens))) if tokens else 0.0
        diversity = min(1.0, len(freq) / 150.0)
        score = min(100.0, 35 + (dominance * 30) + (diversity * 35))
        return score, f"Derived from output-only topical dominance={dominance:.2f}, diversity={diversity:.2f}."

    def _score_reasoning(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        return output_scores.get("reasoning_quality", 0.0), "Derived from reasoning markers, logic connectors, and anti-handwave checks."

    def _score_structure(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        return output_scores.get("structure_quality", 0.0), "Derived from modality-aware organization and structural parsing."

    def _score_depth(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        return output_scores.get("insight_depth", 0.0), "Derived from content density, coverage, and lexical diversity."

    def _score_factual_grounding(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        score = max(0.0, 100.0 - output_scores.get("hallucination_risk", 0.0))
        return score, "Derived from hallucination risk and fact-verification layer."

    def _score_evidence_use(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        output_l = output.lower()
        evidence_refs = len(re.findall(r"\b(source|evidence|according|cited|report|filing|dataset|appendix)\b", output_l))
        page_refs = len(re.findall(r"\b(page|section|sheet|slide)\b", output_l))
        score = min(100.0, 20 + evidence_refs * 12 + page_refs * 5)
        return score, f"Evidence markers={evidence_refs}, traceable location refs={page_refs}."

    def _score_coverage_fidelity(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        prompt_l = prompt.lower()
        output_l = output.lower()
        targets = [t for t in ["summary", "risk", "recommendation", "finding", "driver", "comparison"] if t in prompt_l]
        hits = sum(1 for t in targets if t in output_l)
        score = min(100.0, 45 + (hits * 12))
        return score, f"Prompt coverage markers hit {hits}/{len(targets) if targets else 0}."

    def _score_concision(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        words = len(output.split())
        if words == 0:
            return 0.0, "No content found."
        if words < 40:
            score = 35.0
        elif words < 220:
            score = 85.0
        elif words < 500:
            score = 72.0
        else:
            score = 55.0
        return score, f"Word count={words}, scored for summary-style concision."

    def _score_financial_specificity(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        output_l = output.lower()
        numeric_refs = len(re.findall(r"(\$|%|\bq[1-4]\b|\brevenue\b|\bmargin\b|\bebitda\b|\bcash flow\b|\bcagr\b)", output_l))
        score = min(100.0, 25 + numeric_refs * 8)
        return score, f"Finance-specific references detected={numeric_refs}."

    def _score_technical_specificity(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        output_l = output.lower()
        markers = len(re.findall(r"\b(api|latency|schema|service|database|cache|queue|auth|endpoint|function|class|test)\b", output_l))
        score = min(100.0, 25 + markers * 7)
        return score, f"Technical references detected={markers}."

    def _score_risk_sensitivity(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        output_l = output.lower()
        markers = len(re.findall(r"\b(risk|limitation|compliance|uncertain|assumption|safety|regulation|legal)\b", output_l))
        score = min(100.0, 30 + markers * 7)
        return score, f"Risk/compliance markers detected={markers}."

    def _score_spreadsheet_grounding(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        output_l = output.lower()
        sheet_markers = len(re.findall(r"\b(sheet|rows|columns|mean|min|max|sample rows|numeric summary|categorical summary)\b", output_l))
        score = min(100.0, 20 + sheet_markers * 8)
        return score, f"Spreadsheet grounding markers detected={sheet_markers}."

    def _score_document_coherence(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        output_l = output.lower()
        section_markers = len(re.findall(r"\b(introduction|summary|conclusion|section|appendix|method|findings|discussion)\b", output_l))
        page_markers = len(re.findall(r"\[page\s+\d+\]", output_l))
        score = min(100.0, 20 + section_markers * 6 + page_markers * 2)
        return score, f"Document sections={section_markers}, page refs={page_markers}."

    def _score_slide_narrative(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        output_l = output.lower()
        slide_markers = len(re.findall(r"\bslide\s+\d+\b", output_l))
        hierarchy_markers = len(re.findall(r"\b(title|agenda|summary|key takeaway|roadmap|notes)\b", output_l))
        score = min(100.0, 20 + slide_markers * 5 + hierarchy_markers * 5)
        return score, f"Slides referenced={slide_markers}, hierarchy markers={hierarchy_markers}."

    def _score_code_signals(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        output_l = output.lower()
        code_markers = len(re.findall(r"\b(def|class|function|return|if|for|while|try|except|import|async)\b", output_l))
        score = min(100.0, 20 + code_markers * 7)
        return score, f"Executable/control-flow markers detected={code_markers}."

    def _score_code_maintainability(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        output_l = output.lower()
        maintainability_markers = len(re.findall(r"\b(test|exception|error|edge case|docstring|comment|validate|typing|type hint)\b", output_l))
        score = min(100.0, 25 + maintainability_markers * 8)
        return score, f"Maintainability markers detected={maintainability_markers}."

    def _score_transcript_usability(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        output_l = output.lower()
        transcript_markers = len(re.findall(r"\b(speaker|transcript|minute|second|timestamp|audio)\b", output_l))
        score = min(100.0, 35 + transcript_markers * 7)
        return score, f"Transcript markers detected={transcript_markers}."

    def _score_creative_quality(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        words = [w.lower() for w in re.findall(r"\w+", output)]
        unique_ratio = (len(set(words)) / len(words)) if words else 0.0
        figurative = len(re.findall(r"\b(like|as if|metaphor|whisper|glow|shadow|dream)\b", output.lower()))
        score = min(100.0, 35 + unique_ratio * 45 + figurative * 4)
        return score, f"Lexical diversity={unique_ratio:.2f}, stylistic markers={figurative}."

    def _score_presentation_audience_fit(self, prompt: str, output: str, output_scores: dict[str, float]) -> tuple[float, str]:
        output_l = output.lower()
        audience_markers = len(re.findall(r"\b(executive|stakeholder|takeaway|decision|action|owner|next step)\b", output_l))
        score = min(100.0, 25 + audience_markers * 10)
        return score, f"Audience/actionability markers detected={audience_markers}."
