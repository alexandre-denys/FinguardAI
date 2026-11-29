# FinGuard-AI

Automated Payment Dispute & Chargeback Triage Microservice combining **Deterministic SQL Velocity Tooling**, **Hybrid RAG (BM25 + Dense Embeddings via RRF)**, **Pydantic v2 Structured Outputs**, and an **Automated Evaluation Harness**.

## Architecture
1. **Input Validation (`app/schemas.py`):** Strict Pydantic v2 contracts (`DisputeRequest`, `TriageDecision`) enforcing schema and value invariants.
2. **Deterministic SQL Tooling (`app/db.py`):** Computes user transaction velocity (`LAG()`, `unixepoch()`, `AVG() OVER`, `CASE WHEN` aggregations) and prior chargeback outcomes in SQLite—preventing LLM arithmetic hallucinations.
3. **Hybrid RAG (`app/rag.py`):** Combines sparse keyword retrieval (`BM25Okapi`) for exact regulatory/MCC codes with dense semantic embeddings (`gemini-embedding-001`), fused via Reciprocal Rank Fusion (RRF) over Visa/Mastercard/PSD2 rules (`data/policies.json`).
4. **Two-Turn Agent (`app/agent.py`):** Enforces tool execution first, enriches the context with SQL metrics + top-2 retrieved policies, and outputs a strictly validated JSON decision (`AUTO_REFUND`, `ESCALATE_FRAUD`, or `REJECT_DISPUTE`).

## Evaluation Results (`python3 -m eval.run_eval`)
| Metric | Result |
| :--- | :--- |
| **Action Accuracy** | `10/10 (100.0%)` |
| **Policy Citation Match** | `8/10 (80.0%)` |
| **Latency (Avg / p95)** | `2.51s / 1.92s` |

## Quickstart
```bash
# Local
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # Add GEMINI_API_KEY
uvicorn app.main:app --reload

# Docker
docker build -t finguard-ai .
docker run -p 8000:8000 --env-file .env finguard-ai