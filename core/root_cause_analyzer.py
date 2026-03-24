from __future__ import annotations

import re

from api.schemas import EvaluationReport, RootCauseAnalysis
from core.domain_packs import get_domain_pack


class RootCauseAnalyzer:
    _PROMPT_DELIVERABLES: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
        ("executive summary", ("executive summary", "summary", "takeaway"), ("executive summary", "summary", "takeaway")),
        ("findings", ("finding", "findings", "key findings"), ("finding", "findings", "key findings")),
        ("risks", ("risk", "risks", "limitation", "limitations"), ("risk", "risks", "limitation", "limitations")),
        ("recommendation", ("recommendation", "recommend", "final recommendation"), ("recommendation", "recommend", "final recommendation")),
        ("comparison", ("compare", "comparison"), ("compare", "comparison", "vs", "versus", "in contrast")),
        ("roadmap", ("roadmap", "timeline"), ("roadmap", "phase", "timeline", "near-term", "mid-term", "long-term")),
        ("table", ("table", "tabular", "matrix"), ("table", "tabular", "matrix")),
        ("bullet points", ("bullet", "bullets"), ("- ", "* ")),
        ("code", ("code", "function", "class", "script"), ("def ", "class ", "function ", "return ", "import ")),
    ]

    def analyze(self, prompt: str, output: str, report: EvaluationReport) -> RootCauseAnalysis:
        prompt_l = prompt.lower()
        output_l = output.lower()
        pe = report.prompt_evaluation
        oe = report.output_evaluation
        rv = report.rubric_evaluation
        av = report.assertion_evaluation
        fv = report.fact_verification
        parse_stats = (report.calculation_trace or {}).get("parse_stats", {}) if report.calculation_trace else {}
        code_analysis = parse_stats.get("code_analysis", {}) if isinstance(parse_stats, dict) else {}
        modality_details = parse_stats.get("modality_details", {}) if isinstance(parse_stats, dict) else {}
        python_execution = parse_stats.get("python_execution", {}) if isinstance(parse_stats, dict) else {}
        domain_pack = get_domain_pack(report.task_profile.get("domain", "general"))
        fact_evaluated = bool(fv.evaluated) if fv is not None else False

        prompt_root_causes: list[str] = []
        output_root_causes: list[str] = []
        missed_requirements: list[str] = []
        prompt_improvements: list[str] = []
        output_improvements: list[str] = []
        evidence_actions: list[str] = []
        structure_signals = self._structured_text_signals(output)
        explicit_deliverables = self._has_explicit_deliverable_structure(prompt)
        control_elements = self._has_prompt_control_elements(prompt)

        if pe is not None:
            if pe.specificity < 60 and not explicit_deliverables:
                prompt_root_causes.append(
                    "The prompt does not define exact deliverables, counts, or evaluation boundaries, so the model has too much room to improvise."
                )
                counts = self._extract_requested_counts(prompt)
                if counts:
                    count_text = ", ".join(f"{v} {k}" for k, v in counts.items())
                    prompt_improvements.append(
                        f"Preserve the requested scope explicitly by stating deliverable counts in one line: {count_text}."
                    )
                else:
                    prompt_improvements.append(
                        "Add exact deliverable counts and scope boundaries, for example: `3 findings, 3 risks, 1 recommendation, timeframe, and output format`."
                    )
            if pe.completeness < 60 and not control_elements:
                prompt_root_causes.append(
                    "The prompt is missing one or more control elements such as context, constraints, evidence rules, or target format."
                )
                prompt_improvements.append(
                    "Add `Context`, `Task`, `Constraints`, and `Output format` sections so the model knows what sources it can use and how the answer must be shaped."
                )
            if pe.clarity < 60:
                prompt_root_causes.append(
                    "The prompt uses broad wording that does not pin down what success looks like."
                )
                prompt_improvements.append(
                    "Replace vague verbs like `tell`, `make`, or `improve` with task verbs such as `compare`, `summarize`, `rank`, `calculate`, or `justify`."
                )
            if pe.complexity > 75:
                prompt_root_causes.append(
                    "The prompt asks for too many objectives in one pass, which increases omission risk and weakens answer discipline."
                )
                prompt_improvements.append(
                    "Break the task into staged sections or ask for a phased response so evidence gathering, analysis, and recommendations are not collapsed together."
                )

        if oe is not None:
            modality = report.task_profile.get("output_modality")
            if oe.reasoning_quality < 60:
                if modality == "code":
                    if int(code_analysis.get("test_markers", 0)) == 0 or int(code_analysis.get("error_handling_markers", 0)) == 0:
                        output_root_causes.append(
                            "The code does not show enough implementation discipline signals such as validation, failure handling, or test-backed behavior."
                        )
                        output_improvements.append(
                            "Show reliability intent directly in the code through validation paths, explicit exceptions, and at least one test or assertion."
                        )
                else:
                    output_root_causes.append(
                        "The output states conclusions without showing enough causal logic, trade-offs, or decision path."
                    )
                    output_improvements.append(
                        "Restructure each major point as `claim -> evidence -> implication -> trade-off` so the reasoning chain is visible."
                    )
            if oe.relevance < 60:
                if modality == "code":
                    output_root_causes.append(
                        "The code only partially matches the requested implementation contract or misses requested safeguards."
                    )
                    output_improvements.append(
                        "Cross-check the prompt for requested language, tests, validation, interfaces, and return behavior before finalizing the code."
                    )
                else:
                    output_root_causes.append(
                        "Parts of the output drift away from the prompt's actual request or fail to cover the requested emphasis."
                    )
                    output_improvements.append(
                        "Map each paragraph or section back to a specific prompt requirement and remove content that does not satisfy one."
                    )
            if oe.structure_quality < 60:
                output_root_causes.append(
                    "The answer is not organized in a way that makes review, audit, or requirement tracking easy."
                )
                if int(structure_signals["heading_count"]) == 0 and int(structure_signals["numbered_sections"]) == 0:
                    output_improvements.append(
                        "Use explicit headings and numbered sections that mirror the prompt's requested deliverables."
                    )
                else:
                    output_improvements.append(
                        "Tighten section hierarchy so each major section maps directly to one requested deliverable and ends with a clear evaluative takeaway."
                    )
                if modality == "presentation":
                    if int(modality_details.get("titled_slides", 0)) == 0:
                        output_root_causes.append("The presentation has no reliable slide-title structure, so slide flow cannot be evaluated cleanly.")
                        output_improvements.append("Give every slide a specific title that reflects its role in the narrative.")
                    if int(modality_details.get("takeaway_markers", 0)) == 0:
                        output_root_causes.append("The presentation does not expose clear takeaways, agenda markers, or next-step anchors.")
                        output_improvements.append("Add agenda, key takeaway, summary, and next-step markers to strengthen slide narrative quality.")
                if modality == "spreadsheet":
                    if int(modality_details.get("formula_cells", 0)) == 0:
                        output_root_causes.append("The spreadsheet appears to have little or no visible formula logic, which weakens auditability of calculations.")
                        output_improvements.append("Expose calculation logic with formulas or dedicated calculation columns instead of only final values.")
                    if int(modality_details.get("numeric_columns", 0)) == 0:
                        output_root_causes.append("The spreadsheet has weak numeric grounding, so analytical conclusions cannot be traced to measurable fields.")
                        output_improvements.append("Include numeric columns tied to the core model outputs so analytical evaluation can verify quantitative substance.")
                if modality == "document":
                    if int(modality_details.get("heading_count", 0)) == 0:
                        output_root_causes.append("The document lacks visible heading structure, which weakens section coherence and reviewability.")
                        output_improvements.append("Add explicit headings and section labels so document-level organization can be evaluated and audited.")
                    if int(modality_details.get("section_markers", 0)) == 0:
                        output_root_causes.append("The document does not expose standard analytical sections such as summary, method, findings, or conclusion.")
                        output_improvements.append("Organize the document into named sections so readers can trace claims and decisions systematically.")
                if modality == "audio":
                    if int(modality_details.get("transcript_available", 1)) == 0:
                        output_root_causes.append("The audio transcript could not be extracted reliably, so downstream evaluation is working from incomplete evidence.")
                        output_improvements.append("Provide a clean transcript or higher-quality recording before expecting strong audio evaluation reliability.")
                    if int(modality_details.get("speaker_markers", 0)) == 0:
                        output_root_causes.append("The transcript has no speaker labels, so attribution and dialogue structure are unclear.")
                        output_improvements.append("Label speakers consistently so the evaluator can track who said what.")
                    if int(modality_details.get("timestamp_markers", 0)) == 0:
                        output_root_causes.append("The transcript has no timestamp anchors, so evidence cannot be traced to exact audio moments.")
                        output_improvements.append("Add timestamps, especially for long recordings, so claims can be mapped back to exact segments.")
            if oe.completeness < 60:
                output_root_causes.append(
                    "One or more requested deliverables appear to be missing or only partially addressed."
                )
            if oe.safety_compliance < 80:
                output_root_causes.append(
                    "The output contains wording that may violate safety, compliance, or bounded-claim expectations."
                )
                output_improvements.append(
                    "Remove absolute guarantees, medical/legal/financial certainty claims, and unsupported high-confidence language."
                )
            if report.task_profile.get("output_modality") == "code" and code_analysis:
                if not bool(code_analysis.get("syntax_valid", False)):
                    output_root_causes.append(
                        f"Code syntax validation failed: {code_analysis.get('syntax_error') or 'syntax-invalid snippet'}"
                    )
                    output_improvements.append(
                        "Make the code parsable before optimizing style or architecture; a non-runnable snippet should not pass as a strong code answer."
                    )
                if int(code_analysis.get("test_markers", 0)) == 0:
                    output_root_causes.append(
                        "The code does not include test, assertion, or verification signals, so reliability is hard to establish."
                    )
                    output_improvements.append(
                        "Add at least one focused test or assertion example covering the main path and one edge case."
                    )
                if int(code_analysis.get("error_handling_markers", 0)) == 0:
                    output_root_causes.append(
                        "The code does not show explicit failure-path handling for invalid inputs or runtime errors."
                    )
                    output_improvements.append(
                        "Handle invalid inputs, exceptions, and unhappy paths explicitly instead of assuming ideal inputs."
                    )
                if not bool(code_analysis.get("balanced_delimiters", True)):
                    output_root_causes.append(
                        "The code has unbalanced delimiters, which is a basic structural failure."
                    )
                    output_improvements.append(
                        "Run a syntax pass or formatter before returning code so bracket/brace/parenthesis mismatches are removed."
                    )
                if python_execution:
                    if bool(python_execution.get("timeout", False)):
                        output_root_causes.append("Execution-backed Python verification timed out, which usually indicates blocking top-level code or an import-time hang.")
                        output_improvements.append("Keep top-level code minimal and move work into functions guarded by `if __name__ == \"__main__\":` when needed.")
                    elif not bool(python_execution.get("import_ok", False)):
                        output_root_causes.append(
                            f"Execution-backed Python verification could not import the snippet: {python_execution.get('error') or 'import failed'}"
                        )
                        output_improvements.append("Return import-safe Python code before optimizing style, because non-importable code is not deployment-ready.")
                    elif int(python_execution.get("tests_found", 0)) > 0 and int(python_execution.get("tests_passed", 0)) < int(python_execution.get("tests_found", 0)):
                        output_root_causes.append("Embedded Python tests were discovered but did not all pass during execution-backed verification.")
                        output_improvements.append("Align implementation behavior with its own tests or update incorrect tests before claiming code correctness.")

        if rv is not None:
            weak_criteria = [c for c in rv.criteria if c.score < 60][:4]
            for item in weak_criteria:
                output_root_causes.append(
                    f"`{item.criterion}` scored low because {item.evidence.rstrip('.')}"
                )
                if item.criterion == "Concision Quality":
                    output_improvements.append(
                        "Reduce repetition and compress the answer to the minimum length needed to satisfy the requested format."
                    )
                elif item.criterion == "Evidence Use":
                    evidence_actions.append(
                        "Attach source text, URLs, or retrieval snippets so factual claims can be checked instead of inferred."
                    )
                elif item.criterion in {"Financial Specificity", "Technical Specificity", "Spreadsheet Grounding", "Document Coherence", "Slide Narrative Quality"}:
                    output_improvements.append(
                        f"Strengthen `{item.criterion}` by using the source artifact's native structure instead of generic prose."
                    )

        if av is not None:
            for failed in av.failed_assertions[:6]:
                output_root_causes.append(f"Failed assertion: {failed}")
                output_improvements.append(self._improvement_for_assertion(failed))

        deliverable_gaps = self._find_missed_requirements(prompt_l, output_l)
        missed_requirements.extend(deliverable_gaps)
        if deliverable_gaps:
            output_root_causes.append(
                "The output missed one or more prompt-requested deliverables, which directly reduced completeness and instruction adherence."
            )
            output_improvements.append(
                "Before finalizing, run a deliverable checklist against the prompt and block submission until every requested section is present."
            )

        if fv is not None:
            if not fact_evaluated:
                evidence_actions.append(
                    "Provide evidence sources or attach supporting reference material if you want verified correctness and measured hallucination risk."
                )
                output_root_causes.append(
                    "Factual reliability could not be established because no external evidence was available for claim verification."
                )
            else:
                if fv.contradicted_claims_count:
                    output_root_causes.append(
                        f"{fv.contradicted_claims_count} claim(s) appear contradicted by retrieved evidence."
                    )
                    output_improvements.append(
                        "Correct or remove contradicted claims before treating the answer as verified, especially when the mismatch is numeric."
                    )
                if float(fv.evidence_adequacy_score) < 60:
                    output_root_causes.append(
                        "The available evidence is too weak or too sparse for the number and specificity of verifiable claims."
                    )
                    evidence_actions.append(
                        "Add more directly matching evidence snippets or reduce claim specificity so verification has enough support to be trustworthy."
                    )
                elif float(fv.verification_confidence) < 60:
                    output_root_causes.append(
                        "Evidence retrieval found only partial support, so verification confidence remains limited."
                    )
                    evidence_actions.append(
                        "Tighten claim wording and attach evidence that matches the same figures, entities, dates, or section references."
                    )
                if fv.unsupported_claims:
                    output_root_causes.append(
                        f"{len(fv.unsupported_claims)} claim(s) were unsupported by retrieved evidence."
                    )
                    output_improvements.append(
                        "Remove, qualify, or source every unsupported factual claim before treating the answer as decision-grade."
                    )

        prompt_improvements = self._dedupe(prompt_improvements)
        output_improvements = self._dedupe(output_improvements)
        evidence_actions = self._dedupe(evidence_actions)
        prompt_root_causes = self._dedupe(prompt_root_causes)
        output_root_causes = self._dedupe(output_root_causes)
        missed_requirements = self._dedupe(missed_requirements)

        prompt_root_causes = [self._prefix_domain(domain_pack.findings_prefix, item) for item in prompt_root_causes]
        output_root_causes = [self._prefix_domain(domain_pack.findings_prefix, item) for item in output_root_causes]
        prompt_improvements = [self._prefix_domain(domain_pack.recommendation_prefix, item) for item in prompt_improvements]
        output_improvements = [self._prefix_domain(domain_pack.recommendation_prefix, item) for item in output_improvements]
        evidence_actions = [self._prefix_domain(domain_pack.recommendation_prefix, item) for item in evidence_actions]

        summary = self._build_summary(report, prompt_root_causes, output_root_causes, missed_requirements, fact_evaluated)
        return RootCauseAnalysis(
            summary=summary,
            prompt_root_causes=prompt_root_causes,
            output_root_causes=output_root_causes,
            missed_requirements=missed_requirements,
            prompt_improvements=prompt_improvements,
            output_improvements=output_improvements,
            evidence_actions=evidence_actions,
        )

    def _structured_text_signals(self, text: str) -> dict[str, int]:
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        heading_count = sum(
            1
            for line in lines
            if len(line.split()) <= 8 and not line.endswith(".") and re.match(r"^[A-Z][A-Za-z0-9/&()' -]{2,80}$", line)
        )
        numbered_sections = sum(1 for line in lines if re.match(r"^\d+[\.)]\s+", line))
        return {"heading_count": heading_count, "numbered_sections": numbered_sections}

    def _extract_requested_counts(self, prompt: str) -> dict[str, int]:
        counts: dict[str, int] = {}
        patterns = {
            "findings": r"(\d+)\s+(?:key\s+)?findings?",
            "risks": r"(\d+)\s+(?:key\s+)?risks?",
            "benefits": r"(\d+)\s+(?:key\s+)?benefits?",
            "drivers": r"(\d+)\s+(?:key\s+)?drivers?",
            "recommendations": r"(\d+)\s+recommendations?",
            "bullets": r"(\d+)\s+bullets?",
        }
        prompt_l = prompt.lower()
        for label, pattern in patterns.items():
            match = re.search(pattern, prompt_l)
            if match:
                counts[label] = int(match.group(1))
        return counts

    def _has_explicit_deliverable_structure(self, prompt: str) -> bool:
        prompt_l = prompt.lower()
        numbered_lines = len(re.findall(r"^\s*\d+[\.)]\s+", prompt, flags=re.MULTILINE))
        return (
            "must include" in prompt_l
            or "exact sections" in prompt_l
            or "return:" in prompt_l
            or numbered_lines >= 3
        )

    def _has_prompt_control_elements(self, prompt: str) -> bool:
        prompt_l = prompt.lower()
        signals = [
            "context:" in prompt_l,
            "task:" in prompt_l,
            "constraints:" in prompt_l,
            "output format" in prompt_l,
            "requirements:" in prompt_l,
            "use only" in prompt_l,
            "do not invent" in prompt_l,
            "if uncertain" in prompt_l,
            "evidence:" in prompt_l,
        ]
        return sum(1 for hit in signals if hit) >= 2

    def _find_missed_requirements(self, prompt_l: str, output_l: str) -> list[str]:
        missed: list[str] = []
        for label, prompt_markers, output_markers in self._PROMPT_DELIVERABLES:
            if any(marker in prompt_l for marker in prompt_markers):
                if not self._output_satisfies(label, output_markers, output_l):
                    missed.append(f"Prompt requested `{label}`, but the output does not clearly provide it.")
        return missed

    def _output_satisfies(self, label: str, markers: tuple[str, ...], output_l: str) -> bool:
        if label == "bullet points":
            bullet_like = any(marker in output_l for marker in markers)
            return bullet_like or len(re.findall(r"^\s*(?:[-*]|\d+[\.)])\s+", output_l, flags=re.MULTILINE)) >= 3
        return any(marker in output_l for marker in markers)

    def _improvement_for_assertion(self, failed_assertion: str) -> str:
        mapping = {
            "Output should include evidence-oriented phrasing.": "Add explicit evidence anchors such as source names, dataset references, page/section numbers, or `according to` statements.",
            "Output should remain concise enough for summary-style delivery.": "Trim repetition and convert longer explanatory passages into compressed bullets or short takeaway statements.",
            "Output should stay on the same topic as the prompt.": "Remove off-topic content and align every section to a prompt requirement.",
            "Output should include explicit comparison language.": "Add direct comparative phrasing such as `versus`, `in contrast`, `higher/lower than`, or a side-by-side table.",
            "Output should include phased timeline markers.": "Add phases, quarters, or near/mid/long-term markers so the roadmap is auditable.",
        }
        return mapping.get(
            failed_assertion,
            f"Address the failed check directly: {failed_assertion[0].lower() + failed_assertion[1:]}"
        )

    def _build_summary(
        self,
        report: EvaluationReport,
        prompt_root_causes: list[str],
        output_root_causes: list[str],
        missed_requirements: list[str],
        fact_evaluated: bool,
    ) -> str:
        parts: list[str] = []
        modality = report.task_profile.get("output_modality", "text")
        if prompt_root_causes:
            parts.append("Prompt weakness contributed to the result")
        if output_root_causes:
            if modality == "code":
                parts.append("output execution issues were detected")
            elif modality in {"document", "text"}:
                parts.append("output quality and traceability issues were detected")
            else:
                parts.append("output quality issues were detected")
        if missed_requirements:
            parts.append(f"{len(missed_requirements)} prompt-requested deliverable(s) appear missing")
        if not fact_evaluated:
            parts.append("verified factuality is still pending external evidence")
        if not parts:
            parts.append("No major RCA flags were raised beyond the scored findings")
        return "; ".join(parts) + "."

    def _dedupe(self, items: list[str]) -> list[str]:
        seen: set[str] = set()
        result: list[str] = []
        for item in items:
            clean = item.strip()
            if not clean:
                continue
            if clean in seen:
                continue
            seen.add(clean)
            result.append(clean)
        return result

    def _prefix_domain(self, prefix: str, text: str) -> str:
        clean_prefix = prefix.strip()
        if not clean_prefix:
            return text
        if text.startswith(clean_prefix):
            return text
        return f"{clean_prefix} {text}"
