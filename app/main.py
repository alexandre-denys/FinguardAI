from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException

from app.db import (
    DB_PATH,
    get_transaction_details,
    get_user_transaction_velocity,
    init_db,
)
from app.schemas import DisputeRequest, TriageDecision
from app.agent import LLMServiceUnavailableError, triage_dispute


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize and seed the SQLite database on startup if it doesn't exist."""
    if not DB_PATH.exists():
        init_db(DB_PATH)
    yield


app = FastAPI(
    title="FinGuard-AI Dispute Triage Service",
    description=(
        "Automated Payment Dispute & Chargeback Triage Microservice combining "
        "deterministic SQL velocity tools with LLM Structured Outputs."
    ),
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Liveness check endpoint."""
    return {"status": "ok", "service": "finguard-ai", "sprint": "1"}


@app.get("/users/{user_id}/velocity")
def inspect_user_velocity(user_id: int) -> dict[str, Any]:
    """
    Debug endpoint to directly test your deterministic SQL tool
    `get_user_transaction_velocity(user_id)` before hooking up the LLM.
    """
    try:
        return get_user_transaction_velocity(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/triage", response_model=TriageDecision)
def evaluate_dispute(request: DisputeRequest) -> TriageDecision:
    """
    Main dispute triage endpoint.
    Validates input via `DisputeRequest`, invokes the tool-calling agent,
    and returns a strictly validated `TriageDecision` payload.
    """
    tx = get_transaction_details(request.transaction_id)
    if not tx:
        raise HTTPException(
            status_code=404,
            detail=f"Transaction '{request.transaction_id}' not found.",
        )
    if tx["user_id"] != request.user_id:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Transaction '{request.transaction_id}' does not belong to "
                f"user_id {request.user_id}."
            ),
        )

    try:
        return triage_dispute(request)
    except LLMServiceUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc
