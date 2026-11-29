from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from app.db import get_transaction_details
from app.db import get_user_transaction_velocity as _query_user_velocity
from app.schemas import DisputeRequest, TriageDecision
from app.rag import PolicyHybridRetriever

load_dotenv(override=True)
logger = logging.getLogger("uvicorn.error")

SYSTEM_PROMPT = """You are FinGuard-AI, a Senior Payment Dispute & Fraud Triage Agent at a European neobank (Revolut-style).
Your job is to evaluate incoming customer chargeback/dispute claims and output a strict, auditable TriageDecision.

CRITICAL OPERATING RULES:
1. NEVER guess or calculate user spending velocity or historical fraud metrics yourself.
   Always call the `get_user_transaction_velocity` tool for the `user_id` first.
2. Decision Rubric:
   - AUTO_REFUND: Low-value (< 50 EUR) duplicate charges or merchant errors for low-risk users with clean chargeback history.
   - ESCALATE_FRAUD: Signs of Account Takeover (ATO) — e.g., sudden high-velocity burst of transactions within minutes, foreign non-home countries, non-3DS authenticated (`is_3ds_authenticated == 0`), high-risk MCCs (crypto 6051, digital goods 5816).
   - REJECT_DISPUTE: Signs of Friendly Fraud / First-Party Abuse — e.g., transaction was 3DS-authenticated (`is_3ds_authenticated == 1`) in the user's home country, or the user has multiple prior `FRIENDLY_FRAUD` / `LOST` chargebacks, or high-velocity gambling self-exclusion abuse.
3. Your `reasoning` must explicitly cite the exact deterministic numbers returned by `get_user_transaction_velocity` AND the `policy_code` from the retrieved compliance policies.
"""

FALLBACK_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.7-flash",
]

_policy_retriever = PolicyHybridRetriever()


class LLMServiceUnavailableError(RuntimeError):
    """Raised when all configured LLM models are oversaturated or unreachable."""


def get_user_transaction_velocity(user_id: int) -> dict[str, Any]:
    """Query deterministic SQL spending velocity and chargeback history for a user."""
    return _query_user_velocity(user_id=user_id)


def _generate_with_fallback(
    client: genai.Client,
    candidate_models: list[str],
    contents: str,
    config: types.GenerateContentConfig,
) -> Any:
    """Call Gemini generate_content and fall back to uncongested models on transient errors."""
    last_exc: Exception | None = None
    for model_name in candidate_models:
        # Lite models do not support thinking_config and return 400 if it is set.
        req_config = (
            config.model_copy(update={"thinking_config": None})
            if "lite" in model_name
            else config
        )
        try:
            logger.info("Calling Gemini model '%s'...", model_name)
            return client.models.generate_content(
                model=model_name,
                contents=contents,
                config=req_config,
            )
        except (errors.APIError, httpx.HTTPError) as exc:
            logger.warning(
                "Model '%s' failed (%s); trying next fallback model...",
                model_name,
                exc,
            )
            last_exc = exc

    raise LLMServiceUnavailableError(
        "The AI server is currently oversaturated. Please try again later."
    ) from last_exc

def _apply_guardrails(
    decision: TriageDecision,
    request: DisputeRequest,
    retrieved_policies: list[dict[str, Any]],
) -> TriageDecision:
    """Enforce deterministic business and anti-hallucination guardrails on LLM output."""
    flags = list(decision.risk_flags)
    action = decision.action
    reasoning = decision.reasoning

    # 1. Hard Financial Cap: Never auto-refund >= 50 EUR
    if action == "AUTO_REFUND" and request.claimed_amount_eur >= 50.0:
        action = "ESCALATE_FRAUD"
        flags.append("GUARDRAIL_AUTO_REFUND_CAP_EXCEEDED")
        reasoning += " [Guardrail Override: AUTO_REFUND blocked for amount >= 50.00 EUR.]"

    # 2. Anti-Hallucination: Cited policy must come from the retrieved RAG context
    valid_codes = {p["policy_code"] for p in retrieved_policies}
    if decision.cited_policy_code not in valid_codes:
        flags.append("GUARDRAIL_UNGROUNDED_POLICY_CITATION")
        action = "ESCALATE_FRAUD"
        reasoning += (
            f" [Guardrail Override: Cited policy '{decision.cited_policy_code}' "
            f"was not present in retrieved RAG policies.]"
        )

    # 3. Low-Confidence Human-in-the-Loop Escalation
    if decision.confidence_score < 0.70 and action != "ESCALATE_FRAUD":
        action = "ESCALATE_FRAUD"
        flags.append("GUARDRAIL_LOW_CONFIDENCE_ESCALATION")
        reasoning += " [Guardrail Override: Confidence below 0.70 threshold; escalated for human review.]"

    return decision.model_copy(
        update={
            "action": action,
            "risk_flags": flags,
            "reasoning": reasoning,
        }
    )


