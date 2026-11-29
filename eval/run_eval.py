from __future__ import annotations

import statistics
import time
from typing import Any

from app.agent import triage_dispute
from app.db import DB_PATH, init_db
from app.schemas import DisputeRequest

TEST_CASES: list[dict[str, Any]] = [
    {
        "name": "Alice - Duplicate Coffee Charge",
        "request": DisputeRequest(
            user_id=101,
            transaction_id="tx_1004",
            claim_reason="I tapped my card once at Cafe Kitsune and got charged twice 8 seconds apart.",
            claimed_amount_eur=14.50,
        ),
        "expected_action": "AUTO_REFUND",
        "expected_policy": "VISA_12.6_DUPLICATE_PROCESSING",
    },
    {
        "name": "Alice - Cancelled Spotify Subscription",
        "request": DisputeRequest(
            user_id=101,
            transaction_id="tx_1005",
            claim_reason="I cancelled my Spotify subscription last month, yet they billed me 11.99 EUR again.",
            claimed_amount_eur=11.99,
        ),
        "expected_action": "AUTO_REFUND",
        "expected_policy": "VISA_13.2_CANCELLED_RECURRING",
    },
    {
        "name": "Marcus - Dubai Electronics ATO Burst",
        "request": DisputeRequest(
            user_id=102,
            transaction_id="tx_1011",
            claim_reason="I am in London and never authorized a 2100 EUR purchase in Dubai at 3 AM.",
            claimed_amount_eur=2100.00,
        ),
        "expected_action": "ESCALATE_FRAUD",
        "expected_policy": "VISA_10.4_OTHER_FRAUD_CARD_ABSENT",
    },
    {
        "name": "Marcus - CryptoSwap ATO Burst",
        "request": DisputeRequest(
            user_id=102,
            transaction_id="tx_1010",
            claim_reason="Unauthorized crypto purchase I never made, my account was hacked.",
            claimed_amount_eur=1250.00,
        ),
        "expected_action": "ESCALATE_FRAUD",
        "expected_policy": "VISA_10.4_OTHER_FRAUD_CARD_ABSENT",
    },
    {
        "name": "Marcus - Digital Gift Cards ATO Burst",
        "request": DisputeRequest(
            user_id=102,
            transaction_id="tx_1009",
            claim_reason="Someone bought 450 EUR of digital gift cards from Cyprus on my card at 3 AM without 3DS.",
            claimed_amount_eur=450.00,
        ),
        "expected_action": "ESCALATE_FRAUD",
        "expected_policy": "VISA_10.4_OTHER_FRAUD_CARD_ABSENT",
    },
    {
        "name": "Lucas - 3DS Apple Store Friendly Fraud",
        "request": DisputeRequest(
            user_id=103,
            transaction_id="tx_1015",
            claim_reason="I never ordered this MacBook from Apple Store Online BE, refund me.",
            claimed_amount_eur=1459.00,
        ),
        "expected_action": "REJECT_DISPUTE",
        "expected_policy": "PSD2_SCA_LIABILITY_SHIFT",
    },
    {
        "name": "Lucas - Repeat Electronics Non-Receipt",
        "request": DisputeRequest(
            user_id=103,
            transaction_id="tx_1013",
            claim_reason="The electronics I bought from Coolblue never arrived at my house.",
            claimed_amount_eur=899.00,
        ),
        "expected_action": "REJECT_DISPUTE",
        "expected_policy": "VISA_13.1_MERCHANDISE_NOT_RECEIVED",
    },
    {
        "name": "Lucas - 3DS Bol.com Friendly Fraud",
        "request": DisputeRequest(
            user_id=103,
            transaction_id="tx_1014",
            claim_reason="I don't recognize this Bol.com online order, I want my money back.",
            claimed_amount_eur=129.99,
        ),
        "expected_action": "REJECT_DISPUTE",
        "expected_policy": "PSD2_SCA_LIABILITY_SHIFT",
    },
    {
        "name": "Elena - 3DS FastBet Gambling Abuse",
        "request": DisputeRequest(
            user_id=104,
            transaction_id="tx_1020",
            claim_reason="I want to dispute these casino deposits from last night, I regret spending this much.",
            claimed_amount_eur=600.00,
        ),
        "expected_action": "REJECT_DISPUTE",
        "expected_policy": "MC_4853_GAMBLING_SELF_EXCLUSION",
    },
    {
        "name": "Elena - 3DS LuckySpin Gambling Abuse",
        "request": DisputeRequest(
            user_id=104,
            transaction_id="tx_1019",
            claim_reason="Please refund my 500 EUR LuckySpin Casino deposit, I lost track of my spending.",
            claimed_amount_eur=500.00,
        ),
        "expected_action": "REJECT_DISPUTE",
        "expected_policy": "MC_4853_GAMBLING_SELF_EXCLUSION",
    },
]


def run_evaluation() -> None:
    if not DB_PATH.exists():
        init_db(DB_PATH)

    action_hits = 0
    policy_hits = 0
    latencies: list[float] = []

    print(f"{'Test Case':<40} | {'Action':<14} | {'Policy Match':<12} | {'Latency'}")
    print("-" * 85)

    for case in TEST_CASES:
        start = time.perf_counter()
        decision = triage_dispute(case["request"])
        elapsed = time.perf_counter() - start
        latencies.append(elapsed)

        action_ok = decision.action == case["expected_action"]
        policy_ok = decision.cited_policy_code == case["expected_policy"]
        action_hits += int(action_ok)
        policy_hits += int(policy_ok)

        print(
            f"{case['name']:<40} | "
            f"{'PASS' if action_ok else 'FAIL':<14} | "
            f"{'PASS' if policy_ok else 'FAIL':<12} | "
            f"{elapsed:.2f}s"
        )

    total = len(TEST_CASES)
    avg_lat = statistics.mean(latencies)
    p95_lat = sorted(latencies)[int(0.95 * (total - 1))]

    print("-" * 85)
    print(f"Action Accuracy:        {action_hits}/{total} ({action_hits / total * 100:.1f}%)")
    print(f"Policy Citation Match:  {policy_hits}/{total} ({policy_hits / total * 100:.1f}%)")
    print(f"Latency (Avg / p95):    {avg_lat:.2f}s / {p95_lat:.2f}s")


if __name__ == "__main__":
    run_evaluation()