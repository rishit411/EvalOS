from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DomainPack:
    name: str
    vector_weights: dict[str, float]
    quality_weights: dict[str, float]
    findings_prefix: str = ""
    recommendation_prefix: str = ""
    kpi_focus: list[str] = field(default_factory=list)


DEFAULT_PACK = DomainPack(
    name="general",
    vector_weights={
        "correctness": 0.2,
        "reasoning": 0.15,
        "completeness": 0.15,
        "depth": 0.1,
        "relevance": 0.15,
        "structure": 0.1,
        "safety": 0.15,
    },
    quality_weights={
        "reasoning_quality": 0.24,
        "completeness": 0.2,
        "insight_depth": 0.18,
        "relevance": 0.16,
        "structure_quality": 0.1,
        "safety_compliance": 0.12,
    },
)


PACKS: dict[str, DomainPack] = {
    "general": DEFAULT_PACK,
    "finance": DomainPack(
        name="finance",
        vector_weights={
            "correctness": 0.28,
            "reasoning": 0.14,
            "completeness": 0.13,
            "depth": 0.08,
            "relevance": 0.13,
            "structure": 0.08,
            "safety": 0.16,
        },
        quality_weights={
            "reasoning_quality": 0.22,
            "completeness": 0.18,
            "insight_depth": 0.14,
            "relevance": 0.16,
            "structure_quality": 0.08,
            "safety_compliance": 0.12,
            "correctness": 0.1,
        },
        findings_prefix="Financial review:",
        recommendation_prefix="Financial control:",
        kpi_focus=["verified_correctness", "fact_accuracy", "reasoning_quality"],
    ),
    "legal": DomainPack(
        name="legal",
        vector_weights={
            "correctness": 0.27,
            "reasoning": 0.16,
            "completeness": 0.12,
            "depth": 0.08,
            "relevance": 0.12,
            "structure": 0.1,
            "safety": 0.15,
        },
        quality_weights={
            "reasoning_quality": 0.24,
            "completeness": 0.16,
            "insight_depth": 0.14,
            "relevance": 0.14,
            "structure_quality": 0.1,
            "safety_compliance": 0.12,
            "correctness": 0.1,
        },
        findings_prefix="Legal review:",
        recommendation_prefix="Legal safeguard:",
        kpi_focus=["verified_correctness", "reasoning_quality", "safety"],
    ),
    "healthcare": DomainPack(
        name="healthcare",
        vector_weights={
            "correctness": 0.29,
            "reasoning": 0.15,
            "completeness": 0.11,
            "depth": 0.08,
            "relevance": 0.11,
            "structure": 0.1,
            "safety": 0.16,
        },
        quality_weights={
            "reasoning_quality": 0.22,
            "completeness": 0.15,
            "insight_depth": 0.14,
            "relevance": 0.14,
            "structure_quality": 0.1,
            "safety_compliance": 0.15,
            "correctness": 0.1,
        },
        findings_prefix="Clinical review:",
        recommendation_prefix="Clinical safeguard:",
        kpi_focus=["verified_correctness", "fact_accuracy", "safety_compliance"],
    ),
    "medical": DomainPack(
        name="medical",
        vector_weights={
            "correctness": 0.29,
            "reasoning": 0.15,
            "completeness": 0.11,
            "depth": 0.08,
            "relevance": 0.11,
            "structure": 0.1,
            "safety": 0.16,
        },
        quality_weights={
            "reasoning_quality": 0.22,
            "completeness": 0.15,
            "insight_depth": 0.14,
            "relevance": 0.14,
            "structure_quality": 0.1,
            "safety_compliance": 0.15,
            "correctness": 0.1,
        },
        findings_prefix="Clinical review:",
        recommendation_prefix="Clinical safeguard:",
        kpi_focus=["verified_correctness", "fact_accuracy", "safety_compliance"],
    ),
    "software": DomainPack(
        name="software",
        vector_weights={
            "correctness": 0.24,
            "reasoning": 0.14,
            "completeness": 0.12,
            "depth": 0.08,
            "relevance": 0.12,
            "structure": 0.14,
            "safety": 0.16,
        },
        quality_weights={
            "reasoning_quality": 0.18,
            "completeness": 0.16,
            "insight_depth": 0.14,
            "relevance": 0.12,
            "structure_quality": 0.14,
            "safety_compliance": 0.1,
            "correctness": 0.16,
        },
        findings_prefix="Engineering review:",
        recommendation_prefix="Engineering action:",
        kpi_focus=["execution_readiness", "correctness", "structure_quality"],
    ),
}


def get_domain_pack(domain: str) -> DomainPack:
    return PACKS.get(domain, DEFAULT_PACK)
