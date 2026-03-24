# EVALOS

EVALOS is a multimodal AI evaluation platform for prompts, generated outputs, and uploaded artifacts. It evaluates quality, grounded reliability, and review readiness across text, documents, presentations, spreadsheets, code, and audio/transcripts.

Current metric version:
- `evalos-metrics-v1.9`

## What EVALOS Does

EVALOS supports:
- `prompt_only`, `output_only`, and `both` evaluation scopes
- pasted prompt/output evaluation in the browser UI
- file upload evaluation for documents, presentations, spreadsheets, code, and audio
- evidence-grounded fact verification using pasted sources or an uploaded evidence file
- evidence-absent internal review when external evidence is unavailable
- modality-specific scorecards instead of one generic checklist for every artifact
- executive dashboard, detailed report, RCA, and optional rewrite coaching
- strict verification gating and high-stakes abstain mode for sensitive domains
- benchmark summaries and exportable calibration reports

## Core Capabilities

### 1. Evaluation Scopes
- `prompt_only`
- `output_only`
- `both`

### 2. Supported Modalities
- `text`
- `document`
- `presentation`
- `spreadsheet`
- `code`
- `audio`

### 3. Prompt Evaluation
When prompt evaluation is requested, EVALOS scores:
- clarity
- specificity
- completeness
- ambiguity resistance
- complexity
- prompt difficulty index
- prompt intent classification

### 4. Output Evaluation
EVALOS computes a cross-artifact baseline vector for:
- correctness
- reasoning quality
- relevance
- completeness
- insight depth
- structure quality
- hallucination risk
- safety compliance

### 5. Modality-Specific Profiles
EVALOS also produces a primary scorecard tuned to the artifact type:

- `Prompt Review`
  - clarity control
  - constraint specificity
  - instruction completeness
  - ambiguity resistance

- `Text Analysis Review`
  - argument quality
  - evidence discipline
  - requirement coverage
  - structural clarity

- `Structured Memo Review`
  - section coherence
  - traceability
  - decision readiness
  - grounding strength

- `Document Review`
  - section coherence
  - traceability
  - decision readiness
  - grounding strength
  - OCR / parse fidelity
  - page coverage

- `Presentation Review`
  - narrative flow
  - audience readiness
  - information hierarchy
  - slide evidence density

- `Spreadsheet Review`
  - data integrity
  - formula grounding
  - assumption transparency
  - analytical decision utility

- `Code Review`
  - execution correctness
  - reliability safeguards
  - maintainability
  - implementation coverage

- `Audio Review`
  - transcript fidelity
  - attribution coverage
  - claim grounding
  - review utility

### 6. Evidence-Grounded Verification
When evidence is supplied, EVALOS performs:
- claim extraction
- claim typing
- evidence chunking and retrieval
- support classification
- contradiction detection
- fact accuracy scoring
- hallucination risk estimation
- evidence adequacy scoring
- verification confidence scoring

Claim handling is type-aware. EVALOS distinguishes between:
- hard factual claims
- qualitative claims
- comparative claims
- forecasts and assumptions
- recommendations
- inference and assessment
- explicit evidence gaps
- structural markers and metadata noise

This prevents headers, disclaimers, or clearly hedged statements from being penalized as hallucinations.

### 6A. Evidence-Absent Review Mode
When no external evidence is supplied, EVALOS does not pretend to verify factual truth.

Instead, it switches to an internal-rigor review path that scores:
- claim discipline
- assumption transparency
- internal consistency
- epistemic calibration
- internal traceability or review readiness for memo/document-style artifacts

This keeps no-evidence runs useful without overstating what the system actually knows.

### 7. Contradiction Detection
EVALOS treats contradictions separately from plain unsupported claims.

It checks for:
- numeric contradictions
- date mismatches
- unit mismatches
- entity mismatches

It also applies domain-sensitive contradiction logic for:
- `finance`
- `legal`
- `healthcare`
- `medical`

### 8. Strict Verification Mode
Strict verification mode prevents the system from overstating grounded reliability.

When enabled, EVALOS blocks a `Strong verified reliability` verdict unless:
- evidence adequacy clears the configured threshold
- verification confidence clears the configured threshold
- contradicted claims are `0`

Current defaults:
- adequacy threshold: `80`
- verification confidence threshold: `70`

### 9. High-Stakes Abstain Mode
For `finance`, `legal`, `healthcare`, and `medical` runs, EVALOS can abstain instead of pretending confidence.

When enabled:
- if contradictions are detected in a high-stakes domain
- the run is marked as `abstained`
- an explicit abstain reason is included in the report
- verified reliability is hard-capped

This is a safety guard, not a substitute for human review.

### 9A. No-Evidence Trust Behavior
When no external evidence is available:
- factual verification stays `Unverified`
- hallucination stays `Unverified`
- verified reliability remains conservative
- the primary review shifts toward internal rigor rather than external factual trust

This is intentional. EvalOS is designed to remain useful in evidence-absent scenarios while being explicit about verification limits.

### 10. Full-Document Guarantee
Full-document guarantee blocks scoring if extraction quality is too weak.

