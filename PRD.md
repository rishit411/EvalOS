# EvalOS Product Requirements Document

## 1. Document Overview

### Product Name
EvalOS

### Version
PRD v1.0

### Last Updated
2026-03-24

### Related Product State
- current evaluator metric version: `evalos-metrics-v1.9`
- current app version: `0.1.0`

### Purpose Of This Document
This PRD defines what EvalOS is, what product problem it solves, what we have already built, what requirements the current system satisfies, what trust guarantees it is designed to provide, and what gaps remain before it can be treated as a mature enterprise evaluation platform.

This document is intentionally split between:
- current shipped or implemented capabilities
- product requirements for the next level of maturity

The goal is to make EvalOS understandable as:
- a product
- a platform
- a trust layer
- a roadmap

## 2. Executive Summary

EvalOS is a multimodal AI evaluation platform that assesses prompts, generated outputs, and uploaded artifacts across multiple quality and reliability dimensions. It is designed to evaluate not only whether an output is well written, but whether it is grounded, trustworthy, usable for its artifact type, and appropriate for high-stakes workflows.

EvalOS currently supports:
- prompt-only evaluation
- output-only evaluation
- prompt-plus-output evaluation
- text, documents, presentations, spreadsheets, code, and audio/transcript artifacts
- evidence-grounded fact verification
- evidence-absent internal review for cases where external evidence is unavailable
- contradiction detection
- modality-specific scorecards
- root-cause analysis
- strict verification gating
- high-stakes abstain mode
- benchmark summaries and calibration export

The core product thesis is that AI evaluation should not flatten everything into a single “quality score.” A good evaluator must separate:
- content quality
- verified reliability
- evidence-absent internal rigor
- modality-specific usefulness
- evidence strength
- confidence
- abstention conditions in high-stakes contexts

EvalOS is currently best described as a strong internal beta / advanced prototype with a coherent trust model and meaningful calibration scaffolding, but not yet as a universally benchmark-proven enterprise evaluator.

## 3. Problem Statement

### The Core Problem
Teams shipping AI systems need a reliable way to assess whether outputs are:
- useful
- correct
- grounded
- safe enough for the intended context
- structurally appropriate for the artifact type

Most existing evaluator patterns fail in one or more of these ways:
- they use the same scoring logic for every artifact type
- they conflate polished writing with factual trustworthiness
- they do not differentiate supported claims from unsupported ones
- they cannot explain why a score happened
- they do not handle contradiction explicitly
- they do not abstain when confidence is not justified
- they provide no calibration evidence

### Why This Matters
As AI systems move into finance, legal review, healthcare-adjacent workflows, research, and enterprise operations, the cost of false confidence increases. A mediocre answer that is clearly labeled as uncertain is often safer than a polished answer with unjustified confidence.

### The Product Opportunity
There is space for an evaluation layer that sits between raw model output and human acceptance. That layer should:
- evaluate across modalities
- consume evidence
- expose trust signals clearly
- separate style from verification
- behave conservatively in high-stakes cases
- show benchmarked calibration behavior

EvalOS is built to be that layer.

## 4. Product Vision

### Vision Statement
EvalOS will become a trust-first evaluation platform for AI systems, enabling teams to assess outputs, artifacts, and workflows with explicit grounding, transparent scoring, and defensible abstention behavior.

### Long-Term Vision
EvalOS should evolve into a product that organizations can use to:
- evaluate model outputs before review or release
- compare outputs across providers and prompts
- validate groundedness against source material
- review structured assets like decks, reports, spreadsheets, and code
- enforce stricter trust rules in regulated or high-stakes domains
- benchmark evaluation behavior over time

## 5. Product Goals

### Primary Goals
- Build a multimodal evaluator that is artifact-aware rather than one-size-fits-all.
- Separate content quality from verified reliability.
- Ground factual evaluation in evidence whenever evidence is available.
- Detect contradictions explicitly rather than treating all failures as generic “unsupported claims.”
- Support trust escalation through strict verification and abstain behavior.
- Provide actionable RCA rather than opaque scoring.
- Make the system usable through both API and UI.
- Build a benchmark and calibration layer so scoring behavior can be regression-tested.

