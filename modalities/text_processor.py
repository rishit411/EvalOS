from __future__ import annotations

from pathlib import Path
import re


class TextProcessor:
    _NOISE_PATTERNS = [
        r"^\s*(getty images|explore|related|sponsored|advertisement|read more|continue reading)\s*$",
    ]

    def extract(self, raw: str) -> str:
        try:
            path = Path(raw)
            if len(raw) <= 512 and path.exists() and path.is_file():
                try:
                    raw = path.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    raw = ""
        except Exception:
            pass
        raw = raw.replace("\r\n", "\n").replace("\r", "\n")
        blocks = re.split(r"\n\s*\n", raw)
        cleaned_blocks: list[str] = []
        for block in blocks:
            lines = [re.sub(r"[ \t]+", " ", line).strip() for line in block.splitlines()]
            lines = [
                line
                for line in lines
                if line and not any(re.match(pattern, line, flags=re.IGNORECASE) for pattern in self._NOISE_PATTERNS)
            ]
            if not lines:
                continue
            cleaned_blocks.append("\n".join(lines))
        return "\n\n".join(cleaned_blocks).strip()
