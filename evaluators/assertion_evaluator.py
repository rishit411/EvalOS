from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable


@dataclass
class AssertionRule:
    assertion: str
    checker: Callable[[str, str, str, str, str], tuple[bool, str]]


class AssertionEvaluator:
    def _extract_numbered_requirement(self, prompt: str, phrase: str) -> int | None:
        m = re.search(rf"(\d+)\s+{phrase}", prompt.lower())
        if m:
            return int(m.group(1))
        return None

    def _select_rules(self, prompt: str, task_type: str, domain: str, modality: str) -> list[AssertionRule]:
        has_prompt = bool(prompt.strip())
        rules: list[AssertionRule] = []

        rules.append(AssertionRule("Output should contain enough substantive content for evaluation.", self._check_substantive_content))

        if has_prompt:
            rules.append(AssertionRule("Output should stay on the same topic as the prompt.", self._check_topic_match))
        else:
            rules.append(AssertionRule("Output should show coherent topical language for output-only evaluation.", self._check_output_only_coherence))

        if task_type in {"analysis", "research"}:
            rules.append(AssertionRule("Output should include evidence-oriented phrasing.", self._check_evidence_phrasing))
            rules.append(AssertionRule("Output should include at least one explicit risk, limitation, or trade-off.", self._check_tradeoff_language))

        if task_type == "summarization":
            rules.append(AssertionRule("Output should remain concise enough for summary-style delivery.", self._check_summary_length))
            rules.append(AssertionRule("Output should include summary/finding style language.", self._check_summary_markers))

        if task_type == "coding":
            rules.append(AssertionRule("Output should include executable code constructs.", self._check_code_constructs))
            rules.append(AssertionRule("Output should mention validation, errors, or tests.", self._check_code_reliability))

        if task_type == "presentation_generation":
            rules.append(AssertionRule("Output should reference slide-level flow or audience takeaway markers.", self._check_presentation_flow))

        if task_type == "creative_writing":
            rules.append(AssertionRule("Output should include stylistic or narrative language beyond plain exposition.", self._check_creative_markers))

        n_benefits = self._extract_numbered_requirement(prompt, "key benefits")
        if n_benefits:
            rules.append(
                AssertionRule(
                    f"Output should include at least {n_benefits} benefit items.",
                    lambda p, o, t, d, m, req=n_benefits: self._check_numbered_list_requirement(o, "benefit", req),
                )
            )

        n_risks = self._extract_numbered_requirement(prompt, "key risks")
        if n_risks:
            rules.append(
                AssertionRule(
                    f"Output should include at least {n_risks} risk items.",
                    lambda p, o, t, d, m, req=n_risks: self._check_numbered_list_requirement(o, "risk", req),
                )
            )

        prompt_l = prompt.lower()
        if "comparison" in prompt_l or "compare" in prompt_l:
            rules.append(AssertionRule("Output should include explicit comparison language.", self._check_comparison_language))

        if "roadmap" in prompt_l or "timeline" in prompt_l:
            rules.append(AssertionRule("Output should include phased timeline markers.", self._check_roadmap_markers))

        if domain == "finance":
            rules.append(AssertionRule("Output should include quantitative financial indicators.", self._check_financial_indicators))
        elif domain == "software" and (task_type != "coding" or any(tok in prompt_l for tok in ["api", "service", "database", "cache", "architecture", "deployment", "repository", "system"])):
            rules.append(AssertionRule("Output should include software-specific technical terms.", self._check_software_terms))
        elif domain in {"healthcare", "legal"}:
            rules.append(AssertionRule("Output should include risk/compliance-sensitive phrasing.", self._check_risk_sensitive_terms))

        if modality == "spreadsheet":
            rules.append(AssertionRule("Output should reference tabular structure or calculated fields.", self._check_spreadsheet_grounding))
        elif modality == "document":
            rules.append(AssertionRule("Output should show document grounding such as pages, sections, or headings.", self._check_document_grounding))
        elif modality == "presentation":
            rules.append(AssertionRule("Output should reference slide numbers, titles, or takeaway hierarchy.", self._check_presentation_markers))
        elif modality == "code":
            rules.append(AssertionRule("Output should preserve multi-line code structure.", self._check_code_line_structure))
        elif modality == "audio":
            rules.append(AssertionRule("Output should indicate transcript context such as speaker or timestamps.", self._check_audio_context))

        return rules

    def evaluate(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> dict[str, object]:
        rules = self._select_rules(prompt, task_type, domain, modality)
        results = []
        for rule in rules:
            passed, evidence = rule.checker(prompt, output, task_type, domain, modality)
            results.append({"assertion": rule.assertion, "passed": passed, "evidence": evidence})

        total = len(results)
        passed = sum(1 for r in results if r["passed"])
        score = round((passed / total) * 100, 2) if total else 0.0

        return {
            "method": "assertion_based_dynamic",
            "score": score,
            "passed_count": passed,
            "total_count": total,
            "failed_assertions": [r["assertion"] for r in results if not r["passed"]],
            "assertions": results,
        }

    def _check_substantive_content(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        wc = len(output.split())
        threshold = 60
        if task_type == "summarization":
            threshold = 35
        elif modality == "code":
            threshold = 20
        elif modality == "presentation":
            threshold = 30
        passed = wc >= threshold
        return passed, f"Word count={wc}; threshold>={threshold}."

    def _check_topic_match(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        p_tokens = {t for t in re.findall(r"\w+", prompt.lower()) if len(t) > 4}
        o_tokens = {t for t in re.findall(r"\w+", output.lower()) if len(t) > 4}
        overlap = len(p_tokens & o_tokens) / max(1, len(p_tokens))
        threshold = 0.2 if task_type != "coding" else 0.15
        return overlap >= threshold, f"Topic overlap ratio={overlap:.2f}; threshold>={threshold:.2f}."

    def _check_output_only_coherence(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        word_count = len(output.split())
        if modality in {"document", "presentation", "spreadsheet", "audio"}:
            passed = word_count >= 40
            return passed, f"Artifact-mode output-only coherence uses substantive extracted content size; word count={word_count}; threshold>=40."
        domain_terms_map = {
            "finance": ["revenue", "margin", "cost", "cash", "growth", "risk"],
            "software": ["api", "function", "service", "test", "error", "latency"],
            "general": ["analysis", "finding", "risk", "recommendation", "evidence", "conclusion"],
        }
        terms = domain_terms_map.get(domain, domain_terms_map["general"])
        hits = sum(1 for t in terms if t in output.lower())
        threshold = 2 if modality != "code" else 1
        return hits >= threshold, f"Domain-term hits={hits}; threshold>={threshold}."

    def _check_evidence_phrasing(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        hits = len(re.findall(r"\b(evidence|source|according|report|data|filing|dataset|appendix)\b", output.lower()))
        return hits >= 1, f"Evidence phrase hits={hits}."

    def _check_tradeoff_language(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        hits = len(
            re.findall(
                r"\b(risk|limitation|trade-?off|however|constraint|uncertain|assumption|gap|missing)\b|not established by the evidence|not supported by the evidence",
                output.lower(),
            )
        )
        return hits >= 1, f"Trade-off/risk markers={hits}."

    def _check_summary_length(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        wc = len(output.split())
        passed = 30 <= wc <= 260
        return passed, f"Summary word count={wc}; expected 30-260."

    def _check_summary_markers(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        hits = len(re.findall(r"\b(summary|finding|key point|takeaway|conclusion)\b", output.lower()))
        return hits >= 1, f"Summary markers={hits}."

    def _check_code_constructs(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        hits = len(re.findall(r"\b(def|class|function|return|if|for|while|try|except|import|async)\b", output.lower()))
        return hits >= 2, f"Code construct hits={hits}."

    def _check_code_reliability(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        hits = len(re.findall(r"\b(test|assert|error|exception|validate|edge case|typing|type hint)\b", output.lower()))
        return hits >= 1, f"Code reliability markers={hits}."

    def _check_presentation_flow(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        slide_refs = len(re.findall(r"\bslide\s+\d+\b", output.lower()))
        hierarchy = len(re.findall(r"\b(agenda|summary|title|key takeaway|next step|roadmap)\b", output.lower()))
        return (slide_refs + hierarchy) >= 2, f"Slide refs={slide_refs}, hierarchy refs={hierarchy}."

    def _check_creative_markers(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        hits = len(re.findall(r"\b(dream|shadow|whisper|glow|suddenly|silence|echo|memory)\b", output.lower()))
        return hits >= 1, f"Creative/style markers={hits}."

    def _check_numbered_list_requirement(self, output: str, keyword: str, required: int) -> tuple[bool, str]:
        lines = [l.strip() for l in output.splitlines() if l.strip()]
        cnt = sum(1 for l in lines if re.match(r"^(\d+[\.)]|[-*])\s+", l))
        cnt += len(re.findall(rf"\b{keyword}\b", output.lower()))
        return cnt >= required, f"Detected list/keyword indicators={cnt}; required>={required}."

    def _check_comparison_language(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        hits = len(re.findall(r"\b(compare|comparison|vs|versus|relative to|in contrast)\b", output.lower()))
        return hits >= 1, f"Comparison markers={hits}."

    def _check_roadmap_markers(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        hits = len(re.findall(r"\b(near-term|mid-term|long-term|phase|roadmap|timeline|quarter)\b", output.lower()))
        return hits >= 1, f"Roadmap/timeline markers={hits}."

    def _check_financial_indicators(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        hits = len(re.findall(r"(\$|%|\brevenue\b|\bmargin\b|\bebitda\b|\bcash flow\b|\bcagr\b)", output.lower()))
        return hits >= 1, f"Financial indicator hits={hits}."

    def _check_software_terms(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        hits = len(re.findall(r"\b(api|database|service|schema|queue|cache|endpoint|function|class|test)\b", output.lower()))
        return hits >= 2, f"Software-term hits={hits}."

    def _check_risk_sensitive_terms(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        hits = len(re.findall(r"\b(risk|safety|compliance|regulation|liability|uncertain|assumption)\b", output.lower()))
        return hits >= 1, f"Risk-sensitive term hits={hits}."

    def _check_spreadsheet_grounding(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        hits = len(re.findall(r"\b(sheet|row|rows|column|columns|mean|max|min|numeric summary|sample rows)\b", output.lower()))
        return hits >= 1, f"Spreadsheet grounding hits={hits}."

    def _check_document_grounding(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        hits = len(re.findall(r"\b(page|pages|paragraph|paragraphs|heading|section|appendix|document)\b", output.lower()))
        return hits >= 2, f"Document grounding hits={hits}."

    def _check_presentation_markers(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        slide_refs = len(re.findall(r"\bslide\s+\d+\b", output.lower()))
        title_refs = len(re.findall(r"\b(title|agenda|summary|key takeaway|roadmap|notes)\b", output.lower()))
        return (slide_refs + title_refs) >= 2, f"Slide refs={slide_refs}, title/takeaway refs={title_refs}."

    def _check_code_line_structure(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        lines = [l for l in output.splitlines() if l.strip()]
        return len(lines) >= 3, f"Non-empty code lines={len(lines)}."

    def _check_audio_context(self, prompt: str, output: str, task_type: str, domain: str, modality: str) -> tuple[bool, str]:
        hits = len(re.findall(r"\b(transcript|speaker|audio|timestamp|minute|second)\b", output.lower()))
        return hits >= 1, f"Audio/transcript context hits={hits}."