def _run_gemini_agent(user_prompt: str, rag_query: str, request: DisputeRequest) -> TriageDecision:
    """Run the two-step tool-calling loop and enforce TriageDecision output via Gemini."""
    load_dotenv(override=True)
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not set in environment.")

    primary_model = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")
    candidate_models = [primary_model] + [
        m for m in FALLBACK_MODELS if m != primary_model
    ]

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=25_000,
            retry_options=types.HttpRetryOptions(
                attempts=2,
                initial_delay=1.0,
                max_delay=2.0,
            ),
        ),
    )

    # Turn 1: Ask the model to emit the tool call (disable multi-turn AFC loop)
    first_response = _generate_with_fallback(
        client=client,
        candidate_models=candidate_models,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=[get_user_transaction_velocity],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True
            ),
            thinking_config=types.ThinkingConfig(thinking_budget=0),
            temperature=0.0,
        ),
    )

    if not first_response.function_calls:
        raise RuntimeError("Agent failed to call get_user_transaction_velocity tool.")

    tool_call = first_response.function_calls[0]
    user_id_arg = int(tool_call.args["user_id"])
    logger.info("Executing SQL tool: get_user_transaction_velocity(user_id=%d)", user_id_arg)
    velocity_data = _query_user_velocity(user_id=user_id_arg)

    

    # Turn 2: Feed exact SQL metrics and compliance policies and enforce strict Pydantic structured output
    retrieved_policies = _policy_retriever.search(rag_query, top_k=2)

    enriched_prompt = (
        f"{user_prompt}\n\n"
        f"DETERMINISTIC SQL VELOCITY TOOL OUTPUT:\n"
        f"{json.dumps(velocity_data, indent=2)}\n\n"
        f"RETRIEVED COMPLIANCE POLICIES (HYBRID RAG):\n"
        f"{json.dumps(retrieved_policies, indent=2)}"
    )

    structured_response = _generate_with_fallback(
        client=client,
        candidate_models=candidate_models,
        contents=enriched_prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=TriageDecision,
            thinking_config=types.ThinkingConfig(thinking_budget=0),
            temperature=0.0,
        ),
    )
    logger.info("TriageDecision complete.")
    decision = TriageDecision.model_validate_json(structured_response.text)
    return _apply_guardrails(decision, request, retrieved_policies)

def triage_dispute(request: DisputeRequest) -> TriageDecision:
    """Evaluate a dispute using deterministic SQL metrics and structured LLM output."""
    tx_details = get_transaction_details(request.transaction_id)
    if not tx_details:
        raise ValueError(f"Transaction {request.transaction_id} not found.")

    user_prompt = (
        f"DISPUTE REQUEST:\n"
        f"- User ID: {request.user_id}\n"
        f"- Disputed Transaction ID: {request.transaction_id}\n"
        f"- Claimed Amount (EUR): {request.claimed_amount_eur}\n"
        f"- Customer Claim Reason: {request.claim_reason}\n\n"
        f"DISPUTED TRANSACTION METADATA:\n"
        f"{json.dumps(tx_details, indent=2)}"
    )

    rag_query = (
        f"{request.claim_reason} merchant={tx_details['merchant_name']} "
        f"mcc={tx_details['merchant_category_code']} 3ds={tx_details['is_3ds_authenticated']}"
    )
    return _run_gemini_agent(user_prompt, rag_query, request)
