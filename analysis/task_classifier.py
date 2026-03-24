from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass
class TaskProfile:
    task_type: str
    domain: str
    complexity: str
    output_modality: str
    risk_level: str


class TaskClassifier:
    def classify(self, prompt: str, modality: str, output: str = "") -> TaskProfile:
        p = prompt.lower()
        o = output.lower()
        corpus = f"{p}\n{o}"
        tokens = set(corpus.replace("/", " ").replace("-", " ").split())

        task_type = "analysis"
        if modality == "code" or self._looks_like_code(prompt, output):
            task_type = "coding"
        elif modality == "presentation":
            task_type = "presentation_generation"
        elif modality == "spreadsheet":
            task_type = "analysis"
        elif modality == "document":
            task_type = "analysis" if any(k in p for k in ["evaluate", "assess", "review", "analyze"]) else "research"
        elif any(k in p for k in ["evaluate", "assess", "review", "analyze", "decision quality", "investment committee"]):
            task_type = "analysis"
        elif any(k in p for k in ["summarize", "summary"]):
            task_type = "summarization"
        elif any(k in p for k in ["creative", "story", "poem", "fiction", "narrative"]):
            task_type = "creative_writing"
        elif any(k in p for k in ["code", "implement", "function", "bug"]):
            task_type = "coding"
        elif any(k in p for k in ["research", "cite", "evidence"]):
            task_type = "research"
        elif any(k in p for k in ["slides", "presentation"]):
            task_type = "presentation_generation"

        domain = "general"
        domain_keywords = {
            "finance": ["financial", "revenue", "tesla", "market", "profit"],
            "healthcare": ["medical", "clinical", "health", "diagnosis", "patient", "dose", "dosage", "therapy", "treatment"],
            "legal": ["law", "legal", "regulation", "contract"],
            "software": ["api", "code", "python", "architecture", "repository", "bug", "deployment"],
            "energy": ["energy", "reactor", "smr", "grid", "battery", "decarbonization"],
        }
        for d, keys in domain_keywords.items():
            if any(k in tokens for k in keys):
                domain = d
                break

        if modality == "code" or task_type == "coding":
            domain = "software"

        if domain == "general" and modality == "spreadsheet":
            domain = "finance"

        complex_markers = ["compare", "tradeoff", "multi-step", "evaluate", "design", "end-to-end"]
        complexity = "high" if sum(m in p for m in complex_markers) >= 2 else "medium"
        if len(prompt.split()) < 12:
            complexity = "low"

        risk_level = "low"
        if domain in {"healthcare", "legal", "finance"}:
            risk_level = "medium"
        if any(k in p for k in ["diagnosis", "investment", "surgery", "court"]):
            risk_level = "high"

        return TaskProfile(
            task_type=task_type,
            domain=domain,
            complexity=complexity,
            output_modality=modality,
            risk_level=risk_level,
        )

    def _looks_like_code(self, prompt: str, output: str) -> bool:
        if not output.strip():
            return False
        prose_headers = len(
            re.findall(
                r"^(executive summary|context|investment thesis|supporting analysis|recommendation|findings|risks and assumptions|conclusion)\b",
                output.strip(),
                flags=re.MULTILINE | re.IGNORECASE,
            )
        )
        if prose_headers >= 2:
            return False

        code_lines = len(
            re.findall(
                r"^\s*(def|class|import|from|if __name__ ==|const |let |var |function |async def|public class|package main|fn )",
                output,
                flags=re.MULTILINE,
            )
        )
        indented_lines = len(re.findall(r"^\s{4,}\S", output, flags=re.MULTILINE))
        code_tokens = len(re.findall(r"\b(return|raise|assert|except|catch|await|yield|none|true|false)\b", output, flags=re.IGNORECASE))
        code_punct = len(re.findall(r"[{}();]", output))
        return ((code_lines >= 2 and (indented_lines >= 2 or code_tokens >= 3)) or (code_lines >= 1 and code_punct >= 8 and code_tokens >= 3))
