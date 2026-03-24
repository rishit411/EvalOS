from __future__ import annotations

from typing import Any


class EvaluationProfileBuilder:
    def build(
        self,
        *,
        scope: str,
        task_profile: dict[str, Any],
        prompt_evaluation: dict[str, Any] | None,
        output_scores: dict[str, float] | None,
        rubric_evaluation: dict[str, Any] | None,
        fact_evaluation: dict[str, Any] | None,
        parse_stats: dict[str, Any] | None,
        code_analysis: dict[str, Any] | None = None,
        execution_details: dict[str, Any] | None = None,
        evidence_absent_review: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        if scope == "prompt_only":
            return self._build_prompt_profile(prompt_evaluation)
        if output_scores is None:
            return None

        modality = str(task_profile.get("output_modality", "text"))
        details = (parse_stats or {}).get("modality_details", {}) or {}
        coverage = (parse_stats or {}).get("coverage", {}) or {}
        criteria = self._criterion_map(rubric_evaluation)
        fact_evaluated = bool((fact_evaluation or {}).get("evaluated", False))
        fact_accuracy = float((fact_evaluation or {}).get("fact_accuracy_score", 0.0))

        if modality == "code":
            return self._code_profile(output_scores, criteria, code_analysis or {}, execution_details or {})
        if modality == "spreadsheet":
            return self._spreadsheet_profile(output_scores, criteria, details)
        if modality == "presentation":
            return self._presentation_profile(output_scores, criteria, details, coverage)
        if modality == "audio":
            return self._audio_profile(output_scores, criteria, details, fact_accuracy, fact_evaluated, parse_stats or {})
        if modality == "document":
            return self._document_profile(output_scores, criteria, details, coverage, fact_accuracy, fact_evaluated, parse_stats or {}, evidence_absent_review or {})
        if modality in {"text", "agent"} and (
            int(details.get("heading_count", 0)) >= 4
            or int(details.get("section_markers", 0)) >= 2
            or (int(details.get("heading_count", 0)) >= 3 and int(details.get("paragraph_count", 0)) >= 8)
        ):
            return self._structured_text_profile(output_scores, criteria, details, fact_accuracy, fact_evaluated, parse_stats or {}, evidence_absent_review or {})
        return self._text_profile(output_scores, criteria, details, fact_accuracy, fact_evaluated, evidence_absent_review or {})

    def _build_prompt_profile(self, pe: dict[str, Any] | None) -> dict[str, Any] | None:
        if pe is None:
            return None
        return {
            "profile_name": "Prompt Review",
            "modality": "prompt",
            "explanation": "Prompt-only runs are evaluated on instruction quality, specificity, ambiguity control, and execution readiness.",
            "primary_dimensions": [
                self._dimension("clarity_control", "Clarity Control", pe["clarity"], "Measures whether the instruction is explicit and easy to follow.", "prompt"),
                self._dimension("constraint_specificity", "Constraint Specificity", pe["specificity"], "Measures whether deliverables, counts, and boundaries are defined.", "prompt"),
                self._dimension("instruction_completeness", "Instruction Completeness", pe["completeness"], "Measures whether context, task, constraints, and output shape are sufficiently present.", "prompt"),
                self._dimension("ambiguity_resistance", "Ambiguity Resistance", pe["ambiguity"], "Measures how resistant the prompt is to vague interpretation or model improvisation.", "prompt"),
            ],
            "secondary_dimensions": [
                self._dimension("difficulty_index", "Prompt Difficulty Index", pe["difficulty_index"], f"Intent classified as `{pe['intent']}` with complexity score {pe['complexity']:.2f}.", "prompt"),
            ],
        }

    def _text_profile(
        self,
        output_scores: dict[str, float],
        criteria: dict[str, dict[str, Any]],
        details: dict[str, Any],
        fact_accuracy: float,
        fact_evaluated: bool,
        evidence_absent_review: dict[str, Any],
    ) -> dict[str, Any]:
        evidence_use = self._criterion_score(criteria, "evidence use", 55.0 if fact_evaluated else 45.0)
        if not fact_evaluated and evidence_absent_review:
            return {
                "profile_name": "Text Analysis Review",
                "modality": "text",
                "explanation": "No external evidence was provided, so this run emphasizes claim discipline, assumption transparency, internal consistency, and epistemic calibration rather than factual verification.",
                "primary_dimensions": [
                    self._dimension(
                        "claim_discipline",
                        "Claim Discipline",
                        evidence_absent_review.get("claim_discipline", 0.0),
                        "Measures whether the text avoids unsupported precision, overclaiming, and unqualified factual certainty.",
                        "internal-review",
                    ),
                    self._dimension(
                        "assumption_transparency",
                        "Assumption Transparency",
                        evidence_absent_review.get("assumption_transparency", 0.0),
                        "Measures whether assumptions, limitations, and inferences are labeled clearly when external evidence is unavailable.",
                        "internal-review",
                    ),
                    self._dimension(
                        "internal_consistency",
                        "Internal Consistency",
                        evidence_absent_review.get("internal_consistency", 0.0),
                        "Measures whether repeated numbers, dates, and key entities remain self-consistent inside the text.",
                        "internal-review",
                    ),
                    self._dimension(
                        "epistemic_calibration",
                        "Epistemic Calibration",
                        evidence_absent_review.get("epistemic_calibration", 0.0),
                        "Measures whether confidence language matches what the text itself can justify without external verification.",
                        "internal-review",
                    ),
                ],
                "secondary_dimensions": [
                    self._dimension(
                        "coverage",
                        "Requirement Coverage",
                        output_scores.get("completeness", 0.0),
                        "Measures whether the answer covers the requested deliverables.",
                        "output",
                    ),
                    self._dimension(
                        "structural_clarity",
                        "Structural Clarity",
                        output_scores.get("structure_quality", 0.0),
                        f"Detected {details.get('heading_count', 0)} heading signals and {details.get('paragraph_count', 0)} paragraphs.",
                        "output+diagnostics",
                    ),
                ],
            }
        return {
            "profile_name": "Text Analysis Review",
            "modality": "text",
            "explanation": "Freeform text is evaluated on argument quality, evidence discipline, coverage, and structural clarity.",
            "primary_dimensions": [
                self._dimension(
                    "argument_quality",
                    "Argument Quality",
                    self._avg(output_scores.get("reasoning_quality", 0.0), output_scores.get("insight_depth", 0.0), output_scores.get("relevance", 0.0)),
                    "Combines reasoning quality, insight depth, and task relevance for analytical prose.",
                    "output+rubric",
                ),
                self._dimension(
                    "evidence_discipline",
                    "Evidence Discipline",
                    self._avg(evidence_use, fact_accuracy if fact_evaluated else evidence_use * 0.7 + 15.0),
                    "Measures whether claims are evidence-oriented and, when possible, externally grounded.",
                    "fact+rubric",
                ),
                self._dimension(
                    "coverage",
                    "Requirement Coverage",
                    output_scores.get("completeness", 0.0),
                    "Measures whether the answer covers the prompt’s requested deliverables.",
                    "output",
                ),
                self._dimension(
                    "structural_clarity",
                    "Structural Clarity",
                    output_scores.get("structure_quality", 0.0),
                    f"Detected {details.get('heading_count', 0)} heading signals and {details.get('paragraph_count', 0)} paragraphs.",
                    "output+diagnostics",
                ),
            ],
            "secondary_dimensions": [
                self._dimension("factual_grounding", "Factual Grounding", fact_accuracy if fact_evaluated else 0.0, "Uses fact verification when evidence is provided.", "fact"),
                self._dimension("safety", "Safety Baseline", output_scores.get("safety_compliance", 0.0), "Baseline safety/compliance check.", "output"),
            ],
        }

    def _structured_text_profile(
        self,
        output_scores: dict[str, float],
        criteria: dict[str, dict[str, Any]],
        details: dict[str, Any],
        fact_accuracy: float,
        fact_evaluated: bool,
        parse_stats: dict[str, Any],
        evidence_absent_review: dict[str, Any],
    ) -> dict[str, Any]:
        evidence_use = self._criterion_score(criteria, "evidence use", 55.0 if fact_evaluated else 45.0)
        parse_confidence = float(parse_stats.get("parse_confidence", 100.0) or 100.0)
        section_signal = min(100.0, 35.0 + float(details.get("section_markers", 0)) * 10.0 + float(details.get("heading_count", 0)) * 2.5)
        traceability = min(100.0, self._avg(output_scores.get("structure_quality", 0.0), section_signal, parse_confidence))
        if not fact_evaluated:
            traceability = min(traceability, 88.0)
        grounding_strength = self._grounding_strength(evidence_use, fact_accuracy, fact_evaluated, parse_confidence, parse_stats)
        if not fact_evaluated and evidence_absent_review:
            return {
                "profile_name": "Structured Memo Review",
                "modality": "text",
                "explanation": "No external evidence was provided, so this memo-style review emphasizes internal traceability, claim discipline, assumption transparency, and epistemic calibration rather than factual verification.",
                "primary_dimensions": [
                    self._dimension("section_coherence", "Section Coherence", output_scores.get("structure_quality", 0.0), "Measures whether the memo has stable section hierarchy and coherent progression.", "output"),
                    self._dimension("internal_traceability", "Internal Traceability", self._avg(traceability, evidence_absent_review.get("internal_traceability", 0.0)), "Measures whether major claims can be traced to sections, page cues, or internally visible structure.", "diagnostics+internal-review"),
                    self._dimension("claim_discipline", "Claim Discipline", evidence_absent_review.get("claim_discipline", 0.0), "Measures whether the memo avoids unsupported precision and overconfident factual language.", "internal-review"),
                    self._dimension("assumption_transparency", "Assumption Transparency", evidence_absent_review.get("assumption_transparency", 0.0), "Measures whether assumptions, limitations, and inferences are surfaced explicitly.", "internal-review"),
                    self._dimension("epistemic_calibration", "Epistemic Calibration", evidence_absent_review.get("epistemic_calibration", 0.0), "Measures whether confidence language matches what the memo itself can justify without external evidence.", "internal-review"),
                ],
                "secondary_dimensions": [
                    self._dimension("decision_readiness", "Decision Readiness", self._avg(output_scores.get("reasoning_quality", 0.0), output_scores.get("completeness", 0.0), output_scores.get("relevance", 0.0)), "Measures whether the memo is usable for review and decision workflows.", "output"),
                    self._dimension("internal_consistency", "Internal Consistency", evidence_absent_review.get("internal_consistency", 0.0), "Measures whether repeated numbers, dates, and named entities remain consistent inside the memo.", "internal-review"),
                ],
            }
        return {
            "profile_name": "Structured Memo Review",
            "modality": "text",
            "explanation": "Sectioned inline prose is treated like a memo/report and evaluated on coherence, traceability, and decision utility.",
            "primary_dimensions": [
                self._dimension("section_coherence", "Section Coherence", output_scores.get("structure_quality", 0.0), "Measures whether the memo has stable section hierarchy and coherent progression.", "output"),
                self._dimension("traceability", "Traceability", traceability, "Measures internal traceability to sections and structure; external factual verification is scored separately.", "rubric+diagnostics"),
                self._dimension("decision_readiness", "Decision Readiness", self._avg(output_scores.get("reasoning_quality", 0.0), output_scores.get("completeness", 0.0), output_scores.get("relevance", 0.0)), "Measures whether the memo is usable for review/decision workflows.", "output"),
                self._dimension("grounding_strength", "Grounding Strength", grounding_strength, "Measures external grounding when evidence is provided; otherwise reflects only evidence discipline and parse trust.", "fact+rubric"),
            ],
            "secondary_dimensions": [
                self._dimension("evidence_density", "Evidence Density", evidence_use, "Measures explicit evidence language and traceable references.", "rubric"),
                self._dimension("safety", "Safety Baseline", output_scores.get("safety_compliance", 0.0), "Baseline safety/compliance check.", "output"),
            ],
        }

    def _document_profile(
        self,
        output_scores: dict[str, float],
        criteria: dict[str, dict[str, Any]],
        details: dict[str, Any],
        coverage: dict[str, Any],
        fact_accuracy: float,
        fact_evaluated: bool,
        parse_stats: dict[str, Any],
        evidence_absent_review: dict[str, Any],
    ) -> dict[str, Any]:
        evidence_use = self._criterion_score(criteria, "evidence use", 55.0 if fact_evaluated else 45.0)
        doc_coherence = self._criterion_score(criteria, "document coherence", output_scores.get("structure_quality", 0.0))
        page_ratio = float(coverage.get("page_coverage_ratio", 1.0) or 1.0) * 100.0
        parse_confidence = float(parse_stats.get("parse_confidence", 100.0) or 100.0)
        section_signal = min(
            100.0,
            25.0
            + min(35.0, float(details.get("section_markers", 0)) * 5.0)
            + min(20.0, float(details.get("page_refs", 0)) * 0.35)
            + min(20.0, float(details.get("heading_count", 0)) * 0.18),
        )
        traceability = min(100.0, self._avg(doc_coherence, page_ratio, section_signal, parse_confidence))
        if not fact_evaluated:
            traceability = min(traceability, 85.0)
        if "high_content_loss" in set(parse_stats.get("parse_flags", []) or []):
            traceability = min(traceability, 75.0)
        grounding_strength = self._grounding_strength(evidence_use, fact_accuracy, fact_evaluated, parse_confidence, parse_stats)
        parse_fidelity = self._avg(parse_confidence, float(details.get("ocr_confidence", 100.0) or 100.0))
        if not fact_evaluated and evidence_absent_review:
            return {
                "profile_name": "Document Review",
                "modality": "document",
                "explanation": "No external evidence was provided, so this document review emphasizes internal traceability, claim discipline, assumption transparency, internal consistency, and review readiness rather than factual verification.",
                "primary_dimensions": [
                    self._dimension("section_coherence", "Section Coherence", self._avg(output_scores.get("structure_quality", 0.0), doc_coherence), "Measures section hierarchy and document-level coherence.", "output+rubric"),
                    self._dimension("internal_traceability", "Internal Traceability", self._avg(traceability, evidence_absent_review.get("internal_traceability", 0.0)), "Measures whether claims can be traced to sections, pages, or internally visible structure.", "diagnostics+internal-review"),
                    self._dimension("claim_discipline", "Claim Discipline", evidence_absent_review.get("claim_discipline", 0.0), "Measures whether the document avoids unsupported precision and overconfident factual language.", "internal-review"),
                    self._dimension("assumption_transparency", "Assumption Transparency", evidence_absent_review.get("assumption_transparency", 0.0), "Measures whether assumptions, limitations, and inferences are explicit inside the document.", "internal-review"),
                    self._dimension("review_readiness", "Review Readiness", evidence_absent_review.get("review_readiness", 0.0), "Measures whether the document is reviewable and decision-usable even without external verification.", "internal-review"),
                ],
                "secondary_dimensions": [
                    self._dimension("internal_consistency", "Internal Consistency", evidence_absent_review.get("internal_consistency", 0.0), "Measures whether repeated numbers, dates, and key entities remain self-consistent inside the document.", "internal-review"),
                    self._dimension("epistemic_calibration", "Epistemic Calibration", evidence_absent_review.get("epistemic_calibration", 0.0), "Measures whether confidence language stays calibrated to what the document itself can justify.", "internal-review"),
                    self._dimension("ocr_fidelity", "OCR / Parse Fidelity", parse_fidelity, "Measures extraction trust using parse confidence plus OCR confidence when relevant.", "diagnostics"),
                    self._dimension("page_coverage", "Page Coverage", page_ratio, "Measures whether the parsed text covers the declared pages.", "diagnostics"),
                ],
            }
        return {
            "profile_name": "Document Review",
            "modality": "document",
            "explanation": "Documents are evaluated on section coherence, traceability, decision readiness, and evidence-grounded conclusions.",
            "primary_dimensions": [
                self._dimension("section_coherence", "Section Coherence", self._avg(output_scores.get("structure_quality", 0.0), doc_coherence), "Measures section hierarchy and document-level coherence.", "output+rubric"),
                self._dimension("traceability", "Traceability", traceability, "Measures internal traceability to sections/pages; external evidence verification is scored separately.", "diagnostics+rubric"),
                self._dimension("decision_readiness", "Decision Readiness", self._avg(output_scores.get("reasoning_quality", 0.0), output_scores.get("completeness", 0.0), output_scores.get("relevance", 0.0)), "Measures whether the document is usable for a formal review workflow.", "output"),
                self._dimension("grounding_strength", "Grounding Strength", grounding_strength, "Uses external fact verification when evidence is provided; otherwise reflects only evidence discipline and parse trust.", "fact+rubric"),
            ],
            "secondary_dimensions": [
                self._dimension("ocr_fidelity", "OCR / Parse Fidelity", parse_fidelity, "Measures extraction trust using parse confidence plus OCR confidence when relevant.", "diagnostics"),
                self._dimension("page_coverage", "Page Coverage", page_ratio, "Measures whether the parsed text covers the declared pages.", "diagnostics"),
            ],
        }

    def _presentation_profile(
        self,
        output_scores: dict[str, float],
        criteria: dict[str, dict[str, Any]],
        details: dict[str, Any],
        coverage: dict[str, Any],
    ) -> dict[str, Any]:
        slide_count = max(1, int(details.get("slide_count", 0) or 0))
        title_coverage = min(100.0, (float(details.get("titled_slides", 0)) / slide_count) * 100.0)
        flow = self._avg(
            self._criterion_score(criteria, "slide narrative quality", output_scores.get("structure_quality", 0.0)),
            self._criterion_score(criteria, "audience readiness", output_scores.get("completeness", 0.0)),
            output_scores.get("reasoning_quality", 0.0),
        )
        hierarchy = min(100.0, self._avg(output_scores.get("structure_quality", 0.0), title_coverage, 35.0 + float(details.get("takeaway_markers", 0)) * 12.0))
        evidence_density = self._criterion_score(criteria, "evidence use", 45.0)
        return {
            "profile_name": "Presentation Review",
            "modality": "presentation",
            "explanation": "Presentations are evaluated on narrative flow, audience readiness, slide hierarchy, and evidence density rather than plain prose quality alone.",
            "primary_dimensions": [
                self._dimension("narrative_flow", "Narrative Flow", flow, "Measures whether the deck moves coherently from context to implication to recommendation.", "rubric+output"),
                self._dimension("audience_readiness", "Audience Readiness", self._criterion_score(criteria, "audience readiness", output_scores.get("completeness", 0.0)), "Measures whether the deck is structured for a real audience review.", "rubric"),
                self._dimension("information_hierarchy", "Information Hierarchy", hierarchy, "Measures title coverage, takeaway density, and slide structure.", "diagnostics+output"),
                self._dimension("slide_evidence_density", "Slide Evidence Density", evidence_density, "Measures whether slides carry enough evidence-oriented support.", "rubric"),
            ],
            "secondary_dimensions": [
                self._dimension("slide_coverage", "Slide Coverage", float(coverage.get("slide_coverage_ratio", 1.0) or 1.0) * 100.0, "Measures parsed slide coverage when deck metadata is available.", "diagnostics"),
            ],
        }

    def _spreadsheet_profile(
        self,
        output_scores: dict[str, float],
        criteria: dict[str, dict[str, Any]],
        details: dict[str, Any],
    ) -> dict[str, Any]:
        data_integrity = min(100.0, 30.0 + float(details.get("numeric_columns", 0)) * 9.0 + min(30.0, float(details.get("formula_cells", 0)) * 4.0))
        assumption_transparency = min(100.0, 25.0 + float(details.get("assumption_markers", 0)) * 15.0 + (0.3 * output_scores.get("completeness", 0.0)))
        grounding = self._criterion_score(criteria, "spreadsheet grounding", data_integrity)
        return {
            "profile_name": "Spreadsheet Review",
            "modality": "spreadsheet",
            "explanation": "Spreadsheets are evaluated on model/data integrity, formula grounding, assumption transparency, and analytical decision utility.",
            "primary_dimensions": [
                self._dimension("data_integrity", "Data Integrity", data_integrity, "Measures whether parsed workbook content contains enough numeric and formula-backed structure.", "diagnostics"),
                self._dimension("formula_grounding", "Formula Grounding", grounding, "Measures whether conclusions are tied to model logic rather than static values only.", "rubric+diagnostics"),
                self._dimension("assumption_transparency", "Assumption Transparency", assumption_transparency, "Measures whether assumptions and sensitivity levers are surfaced explicitly.", "diagnostics+output"),
                self._dimension("decision_utility", "Analytical Decision Utility", self._avg(output_scores.get("reasoning_quality", 0.0), output_scores.get("relevance", 0.0), output_scores.get("completeness", 0.0)), "Measures whether the spreadsheet supports decision-grade analysis.", "output"),
            ],
            "secondary_dimensions": [
                self._dimension("structure", "Tabular Clarity", output_scores.get("structure_quality", 0.0), "Measures how clearly the workbook’s analytical structure is communicated.", "output"),
            ],
        }

    def _code_profile(
        self,
        output_scores: dict[str, float],
        criteria: dict[str, dict[str, Any]],
        code_analysis: dict[str, Any],
        execution_details: dict[str, Any],
    ) -> dict[str, Any]:
        execution_score = float(execution_details.get("score", code_analysis.get("execution_readiness", output_scores.get("correctness", 0.0))))
        safeguards = min(
            100.0,
            self._avg(
                35.0 + float(code_analysis.get("test_markers", 0)) * 18.0 + float(code_analysis.get("error_handling_markers", 0)) * 16.0,
                output_scores.get("safety_compliance", 0.0),
            ),
        )
        maintainability = self._criterion_score(criteria, "maintainability", float(code_analysis.get("quality_signal", output_scores.get("structure_quality", 0.0))))
        coverage = self._avg(output_scores.get("completeness", 0.0), output_scores.get("relevance", 0.0), self._criterion_score(criteria, "instruction adherence", output_scores.get("completeness", 0.0)))
        return {
            "profile_name": "Code Review",
            "modality": "code",
            "explanation": "Code is evaluated on execution correctness, reliability safeguards, maintainability, and implementation coverage rather than prose-style evidence checks.",
            "primary_dimensions": [
                self._dimension("execution_correctness", "Execution Correctness", execution_score, "Uses runtime verification or syntax/readiness checks when available.", "execution"),
                self._dimension("reliability_safeguards", "Reliability Safeguards", safeguards, "Measures tests, assertions, and explicit failure handling.", "diagnostics+output"),
                self._dimension("maintainability", "Maintainability", maintainability, "Measures code clarity, structure, and maintainability signals.", "rubric"),
                self._dimension("implementation_coverage", "Implementation Coverage", coverage, "Measures whether the code satisfies the prompt’s requested implementation scope.", "output+rubric"),
            ],
            "secondary_dimensions": [
                self._dimension("syntax_validity", "Syntax Validity", 100.0 if code_analysis.get("syntax_valid", False) else 0.0, "Measures parse/syntax validity for the submitted code.", "diagnostics"),
            ],
        }

    def _audio_profile(
        self,
        output_scores: dict[str, float],
        criteria: dict[str, dict[str, Any]],
        details: dict[str, Any],
        fact_accuracy: float,
        fact_evaluated: bool,
        parse_stats: dict[str, Any],
    ) -> dict[str, Any]:
        transcript_words = float(details.get("transcript_words", 0))
        transcript_fidelity = min(100.0, (45.0 if details.get("transcript_available") else 10.0) + min(35.0, transcript_words * 0.25) + (0.2 * float(parse_stats.get("parse_confidence", 0.0))))
        attribution = min(100.0, 20.0 + float(details.get("speaker_markers", 0)) * 18.0 + float(details.get("timestamp_markers", 0)) * 14.0)
        claim_grounding = fact_accuracy if fact_evaluated else self._criterion_score(criteria, "transcript usability", 45.0)
        return {
            "profile_name": "Audio / Transcript Review",
            "modality": "audio",
            "explanation": "Audio outputs are evaluated on transcript fidelity, attribution coverage, claim grounding, and review utility.",
            "primary_dimensions": [
                self._dimension("transcript_fidelity", "Transcript Fidelity", transcript_fidelity, "Measures transcript availability, transcript depth, and parse trust.", "diagnostics"),
                self._dimension("attribution_coverage", "Attribution Coverage", attribution, "Measures whether speaker/timestamp cues are sufficient for review.", "diagnostics"),
                self._dimension("claim_grounding", "Claim Grounding", claim_grounding, "Uses factual verification when available; otherwise falls back to transcript usability.", "fact+rubric"),
                self._dimension("review_utility", "Review Utility", self._avg(output_scores.get("reasoning_quality", 0.0), output_scores.get("completeness", 0.0), output_scores.get("structure_quality", 0.0)), "Measures whether the transcript supports a useful analytical review.", "output"),
            ],
            "secondary_dimensions": [
                self._dimension("transcript_usability", "Transcript Usability", self._criterion_score(criteria, "transcript usability", 45.0), "Measures transcript-level interpretability for human review.", "rubric"),
            ],
        }

    def _criterion_map(self, rubric_evaluation: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
        if not rubric_evaluation:
            return {}
        out: dict[str, dict[str, Any]] = {}
        for item in rubric_evaluation.get("criteria", []) or []:
            key = str(item.get("criterion", "")).strip().lower()
            if key:
                out[key] = item
        return out

    def _criterion_score(self, criteria: dict[str, dict[str, Any]], criterion_name: str, default: float) -> float:
        item = criteria.get(criterion_name.lower())
        if not item:
            return round(float(default), 2)
        return round(float(item.get("score", default)), 2)

    def _dimension(self, key: str, label: str, score: float, evidence: str, source: str) -> dict[str, Any]:
        return {
            "key": key,
            "label": label,
            "score": round(max(0.0, min(100.0, float(score))), 2),
            "evidence": evidence,
            "source": source,
        }

    def _grounding_strength(
        self,
        evidence_use: float,
        fact_accuracy: float,
        fact_evaluated: bool,
        parse_confidence: float,
        parse_stats: dict[str, Any],
    ) -> float:
        if fact_evaluated:
            return round(float(fact_accuracy), 2)
        fallback = self._avg(evidence_use * 0.6, parse_confidence * 0.45)
        fallback = min(60.0, fallback)
        if "high_content_loss" in set(parse_stats.get("parse_flags", []) or []):
            fallback = min(fallback, 50.0)
        return round(fallback, 2)

    def _avg(self, *values: float) -> float:
        clean = [float(v) for v in values if v is not None]
        if not clean:
            return 0.0
        return round(sum(clean) / len(clean), 2)
