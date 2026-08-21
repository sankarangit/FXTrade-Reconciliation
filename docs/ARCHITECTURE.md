# Architecture Decisions

The color diagram in `architecture.png` is the visual overview for this implementation.

## Trust boundaries

1. CSV ingestion validates every row using Pydantic.
2. The reconciliation engine creates facts and never calls an LLM.
3. RAG provides untrusted evidence with stable chunk IDs.
4. AutoGen roles receive only validated context and cannot execute actions.
5. Deterministic services calculate risk/confidence and validate state transitions.
6. Streamlit captures the human decision.
7. The resolution service accepts only enumerated actions and stores non-destructive overrides.
8. Reconciliation must pass before an exception becomes resolved.

## V1-to-production mapping

| Local V1 | Possible controlled production equivalent |
|---|---|
| CSV files | Murex/Calypso adapters or governed trade data platform |
| SQLite | Enterprise relational store and immutable audit archive |
| Synthetic market/SSI CSV | Approved market-data and reference-data services |
| Streamlit identity setting | SSO, RBAC and maker-checker workflow |
| Local FAISS | Governed vector service with document entitlements |
| In-process workflow | Durable orchestration and event-driven case management |
| Simulated overrides | Approved correction adapters with segregation of duties |

