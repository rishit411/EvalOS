from __future__ import annotations

import io
from pathlib import Path
import re

from docx import Document
from pypdf import PdfReader


class DocumentProcessor:
    _HEADING_METADATA_PREFIXES = (
        "document:",
        "type:",
        "pages:",
        "ocr used:",
        "ocr pages:",
        "detected headings:",
        "heading samples:",
    )
    _PAGE_MARKER_RE = re.compile(r"^\[page\s+\d+\]$", re.IGNORECASE)
    _PAGE_HEADER_RE = re.compile(r"^[A-Z][A-Z\s&/,'-]{2,}\s+\d{1,4}$")
    _NUMBERED_HEADING_RE = re.compile(r"^(?:section\s+)?\d+(?:\.\d+)*[\):.\-]?\s+[A-Za-z].{0,72}$", re.IGNORECASE)
    _TOC_LEADER_RE = re.compile(r"\.{3,}\s*\d+\s*$")
    _HEADING_KEYWORDS = {
        "summary",
        "introduction",
        "index",
        "chapter",
        "section",
        "conclusion",
        "appendix",
        "exercise",
        "comparison",
        "table",
        "framework",
        "checklist",
        "playbook",
        "findings",
        "recommendation",
        "assumptions",
        "discussion",
        "overview",
        "thesis",
        "risk",
    }
    _SINGLE_WORD_HEADINGS = {"index", "introduction", "conclusion", "appendix", "summary", "overview"}
    _SENTENCE_VERB_RE = re.compile(r"\b(is|are|was|were|be|have|has|had|do|does|did|can|could|will|would|should|may|might)\b", re.IGNORECASE)

    def extract(self, source: str) -> str:
        path = Path(source)
        if path.exists() and path.suffix.lower() == ".pdf":
            reader = PdfReader(str(path))
            page_texts: list[str] = []
            ocr_page_count = 0
            for idx, page in enumerate(reader.pages, start=1):
                extracted = (page.extract_text() or "").strip()
                extracted_words = len(extracted.split())
                # OCR per-page when text extraction is weak (mixed PDFs are common).
                if extracted_words < 20:
                    ocr_text = self._ocr_page_images(page, idx)
                    if len(ocr_text.split()) > extracted_words:
                        extracted = ocr_text
                        ocr_page_count += 1
                page_texts.append(f"[Page {idx}]\n{extracted}".strip())

            full_text = "\n\n".join(t for t in page_texts if t).strip()
            ocr_used = ocr_page_count > 0

            # Whole-document OCR rescue path for heavily scanned PDFs.
            if len(full_text.split()) < 120:
                ocr_text = self._ocr_pdf_images(reader)
                if len(ocr_text.split()) > len(full_text.split()):
                    full_text = ocr_text
                    ocr_used = True

            headings = self._detect_headings(full_text)
            heading_count = self._cap_heading_count(len(headings), page_count=len(reader.pages))
            header = [
                f"Document: {path.name}",
                "Type: pdf",
                f"Pages: {len(reader.pages)}",
                f"OCR Used: {'true' if ocr_used else 'false'}",
                f"OCR Pages: {ocr_page_count}",
                f"Detected Headings: {heading_count}",
            ]
            if headings:
                header.append("Heading Samples: " + " | ".join(headings[:6]))
            return "\n".join(header) + "\n\n" + full_text
        if path.exists() and path.suffix.lower() == ".docx":
            doc = Document(str(path))
            paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            table_chunks: list[str] = []
            for t_idx, table in enumerate(doc.tables, start=1):
                row_lines: list[str] = []
                for row in table.rows:
                    cells = [" ".join(c.text.split()) for c in row.cells]
                    if any(cells):
                        row_lines.append(" | ".join(cells))
                if row_lines:
                    table_chunks.append(f"[Table {t_idx}]\n" + "\n".join(row_lines[:80]))
            doc_text = "\n".join(paragraphs + table_chunks)
            headings = self._detect_headings(doc_text)
            heading_count = self._cap_heading_count(len(headings), paragraph_count=len(paragraphs))
            header = [
                f"Document: {path.name}",
                "Type: docx",
                f"Paragraphs: {len(paragraphs)}",
                f"Tables: {len(doc.tables)}",
                f"Detected Headings: {heading_count}",
            ]
            if headings:
                header.append("Heading Samples: " + " | ".join(headings[:6]))
            return "\n".join(header) + "\n\n" + doc_text
        if path.exists() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".tiff", ".bmp"}:
            image_text = self._ocr_image(path)
            return (
                f"Document: {path.name}\n"
                "Type: image\n"
                "OCR Used: true\n\n"
                + image_text
            ).strip()
        return source

    def analyze(self, source: str, extracted_text: str = "") -> dict[str, float | int]:
        text = extracted_text or ""
        text_l = text.lower()
        headings = self._detect_headings(text)
        analysis = {
            "page_count": 0,
            "paragraph_count": 0,
            "heading_count": len(headings),
            "table_count": 0,
            "ocr_used": 1 if "ocr used: true" in text_l else 0,
            "ocr_pages": 0,
            "ocr_confidence": 100.0,
            "section_markers": len(re.findall(r"\b(summary|introduction|method|findings|discussion|appendix|conclusion)\b", text_l)),
            "page_refs": len(re.findall(r"\[page\s+\d+\]", text_l)),
        }

        path = Path(source)
        if not path.exists():
            m = re.search(r"pages:\s*(\d+)", text, flags=re.IGNORECASE)
            if m:
                analysis["page_count"] = int(m.group(1))
            ocr_match = re.search(r"ocr pages:\s*(\d+)", text, flags=re.IGNORECASE)
            if ocr_match:
                analysis["ocr_pages"] = int(ocr_match.group(1))
            analysis["paragraph_count"] = max(0, len([p for p in text.splitlines() if len(p.split()) > 8]))
            analysis["heading_count"] = self._cap_heading_count(
                int(analysis["heading_count"]),
                page_count=int(analysis["page_count"]),
                paragraph_count=int(analysis["paragraph_count"]),
            )
            analysis["ocr_confidence"] = self._ocr_confidence_proxy(
                int(analysis["page_count"]),
                int(analysis["ocr_pages"]),
                int(analysis["heading_count"]),
                int(analysis["page_refs"]),
            )
            return analysis

        suffix = path.suffix.lower()
        if suffix == ".pdf":
            try:
                reader = PdfReader(str(path))
                analysis["page_count"] = len(reader.pages)
            except Exception:
                pass
        elif suffix == ".docx":
            try:
                doc = Document(str(path))
                analysis["paragraph_count"] = len([p for p in doc.paragraphs if p.text.strip()])
                analysis["table_count"] = len(doc.tables)
            except Exception:
                pass
        elif suffix in {".png", ".jpg", ".jpeg", ".tiff", ".bmp"}:
            analysis["ocr_used"] = 1
            analysis["ocr_pages"] = 1

        if analysis["paragraph_count"] == 0:
            analysis["paragraph_count"] = max(0, len([p for p in text.splitlines() if len(p.split()) > 8]))
        analysis["heading_count"] = self._cap_heading_count(
            int(analysis["heading_count"]),
            page_count=int(analysis["page_count"]),
            paragraph_count=int(analysis["paragraph_count"]),
        )
        ocr_match = re.search(r"ocr pages:\s*(\d+)", text, flags=re.IGNORECASE)
        if ocr_match:
            analysis["ocr_pages"] = int(ocr_match.group(1))
        analysis["ocr_confidence"] = self._ocr_confidence_proxy(
            int(analysis["page_count"]),
            int(analysis["ocr_pages"]),
            int(analysis["heading_count"]),
            int(analysis["page_refs"]),
        )
        return analysis

    def _ocr_confidence_proxy(self, page_count: int, ocr_pages: int, heading_count: int, page_refs: int) -> float:
        if page_count <= 0:
            return 70.0
        ocr_ratio = ocr_pages / max(1, page_count)
        confidence = 92.0 - (ocr_ratio * 32.0)
        confidence += min(8.0, heading_count * 1.2)
        confidence += min(6.0, page_refs * 0.3)
        return round(max(30.0, min(100.0, confidence)), 2)

    def _cap_heading_count(self, count: int, page_count: int = 0, paragraph_count: int = 0) -> int:
        if count <= 0:
            return 0
        if page_count > 0:
            return min(count, max(12, page_count * 3))
        if paragraph_count > 0:
            return min(count, max(12, paragraph_count // 4))
        return count

    def _detect_headings(self, text: str) -> list[str]:
        headings: list[str] = []
        lines = text.splitlines()
        for idx, line in enumerate(lines):
            clean = re.sub(r"\s+", " ", line).strip()
            if not clean:
                continue
            if clean.lower().startswith(self._HEADING_METADATA_PREFIXES):
                continue
            if self._PAGE_MARKER_RE.match(clean):
                continue
            if self._PAGE_HEADER_RE.match(clean):
                continue
            if self._TOC_LEADER_RE.search(clean):
                continue
            if len(clean) > 80 or len(clean) < 3:
                continue
            if clean.startswith(("•", "-", "*")):
                continue
            if clean.endswith((".", "?", "!", ";")):
                continue

            prev_line = re.sub(r"\s+", " ", lines[idx - 1]).strip() if idx > 0 else ""
            next_line = re.sub(r"\s+", " ", lines[idx + 1]).strip() if idx + 1 < len(lines) else ""
            boundary_context = (
                not prev_line
                or not next_line
                or self._PAGE_MARKER_RE.match(prev_line)
                or self._PAGE_MARKER_RE.match(next_line)
            )

            words = clean.split()
            alpha_words = [w for w in words if any(ch.isalpha() for ch in w)]
            title_case_ratio = (
                sum(1 for w in alpha_words if w[:1].isupper()) / max(1, len(alpha_words))
            )
            lower_words = {re.sub(r"[^a-z0-9#]+", "", w.lower()) for w in alpha_words}
            keyword_match = any(keyword in lower_words for keyword in self._HEADING_KEYWORDS)
            numbered_heading = bool(self._NUMBERED_HEADING_RE.match(clean))
            short_upper = clean.isupper() and len(words) <= 7
            short_title = 2 <= len(alpha_words) <= 10 and title_case_ratio >= 0.8
            allowed_single_word = len(alpha_words) == 1 and lower_words.intersection(self._SINGLE_WORD_HEADINGS)
            looks_like_sentence = bool(self._SENTENCE_VERB_RE.search(clean))
            colon_heading = clean.endswith(":") and boundary_context and (keyword_match or numbered_heading) and not looks_like_sentence

            if numbered_heading:
                headings.append(clean)
                continue
            if boundary_context and not looks_like_sentence and (keyword_match or short_upper or short_title or allowed_single_word):
                headings.append(clean)
                continue
            if colon_heading:
                headings.append(clean)
        # De-duplicate while preserving order.
        seen: set[str] = set()
        deduped: list[str] = []
        for h in headings:
            key = h.lower()
            if key in seen:
                continue
            seen.add(key)
            deduped.append(h)
        return deduped

    def _ocr_pdf_images(self, reader: PdfReader) -> str:
        chunks: list[str] = []
        for page_idx, page in enumerate(reader.pages, start=1):
            page_ocr = self._ocr_page_images(page, page_idx)
            if page_ocr:
                chunks.append(page_ocr)
        return "\n".join(chunks).strip()

    def _ocr_page_images(self, page, page_idx: int) -> str:
        chunks: list[str] = []
        page_imgs = getattr(page, "images", [])
        for img_idx, image_file in enumerate(page_imgs, start=1):
            image_bytes = getattr(image_file, "data", b"")
            if not image_bytes:
                continue
            text = self._ocr_bytes(image_bytes)
            if text:
                chunks.append(f"[Page {page_idx} Image {img_idx}] {text}")
        return "\n".join(chunks).strip()

    def _ocr_image(self, image_path: Path) -> str:
        try:
            image_bytes = image_path.read_bytes()
        except Exception:
            return ""
        return self._ocr_bytes(image_bytes)

    def _ocr_bytes(self, image_bytes: bytes) -> str:
        try:
            import pytesseract
            from PIL import Image
        except Exception:
            return ""

        try:
            with Image.open(io.BytesIO(image_bytes)) as img:
                # Keep OCR deterministic for evaluations.
                text = pytesseract.image_to_string(img)
                return " ".join(text.split())
        except Exception:
            return ""
