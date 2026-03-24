from __future__ import annotations

from pathlib import Path
import re

import openpyxl
import pandas as pd


class SpreadsheetProcessor:
    def extract(self, source: str) -> str:
        path = Path(source)
        if not path.exists():
            return source

        suffix = path.suffix.lower()
        try:
            if suffix == ".csv":
                df = pd.read_csv(path)
                return self._summarize_single_sheet("csv", df)

            if suffix in {".xlsx", ".xls"}:
                sheets = pd.read_excel(path, sheet_name=None)
                chunks: list[str] = [f"Workbook: {path.name}"]
                for sheet_name, df in sheets.items():
                    chunks.append(self._summarize_single_sheet(sheet_name, df))
                return "\n\n".join(chunks)
        except Exception:
            return source

        return source

    def _summarize_single_sheet(self, name: str, df: pd.DataFrame) -> str:
        rows, cols = df.shape
        columns = [str(c) for c in df.columns.tolist()[:20]]

        header = [
            f"Sheet: {name}",
            f"Rows: {rows}",
            f"Columns: {cols}",
            f"Column Names: {', '.join(columns)}",
        ]

        numeric_cols = df.select_dtypes(include=["number"]).columns.tolist()[:8]
        numeric_summary: list[str] = []
        if numeric_cols:
            stats = df[numeric_cols].describe().T.fillna(0)
            for col in numeric_cols:
                row = stats.loc[col]
                numeric_summary.append(
                    f"{col}: mean={row.get('mean', 0):.2f}, min={row.get('min', 0):.2f}, max={row.get('max', 0):.2f}"
                )

        categorical_cols = [c for c in df.columns if c not in numeric_cols][:5]
        categorical_summary: list[str] = []
        for col in categorical_cols:
            try:
                nunique = int(df[col].nunique(dropna=True))
                top_values = df[col].dropna().astype(str).value_counts().head(3).index.tolist()
                if top_values:
                    categorical_summary.append(f"{col}: unique={nunique}, top={', '.join(top_values)}")
            except Exception:
                continue

        sample_head = ""
        sample_mid = ""
        sample_tail = ""
        if rows > 0:
            sample_head = df.head(6).fillna("").to_string(index=False, max_cols=12)
            if rows > 16:
                start = max(0, (rows // 2) - 3)
                sample_mid = df.iloc[start : start + 6].fillna("").to_string(index=False, max_cols=12)
            if rows > 12:
                sample_tail = df.tail(6).fillna("").to_string(index=False, max_cols=12)

        parts = ["\n".join(header)]
        if numeric_summary:
            parts.append("Numeric Summary:\n" + "\n".join(numeric_summary))
        if categorical_summary:
            parts.append("Categorical Summary:\n" + "\n".join(categorical_summary))
        if sample_head:
            parts.append("Sample Rows (Head):\n" + sample_head)
        if sample_mid:
            parts.append("Sample Rows (Middle):\n" + sample_mid)
        if sample_tail:
            parts.append("Sample Rows (Tail):\n" + sample_tail)

        return "\n\n".join(parts)

    def analyze(self, source: str, extracted_text: str = "") -> dict[str, float | int]:
        path = Path(source)
        analysis = {
            "sheet_count": 0,
            "total_rows": 0,
            "total_columns": 0,
            "numeric_columns": 0,
            "categorical_columns": 0,
            "formula_cells": 0,
            "assumption_markers": 0,
            "source_link_markers": 0,
        }
        if not path.exists():
            lower = extracted_text.lower()
            analysis["sheet_count"] = len(re.findall(r"^sheet:", lower, flags=re.MULTILINE))
            analysis["formula_cells"] = len(re.findall(r"\b(sum|average|vlookup|xlookup|iferror|index|match)\b", lower))
            return analysis

        suffix = path.suffix.lower()
        try:
            if suffix == ".csv":
                df = pd.read_csv(path)
                analysis.update(
                    {
                        "sheet_count": 1,
                        "total_rows": int(df.shape[0]),
                        "total_columns": int(df.shape[1]),
                        "numeric_columns": int(len(df.select_dtypes(include=["number"]).columns)),
                        "categorical_columns": int(df.shape[1] - len(df.select_dtypes(include=["number"]).columns)),
                    }
                )
                return analysis

            if suffix in {".xlsx", ".xls"}:
                sheets = pd.read_excel(path, sheet_name=None)
                total_rows = 0
                total_columns = 0
                numeric_columns = 0
                categorical_columns = 0
                lower_text = extracted_text.lower()

                for _, df in sheets.items():
                    rows, cols = df.shape
                    total_rows += int(rows)
                    total_columns += int(cols)
                    num_cols = len(df.select_dtypes(include=["number"]).columns)
                    numeric_columns += int(num_cols)
                    categorical_columns += int(max(0, cols - num_cols))

                formula_cells = 0
                wb = openpyxl.load_workbook(path, data_only=False, read_only=True)
                for ws in wb.worksheets:
                    for row in ws.iter_rows():
                        for cell in row:
                            if isinstance(cell.value, str) and cell.value.startswith("="):
                                formula_cells += 1

                analysis.update(
                    {
                        "sheet_count": len(sheets),
                        "total_rows": total_rows,
                        "total_columns": total_columns,
                        "numeric_columns": numeric_columns,
                        "categorical_columns": categorical_columns,
                        "formula_cells": formula_cells,
                        "assumption_markers": len(re.findall(r"\bassumptions?\b", lower_text)),
                        "source_link_markers": len(re.findall(r"\b(source|link|reference|citation)\b", lower_text)),
                    }
                )
                return analysis
        except Exception:
            return analysis

        return analysis
