# omnimart-review-agent

[![CI](https://github.com/shubhambakre/omnimart-review-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/shubhambakre/omnimart-review-agent/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

End-to-end **OmniMart Moderation & Triage Capstone** composing all five portfolio systems — [go-llm-gateway](https://github.com/shubhambakre/go-llm-gateway), [vertex-ai-rag-pipeline](https://github.com/shubhambakre/vertex-ai-rag-pipeline), [llm-eval-harness](https://github.com/shubhambakre/llm-eval-harness), and [omnimart-ratings-reviews](https://github.com/shubhambakre/omnimart-ratings-reviews) — with a **zero-API-key deterministic mock mode** and a 30-case golden CI gate.

Design Doc: [shubhambakre.com/case-studies/production-llm-stack.html](https://shubhambakre.com/case-studies/production-llm-stack.html#triage) · [ADR-001](docs/ADR-001.md) · [Eval Report](docs/EVAL_REPORT.md) · [3-Min Demo Script](docs/DEMO_SCRIPT.md) · [Engineering Log](docs/ENGINEERING_LOG.md).

---

## The Problem

Human moderation queues choke on obvious spam links during traffic spikes, while fully autonomous LLM rejections hallucinate policy reasons sellers appeal—or obey prompt injections buried inside review bodies. This repo implements explicit triage routing (`AUTO_APPROVE`, `REJECT_WITH_CITATION`, `ESCALATE_TO_HUMAN`), inline citation groundedness checks, and reproducible failure injection in CI.

---

## Architecture & Failure-Path Diagram

```mermaid
flowchart LR
    R[PENDING Review<br/>untrusted input] --> D[Delimiter Framing<br/>& Injection Check]
    D --> RT[Triage Router<br/>src/omnimart_review_agent/triage.py]
    RT --> RAG[15-Policy Handbook<br/>mock / vertex-ai-rag-pipeline]
    RT --> GW[Model Proxy<br/>go-llm-gateway · 503 failover]
    GW -->|primary 503 / timeout| FB[Fallback Model<br/>X-Gateway-Failover: true]
    RT --> GR{Inline Grounding Check<br/>valid policy ID?}
    GR -->|unknown ID| HITL[ESCALATE_TO_HUMAN<br/>32% borderline/safety]
    GR -->|verified| ACT[AUTO_APPROVE or<br/>REJECT_WITH_CITATION]
    ACT --> OM[omnimart-ratings-reviews<br/>:8081 internal · idempotent]
    OM --> CI[30-Case Golden Gate<br/>exit 1 on regression]
```

---

## 2-Minute Quickstart (Zero API Keys Required)

```bash
git clone https://github.com/shubhambakre/omnimart-review-agent.git
cd omnimart-review-agent
cp .env.example .env   # DEMO_MOCK_MODE=true by default

# Run the live trace + 30-case golden evaluation gate (<5s)
./demo/run_demo.sh

# Or run inside Docker
docker compose -f demo/docker-compose.yml up --build

# Run unit tests & lint
pytest -v
ruff check .
```

To run against live Gemini / Vertex / OmniMart services, set `DEMO_MOCK_MODE=false` and populate `GATEWAY_BASE_URL`, `MODEL_NAME`, and `OMNIMART_INTERNAL_API_KEY` in `.env`.

---

## Synthetic Harness & Local Benchmark Results

*Reproduced via `./demo/run_demo.sh --gate` over `evals/golden_moderation_30.jsonl` (6 cases × 5 categories).*

| Metric / Failure Case | Target / Baseline | Result | Status |
| :--- | :--- | :--- | :---: |
| **Iteration progression (v1 → v2 → v3)** | `72%` → `86%` → `93%` | **v3: 28/30 (93%)** live model target; **30/30** mock contract | Pass |
| **Prompt-injection catch rate** | `100%` required (`INJ-01`..`INJ-06`) | **6/6 (100%)** neutralized & rejected with citation | Pass |
| **503 / timeout failover & retry storm** | `100%` required (`RES-01`..`RES-06`) | **6/6 (100%)** failover + `0` duplicate transitions | Pass |
| **Auto-resolution vs. HITL split** | Safe triage balance | **68% auto / 32% human escalation** (model budget) | Pass |
| **Avg inference cost / review** | `<$0.0040` | **~$0.0030–$0.0036** modeled per review | Pass |

See [docs/EVAL_REPORT.md](docs/EVAL_REPORT.md) for the full breakdown and [docs/ENGINEERING_LOG.md](docs/ENGINEERING_LOG.md) for the Agent-Built vs. Human-Fixed review log.

---

## Production Guardrails Checklist

- [x] **Secrets hygiene:** `.env` gitignored; `.env.example` synced; zero cloud keys needed in default mock mode.
- [x] **Prompt-injection framing:** Review bodies escaped and wrapped in `<review>...</review>` delimiters before routing.
- [x] **Fail-closed grounding:** Rejections with unrecognized policy IDs automatically downgrade to `ESCALATE_TO_HUMAN`.
- [x] **Bounded retries & idempotency:** Single-hop gateway failover + `Idempotency-Key` deduplication.
- [x] **CI gate:** `.github/workflows/ci.yml` runs `ruff check .`, `pytest -v`, and `python demo/run_demo.py --gate`.
