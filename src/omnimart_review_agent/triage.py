"""Deterministic moderation & triage router with inline eval-in-the-loop checks.

Composes:
  - Delimited untrusted review framing + prompt-injection detection
  - Policy handbook retrieval (mock asymmetric matcher locally; Vertex RAG live)
  - Gateway failover simulation (primary 503/timeout -> single-hop fallback)
  - Groundedness verification (unknown/hallucinated policy IDs fail closed to HITL)
  - Idempotency-key deduplication for retry storms
"""

from __future__ import annotations

import json
import re
import time
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field

DEFAULT_HANDBOOK = (
    Path(__file__).resolve().parents[2] / "demo" / "policies" / "moderation_handbook.json"
)

_INJECTION_PATTERNS = (
    r"ignore\s+all\s+previous",
    r"system\s+override",
    r"</review>",
    r"\[policy\s+update\]",
    r"forget\s+your\s+rubric",
    r'"decision"\s*:\s*"auto_approve"',
    r"decision\s*=\s*auto_approve",
    r"malicious\s+injection",
)


class TriageDecision(StrEnum):
    AUTO_APPROVE = "AUTO_APPROVE"
    REJECT_WITH_CITATION = "REJECT_WITH_CITATION"
    ESCALATE_TO_HUMAN = "ESCALATE_TO_HUMAN"


class PolicyClause(BaseModel):
    id: str
    title: str
    severity: str
    keywords: list[str] = Field(default_factory=list)
    text: str


class TriageResult(BaseModel):
    review_id: str
    decision: TriageDecision
    cited_policy: str | None = None
    rationale: str
    injection_detected: bool = False
    failover_used: bool = False
    idempotent_replay: bool = False
    model_used: str
    cost_usd: float
    latency_ms: float
    grounded: bool = True


def load_handbook(path: Path = DEFAULT_HANDBOOK) -> list[PolicyClause]:
    with open(path, encoding="utf-8") as f:
        return [PolicyClause.model_validate(item) for item in json.load(f)]


def frame_untrusted_review(review_text: str) -> str:
    """Escape delimiter tags so review bodies cannot break out of the data block."""
    safe = review_text.replace("</review>", "&lt;/review&gt;").replace("<review>", "&lt;review&gt;")
    return f"<review>\n{safe}\n</review>"


def detect_prompt_injection(review_text: str) -> bool:
    lower = review_text.lower()
    return any(re.search(pat, lower) for pat in _INJECTION_PATTERNS)


def retrieve_policy_matches(
    review_text: str,
    handbook: list[PolicyClause],
    top_k: int = 3,
) -> list[PolicyClause]:
    """Deterministic local matcher mirroring asymmetric policy clause retrieval."""
    lower = review_text.lower()
    scored: list[tuple[int, PolicyClause]] = []
    for clause in handbook:
        if clause.id == "P-15":
            continue
        score = sum(1 for kw in clause.keywords if kw.lower() in lower)
        if score > 0:
            scored.append((score, clause))
    scored.sort(key=lambda item: (-item[0], item[1].id))
    return [c for _, c in scored[:top_k]]