This helps prevent partial or low-confidence parses from being presented as trustworthy evaluations.

Current coverage checks include:
- minimum token count
- minimum extracted claims
- minimum parse confidence
- minimum page coverage
- minimum slide coverage

### 11. Code Evaluation
Code evaluation is artifact-aware, not just prose scoring.

Current behavior includes:
- language-aware parsing
- code structure inspection
- syntax checks
- reliability marker detection
- maintainability signals
- execution-backed verification for Python

Python evaluation can verify:
- import success
- embedded `test_*` functions
- test pass/fail outcomes
- execution timeout behavior

### 12. Root Cause Analysis
Each detailed report can include RCA covering:
- prompt weaknesses
- output weaknesses
- unsupported or contradicted claims
- missing evidence
- failed assertions
- remediation actions

### 13. Rewrite Coach
EVALOS includes an optional rewrite coach that can:
- suggest prompt edits
- suggest output edits
- generate a rewritten prompt recommendation

If Gemini is not configured or unavailable, the system falls back to heuristic coaching.

### 14. Process Metadata
EVALOS also accepts lightweight process metadata so evaluations can include execution context when it exists.

Supported metadata fields:
- `multi_agent`
- `tools_used`
- `reasoning_trace`
- `retrieval_sources`

This is useful for capturing how a result was produced, even though EVALOS is currently strongest on prompt, artifact, and grounded-output evaluation rather than full agent-trace evaluation.

## Trust Model

EVALOS separates:
- `Content Quality`
- `Verified Reliability`

This is deliberate.

An output can be:
- well structured
- complete
- insightful

and still not deserve a strong verified reliability score if:
- there is no evidence
- evidence is thin
- claims are contradicted
- verification confidence is weak

Hallucination handling follows the same principle:
- if no evidence is provided, hallucination is shown as `Unverified`
- if evidence is provided, hallucination risk is estimated from unsupported and contradicted claim behavior

The system is designed to avoid fake certainty.

## Benchmarks And Calibration

EVALOS ships with:
- a regression validation suite
- a small gold benchmark pack
- benchmark summary endpoints
- an exportable calibration report

The current gold pack covers:
- grounded text review
- contradicted finance review
- high-stakes finance abstention
- document review
- spreadsheet review
- execution-verified Python code

The benchmark layer is intended for:
- regression protection
- calibration sanity checks
- UI visibility into evaluation trust behavior

It is not proof of universal correctness.

The validation suite also protects evidence-absent behavior so artifact-only reviews become more useful without weakening the evidence-backed path.

## Web UI

Open the UI at:
- `http://127.0.0.1:8000/app`

The UI supports:
- prompt input
- output input
- file upload
- evidence source textarea
- evidence file upload
- modality selection
- evaluation scope selection
- full-document guarantee toggle
- strict verification mode toggle
- high-stakes abstain mode toggle
- report download
- raw JSON download
- benchmark summary display
- calibration report download

For no-evidence runs, the UI now emphasizes internal-rigor review dimensions instead of making the run feel like a failed fact-check.

## API Surface

### Evaluation Endpoints
- `POST /evaluate`
- `POST /evaluate/detailed`
- `POST /evaluate/upload`
- `POST /evaluate/upload/detailed`
- `POST /evaluate/async`
- `GET /jobs/{job_id}`

### Platform Endpoints
- `GET /metrics`
- `GET /benchmarks/summary`
- `GET /benchmarks/calibration`
- `GET /health`
- `GET /admin/auth-check`

### Scope Notes
- use `prompt_only` to evaluate the instruction only
- use `output_only` to evaluate an artifact or model output only
- use `both` for full prompt + output evaluation

## Local Run

```bash
cd evalos
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Open:
- `http://127.0.0.1:8000/app`

Health:
- `GET http://127.0.0.1:8000/`

OCR dependency for scanned PDFs/images on macOS:

```bash
brew install tesseract
```

## Example API Usage

### JSON Evaluation

```bash
curl -X POST "http://127.0.0.1:8000/evaluate" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Evaluate this memo using only the supplied evidence.",
    "output": "Revenue increased due to enterprise demand. Risks include slower renewals and margin pressure.",
    "model_name": "gemini-2.0-flash",
    "evaluation_scope": "both",
    "modality": "text",
    "strict_verification_mode": true,
    "high_stakes_abstain_mode": false,
    "metadata": {
      "multi_agent": false,
      "tools_used": ["fact-verifier"],
      "reasoning_trace": "prompt-analysis -> output-analysis -> fact-check -> score-aggregation",
      "retrieval_sources": [
        "Enterprise demand contributed to revenue growth in the current period.",
        "Key risks include renewal pressure and margin compression."
      ]
    }
  }'
```

### Upload Evaluation

`POST /evaluate/upload`

Use `output_text` or `file`.

```bash
curl -X POST "http://127.0.0.1:8000/evaluate/upload" \
  -F "prompt=Evaluate this uploaded board memo." \
  -F "model_name=gemini-2.0-flash" \
  -F "evaluation_scope=both" \
  -F "full_document_guarantee=true" \
  -F "strict_verification_mode=true" \
  -F "high_stakes_abstain_mode=false" \
  -F "modality=auto" \
  -F "file=@/absolute/path/to/report.pdf" \
  -F "retrieval_sources=Board pack says launch capital is 2.4 to 2.8 crore INR per site." \
  -F "multi_agent=false"
```