### Secondary Goals
- Support internal demos, pilots, and early customer conversations.
- Support side-by-side evaluation of ChatGPT, Gemini, and other model outputs.
- Make evaluation results understandable to both technical and non-technical stakeholders.

### Non-Goals
- Guarantee universal factual correctness across all domains.
- Replace domain experts in legal, medical, or financial review.
- Fully evaluate multi-agent execution traces end to end in the current version.
- Provide certified compliance or regulatory-grade assurance.
- Act as a full observability platform for deployed AI systems.

## 6. Target Users

### Primary Users
- AI product managers
- AI engineers
- evaluation and red-team practitioners
- internal platform teams
- founders building AI products

### Secondary Users
- operations leaders reviewing AI-generated analyses
- investors or advisors assessing AI product quality
- QA and trust/safety teams
- research teams comparing model behavior

### High-Stakes User Segments
- finance review teams
- legal operations teams
- healthcare-adjacent product teams

These users care more about trust, grounding, and abstention than about surface polish alone.

## 7. Jobs To Be Done

Users hire EvalOS to:
- evaluate whether a prompt is well specified before generation
- evaluate whether a model output is useful and trustworthy
- compare grounded outputs across model providers
- review uploaded documents, decks, spreadsheets, code, or transcripts
- identify unsupported or contradicted claims
- understand why a result scored poorly
- determine whether a strong verified verdict is justified
- block overconfident verdicts in high-stakes cases
- track whether evaluator behavior remains calibrated across versions

## 8. Product Principles

### 1. Separate Quality From Trust
An answer can be polished and still not be well grounded.

### 2. Modality Matters
A spreadsheet should not be evaluated like a memo. Code should not be evaluated like prose.

### 3. Trustworthy Uncertainty Beats False Confidence
The product should prefer unverified, capped, or abstained verdicts over overstated certainty.

### 4. Evidence Is First-Class
If factual verification matters, evidence must be part of the workflow.

### 5. Every Score Needs A Trace
Users should be able to see why a score happened and what to do next.

### 6. Calibration Matters
Evaluation logic without benchmark and regression visibility is not trustworthy enough.

## 9. Current Product Scope

### Supported Evaluation Scopes
- `prompt_only`
- `output_only`
- `both`

### Supported Modalities
- `text`
- `document`
- `presentation`
- `spreadsheet`
- `code`
- `audio`

### Supported Trust Controls
- evidence-grounded fact verification
- evidence-absent internal review
- strict verification mode
- high-stakes abstain mode
- contradiction detection
- full-document guarantee

### Supported Interfaces
- browser UI
- REST API
- async job API
- benchmark summary endpoint
- calibration export endpoint

## 10. Current Product Capabilities

### 10.1 Prompt Evaluation
When prompt evaluation is requested, EvalOS scores:
- clarity
- specificity
- completeness
- ambiguity resistance
- complexity
- prompt difficulty index
- prompt intent classification

Purpose:
- identify prompt weakness as a source of bad outputs
- provide RCA for prompt-driven failures

### 10.2 Output Evaluation
EvalOS computes a cross-artifact baseline vector for:
- correctness
- reasoning quality
- relevance
- completeness
- insight depth
- structure quality
- hallucination risk
- safety compliance

Purpose:
- provide a common evaluation layer across different artifact types

### 10.3 Modality-Specific Profiles
EvalOS adds a primary scorecard tuned to the artifact type.

Current profiles:
- Prompt Review
- Text Analysis Review
- Structured Memo Review
- Document Review
- Presentation Review
- Spreadsheet Review
- Code Review
- Audio Review

Each profile uses dimensions that are meaningful for that artifact.

Examples:
- documents emphasize section coherence, traceability, decision readiness, and grounding strength
- spreadsheets emphasize data integrity, formula grounding, and analytical utility
- code emphasizes execution correctness and maintainability

### 10.4 Fact Verification
When evidence is available, EvalOS performs:
- claim extraction
- claim typing
- evidence chunking
- claim-to-evidence retrieval
- support classification
- unsupported claim detection
- contradicted claim detection
- fact accuracy scoring
- hallucination risk estimation
- evidence adequacy scoring
- verification confidence scoring

