from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


HARNESS = """\
import importlib.util
import json
import sys
from pathlib import Path

code_path = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("evalos_candidate", code_path)
module = importlib.util.module_from_spec(spec)
result = {
    "import_ok": False,
    "tests_found": 0,
    "tests_passed": 0,
    "error": "",
}
try:
    spec.loader.exec_module(module)
    result["import_ok"] = True
    for name in dir(module):
        if not name.startswith("test_"):
            continue
        candidate = getattr(module, name)
        if callable(candidate):
            result["tests_found"] += 1
            try:
                candidate()
                result["tests_passed"] += 1
            except Exception as exc:
                result["error"] = f"test {name} failed: {exc}"
                break
except Exception as exc:
    result["error"] = str(exc)
print(json.dumps(result))
"""


class PythonExecutionVerifier:
    def verify(self, code: str, timeout_s: int = 4) -> dict[str, object]:
        result = {
            "executed": False,
            "import_ok": False,
            "tests_found": 0,
            "tests_passed": 0,
            "timeout": False,
            "returncode": None,
            "error": "",
            "score": 0.0,
        }
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            code_path = td_path / "candidate.py"
            harness_path = td_path / "harness.py"
            code_path.write_text(code, encoding="utf-8")
            harness_path.write_text(HARNESS, encoding="utf-8")
            env = {
                "PYTHONNOUSERSITE": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "PYTHONPATH": "",
            }
            try:
                proc = subprocess.run(
                    [sys.executable, str(harness_path), str(code_path)],
                    capture_output=True,
                    text=True,
                    timeout=timeout_s,
                    cwd=td,
                    env={**os.environ, **env},
                )
                result["executed"] = True
                result["returncode"] = proc.returncode
                stdout = (proc.stdout or "").strip()
                if stdout:
                    payload = json.loads(stdout.splitlines()[-1])
                    result.update(payload)
            except subprocess.TimeoutExpired:
                result["executed"] = True
                result["timeout"] = True
                result["error"] = f"python execution timed out after {timeout_s}s"
            except Exception as exc:
                result["error"] = str(exc)

        score = 20.0
        if result["import_ok"]:
            score += 45.0
        if result["timeout"]:
            score = 5.0
        tests_found = int(result.get("tests_found", 0) or 0)
        tests_passed = int(result.get("tests_passed", 0) or 0)
        if tests_found > 0:
            score += min(35.0, (tests_passed / max(1, tests_found)) * 35.0)
        elif result["import_ok"]:
            score += 10.0
        result["score"] = round(max(0.0, min(100.0, score)), 2)
        return result

    def verify_javascript(self, code: str, timeout_s: int = 4) -> dict[str, object]:
        result = {
            "executed": False,
            "syntax_ok": False,
            "timeout": False,
            "returncode": None,
            "error": "",
            "score": 0.0,
        }
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            code_path = td_path / "candidate.js"
            code_path.write_text(code, encoding="utf-8")
            try:
                proc = subprocess.run(
                    ["node", "--check", str(code_path)],
                    capture_output=True,
                    text=True,
                    timeout=timeout_s,
                    cwd=td,
                    env={**os.environ, "NODE_DISABLE_COLORS": "1"},
                )
                result["executed"] = True
                result["returncode"] = proc.returncode
                result["syntax_ok"] = proc.returncode == 0
                stderr = (proc.stderr or "").strip()
                stdout = (proc.stdout or "").strip()
                result["error"] = stderr or stdout
            except FileNotFoundError:
                result["error"] = "node_not_available"
            except subprocess.TimeoutExpired:
                result["executed"] = True
                result["timeout"] = True
                result["error"] = f"javascript syntax check timed out after {timeout_s}s"
            except Exception as exc:
                result["error"] = str(exc)

        score = 10.0
        if result["syntax_ok"]:
            score = 85.0
        elif result["error"] == "node_not_available":
            score = 0.0
        elif result["timeout"]:
            score = 5.0
        result["score"] = round(max(0.0, min(100.0, score)), 2)
        return result
