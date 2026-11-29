from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class DisputeRequest(BaseModel):
    """Incoming customer chargeback / dispute payload."""

    user_id: int = Field(
        ...,
        gt=0,
        description="Unique integer identifier of the Revolut user filing the dispute.",
    )
    transaction_id: str = Field(
        ...,
        min_length=3,
        pattern=r"^tx_\d+$",
        description="Unique transaction identifier being disputed (e.g., 'tx_1004').",
    )
    claim_reason: str = Field(
        ...,
        min_length=10,
        max_length=1000,
        description="Customer's free-text statement explaining why they dispute the transaction.",
    )
    claimed_amount_eur: float = Field(
        ...,
        gt=0.0,
        description="Disputed amount in EUR.",
    )


class TriageDecision(BaseModel):
    """Strict structured output returned by the FinGuard-AI triage agent."""

    action: Literal["AUTO_REFUND", "ESCALATE_FRAUD", "REJECT_DISPUTE"] = Field(
        ...,
        description=(
            "Deterministic routing action: "
            "'AUTO_REFUND' for low-value merchant/duplicate errors on low-risk users; "
            "'ESCALATE_FRAUD' for suspected Account Takeover (ATO) or unauthorized foreign velocity bursts; "
            "'REJECT_DISPUTE' for suspected Friendly Fraud (e.g., 3DS-verified home country spend or repeat chargeback abuse)."
        ),
    )
    cited_policy_code: str = Field(
        ...,
        description="Exact policy_code from the retrieved compliance policies that justifies this decision (e.g., 'VISA_12.6_DUPLICATE_PROCESSING').",
    )
    confidence_score: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Calibrated confidence score between 0.0 and 1.0.",
    )
    risk_flags: list[str] = Field(
        default_factory=list,
        description=(
            "Machine-readable risk indicators triggered during triage "
            "(e.g., 'HIGH_VELOCITY_BURST', 'NON_3DS_FOREIGN', 'REPEAT_FRIENDLY_FRAUD', 'DUPLICATE_CHARGE')."
        ),
    )
    reasoning: str = Field(
        ...,
        min_length=20,
        description=(
            "Audit-ready explanation citing exact deterministic SQL velocity metrics "
            "(transaction counts, time deltas, 3DS status, and prior chargeback outcomes)."
        ),
    )
