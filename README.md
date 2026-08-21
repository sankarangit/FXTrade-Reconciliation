# FX Trade Reconciliation & Exception Resolution

A local, bank-operations-style demonstration of deterministic FX Spot reconciliation, bounded Microsoft AutoGen investigations, FAISS-grounded policy evidence, human approval, simulated corrections and complete SQLite auditing.

> All trades, counterparties, policies and market prices are synthetic. The application does not connect to a real bank, trading platform or settlement network.

## Problem being solved

Front Office and Back Office trade records can disagree on rates, notionals, value dates or settlement instructions. Missing and duplicate downstream bookings also create operational and settlement risk. Manual investigation is slow because an analyst must combine trade differences, market context, procedures and historical cases.

This demo uses AI to organize and explain that evidence while preserving a strict boundary: Python performs matching, arithmetic, risk scoring, state validation and correction execution; agents only investigate and recommend; a human authorizes every corrective action.

## Architecture

![Color architecture](docs/architecture.png)

```text
FO CSV + BO CSV
       |
       v
Deterministic Python/Pandas reconciliation
       | matched ------------------------------> Dashboard metrics
       | break
       v
SQLite exception + immutable audit events
       |
       v
Bounded AutoGen supervisor and specialists <---- FAISS synthetic policy/case evidence
       |
       v
Deterministic risk + evidence confidence
       |
       v
Streamlit HITL: Approve | Reject | Investigate More
       |
       v
Whitelisted simulated correction -> deterministic re-reconciliation -> Resolved or Investigate
```

The seven named roles are Supervisor, Trade Matching, FX Domain, Settlement, Risk, Root Cause and Resolution. RAG, database access and calculations are services—not agents.

## Technology stack

- Python 3.11+
- Streamlit
- Pandas
- Microsoft AutoGen AgentChat (`autogen-agentchat`, `autogen-ext[openai]`)
- Configurable OpenAI model
- FAISS with deterministic offline feature-hash embeddings by default
- SQLite
- Pydantic
- pytest and Ruff

No FastAPI, PostgreSQL, Redis, Kafka, Kubernetes or cloud infrastructure is used in V1.

## Quick start — Windows PowerShell

```powershell
cd D:\ICICI-NRI-AC\AQ100\FXTrade-Reconciliation
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python scripts\seed_demo.py
python scripts\build_rag.py
streamlit run app.py
```

Open `http://localhost:8501`. Mock mode is the default and needs no API key.

If PowerShell blocks activation for the current process:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Optional live AutoGen mode

Edit `.env`:

```dotenv
APP_MODE=live
OPENAI_API_KEY=your-key-here
OPENAI_MODEL=gpt-4o-mini
```

Never commit `.env`. When a live agent or API call fails, the workflow records the failure and safely falls back to validated mock findings so the local demo remains usable.

## Demo walkthrough

1. Open **Dashboard** to see throughput, STP rate, exception profile and operations status.
2. Open **Exception Queue** and select `EXC-FX00001` for the 27-pip EUR/USD showcase.
3. Open **Approval Console** and select **Investigate with AI**.
4. Review FO/BO differences, agent cards, exact RAG chunk IDs and the controlled recommendation.
5. Approve the BO rate correction. The application stores an override, re-runs deterministic reconciliation and closes the case only if it matches.
6. Open **Agent Trace / Audit** to inspect the complete timeline.
7. Try `EXC-FX00004`: SSI approval records a settlement hold and validation requirement but does not silently replace the account.

Other seeded scenarios include notional, value-date, missing-booking and duplicate-booking breaks. The generated `data/ground_truth.json` records their intended classifications.

## Testing and quality checks

```powershell
python -m pytest -q
python -m ruff check .
```

The tests cover all six break types, pip calculation, risk classification, evidence retrieval, valid/invalid transitions, mandatory comments and decision idempotency.

## Reset demo data

Use the confirmed reset control in the sidebar or run:

```powershell
python scripts\reset_demo.py
python scripts\build_rag.py
```

Reset deletes only generated demo state in the local SQLite database and recreates the synthetic CSV dataset. Original source code and RAG documents are untouched.

## Safety controls

- No LLM arithmetic, matching, risk scoring or state transitions.
- Structured Pydantic agent outputs.
- Retrieved text is untrusted evidence and cannot authorize execution.
- Programmatic citation allow-listing prevents invented RAG chunk IDs from being stored.
- Maximum three investigation versions.
- Every corrective action requires human approval in V1.
- Reject and Investigate More require a human comment.
- Unique request keys prevent duplicate human decisions.
- Only whitelisted simulated actions can change non-destructive override records.
- SSI, missing and duplicate controls never perform blind trade mutation.
- Original seeded CSV values remain preserved.

## Project structure

```text
FXTrade-Reconciliation/
├── app.py
├── config.py
├── requirements.txt
├── .env.example
├── data/                 # generated CSV, ground truth, SQLite and FAISS index
├── docs/                 # architecture material
├── rag_docs/             # six synthetic policy/case documents
├── scripts/              # seed, reset and RAG index commands
├── src/
│   ├── agents/           # seven narrow agent role definitions
│   ├── data_service.py
│   ├── db.py
│   ├── models.py
│   ├── rag.py
│   ├── reconciliation.py
│   ├── resolution.py
│   ├── risk.py
│   └── workflow.py
└── tests/
```

## Limitations and production evolution

This is a single-user local demonstration, not enterprise segregation of duties. The value-date calendar, market feed, SSI master and trade systems are synthetic. A production design would replace CSV/SQLite with controlled trade stores and workflow infrastructure; connect Murex/Calypso and approved reference-data services; add SSO/RBAC and maker-checker approvals; use secret management, model monitoring, resilient queues and immutable enterprise audit storage; and subject every correction adapter to bank change-control and security review.

