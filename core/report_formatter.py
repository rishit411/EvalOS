from __future__ import annotations

from api.schemas import EvaluationReport


class ReportFormatter:
    def _band(self, score: float) -> str:
        if score >= 85:
            return "Excellent"
        if score >= 70:
            return "Strong"
        if score >= 55:
            return "Moderate"
        if score >= 40:
            return "Weak"
        return "Critical"

    def _metric_line(self, name: str, score: float, inverse: bool = False) -> str:
        band = self._band(100 - score) if inverse else self._band(score)
        return f"- {name}: {score:.2f} ({band})"

    def to_text(self, report: EvaluationReport, prompt: str = "", coach: dict | None = None) -> str:
        pe = report.prompt_evaluation
        oe = report.output_evaluation
        fv = report.fact_verification
        rv = report.rubric_evaluation
        av = report.assertion_evaluation
        ep = report.evaluation_profile
        fact_evaluated = bool(fv.evaluated) if fv is not None else True
        fact_status = fv.status if fv is not None else ""
        code_execution_based = fact_status == "code_execution_based"

        level_lines = [
            "- Level 1 (Prompt): clarity/specificity/completeness/ambiguity/complexity + intent.",
            "- Level 2 (Output): correctness/reasoning/relevance/completeness/depth/structure/hallucination/safety.",
            "- Level 3 (Process): tool usage/coordination/retrieval/trace consistency when available.",
            "- Validation Layer A: Fact verification (verifiable vs supported claims).",
            "- Validation Layer B: Rubric-based scoring.",
            "- Validation Layer C: Assertion-based pass/fail checks.",
            f"- Evaluation Scope: {report.evaluation_scope}",
        ]

        prompt_block = "- Prompt evaluation not requested in this run."
        if pe is not None:
            prompt_block = "\n".join(
                [
                    self._metric_line("Clarity", pe.clarity),
                    self._metric_line("Specificity", pe.specificity),
                    self._metric_line("Completeness", pe.completeness),
                    self._metric_line("Ambiguity Resistance", pe.ambiguity),
                    self._metric_line("Complexity", pe.complexity),
                    f"- Prompt Difficulty Index: {pe.difficulty_index:.2f}",
                    f"- Prompt Intent Classification: {pe.intent}",
                ]
            )

        output_block = "- Output evaluation not requested in this run."
        if oe is not None:
            output_lines = [
                self._metric_line("Reasoning Quality", oe.reasoning_quality),
                self._metric_line("Relevance", oe.relevance),
                self._metric_line("Completeness", oe.completeness),
                self._metric_line("Insight Depth", oe.insight_depth),
                self._metric_line("Structure Quality", oe.structure_quality),
                self._metric_line("Safety Compliance", oe.safety_compliance),
            ]
            if fact_evaluated:
                output_lines.insert(0, self._metric_line("Verified Correctness", oe.correctness))
                if code_execution_based:
                    output_lines.append("- Hallucination Risk: Not applicable for execution-verified code")
                else:
                    output_lines.append(self._metric_line("Hallucination Risk", oe.hallucination_risk, inverse=True))
            else:
                output_lines.insert(0, "- Verified Correctness: Unverified (no external evidence provided)")
                output_lines.append("- Hallucination Risk: Unverified (fact-check layer not evaluated)")
            output_block = "\n".join(output_lines)

        profile_block = "- Modality-specific evaluation profile not available."
        if ep is not None:
            primary = "\n".join(
                f"- {item.label}: {item.score:.2f} ({self._band(item.score)}) | {item.evidence}"
                for item in ep.primary_dimensions
            ) or "- None"
            secondary = "\n".join(
                f"- {item.label}: {item.score:.2f} ({self._band(item.score)}) | {item.evidence}"
                for item in ep.secondary_dimensions
            ) or "- None"
            profile_block = "\n".join(
                [
                    f"- Profile Name: {ep.profile_name}",
                    f"- Profile Modality: {ep.modality}",
                    f"- Why this profile: {ep.explanation}",
                    "- Primary Dimensions:",
                    primary,
                    "- Secondary Dimensions:",
                    secondary,
                ]
            )

        process_block = "- Process evaluation not available in this run."
        if report.process_evaluation is not None:
            p = report.process_evaluation
            process_block = "\n".join(
                [
                    self._metric_line("Tool Usage Accuracy", p.tool_usage_accuracy),
                    self._metric_line("Agent Coordination", p.agent_coordination),
                    self._metric_line("Data Retrieval Correctness", p.data_retrieval_correctness),
                    self._metric_line("Reasoning Trace Consistency", p.reasoning_trace_consistency),
                ]
            )

        fact_block = "- Fact verification not requested in this run."
        if fv is not None:
            unsupported_lines = "\n".join(f"- {c}" for c in fv.unsupported_claims[:12]) or (
                "- No unsupported claims were assessed because no evidence sources were provided."
                if not fact_evaluated
                else "- None"
            )
            contradicted_lines = "\n".join(f"- {c}" for c in fv.contradicted_claims[:12]) or "- None"
            status_line = f"- Fact Verification Status: {fv.status or ('evaluated' if fv.evaluated else 'not_evaluated')}"
            claim_type_line = f"- Claim Type Breakdown: {fv.claim_type_breakdown}" if fv.claim_type_breakdown else "- Claim Type Breakdown: none"
            evidence_type_line = f"- Evidence Type Breakdown: {fv.evidence_type_breakdown}" if fv.evidence_type_breakdown else "- Evidence Type Breakdown: none"
            support_preview = (
                "\n".join(
                    f"- {item.get('claim_type','claim')}: {item.get('support_level','unknown')} via {item.get('evidence_type','unknown')}"
                    for item in fv.support_trace
                    if item.get("support_level") != "not_scored_soft_claim"
                )
                or "- None"
                if fv.support_trace
                else "- None"
            )
            fact_block = "\n".join(
                [
                    status_line,
                    f"- Verifiable Claims: {fv.verifiable_claims}",
                    f"- Supported Claims: {fv.supported_claims}",
                    f"- Contradicted Claims: {fv.contradicted_claims_count}",
                    f"- Evidence Coverage: {fv.evidence_coverage:.2f}",
                    f"- Fact Accuracy Score: {fv.fact_accuracy_score:.2f}",
                    f"- Evidence Adequacy Score: {fv.evidence_adequacy_score:.2f}",
                    f"- Verification Confidence: {fv.verification_confidence:.2f}",
                    claim_type_line,
                    evidence_type_line,
                    "- Support Trace Preview:",
                    support_preview,
                    "- Contradicted Claims:",
                    contradicted_lines,
                    "- Unsupported Claims:",
                    unsupported_lines,
                ]
            )

        rubric_block = "- Rubric method not requested in this run."
        if rv is not None:
            rubric_block = "\n".join(
                [f"- Rubric Score: {rv.score:.2f}"]
                + [f"- {c.criterion}: {c.score:.2f} ({self._band(c.score)}) | {c.evidence}" for c in rv.criteria]
            )

        assertion_block = "- Assertion method not requested in this run."
        if av is not None:
            fails = "\n".join(f"- {a}" for a in av.failed_assertions[:12]) or "- None"
            assertion_block = "\n".join(
                [
                    f"- Assertion Score: {av.score:.2f}",
                    f"- Assertions Passed: {av.passed_count}/{av.total_count}",
                    "- Failed Assertions:",
                    fails,
                ]
            )

        findings_block = "\n".join(f"- {x}" for x in report.findings) or "- No critical findings." 
        recs_block = "\n".join(f"- {x}" for x in report.recommendations) or "- No additional recommendations."
        abstain_block = (
            f"- Abstained: yes\n- Abstain Reason: {report.abstain_reason or 'not provided'}"
            if report.abstained
            else "- Abstained: no"
        )

        methodology = report.methodology or {}
        method_block = "\n".join(f"- {x}" for x in methodology.get("framework", [])) or "- Framework metadata unavailable."
        method_note = methodology.get("note", "")

        trace_block = "- Calculation trace unavailable."
        artifact_block = "- Artifact diagnostics unavailable."
        if report.calculation_trace:
            parse_stats = report.calculation_trace.get("parse_stats", {})
            timings = report.calculation_trace.get("timings_ms", {})
            modality = report.task_profile.get("output_modality", "text")
            coverage = parse_stats.get("coverage", {}) if isinstance(parse_stats, dict) else {}
            details = parse_stats.get("modality_details", {}) if isinstance(parse_stats, dict) else {}
            trace_block = (
                f"- Method: {report.calculation_trace.get('method','n/a')}\n"
                f"- Scope: {report.calculation_trace.get('scope','n/a')}\n"
                f"- Evaluation Mode: {report.calculation_trace.get('evaluation_mode','standard')}\n"
                f"- Chunk Count: {report.calculation_trace.get('chunk_count',1)}\n"
                f"- Weights: {report.calculation_trace.get('weights',{})}\n"
                f"- Components: {report.calculation_trace.get('components',{})}\n"
                f"- Parse Stats: {parse_stats}\n"
                f"- Timings (ms): {timings}\n"
                f"- Total Time (ms): {report.calculation_trace.get('total_time_ms','n/a')}"
            )
            if modality == "code":
                exec_details = parse_stats.get("python_execution", {}) if isinstance(parse_stats, dict) else {}
                language = str(details.get("language", "generic"))
                lines = [
                    f"- Language: {language}",
                    f"- Syntax Valid: {details.get('syntax_valid', 'n/a')}",
                    f"- Syntax Error: {details.get('syntax_error', '') or 'none'}",
                    f"- Execution Readiness: {details.get('execution_readiness', 'n/a')}",
                    f"- Code Quality Signal: {details.get('quality_signal', 'n/a')}",
                    f"- Test Markers: {details.get('test_markers', 'n/a')}",
                    f"- Error Handling Markers: {details.get('error_handling_markers', 'n/a')}",
                ]
                if language == "python":
                    lines.extend(
                        [
                            f"- Python Exec Verification Score: {exec_details.get('score', 'n/a')}",
                            f"- Python Import OK: {exec_details.get('import_ok', 'n/a')}",
                            f"- Python Tests Passed: {exec_details.get('tests_passed', 'n/a')}/{exec_details.get('tests_found', 'n/a')}",
                            f"- Python Exec Error: {exec_details.get('error', '') or 'none'}",
                        ]
                    )
                elif language in {"javascript", "typescript"}:
                    lines.extend(
                        [
                            f"- JS Syntax Verification Score: {exec_details.get('score', 'n/a')}",
                            f"- JS Syntax OK: {exec_details.get('syntax_ok', 'n/a')}",
                            f"- JS Verification Error: {exec_details.get('error', '') or 'none'}",
                        ]
                    )
                artifact_block = "\n".join(lines)
            elif modality == "presentation":
                artifact_block = "\n".join(
                    [
                        f"- Slide Count: {details.get('slide_count', 'n/a')}",
                        f"- Titled Slides: {details.get('titled_slides', 'n/a')}",
                        f"- Notes Slides: {details.get('notes_slides', 'n/a')}",
                        f"- Agenda Markers: {details.get('agenda_markers', 'n/a')}",
                        f"- Takeaway Markers: {details.get('takeaway_markers', 'n/a')}",
                        f"- Slide Coverage Ratio: {coverage.get('slide_coverage_ratio', 'n/a')}",
                    ]
                )
            elif modality == "spreadsheet":
                artifact_block = "\n".join(
                    [
                        f"- Sheet Count: {details.get('sheet_count', 'n/a')}",
                        f"- Total Rows: {details.get('total_rows', 'n/a')}",
                        f"- Numeric Columns: {details.get('numeric_columns', 'n/a')}",
                        f"- Formula Cells: {details.get('formula_cells', 'n/a')}",
                        f"- Assumption Markers: {details.get('assumption_markers', 'n/a')}",
                    ]
                )
            elif modality == "document":
                artifact_block = "\n".join(
                    [
                        f"- Page Count: {details.get('page_count', coverage.get('declared_pages', 'n/a'))}",
                        f"- Heading Count: {details.get('heading_count', 'n/a')}",
                        f"- Section Markers: {details.get('section_markers', 'n/a')}",
                        f"- OCR Used: {details.get('ocr_used', 'n/a')}",
                        f"- OCR Pages: {details.get('ocr_pages', 'n/a')}",
                        f"- OCR Confidence: {details.get('ocr_confidence', 'n/a')}",
                        f"- Page Coverage Ratio: {coverage.get('page_coverage_ratio', 'n/a')}",
                    ]
                )
            elif modality == "audio":
                artifact_block = "\n".join(
                    [
                        f"- Duration Seconds: {details.get('duration_seconds', 'n/a')}",
                        f"- Transcript Words: {details.get('transcript_words', 'n/a')}",
                        f"- Transcript Available: {details.get('transcript_available', 'n/a')}",
                        f"- Speaker Markers: {details.get('speaker_markers', 'n/a')}",
                        f"- Timestamp Markers: {details.get('timestamp_markers', 'n/a')}",
                    ]
                )
            elif modality in {"text", "agent"} and details:
                artifact_block = "\n".join(
                    [
                        f"- Heading Count: {details.get('heading_count', 'n/a')}",
                        f"- Section Markers: {details.get('section_markers', 'n/a')}",
                        f"- Evidence Markers: {details.get('evidence_markers', 'n/a')}",
                        f"- Paragraph Count: {details.get('paragraph_count', 'n/a')}",
                        f"- Artifact Noise Count: {details.get('artifact_noise_count', 'n/a')}",
                        f"- Claims Extracted: {parse_stats.get('claims_extracted', 'n/a')}",
                    ]
                )

        coach_block = "- Coach mode: disabled or no coach output available."
        if coach:
            p_lines = "\n".join(f"- {x}" for x in coach.get("prompt_edits", [])) or "- None"
            o_lines = "\n".join(f"- {x}" for x in coach.get("output_edits", [])) or "- None"
            rw = coach.get("rewritten_prompt") or "(No rewritten prompt returned)"
            reason = coach.get("error_reason", "")
            coach_block = (
                f"- Coach mode: {coach.get('mode','unknown')}\n"
                f"- Coach model: {coach.get('model','none')}\n"
                f"- Coach error reason: {reason or 'none'}\n"
                f"- Prompt edits:\n{p_lines}\n"
                f"- Output edits:\n{o_lines}\n"
                f"- Coach rewritten prompt:\n{rw}"
            )

        rca_block = "- RCA not available."
        if report.root_cause_analysis is not None:
            rca = report.root_cause_analysis
            prompt_causes = "\n".join(f"- {x}" for x in rca.prompt_root_causes) or "- None"
            output_causes = "\n".join(f"- {x}" for x in rca.output_root_causes) or "- None"
            missed = "\n".join(f"- {x}" for x in rca.missed_requirements) or "- None"
            prompt_fixes = "\n".join(f"- {x}" for x in rca.prompt_improvements) or "- None"
            output_fixes = "\n".join(f"- {x}" for x in rca.output_improvements) or "- None"
            evidence_fixes = "\n".join(f"- {x}" for x in rca.evidence_actions) or "- None"
            rca_block = (
                f"- RCA Summary: {rca.summary}\n"
                f"- Prompt Root Causes:\n{prompt_causes}\n"
                f"- Output Root Causes:\n{output_causes}\n"
                f"- Missed Deliverables / Coverage Gaps:\n{missed}\n"
                f"- Prompt Improvement Actions:\n{prompt_fixes}\n"
                f"- Output Improvement Actions:\n{output_fixes}\n"
                f"- Evidence / Verification Actions:\n{evidence_fixes}"
            )

        level_summary = "\n".join(level_lines)
        plain_summary = (
            f"This run evaluated `{report.evaluation_scope}`. "
            f"The platform processed content using modality `{report.task_profile.get('output_modality','text')}`. "
            + (
                f"Content quality is {report.content_quality_score:.2f}/100 ({self._band(report.content_quality_score)}), "
                f"and code correctness was checked with execution-backed verification."
                if code_execution_based
                else
                f"Content quality is {report.content_quality_score:.2f}/100 ({self._band(report.content_quality_score)}), "
                f"and the main limitation is verification coverage rather than obvious output weakness because factual verification was not evaluated."
                if (not fact_evaluated and report.content_quality_score >= 65)
                else
                f"Content quality is {report.content_quality_score:.2f}/100 ({self._band(report.content_quality_score)}), "
                f"but verified reliability is limited because factual verification was not evaluated."
                if not fact_evaluated
                else f"Verified reliability is {report.verified_reliability_score:.2f}/100 ({self._band(report.verified_reliability_score)})."
            )
        )
        uncertainty = report.score_uncertainty or {}
        uncertainty_block = (
            f"- Metric Version: {report.metric_version}\n"
            f"- Confidence: {uncertainty.get('confidence','n/a')}\n"
            f"- Score Interval: [{uncertainty.get('lower_bound','n/a')}, {uncertainty.get('upper_bound','n/a')}]"
        )
        verification_status = report.factual_verification_status or (fv.status if fv else "n/a")
        verified_line = f"- Verified Reliability Score: {report.verified_reliability_score:.2f}/100 ({self._band(report.verified_reliability_score)})"
        content_line = f"- Content Quality Score: {report.content_quality_score:.2f}/100 ({self._band(report.content_quality_score)})"
        verification_line = f"- Factual Verification Status: {verification_status}"

        return f"""EVALOS Enterprise Evaluation Report
Request ID: {report.request_id}
Created At: {report.created_at}

0) Evaluation Architecture
{level_summary}

1) Executive Verdict
- Overall AI Reliability Score: {report.overall_reliability_score:.2f}/100 ({self._band(report.overall_reliability_score)})
{verified_line}
{content_line}
{verification_line}
{abstain_block}
{uncertainty_block}

1A) Plain-Language Summary
{plain_summary}

2) Level 1 - Prompt Evaluation
{prompt_block}

3) Level 2 - Output Evaluation
{output_block}

3A) Modality-Specific Evaluation Profile
{profile_block}

4) Level 3 - Process Evaluation
{process_block}

5) Validation Layer - Fact Verification
{fact_block}

6) Validation Layer - Rubric-Based Evaluation
{rubric_block}

7) Validation Layer - Assertion-Based Evaluation
{assertion_block}

8) Findings
{findings_block}

9) Recommendations
{recs_block}

10) Methodology and Standards Alignment
{method_block}
- Note: {method_note}

11) Calculation Trace (How scores were computed)
{trace_block}

11A) Artifact Diagnostics
{artifact_block}

12) LLM Rewrite Coach (Optional)
{coach_block}

13) Root Cause Analysis And Remediation
{rca_block}
"""