### 10.4A Evidence-Absent Review
When external evidence is not available, EvalOS switches from factual verification to an internal-rigor review path.

Current no-evidence review dimensions include:
- claim discipline
- assumption transparency
- internal consistency
- epistemic calibration
- internal traceability or review readiness for memo/document-style artifacts

Purpose:
- keep no-evidence runs useful
- avoid pretending that factual verification occurred
- give reviewers a disciplined way to judge artifact quality when grounding is not possible

### 10.5 Contradiction Detection
Contradictions are treated as a distinct failure mode.

Current contradiction checks include:
- numeric mismatches
- date mismatches
- unit mismatches
- entity mismatches

Domain-specific logic exists for:
- finance
- legal
- healthcare
- medical

### 10.6 Strict Verification Mode
Strict mode blocks a strong verified verdict unless:
- evidence adequacy clears threshold
- verification confidence clears threshold
- contradicted claims are zero

This mode is designed to stop the UI and API from sounding more certain than the underlying evidence supports.

### 10.7 High-Stakes Abstain Mode
When enabled for finance, legal, healthcare, or medical contexts:
- if contradictions are detected
- EvalOS marks the run as abstained
- includes an abstain reason
- hard-caps verified reliability

This is designed as a safety guard in domains where contradiction is especially risky.

### 10.8 Full-Document Guarantee
This mode blocks scoring on low-quality parse or coverage.

Checks include:
- minimum token count
- minimum extracted claims
- minimum parse confidence
- minimum page coverage
- minimum slide coverage

### 10.9 Root Cause Analysis
Detailed reports include RCA covering:
- prompt weaknesses
- output weaknesses
- factual grounding problems
- contradiction issues
- missed deliverables
- remediation actions

### 10.10 Rewrite Coach
The system can provide:
- prompt improvement suggestions
- output improvement suggestions
- rewritten prompt guidance

This feature uses Gemini when available and falls back to heuristic coaching otherwise.

### 10.11 Benchmark And Calibration Layer
EvalOS includes:
- a regression validation suite
- a gold benchmark pack
- benchmark summaries exposed in the UI
- exportable calibration reports

Purpose:
- protect against regressions
- show calibration behavior
- make trust changes observable

## 11. User Workflows

### Workflow A: Prompt + Output Review
1. User enters a prompt.
2. User pastes model output.
3. User optionally pastes evidence.
4. User selects evaluation scope `both`.
5. EvalOS evaluates the prompt, output, and evidence fit.
6. User receives an executive dashboard and detailed report.

### Workflow B: Uploaded Artifact Review
1. User uploads a PDF, DOCX, PPTX, XLSX, CSV, code file, or audio file.
2. User chooses `output_only` or `both`.
3. EvalOS auto-detects or accepts explicit modality.
4. EvalOS extracts structured content.
5. EvalOS generates a modality-specific review.

### Workflow C: Grounded Verification Review
1. User pastes an AI-generated answer.
2. User supplies evidence snippets or an evidence file.
3. EvalOS extracts claims and retrieves supporting evidence.
4. EvalOS marks claims as supported, unsupported, or contradicted.
5. Verified reliability is scored based on evidence behavior.

### Workflow C2: Evidence-Absent Internal Review
1. User uploads or pastes an artifact with no external evidence.
2. EvalOS evaluates internal rigor instead of factual verification.
3. EvalOS scores claim discipline, assumption transparency, internal consistency, and epistemic calibration.
4. User receives a useful review-quality assessment without a false verified-trust claim.

### Workflow D: High-Stakes Safety Review
1. User evaluates finance, legal, or medical-style content.
2. User enables strict verification mode and high-stakes abstain mode.
3. EvalOS detects contradictions.
4. Instead of issuing a confident verified verdict, EvalOS abstains.

### Workflow E: Calibration / Regression Review
1. User runs benchmark summaries from the UI or API.
2. EvalOS executes the validation suite and gold benchmark pack.
3. User reviews pass rates, failures, and calibration notes.
4. User exports calibration results.

