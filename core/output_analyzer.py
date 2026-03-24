from __future__ import annotations

from pathlib import Path
import re

from modalities.audio_processor import AudioProcessor
from modalities.code_processor import CodeProcessor
from modalities.document_processor import DocumentProcessor
from modalities.presentation_processor import PresentationProcessor
from modalities.spreadsheet_processor import SpreadsheetProcessor
from modalities.text_processor import TextProcessor


class OutputAnalyzer:
    _ARTIFACT_NOISE_PATTERNS = [
        r"^\s*(getty images|explore|related|sponsored|advertisement|read more|continue reading)\s*$",
    ]

    def __init__(self) -> None:
        self.text = TextProcessor()
        self.doc = DocumentProcessor()
        self.presentation = PresentationProcessor()
        self.audio = AudioProcessor()
        self.code = CodeProcessor()
        self.spreadsheet = SpreadsheetProcessor()

    def analyze_code(self, raw_output: str, normalized_output: str) -> dict[str, object]:
        return self.code.analyze(raw_output, normalized_output)

    def analyze_presentation(self, raw_output: str, normalized_output: str) -> dict[str, object]:
        return self.presentation.analyze(raw_output, normalized_output)

    def analyze_spreadsheet(self, raw_output: str, normalized_output: str) -> dict[str, object]:
        return self.spreadsheet.analyze(raw_output, normalized_output)

    def analyze_document(self, raw_output: str, normalized_output: str) -> dict[str, object]:
        return self.doc.analyze(raw_output, normalized_output)

    def analyze_audio(self, raw_output: str, normalized_output: str) -> dict[str, object]:
        return self.audio.analyze(raw_output, normalized_output)

    def normalize(self, output: str, modality: str) -> str:
        modality = modality.lower()
        if modality == "text" or modality == "agent":
            return self.text.extract(output)
        if modality == "document":
            return self.doc.extract(output)
        if modality == "presentation":
            return self.presentation.extract(output)
        if modality == "audio":
            return self.audio.extract(output)
        if modality == "code":
            return self.code.extract(output)
        if modality == "spreadsheet":
            return self.spreadsheet.extract(output)
        return self.text.extract(output)

    def parse_quality(self, raw_output: str, normalized_output: str, modality: str) -> dict[str, object]:
        text = normalized_output or ""
        words = text.split()
        tokens = len(words)
        raw_chars = len(raw_output or "")
        source_type = "inline_text"
        try:
            path = Path(raw_output)
            if len(raw_output) <= 512 and path.exists() and path.is_file():
                source_type = "uploaded_file"
                raw_chars = max(raw_chars, int(path.stat().st_size))
        except Exception:
            pass
        norm_chars = len(text)
        compression_ratio = (norm_chars / raw_chars) if raw_chars else 1.0

        flags: list[str] = []
        confidence = 90.0
        artifact_noise_count = sum(
            1
            for line in (raw_output or "").splitlines()
            if any(re.match(pattern, line.strip(), flags=re.IGNORECASE) for pattern in self._ARTIFACT_NOISE_PATTERNS)
        )
        if artifact_noise_count > 0:
            confidence -= min(8.0, float(artifact_noise_count) * 2.0)
            flags.append("generation_artifact_noise_detected")

        if modality == "code":
            code_preview = self.analyze_code(raw_output, normalized_output)
            line_count = int(code_preview.get("line_count", 0))
            if line_count < 3:
                confidence -= 35
                flags.append("low_extracted_text")
            elif line_count < 8:
                confidence -= 12
                flags.append("limited_extracted_text")
        elif tokens < 30:
            confidence -= 35
            flags.append("low_extracted_text")
        elif tokens < 120:
            confidence -= 15
            flags.append("limited_extracted_text")

        if modality == "document":
            document_analysis = self.analyze_document(raw_output, normalized_output)
            if "ocr used: true" in text.lower():
                flags.append("ocr_fallback_used")
                confidence -= 6
            if "detected headings: 0" in text.lower():
                confidence -= 8
                flags.append("no_headings_detected")
            if int(document_analysis.get("heading_count", 0)) == 0:
                flags.append("missing_document_headings")
            if float(document_analysis.get("ocr_confidence", 100.0)) < 60:
                confidence -= 12
                flags.append("low_ocr_confidence")
        elif modality == "audio":
            audio_analysis = self.analyze_audio(raw_output, normalized_output)
            if "transcript unavailable from parser" in text.lower():
                confidence -= 50
                flags.append("transcript_unavailable")
            elif "estimated duration seconds" in text.lower() and tokens < 50:
                confidence -= 12
                flags.append("short_transcript_for_audio")
            if int(audio_analysis.get("speaker_markers", 0)) == 0:
                flags.append("missing_speaker_markers")
            if int(audio_analysis.get("timestamp_markers", 0)) == 0:
                flags.append("missing_timestamp_markers")
        elif modality == "presentation":
            presentation_analysis = self.analyze_presentation(raw_output, normalized_output)
            if "slides:" in text.lower() and "slide 1:" not in text.lower():
                confidence -= 18
                flags.append("missing_slide_content")
            if int(presentation_analysis.get("titled_slides", 0)) == 0:
                confidence -= 10
                flags.append("missing_slide_titles")
            if int(presentation_analysis.get("takeaway_markers", 0)) == 0:
                flags.append("missing_takeaway_markers")
        elif modality == "code":
            code_analysis = code_preview
            code_markers = sum(k in text for k in ["def ", "class ", "function", "return", "{", "}"])
            if code_markers == 0:
                confidence -= 25
                flags.append("weak_code_signal")
            if not bool(code_analysis.get("syntax_valid", False)):
                confidence -= 18
                flags.append("syntax_invalid")
            if not bool(code_analysis.get("balanced_delimiters", True)):
                confidence -= 10
                flags.append("unbalanced_delimiters")
            if int(code_analysis.get("line_count", 0)) < 3:
                confidence -= 12
                flags.append("too_short_for_code")
            if int(code_analysis.get("test_markers", 0)) == 0:
                flags.append("no_test_markers")
        elif modality == "spreadsheet":
            spreadsheet_analysis = self.analyze_spreadsheet(raw_output, normalized_output)
            if "column names:" not in text.lower():
                confidence -= 20
                flags.append("missing_spreadsheet_schema")
            if int(spreadsheet_analysis.get("numeric_columns", 0)) == 0:
                flags.append("no_numeric_columns_detected")
            if int(spreadsheet_analysis.get("formula_cells", 0)) == 0:
                flags.append("no_formula_cells_detected")

        binary_upload = source_type == "uploaded_file" and modality in {"document", "presentation", "spreadsheet", "audio"}
        if binary_upload:
            compression_ratio = 1.0
        if compression_ratio < 0.1:
            confidence -= 12
            flags.append("high_content_loss")

        coverage: dict[str, float] = {}
        if modality == "document":
            declared_pages = 0
            m = re.search(r"Pages:\s*(\d+)", text, flags=re.IGNORECASE)
            if m:
                declared_pages = int(m.group(1))
            extracted_pages = len(set(re.findall(r"\[Page\s+(\d+)\]", text)))
            page_ratio = (extracted_pages / declared_pages) if declared_pages > 0 else 0.0
            coverage = {
                "declared_pages": float(declared_pages),
                "extracted_pages": float(extracted_pages),
                "page_coverage_ratio": round(page_ratio, 4),
            }
        elif modality == "presentation":
            declared_slides = 0
            m = re.search(r"Slides:\s*(\d+)", text, flags=re.IGNORECASE)
            if m:
                declared_slides = int(m.group(1))
            extracted_slides = len(set(re.findall(r"\bSlide\s+(\d+):", text)))
            slide_ratio = (extracted_slides / declared_slides) if declared_slides > 0 else 0.0
            coverage = {
                "declared_slides": float(declared_slides),
                "extracted_slides": float(extracted_slides),
                "slide_coverage_ratio": round(slide_ratio, 4),
            }

        modality_details: dict[str, object] = {}
        if modality == "code":
            modality_details = code_preview
        elif modality == "document":
            modality_details = self.analyze_document(raw_output, normalized_output)
        elif modality == "audio":
            modality_details = self.analyze_audio(raw_output, normalized_output)
        elif modality == "presentation":
            modality_details = self.analyze_presentation(raw_output, normalized_output)
        elif modality == "spreadsheet":
            modality_details = self.analyze_spreadsheet(raw_output, normalized_output)
        elif modality in {"text", "agent"}:
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            heading_count = sum(
                1
                for line in lines
                if (
                    len(re.sub(r"^\d+[\.)]\s*", "", line).split()) <= 8
                    and not line.endswith(".")
                    and re.match(r"^(?:\d+[\.)]\s*)?[A-Z][A-Za-z0-9/&()' -]{2,80}$", line)
                )
            )
            section_markers = len(
                re.findall(
                    r"^(?:\d+[\.)]\s*)?(executive summary|strategic context|business context|investment thesis|strategic thesis|supporting analysis|financial analysis|operating and financial analysis|evidence and benchmarking|risks and assumptions|risk review|assumptions|assumptions and governance|recommendation|recommendation assessment|recommendation quality|conclusion|findings|discussion|gaps before|final .* statement|top \d+ strengths|top \d+ weaknesses|top \d+ improvements|specific improvements|\d+\s+strongest takeaways(?:\s+for.*)?|\d+\s+gaps(?:\s+or\s+limitations)?|\d+\s+key\s+strengths|\d+\s+key\s+weaknesses|who the book is best suited for|final assessment)",
                    text,
                    flags=re.MULTILINE | re.IGNORECASE,
                )
            )
            evidence_markers = len(re.findall(r"\b(according to|evidence|benchmark|data|model|analysis|references|cites?)\b", text, flags=re.IGNORECASE))
            modality_details = {
                "heading_count": heading_count + section_markers,
                "section_markers": section_markers,
                "evidence_markers": evidence_markers,
                "paragraph_count": len(re.split(r"\n\s*\n", text.strip())) if text.strip() else 0,
                "artifact_noise_count": artifact_noise_count,
            }

        return {
            "confidence": round(max(0.0, min(100.0, confidence)), 2),
            "tokens": tokens,
            "chars": norm_chars,
            "compression_ratio": round(compression_ratio, 4),
            "flags": flags,
            "source_type": source_type,
            "coverage": coverage,
            "modality_details": modality_details,
        }
