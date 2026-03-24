from __future__ import annotations

import json
import re
from typing import Any

import requests

from api.schemas import EvaluationReport
from config import get_settings


class RewriteCoach:
    def __init__(self) -> None:
        s = get_settings()
        self.api_key = s.gemini_api_key.strip()
        self.model = s.gemini_model.strip()
        self.timeout_s = s.gemini_timeout_s

    def _heuristic(self, prompt: str, report: EvaluationReport) -> dict[str, Any]:
        pe = report.prompt_evaluation
        oe = report.output_evaluation
        scope = report.evaluation_scope
        modality = report.task_profile.get("output_modality", "text")

        prompt_edits: list[str] = []
        output_edits: list[str] = []

        if scope in {"both", "prompt_only"} and pe is not None and pe.specificity < 60:
            prompt_edits.append("Add explicit deliverable counts (e.g., exactly 3 risks, 3 drivers, and 1 recommendation).")
        if scope in {"both", "prompt_only"} and pe is not None and pe.completeness < 60:
            prompt_edits.append("Add `Context`, `Task`, `Constraints`, and `Output format` sections to the prompt.")
        if scope in {"both", "prompt_only"} and pe is not None and pe.ambiguity < 70:
            prompt_edits.append("Remove ambiguous words like 'maybe', 'etc', and define measurable success criteria.")
        if oe is not None and oe.hallucination_risk > 40:
            prompt_edits.append("Require evidence for each factual claim or label it as an assumption.")

        if oe is not None and oe.correctness < 65:
            output_edits.append("Run a final fact-check pass and remove unsupported numerical or absolute claims.")
        if oe is not None and oe.structure_quality < 60:
            output_edits.append("Use strict headings and numbered sections to improve auditability.")
        if oe is not None and oe.reasoning_quality < 60:
            output_edits.append("Use `claim -> evidence -> implication -> trade-off` pattern per key point.")
        if modality == "spreadsheet":
            output_edits.append("Validate numeric consistency across sheets (totals, links, and sign conventions) before final conclusions.")
            output_edits.append("Cite the exact sheet/column names used for each financial claim.")
        elif modality == "document":
            output_edits.append("Anchor major conclusions to explicit sections/pages so reviewers can trace each claim.")
            output_edits.append("Use consistent section hierarchy: objective -> method -> findings -> risks -> conclusion.")
        elif modality == "presentation":
            output_edits.append("Make slide storyline explicit: context -> evidence -> implication -> recommendation.")
            output_edits.append("Add one takeaway per slide and avoid mixing multiple decisions on the same slide.")
        elif modality == "code":
            output_edits.append("Include runnable snippets with function boundaries and expected input/output behavior.")
            output_edits.append("Add edge-case handling and verify error paths with minimal tests.")
        elif modality == "audio":
            output_edits.append("Provide speaker-aware transcript segments and call out unclear regions explicitly.")
            output_edits.append("Separate verbatim transcript from inferred conclusions.")

        rewritten_prompt = self._rewrite_template(modality)
        if scope == "output_only":
            rewritten_prompt = "Prompt rewrite is not applicable because this run used output-only scope."

        return {
            "mode": "heuristic",
            "available": False,
            "model": "none",
            "error_reason": "gemini_api_key_missing",
            "prompt_edits": prompt_edits,
            "output_edits": output_edits,
            "rewritten_prompt": rewritten_prompt,
            "raw_text": "",
        }

    def _rewrite_template(self, modality: str) -> str:
        if modality == "spreadsheet":
            return (
                "Context: You are given a spreadsheet workbook.\n"
                "Task: Produce an evidence-grounded analysis using only workbook data.\n"
                "Constraints:\n"
                "- Cite exact sheet and column names for every metric\n"
                "- Reconcile totals/subtotals and sign conventions\n"
                "- Mark missing data as assumption\n"
                "Output format:\n"
                "1) Data quality checks\n"
                "2) Key metrics with formulas\n"
                "3) Risks and sensitivities\n"
                "4) Recommendation with confidence"
            )
        if modality == "document":
            return (
                "Context: You are given a document/report.\n"
                "Task: Extract decision-ready insights with section-level traceability.\n"
                "Constraints:\n"
                "- Quote section/page reference per key claim\n"
                "- Distinguish facts vs assumptions\n"
                "Output format:\n"
                "1) Executive summary\n"
                "2) Evidence map (claim -> section/page)\n"
                "3) Risks and limitations\n"
                "4) Final recommendation"
            )
        if modality == "presentation":
            return (
                "Context: You are given a slide deck.\n"
                "Task: Evaluate strategic narrative quality and factual support.\n"
                "Constraints:\n"
                "- Assess flow slide-by-slide\n"
                "- Flag unsupported claims and weak transitions\n"
                "Output format:\n"
                "1) Storyline quality\n"
                "2) Slide-level findings\n"
                "3) Risks/confusions for audience\n"
                "4) Concrete slide rewrite suggestions"
            )
        if modality == "code":
            return (
                "Context: You are given generated code.\n"
                "Task: Evaluate correctness, reliability, and maintainability.\n"
                "Constraints:\n"
                "- Identify bug-prone paths and missing edge handling\n"
                "- Recommend targeted tests with expected outcomes\n"
                "Output format:\n"
                "1) Critical defects\n"
                "2) Logic and design issues\n"
                "3) Test plan\n"
                "4) Refactor recommendation"
            )
        if modality == "audio":
            return (
                "Context: You are given an audio transcript.\n"
                "Task: Evaluate transcript usability and factual reliability.\n"
                "Constraints:\n"
                "- Separate transcript facts from inferred interpretation\n"
                "- Flag low-confidence segments\n"
                "Output format:\n"
                "1) Transcript quality summary\n"
                "2) Key claims with confidence\n"
                "3) Unsupported/unclear statements\n"
                "4) Improvement actions"
            )
        return (
            "Context: [insert trusted source set and timeframe].\n"
            "Task: Provide decision-grade analysis with explicit evidence support.\n"
            "Constraints:\n"
            "- Use only provided sources\n"
            "- Label assumptions clearly\n"
            "- Include confidence (0-100)\n"
            "Output format:\n"
            "1) Executive Summary (5 bullets)\n"
            "2) Findings (3 with evidence)\n"
            "3) Risks (3 with probability/impact)\n"
            "4) Recommendation (one line + rationale)"
        )

    def _extract_json(self, text: str) -> dict[str, Any] | None:
        text = text.strip()
        try:
            return json.loads(text)
        except Exception:
            pass

        m = re.search(r"```json\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except Exception:
                return None
        return None

    def _llm(self, prompt: str, output: str, report: EvaluationReport) -> dict[str, Any]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        instruction = (
            "You are a strict AI evaluation coach. Given a prompt, output, and metric summary, "
            "produce specific, actionable improvements. Return strict JSON with keys: "
            "prompt_edits (array of strings), output_edits (array of strings), rewritten_prompt (string)."
        )
        pe = report.prompt_evaluation
        oe = report.output_evaluation
        fv = report.fact_verification
        payload = {
            "contents": [
                {
                    "parts": [
                        {
                            "text": (
                                f"{instruction}\n\n"
                                f"PROMPT:\n{prompt}\n\n"
                                f"OUTPUT:\n{output}\n\n"
                                f"METRICS:\n"
                                f"prompt_quality={(pe.quality_score if pe else 'n/a')}, "
                                f"correctness={(oe.correctness if oe else 'n/a')}, "
                                f"reasoning={(oe.reasoning_quality if oe else 'n/a')}, "
                                f"relevance={(oe.relevance if oe else 'n/a')}, "
                                f"structure={(oe.structure_quality if oe else 'n/a')}, "
                                f"hallucination_risk={(oe.hallucination_risk if oe else 'n/a')}, "
                                f"fact_accuracy={(fv.fact_accuracy_score if fv else 'n/a')}, "
                                f"unsupported_claims={(len(fv.unsupported_claims) if fv else 0)}"
                            )
                        }
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.2,
                "topP": 0.9,
            },
        }
        r = requests.post(
            url,
            params={"key": self.api_key},
            json=payload,
            timeout=self.timeout_s,
        )
        r.raise_for_status()
        data = r.json()

        text = ""
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "\n".join(p.get("text", "") for p in parts)
        except Exception:
            text = json.dumps(data)

        parsed = self._extract_json(text)
        if not parsed:
            return {
                "mode": "llm",
                "available": True,
                "model": self.model,
                "error_reason": "response_not_json",
                "prompt_edits": [],
                "output_edits": [],
                "rewritten_prompt": "",
                "raw_text": text,
            }

        return {
            "mode": "llm",
            "available": True,
            "model": self.model,
            "error_reason": "",
            "prompt_edits": parsed.get("prompt_edits", []),
            "output_edits": parsed.get("output_edits", []),
            "rewritten_prompt": parsed.get("rewritten_prompt", ""),
            "raw_text": text,
        }

    def suggest(self, prompt: str, output: str, report: EvaluationReport) -> dict[str, Any]:
        base = self._heuristic(prompt, report)
        if not self.api_key:
            return base

        try:
            llm_out = self._llm(prompt, output, report)
            if llm_out.get("prompt_edits") or llm_out.get("rewritten_prompt"):
                return llm_out
            # If LLM doesn't return valid JSON structure, fallback to deterministic + attach raw.
            base["raw_text"] = llm_out.get("raw_text", "")
            base["mode"] = "heuristic_fallback"
            base["available"] = True
            base["model"] = self.model
            base["error_reason"] = llm_out.get("error_reason", "response_not_json")
            return base
        except Exception as exc:
            base["mode"] = "heuristic_fallback"
            base["available"] = True
            base["model"] = self.model
            msg = str(exc).lower()
            reason = "unknown_error"
            if isinstance(exc, requests.Timeout):
                reason = "gemini_timeout"
            elif isinstance(exc, requests.HTTPError):
                status = getattr(exc.response, "status_code", None)
                if status in {401, 403}:
                    reason = "gemini_auth_error"
                elif status == 404:
                    reason = "gemini_model_not_found"
                elif status == 429:
                    reason = "gemini_rate_limited"
                elif status is not None and status >= 500:
                    reason = "gemini_server_error"
                else:
                    reason = "gemini_http_error"
            elif isinstance(exc, requests.RequestException):
                reason = "gemini_network_error"
            base["error_reason"] = reason
            base["raw_text"] = f"LLM coach failed: {exc}"
            return base