### Detailed Upload Evaluation

`POST /evaluate/upload/detailed`

Returns:
- `report_text`
- `evaluation_report`
- `coach`

### Async Evaluation

```bash
curl -X POST "http://127.0.0.1:8000/evaluate/async" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Analyze this output.",
    "output": "Sample output",
    "evaluation_scope": "both",
    "modality": "text"
  }'
```

Then poll:
- `GET /jobs/{job_id}`

### Metrics

```bash
curl "http://127.0.0.1:8000/metrics"
```

### Benchmark Summary

```bash
curl "http://127.0.0.1:8000/benchmarks/summary"
```

### Calibration Report

```bash
curl "http://127.0.0.1:8000/benchmarks/calibration"
```

## Authentication And Roles

API-key auth is optional.

Supported roles:
- `viewer`
- `analyst`
- `admin`

Current route behavior:
- most evaluation and benchmark endpoints require `analyst`
- `/admin/auth-check` requires `admin`

If auth is disabled, local development uses a permissive local role.

## Environment Variables

### Core App
- `EVALOS_DEBUG`
- `DATABASE_URL` default: `sqlite:///./evalos.db`
- `REDIS_URL` default: `redis://localhost:6379/0`
- `CHROMA_PATH` default: `./chroma_store`

### Models
- `EMBEDDING_MODEL` default: `all-MiniLM-L6-v2`
- `GEMINI_API_KEY` optional
- `GEMINI_MODEL` default: `gemini-2.0-flash`
- `GEMINI_TIMEOUT_S` default: `20`

### Auth
- `EVALOS_REQUIRE_API_KEY` default: `false`
- `EVALOS_API_KEYS` example: `abc123:admin,xyz456:analyst`

### Full-Document Guarantee
- `EVALOS_FDG_MIN_TOKENS` default: `120`
- `EVALOS_FDG_MIN_CLAIMS` default: `3`
- `EVALOS_FDG_MIN_PARSE_CONFIDENCE` default: `60`
- `EVALOS_FDG_MIN_PAGE_COVERAGE` default: `0.8`
- `EVALOS_FDG_MIN_SLIDE_COVERAGE` default: `0.8`

### Strict Verification
- `EVALOS_STRICT_VERIFICATION_ADEQUACY_MIN` default: `80`
- `EVALOS_STRICT_VERIFICATION_CONFIDENCE_MIN` default: `70`

### Code Execution Verification
- `EVALOS_ENABLE_PYTHON_EXEC_VERIFICATION` default: `true`
- `EVALOS_PYTHON_EXEC_TIMEOUT_S` default: `4`

## Benchmark Commands

Run the broader regression suite:

```bash
cd evalos
source .venv/bin/activate
python benchmarks/validation_suite.py
```

Run the gold benchmark pack:

```bash
cd evalos
source .venv/bin/activate
python benchmarks/run_gold_pack.py
```

## Project Shape

High-level layout:
- `api/`
  - request/response schemas
  - FastAPI routes
- `core/`
  - evaluation engine
  - aggregation
  - profile builder
  - report formatter
  - RCA
  - auth
- `evaluators/`
  - correctness, reasoning, completeness, depth, structure, hallucination, rubric, assertions
- `rag/`
  - claim extraction
  - claim typing
  - retrieval
  - fact verification
- `modalities/`
  - text, document, presentation, spreadsheet, code, audio processors
- `monitoring/`
  - metrics
  - async jobs
  - evaluation logging
- `benchmarks/`
  - validation suite
  - gold benchmark pack
- `web/`
  - browser UI

## Current Strengths

EVALOS is strongest today on:
- structured text and memo evaluation
- prompt evaluation
- evidence-grounded text review
- document parsing and document review
- execution-backed Python code evaluation
- RCA and trust-oriented reporting
- benchmark-backed calibration sanity checks

## Current Limitations

EVALOS is intentionally conservative in some areas, and it is not a claim of universal correctness.

Current limitations:
- reasoning and depth still rely partly on heuristic proxies
- fact verification quality depends on the quality and coverage of the supplied evidence
- evidence-absent review improves no-evidence runs, but it still does not establish real-world factual correctness
- spreadsheet, presentation, and audio evaluation are useful but less mature than text and document evaluation
- non-Python code evaluation is still lighter than Python execution-backed verification
- the rewrite coach falls back to heuristics if Gemini is unavailable
- the gold pack is a calibration artifact, not a proof that hallucination is impossible

## Important Trust Note

EVALOS does not guarantee zero hallucination.

What it does aim to do is:
- detect unsupported claims
- detect contradicted claims
- reduce trust when evidence is weak
- provide a useful internal-rigor review when evidence is absent
- block overly strong verified verdicts in strict mode
- abstain in high-stakes contradictory cases
- make uncertainty explicit in the report

That is the intended design philosophy: trustworthy uncertainty over false certainty.