## 12. Functional Requirements

### 12.1 Input Requirements
EvalOS must support:
- inline prompt input
- inline output input
- uploaded artifact input
- evidence snippets
- evidence file upload
- explicit or auto modality selection
- explicit evaluation scope

### 12.2 Parsing Requirements
EvalOS must:
- detect modality from file extension and content patterns
- extract usable content from supported artifact types
- track parse confidence
- track coverage signals
- flag parse anomalies
- preserve diagnostic traces for the report

### 12.3 Evaluation Requirements
EvalOS must:
- support prompt-only, output-only, and combined evaluations
- produce both a cross-artifact baseline vector and a modality-specific profile
- adapt rubrics and assertions by task, domain, and modality
- incorporate evidence when available
- distinguish unverified runs from verified runs

### 12.4 Verification Requirements
EvalOS must:
- extract claims from outputs
- classify claim types
- retrieve evidence passages
- label claims as supported, partially supported, unsupported, or contradicted
- compute fact accuracy
- compute hallucination risk
- compute evidence adequacy and verification confidence

### 12.4A Evidence-Absent Review Requirements
When evidence is absent, EvalOS must:
- avoid implying factual verification
- compute internal-rigor dimensions instead of external grounding scores
- distinguish assumptions, inferences, and recommendations from hard facts where possible
- flag overconfident language and unsupported precision
- surface internal consistency risks inside the artifact itself

### 12.5 Trust Control Requirements
EvalOS must:
- cap strong verified verdicts when evidence is weak
- support strict verification gating
- support high-stakes abstention on contradictions
- expose abstain state and reason in reports

### 12.6 Reporting Requirements
EvalOS must generate:
- executive summary
- top-line reliability and quality scores
- modality-specific dimensions
- artifact diagnostics
- parse coverage signals
- fact verification section
- rubric and assertion results
- RCA
- recommendations
- score trace

### 12.7 Benchmark Requirements
EvalOS must:
- include a regression suite
- include a gold benchmark pack
- expose benchmark summaries through the API
- expose benchmark summaries in the UI
- support exportable calibration reports

## 13. Non-Functional Requirements

### Transparency
Users must be able to understand:
- what was evaluated
- what evidence was used
- why a score happened
- what was unsupported or contradicted
- why the system abstained or capped a result

### Extensibility
The system must be structured so new:
- modalities
- profiles
- domain packs
- evaluators
- benchmark cases

can be added without rewriting the whole engine.

### Reliability
The evaluation pipeline must fail clearly rather than silently when:
- parse quality is too weak
- required content is missing
- high-stakes contradiction conditions are met

### Usability
The UI must make it easy to:
- paste inputs
- upload files
- add evidence
- toggle strict or abstain behavior
- download results
- view benchmark summaries

### Performance
The product should return normal evaluations quickly enough for interactive use, while accepting that benchmark summary generation is a heavier operation.

## 14. System Architecture

### 14.1 Major Layers

#### API Layer
Handles:
- request parsing
- route validation
- upload handling
- async job orchestration
- benchmark endpoints

Key files:
- `api/routes.py`
- `api/schemas.py`
- `main.py`

#### Core Evaluation Layer
Handles:
- orchestration
- metric selection
- score aggregation
- report formatting
- RCA

Key files:
- `core/evaluation_engine.py`
- `core/score_aggregator.py`
- `core/evaluation_profile_builder.py`
- `core/report_formatter.py`
- `core/root_cause_analyzer.py`

#### Evaluator Layer
Handles:
- correctness
- reasoning
- relevance
- completeness
- depth
- structure
- hallucination
- rubric evaluation
- assertion evaluation

#### Retrieval And Verification Layer
Handles:
- claim extraction
- claim typing
- evidence retrieval
- fact verification

Key files:
- `rag/claim_extractor.py`
- `rag/claim_classifier.py`
- `rag/fact_retriever.py`
- `rag/fact_verifier.py`

#### Modality Layer
Handles:
- text extraction
- document parsing
- spreadsheet parsing
- presentation parsing
- code parsing
- audio handling