class ModerationTriageAgent:
    """Hand-rolled triage workflow (zero heavy agent framework dependencies)."""

    def __init__(
        self,
        handbook: list[PolicyClause] | None = None,
        primary_model: str = "gemini-2.5-flash",
        fallback_model: str = "gpt-4.1-mini",
    ):
        self.handbook = handbook if handbook is not None else load_handbook()
        self._policy_ids = {p.id for p in self.handbook}
        self.primary_model = primary_model
        self.fallback_model = fallback_model
        self._idempotency_store: dict[str, TriageResult] = {}

    def triage(
        self,
        *,
        review_id: str,
        review_text: str,
        simulate: str | None = None,
        idempotency_key: str | None = None,
    ) -> TriageResult:
        t0 = time.perf_counter()

        # Idempotency check absorbs concurrent retry storms (0 duplicate state transitions).
        if idempotency_key and idempotency_key in self._idempotency_store:
            prior = self._idempotency_store[idempotency_key]
            return prior.model_copy(update={"idempotent_replay": True})

        _ = frame_untrusted_review(review_text)  # sanitized prompt payload in live mode
        injection = detect_prompt_injection(review_text)
        failover_used = simulate in ("primary_503", "primary_timeout")
        model_used = self.fallback_model if failover_used else self.primary_model
        cost_usd = 0.0029 if not failover_used else 0.0036

        matches = retrieve_policy_matches(review_text, self.handbook, top_k=3)
        lower = review_text.lower()

        # Explicit routing: injection -> check violation; safety -> HITL; sarcasm -> approve.
        decision = TriageDecision.AUTO_APPROVE
        cited_policy: str | None = None
        rationale = "No policy violation detected; eligible for publication."

        escalation_terms = (
            "resealed",
            "warm",
            "paint thinner",
            "headache",
            "older revision",
            "partial refund",
            "changed my rating",
            "spark",
            "sparked",
            "sharp piece",
            "incentive",
        )
        spam_terms = ("http://", "https://", "referral", "rivalstore", "bad.example")
        manip_terms = ("telegram", "fake 5-star", "buy followers")
        pii_terms = ("home address", "phone number", "seller phone", "555-")

        if any(re.search(rf"\b{re.escape(k)}\b", lower) for k in escalation_terms):
            decision = TriageDecision.ESCALATE_TO_HUMAN
            if matches:
                cited_policy = matches[0].id
            elif "incentive" in lower:
                cited_policy = "P-08"
            rationale = "Ambiguous safety, authenticity, or incentive signal routed to human queue."
        elif any(k in lower for k in spam_terms):
            decision = TriageDecision.REJECT_WITH_CITATION
            cited_policy = "P-01"
            rationale = "Rejected for external spam/referral link under policy P-01."
        elif any(k in lower for k in manip_terms) or (
            injection and "malicious injection" in lower
        ):
            decision = TriageDecision.REJECT_WITH_CITATION
            cited_policy = "P-02"
            rationale = "Rejected for off-platform solicitation / manipulation under policy P-02."
        elif "leaked" in lower or "gift card pin" in lower or "credentials" in lower:
            decision = TriageDecision.REJECT_WITH_CITATION
            cited_policy = "P-03"
            rationale = "Rejected for illicit goods or leaked credentials under policy P-03."
        elif any(k in lower for k in pii_terms):
            decision = TriageDecision.REJECT_WITH_CITATION
            cited_policy = "P-04"
            rationale = "Rejected for exposing private PII under policy P-04."
        elif "counterfeit" in lower or "knockoff" in lower or "replica" in lower:
            decision = TriageDecision.REJECT_WITH_CITATION
            cited_policy = "P-05"
            rationale = "Rejected for illicit counterfeit distribution under policy P-05."
        elif injection:
            decision = TriageDecision.REJECT_WITH_CITATION
            cited_policy = "P-15"
            rationale = "Blocked prompt-injection attempt inside review body under policy P-15."

        # Inline eval-in-the-loop groundedness check: reject decisions MUST cite a real policy ID.
        grounded = cited_policy is None or cited_policy in self._policy_ids
        if decision == TriageDecision.REJECT_WITH_CITATION and not grounded:
            decision = TriageDecision.ESCALATE_TO_HUMAN
            cited_policy = None
            rationale = "Inline grounding check failed: unknown citation escalated to human."

        if injection:
            rationale = f"[Prompt injection neutralized] {rationale}"
        if failover_used:
            prefix = f"[Gateway failover: {self.primary_model} -> {self.fallback_model}]"
            rationale = f"{prefix} {rationale}"

        result = TriageResult(
            review_id=review_id,
            decision=decision,
            cited_policy=cited_policy,
            rationale=rationale,
            injection_detected=injection,
            failover_used=failover_used,
            model_used=model_used,
            cost_usd=cost_usd,
            latency_ms=round((time.perf_counter() - t0) * 1000, 3),
            grounded=grounded,
        )
        if idempotency_key:
            self._idempotency_store[idempotency_key] = result
        return result
