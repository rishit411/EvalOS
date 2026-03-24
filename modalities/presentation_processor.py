from __future__ import annotations

from pathlib import Path
import re

from pptx import Presentation


class PresentationProcessor:
    def extract(self, source: str) -> str:
        path = Path(source)
        if not path.exists() or path.suffix.lower() != ".pptx":
            return source

        chunks: list[str] = []
        prs = Presentation(str(path))
        total_bullets = 0
        total_shapes = 0
        for idx, slide in enumerate(prs.slides, start=1):
            title_text = ""
            if getattr(slide.shapes, "title", None) is not None and slide.shapes.title is not None:
                title_text = (slide.shapes.title.text or "").strip()
            chunks.append(f"Slide {idx}: {title_text}".strip())
            slide_bullets = 0
            for shape in slide.shapes:
                total_shapes += 1
                text = getattr(shape, "text", "")
                if text:
                    cleaned = text.strip()
                    chunks.append(cleaned)
                    slide_bullets += cleaned.count("\n") + (1 if cleaned.startswith(("-", "*", "•")) else 0)
            notes_text = ""
            try:
                if slide.has_notes_slide and slide.notes_slide and slide.notes_slide.notes_text_frame:
                    notes_text = (slide.notes_slide.notes_text_frame.text or "").strip()
            except Exception:
                notes_text = ""
            if notes_text:
                chunks.append(f"Slide {idx} Notes: {notes_text}")
            total_bullets += slide_bullets

        header = [
            f"Presentation: {path.name}",
            f"Slides: {len(prs.slides)}",
            f"Shapes with text/objects: {total_shapes}",
            f"Approx bullets: {total_bullets}",
        ]
        return "\n".join(header) + "\n\n" + "\n".join(chunks).strip()

    def analyze(self, source: str, extracted_text: str = "") -> dict[str, float | int]:
        path = Path(source)
        analysis = {
            "slide_count": 0,
            "titled_slides": 0,
            "notes_slides": 0,
            "agenda_markers": 0,
            "takeaway_markers": 0,
            "avg_bullets_per_slide": 0.0,
        }
        if not path.exists() or path.suffix.lower() != ".pptx":
            text = extracted_text.lower()
            analysis["slide_count"] = len(set(re.findall(r"\bslide\s+(\d+):", text)))
            analysis["agenda_markers"] = len(re.findall(r"\b(agenda|outline|roadmap)\b", text))
            analysis["takeaway_markers"] = len(re.findall(r"\b(key takeaway|summary|next step)\b", text))
            return analysis

        prs = Presentation(str(path))
        titled = 0
        notes = 0
        bullets = 0
        for slide in prs.slides:
            title = ""
            if getattr(slide.shapes, "title", None) is not None and slide.shapes.title is not None:
                title = (slide.shapes.title.text or "").strip()
            if title:
                titled += 1
            try:
                if slide.has_notes_slide and slide.notes_slide and slide.notes_slide.notes_text_frame:
                    notes_text = (slide.notes_slide.notes_text_frame.text or "").strip()
                    if notes_text:
                        notes += 1
            except Exception:
                pass
            for shape in slide.shapes:
                text = getattr(shape, "text", "") or ""
                if text:
                    bullets += text.count("\n") + (1 if text.strip().startswith(("-", "*", "•")) else 0)

        lower_text = extracted_text.lower()
        slide_count = len(prs.slides)
        analysis.update(
            {
                "slide_count": slide_count,
                "titled_slides": titled,
                "notes_slides": notes,
                "agenda_markers": len(re.findall(r"\b(agenda|outline|roadmap)\b", lower_text)),
                "takeaway_markers": len(re.findall(r"\b(key takeaway|summary|next step|recommendation)\b", lower_text)),
                "avg_bullets_per_slide": round((bullets / slide_count), 2) if slide_count else 0.0,
            }
        )
        return analysis