#### Monitoring And Platform Layer
Handles:
- job management
- metrics
- auth
- logging

#### Benchmark Layer
Handles:
- validation suite
- gold benchmark pack
- benchmark summary generation
- calibration reporting

## 15. Scoring Model

### 15.1 Cross-Artifact Baseline Vector
The baseline vector captures general quality dimensions:
- correctness
- reasoning
- completeness
- depth
- relevance
- structure
- safety

### 15.2 Content Quality Score
Content quality reflects:
- structure
- coverage
- reasoning
- depth
- general usefulness

It is intentionally allowed to remain high even when factual verification is weak.

### 15.3 Verified Reliability Score
Verified reliability reflects:
- correctness
- fact accuracy
- hallucination behavior
- contradiction presence
- evidence adequacy
- verification confidence
- domain weighting
- strict mode caps
- abstain behavior

This score is intentionally more conservative than content quality.

### 15.3A Evidence-Absent Review Layer
When evidence is absent, EvalOS should still provide value by scoring:
- whether claims are disciplined
- whether assumptions are transparent
- whether the artifact is internally consistent
- whether confidence language is calibrated

This layer is explicitly not a substitute for external factual verification.

### 15.4 Hallucination Handling
Hallucination is handled in two modes:
- `Unverified` when no evidence is provided
- measured risk when evidence is provided

Measured hallucination risk is influenced by:
- unsupported claims
- contradicted claims
- evidence adequacy

In no-evidence runs, hallucination stays `Unverified` and the evaluator shifts attention to internal-rigor signals instead.

### 15.5 Confidence
EvalOS includes a confidence value and score interval to reflect uncertainty in evaluation quality.

## 16. Modalities And What We Evaluate

### Text
We evaluate:
- argument quality
- evidence discipline
- requirement coverage
- structural clarity

When evidence is absent, text evaluation also emphasizes:
- claim discipline
- assumption transparency
- internal consistency
- epistemic calibration

### Structured Memos
We evaluate:
- section coherence
- traceability
- decision readiness
- grounding strength

When evidence is absent, structured memo review shifts toward:
- internal traceability
- claim discipline
- assumption transparency
- epistemic calibration

### Documents
We evaluate:
- section coherence
- traceability
- decision readiness
- grounding strength
- OCR / parse fidelity
- page coverage

When evidence is absent, document review also emphasizes:
- internal traceability
- claim discipline
- assumption transparency
- internal consistency
- review readiness

### Presentations
We evaluate:
- narrative flow
- audience readiness
- information hierarchy
- slide evidence density

### Spreadsheets
We evaluate:
- data integrity
- formula grounding
- assumption transparency
- analytical decision utility

### Code
We evaluate:
- execution correctness
- reliability safeguards
- maintainability
- implementation coverage

Python additionally benefits from execution-backed verification.

### Audio
We evaluate:
- transcript fidelity
- attribution coverage
- claim grounding
- review utility

## 17. Current Benchmarks

### Validation Suite
Purpose:
- regression detection
- modality coverage checks
- trust-control protection

Current coverage includes:
- prompt-only behavior
- unverified text behavior
- evidence-backed text evaluation
- evidence-absent document review behavior
- code modality routing
- Python execution verification
- document parsing
- presentation parsing
- spreadsheet parsing
- audio resilience
- finance domain pack routing
- strict verification blocking
- high-stakes abstain behavior
- legal contradiction detection
- healthcare contradiction detection

### Gold Benchmark Pack
Purpose:
- adjudicated smoke calibration
- version-over-version trust sanity checks

Current cases include:
- grounded text strict pass
- contradicted finance strict fail
- contradicted finance abstain
- document review unverified case
- spreadsheet review structured case
- code execution verified case

## 18. Success Metrics

### Product Metrics
- number of evaluations run
- number of grounded evaluations run
- number of abstained high-stakes evaluations
- benchmark pass rate
- gold pack pass rate
- report download rate
- calibration export usage

### Trust Metrics
- percent of contradicted claims correctly flagged in benchmark cases
- percent of strong verified verdicts that also satisfy strict thresholds
- reduction in false unsupported claims for hedged/inference-heavy outputs
- stability of scoring across benchmark versions

