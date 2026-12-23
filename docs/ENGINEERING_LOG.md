# Engineering Log — Agent-Built vs. Human-Fixed

A transparent record of modern AI-assisted engineering: where coding agents accelerated repetitive scaffolding versus where senior engineering judgment caught silent production failures. Cross-linked from [shubhambakre.com/case-studies/production-llm-stack.html](https://shubhambakre.com/case-studies/production-llm-stack.html).

| Area | Agent-Built (Velocity Gain) | Human-Fixed (Production Risk Caught) |
| :--- | :--- | :--- |
| **1. Idempotent Moderation Writes** | Scaffolded Go HTTP handlers, SQLite DDL schema, and initial CRUD test fixtures. | Caught a race condition on duplicate moderation clicks lacking atomic idempotency-key locking under concurrent retries; added 5x retry-storm tests verifying `0` duplicate state transitions. |
| **2. Asymmetric Policy RAG** | Generated sliding-window word chunker and BigQuery `VECTOR_SEARCH` query templates. | Caught a symmetric embedding task-type mismatch (`RETRIEVAL_DOCUMENT` used for queries too) that muted Recall@5 on short queries; switched queries to `RETRIEVAL_QUERY` (+14% Recall@5 lift) and added small-corpus exact-search fallback. |
| **3. Golden Eval Integrity** | Drafted JSONL loader, CSV/JSON reporter, and CLI summary progress bars. | Removed eval-set leakage where few-shot prompt examples overlapped golden test cases; isolated `evals/golden_moderation_30.jsonl` and added fail-closed score parsing (`0.0` on malformed judge JSON) plus exit-1 CI gating. |
| **4. API Surface Isolation** | Built HTTP middleware chain (`RequestID`, `Logger`, `Recover`) and API-key check boilerplate. | Refused a shared router for public shopper reads and internal moderation writes; encoded physically separate `:8080` public and `:8081` internal listeners so a middleware typo cannot expose the pending queue. |
| **5. Gateway Failover & Retries** | Generated reverse-proxy forwarding and `sync/atomic` token-cost counters in Go. | Bounded failover to max 1 fallback hop (preventing retry amplification storms), added configurable `UPSTREAM_TIMEOUT_MS`, stripped duplicate `Content-Type`/`Content-Length` headers, and replaced raw `fmt.Sprintf` error JSON with `json.Encoder`. |
