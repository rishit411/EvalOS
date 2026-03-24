from __future__ import annotations

import ast
import re
from pathlib import Path


class CodeProcessor:
    def extract(self, source: str) -> str:
        try:
            path = Path(source)
            if len(source) <= 512 and path.exists() and path.is_file():
                try:
                    source = path.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    source = ""
        except Exception:
            pass
        # Preserve line structure for code-quality and structure checks.
        normalized = source.replace("\r\n", "\n").replace("\r", "\n")
        lines = [re.sub(r"\s+$", "", line) for line in normalized.split("\n")]
        return "\n".join(lines).strip()

    def analyze(self, source: str, code: str) -> dict[str, object]:
        language = self._infer_language(source, code)
        lines = [line for line in code.splitlines() if line.strip()]
        analysis = {
            "language": language,
            "line_count": len(lines),
            "function_count": 0,
            "class_count": 0,
            "import_count": 0,
            "comment_lines": sum(1 for line in lines if line.strip().startswith(("#", "//", "/*", "*"))),
            "test_markers": len(re.findall(r"\b(test|assert|pytest|unittest|jest|mocha|spec)\b", code.lower())),
            "error_handling_markers": len(re.findall(r"\b(try|except|catch|finally|raise|throw|error)\b", code.lower())),
            "type_markers": len(re.findall(r"\b(typing|type hint|interface|type |->|:\s*[A-Z]|\bAny\b)\b", code)),
            "doc_markers": len(re.findall(r'("""|\'\'\'|/\*\*|@param|@returns|docstring)', code)),
            "balanced_delimiters": self._balanced_delimiters(code),
            "syntax_valid": False,
            "syntax_error": "",
            "execution_readiness": 0.0,
            "quality_signal": 0.0,
        }

        if language == "python":
            analysis.update(self._analyze_python(code))
        else:
            analysis.update(self._analyze_generic(language, code))

        quality = 35.0
        if analysis["syntax_valid"]:
            quality += 25
        if analysis["balanced_delimiters"]:
            quality += 8
        quality += min(10, int(analysis["function_count"]) * 3)
        quality += min(8, int(analysis["class_count"]) * 4)
        quality += min(6, int(analysis["test_markers"]) * 3)
        quality += min(6, int(analysis["error_handling_markers"]) * 2)
        quality += min(4, int(analysis["doc_markers"]) * 2)
        quality += min(4, int(analysis["type_markers"]) * 2)
        if int(analysis["line_count"]) < 3:
            quality -= 18
        analysis["quality_signal"] = round(max(0.0, min(100.0, quality)), 2)

        readiness = 25.0
        if analysis["syntax_valid"]:
            readiness += 35
        if analysis["balanced_delimiters"]:
            readiness += 10
        if int(analysis["function_count"]) + int(analysis["class_count"]) > 0:
            readiness += 10
        if int(analysis["error_handling_markers"]) > 0:
            readiness += 8
        if int(analysis["test_markers"]) > 0:
            readiness += 6
        analysis["execution_readiness"] = round(max(0.0, min(100.0, readiness)), 2)
        return analysis

    def _infer_language(self, source: str, code: str) -> str:
        suffix = Path(source).suffix.lower()
        suffix_map = {
            ".py": "python",
            ".js": "javascript",
            ".ts": "typescript",
            ".jsx": "javascript",
            ".tsx": "typescript",
            ".java": "java",
            ".go": "go",
            ".rs": "rust",
            ".cpp": "cpp",
            ".cc": "cpp",
            ".c": "c",
            ".cs": "csharp",
            ".rb": "ruby",
            ".php": "php",
        }
        if suffix in suffix_map:
            return suffix_map[suffix]

        code_l = code.lower()
        if "def " in code_l or "import " in code_l or "from " in code_l:
            return "python"
        if "function " in code_l or "console.log" in code_l or "=>" in code_l:
            return "javascript"
        if "interface " in code_l or "type " in code_l or ": string" in code_l:
            return "typescript"
        if "public static void main" in code_l or "system.out.println" in code_l:
            return "java"
        if "fn main" in code_l or "println!" in code_l:
            return "rust"
        if "package main" in code_l or "fmt.println" in code_l:
            return "go"
        return "generic"

    def _analyze_python(self, code: str) -> dict[str, object]:
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            return {
                "syntax_valid": False,
                "syntax_error": f"{exc.msg} (line {exc.lineno})",
                "function_count": len(re.findall(r"^\s*def\s+", code, flags=re.MULTILINE)),
                "class_count": len(re.findall(r"^\s*class\s+", code, flags=re.MULTILINE)),
                "import_count": len(re.findall(r"^\s*(?:import|from)\s+", code, flags=re.MULTILINE)),
            }

        function_count = sum(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) for node in ast.walk(tree))
        class_count = sum(isinstance(node, ast.ClassDef) for node in ast.walk(tree))
        import_count = sum(isinstance(node, (ast.Import, ast.ImportFrom)) for node in ast.walk(tree))
        return {
            "syntax_valid": True,
            "syntax_error": "",
            "function_count": function_count,
            "class_count": class_count,
            "import_count": import_count,
        }

    def _analyze_generic(self, language: str, code: str) -> dict[str, object]:
        function_count = len(
            re.findall(r"\b(def|function|func|fn|public\s+\w+|private\s+\w+|static\s+\w+)\b", code)
        )
        class_count = len(re.findall(r"\b(class|struct|interface)\b", code))
        import_count = len(re.findall(r"\b(import|require|include|using|package)\b", code))
        syntax_valid = self._balanced_delimiters(code)
        syntax_error = "" if syntax_valid else "Unbalanced delimiters detected."
        if language in {"javascript", "typescript"}:
            if re.search(r"\b(function|const|let|var|class|export|import)\b", code):
                syntax_valid = syntax_valid and True
        return {
            "syntax_valid": syntax_valid,
            "syntax_error": syntax_error,
            "function_count": function_count,
            "class_count": class_count,
            "import_count": import_count,
        }

    def _balanced_delimiters(self, code: str) -> bool:
        pairs = {"(": ")", "[": "]", "{": "}"}
        opening = set(pairs.keys())
        closing = {v: k for k, v in pairs.items()}
        stack: list[str] = []
        for char in code:
            if char in opening:
                stack.append(char)
            elif char in closing:
                if not stack or stack[-1] != closing[char]:
                    return False
                stack.pop()
        return not stack