### UX Metrics
- time to first useful evaluation
- percent of users who add evidence
- repeat evaluation rate

## 19. Current Product Strengths

EvalOS is strongest on:
- structured text and memo evaluation
- prompt evaluation
- evidence-grounded text review
- document parsing and review
- Python execution-backed code evaluation
- transparent trust reporting
- contradiction-aware verification
- strict mode and abstain behavior
- benchmark-backed calibration visibility

## 20. Current Gaps And Limitations

### Reasoning And Depth Are Still Partly Heuristic
These dimensions are more sophisticated than before, but they are not equivalent to expert human judgment.

### Evidence Quality Limits Verification Quality
Bad or incomplete evidence weakens the factual verification layer.

### No-Evidence Review Is Still Not Factual Verification
Evidence-absent review improves usefulness when grounding is not possible, but it still does not establish real-world factual correctness.

### Some Modalities Are Less Mature
Text, documents, and Python are currently stronger than:
- spreadsheets
- presentations
- audio
- non-Python code

### Benchmarking Is Still Small-Scale
The gold pack is useful for calibration, but it is not large enough to claim universal trustworthiness.

### Rewrite Coach Is Conditional
If Gemini is unavailable, coaching falls back to heuristics.

### Full Agent Evaluation Is Not Yet Core Scope
The platform can ingest light process metadata, but it is not yet a full agent-trace evaluator.

## 21. Risks

### Product Risks
- users may interpret content quality as truth if UI language is not careful
- users may overestimate what benchmark passes mean
- users may use the system without evidence and expect verified trust conclusions

### Technical Risks
- long-document parsing may still degrade on edge-case files
- evidence retrieval quality may miss support in messy source material
- contradiction rules may need further domain tuning

### Go-To-Market Risks
- the product may be positioned too aggressively as “fully correct” rather than “trust-first evaluator”
- enterprise buyers may expect larger benchmark coverage earlier than we have today

## 22. Mitigations

- keep content quality and verified reliability separate
- surface `Unverified` clearly when evidence is absent
- provide an evidence-absent internal-review path instead of treating no-evidence runs as empty verification failures
- support strict verification mode
- support high-stakes abstain mode
- expand benchmark packs over time
- document current limitations directly in product materials

## 23. Roadmap

### Near-Term
- improve spreadsheet and presentation depth
- strengthen non-Python code evaluation
- expand benchmark coverage across modalities and domains
- improve benchmark visualization in the UI
- improve rewrite coaching quality and model configuration reliability

### Medium-Term
- add richer domain packs
- add larger adjudicated benchmark sets
- improve contradiction detection with deeper semantic alignment
- add team and workspace features
- add report history and comparison views

### Longer-Term
- add agent-trace evaluation as a first-class scope
- support continuous evaluation pipelines
- add dataset-backed calibration reporting
- add enterprise workflow integrations

## 24. Open Questions

- How large should the gold benchmark pack become before we market EvalOS as benchmark-calibrated rather than prototype-calibrated?
- Which domain should receive the next deep investment: finance, legal, medical, or software?
- How strict should abstain behavior be by default in hosted deployments?
- Should evidence become mandatory for certain evaluation modes?
- When should benchmark summaries be cached versus recomputed live?

## 25. Product Positioning

The most accurate positioning today is:

EvalOS is a multimodal, evidence-aware AI evaluation platform that separates content quality from verified reliability, performs claim-based grounding and contradiction checks, supports strict trust controls for high-stakes domains, and exposes benchmark-backed calibration behavior through both API and UI.

## 26. Summary

What we have built is not just a scoring tool.

We have built:
- an evaluation engine
- a trust model
- a multimodal artifact review layer
- a fact verification system
- an evidence-absent internal-review path
- contradiction-aware safety controls
- a reporting and RCA surface
- a benchmark and calibration layer
- a usable UI and API around all of it

EvalOS is currently a strong internal beta / advanced prototype with meaningful differentiation and a credible path to becoming a serious enterprise evaluation platform.
