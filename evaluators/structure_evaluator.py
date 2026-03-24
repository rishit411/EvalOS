from __future__ import annotations

import re


class StructureEvaluator:
    def evaluate(self, output: str, modality: str) -> float:
        lines = [l.strip() for l in output.splitlines() if l.strip()]
        if not lines:
            return 0.0

        heading_like = sum(
            1
            for l in lines
            if l.endswith(":")
            or re.match(r"^(#+|\d+\.)", l)
            or self._looks_like_heading(l)
        )
        paragraph_count = sum(1 for l in lines if len(l.split()) > 8)
        section_labels = len(
            re.findall(
                r"^(executive summary|context|investment thesis|supporting analysis|risks and assumptions|recommendation|conclusion|findings|gaps before)",
                output,
                flags=re.MULTILINE | re.IGNORECASE,
            )
        )
        score = 38 + heading_like * 8 + min(paragraph_count * 2, 20) + min(18, section_labels * 3)

        if modality == "presentation":
            bullets = sum(1 for l in lines if l.startswith("-") or l.startswith("*"))
            score += min(20, bullets * 2)
            slide_refs = len([l for l in lines if re.match(r"^Slide\s+\d+:", l, flags=re.IGNORECASE)])
            score += min(18, slide_refs * 1.8)
            title_refs = len([l for l in lines if re.match(r"^Slide\s+\d+:\s+\S+", l, flags=re.IGNORECASE)])
            takeaway_refs = len(re.findall(r"\b(agenda|summary|key takeaway|next step|recommendation)\b", output, flags=re.IGNORECASE))
            score += min(12, title_refs * 1.5) + min(10, takeaway_refs * 2.0)
        elif modality == "document":
            page_refs = len([l for l in lines if re.match(r"^\[Page\s+\d+\]", l, flags=re.IGNORECASE)])
            section_markers = len([l for l in lines if re.search(r"\b(section|chapter|appendix|summary|conclusion|context|method|recommendation|findings)\b", l, flags=re.IGNORECASE)])
            title_case_headings = sum(1 for l in lines if self._looks_like_heading(l))
            score += min(14, page_refs * 0.6) + min(16, section_markers * 1.3) + min(14, title_case_headings * 1.6)
        elif modality == "code":
            block_markers = len(re.findall(r"\b(def|class|if|for|while|try|except|return)\b", output))
            line_count = len(lines)
            score = 35 + min(25, block_markers * 2.5) + min(20, line_count * 0.4)
        elif modality == "spreadsheet":
            table_markers = len(re.findall(r"\b(sheet|rows|columns|sample rows|numeric summary|categorical summary)\b", output.lower()))
            formula_markers = len(re.findall(r"\b(formula|sum|average|vlookup|xlookup|iferror|index|match)\b", output.lower()))
            score += min(22, table_markers * 2.0) + min(12, formula_markers * 1.5)
        else:
            section_markers = len(
                re.findall(
                    r"^(executive summary|context|investment thesis|supporting analysis|risks and assumptions|recommendation|conclusion|findings|discussion)",
                    output,
                    flags=re.MULTILINE | re.IGNORECASE,
                )
            )
            score += min(18, section_markers * 2.6)

        return float(round(min(100.0, score), 2))

    def _looks_like_heading(self, line: str) -> bool:
        clean = line.strip()
        if not clean or len(clean) > 90:
            return False
        words = clean.split()
        if not (1 <= len(words) <= 8):
            return False
        if clean.endswith("."):
            return False
        alpha_words = [w for w in words if any(ch.isalpha() for ch in w)]
        if not alpha_words:
            return False
        return all((w[0].isupper() or w.isupper()) for w in alpha_words if w[0].isalpha())
