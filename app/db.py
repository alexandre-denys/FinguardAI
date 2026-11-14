from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent.parent / "finguard.db"


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Create a SQLite connection with row factory enabled."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DB_PATH) -> None:
    """Create tables and seed 20 realistic fintech transactions and user risk profiles."""
    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.executescript(
        """
        DROP TABLE IF EXISTS chargeback_history;
        DROP TABLE IF EXISTS transactions;
        DROP TABLE IF EXISTS users;

        CREATE TABLE users (
            user_id INTEGER PRIMARY KEY,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            account_tier TEXT NOT NULL CHECK(account_tier IN ('STANDARD', 'PLUS', 'PREMIUM', 'METAL', 'ULTRA')),
            account_created_at TIMESTAMP NOT NULL,
            kyc_verified INTEGER NOT NULL DEFAULT 0,
            home_country TEXT NOT NULL,
            baseline_risk_score REAL NOT NULL
        );

        CREATE TABLE transactions (
            transaction_id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            merchant_name TEXT NOT NULL,
            merchant_category_code TEXT NOT NULL,
            amount_eur REAL NOT NULL,
            currency TEXT NOT NULL,
            country TEXT NOT NULL,
            is_card_present INTEGER NOT NULL,
            is_3ds_authenticated INTEGER NOT NULL,
            created_at TIMESTAMP NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('SETTLED', 'PENDING', 'DECLINED')),
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        );

        CREATE TABLE chargeback_history (
            chargeback_id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            transaction_id TEXT NOT NULL,
            reason_code TEXT NOT NULL,
            amount_eur REAL NOT NULL,
            outcome TEXT NOT NULL CHECK(outcome IN ('WON', 'LOST', 'FRAUD_CONFIRMED', 'FRIENDLY_FRAUD')),
            filed_at TIMESTAMP NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(user_id),
            FOREIGN KEY (transaction_id) REFERENCES transactions(transaction_id)
        );

        -- Users:
        -- 101: Ultra customer, low risk, duplicate coffee charge
        -- 102: Account takeover victim, rapid foreign non-3DS burst
        -- 103: Repeat friendly fraud user, 3DS-verified home country purchases
        -- 104: New Standard user, high-velocity online gambling deposits
        INSERT INTO users (
            user_id, first_name, last_name, account_tier, account_created_at,
            kyc_verified, home_country, baseline_risk_score
        ) VALUES
            (101, 'Alice', 'Dubois', 'ULTRA', '2021-03-14T10:00:00Z', 1, 'FR', 0.08),
            (102, 'Marcus', 'Vance', 'PREMIUM', '2022-07-22T15:30:00Z', 1, 'GB', 0.15),
            (103, 'Lucas', 'Peeters', 'STANDARD', '2024-01-10T09:12:00Z', 1, 'BE', 0.78),
            (104, 'Elena', 'Rostova', 'STANDARD', '2026-10-28T19:45:00Z', 1, 'LT', 0.62);

        INSERT INTO transactions (
            transaction_id, user_id, merchant_name, merchant_category_code,
            amount_eur, currency, country, is_card_present,
            is_3ds_authenticated, created_at, status
        ) VALUES
            -- User 101 (Alice)
            ('tx_1001', 101, 'Carrefour City Paris', '5411', 42.50, 'EUR', 'FR', 1, 0, '2026-11-05T18:10:00Z', 'SETTLED'),
            ('tx_1002', 101, 'SNCF Connect', '4112', 89.00, 'EUR', 'FR', 0, 1, '2026-11-07T08:30:00Z', 'SETTLED'),
            ('tx_1003', 101, 'Café Kitsuné Paris', '5812', 14.50, 'EUR', 'FR', 1, 0, '2026-11-10T09:15:00Z', 'SETTLED'),
            ('tx_1004', 101, 'Café Kitsuné Paris', '5812', 14.50, 'EUR', 'FR', 1, 0, '2026-11-10T09:15:08Z', 'SETTLED'),
            ('tx_1005', 101, 'Spotify AB', '4899', 11.99, 'EUR', 'SE', 0, 1, '2026-11-11T01:00:00Z', 'SETTLED'),

            -- User 102 (Marcus)
            ('tx_1006', 102, 'TfL Travel Charge', '4111', 8.50, 'GBP', 'GB', 1, 0, '2026-11-09T08:45:00Z', 'SETTLED'),
            ('tx_1007', 102, 'Pret A Manger London', '5814', 9.20, 'GBP', 'GB', 1, 0, '2026-11-09T12:30:00Z', 'SETTLED'),
            ('tx_1008', 102, 'Waitrose Canary Wharf', '5411', 64.10, 'GBP', 'GB', 1, 0, '2026-11-10T19:00:00Z', 'SETTLED'),
            ('tx_1009', 102, 'DigitalGiftCards-24', '5816', 450.00, 'EUR', 'CY', 0, 0, '2026-11-11T03:12:00Z', 'SETTLED'),
            ('tx_1010', 102, 'CryptoSwap Instant', '6051', 1250.00, 'EUR', 'EE', 0, 0, '2026-11-11T03:14:20Z', 'SETTLED'),
            ('tx_1011', 102, 'LuxuryElectro Dubai', '5732', 2100.00, 'EUR', 'AE', 0, 0, '2026-11-11T03:16:05Z', 'SETTLED'),

            -- User 103 (Lucas)
            ('tx_1012', 103, 'Delhaize Brussels', '5411', 55.80, 'EUR', 'BE', 1, 0, '2026-11-01T17:20:00Z', 'SETTLED'),
            ('tx_1013', 103, 'Coolblue BE', '5732', 899.00, 'EUR', 'BE', 0, 1, '2026-11-03T14:00:00Z', 'SETTLED'),
            ('tx_1014', 103, 'Bol.com', '5311', 129.99, 'EUR', 'NL', 0, 1, '2026-11-06T20:10:00Z', 'SETTLED'),
            ('tx_1015', 103, 'Apple Store Online BE', '5732', 1459.00, 'EUR', 'BE', 0, 1, '2026-11-10T21:05:00Z', 'SETTLED'),

            -- User 104 (Elena)
            ('tx_1016', 104, 'Maxima Vilnius', '5411', 23.40, 'EUR', 'LT', 1, 0, '2026-11-08T16:00:00Z', 'SETTLED'),
            ('tx_1017', 104, 'LuckySpin Casino', '7995', 200.00, 'EUR', 'MT', 0, 1, '2026-11-11T01:10:00Z', 'SETTLED'),
            ('tx_1018', 104, 'LuckySpin Casino', '7995', 350.00, 'EUR', 'MT', 0, 1, '2026-11-11T01:45:00Z', 'SETTLED'),
            ('tx_1019', 104, 'LuckySpin Casino', '7995', 500.00, 'EUR', 'MT', 0, 1, '2026-11-11T02:15:00Z', 'SETTLED'),
            ('tx_1020', 104, 'FastBet Gaming', '7995', 600.00, 'EUR', 'MT', 0, 1, '2026-11-11T02:50:00Z', 'SETTLED');

        INSERT INTO chargeback_history (
            chargeback_id, user_id, transaction_id, reason_code,
            amount_eur, outcome, filed_at
        ) VALUES
            ('cb_901', 101, 'tx_1001', 'VISA_12.6_DUPLICATE_PROCESSING', 42.50, 'WON', '2025-04-12T10:00:00Z'),
            ('cb_902', 103, 'tx_1013', 'VISA_13.1_MERCHANDISE_NOT_RECEIVED', 899.00, 'FRIENDLY_FRAUD', '2026-08-19T11:30:00Z'),
            ('cb_903', 103, 'tx_1014', 'VISA_10.4_OTHER_FRAUD_CARD_ABSENT', 129.99, 'FRIENDLY_FRAUD', '2026-09-25T16:45:00Z'),
            ('cb_904', 103, 'tx_1012', 'VISA_13.3_NOT_AS_DESCRIBED', 55.80, 'LOST', '2026-10-14T14:20:00Z'),
            ('cb_905', 104, 'tx_1017', 'MC_4853_CARDHOLDER_DISPUTE', 200.00, 'LOST', '2026-11-02T09:00:00Z');
        """
    )

    conn.commit()
    conn.close()


def get_transaction_details(transaction_id: str, db_path: Path = DB_PATH) -> dict[str, Any] | None:
    """Fetch a single transaction and its associated user profile."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT
            t.*,
            u.first_name,
            u.last_name,
            u.account_tier,
            u.home_country,
            u.baseline_risk_score
        FROM transactions t
        JOIN users u ON t.user_id = u.user_id
        WHERE t.transaction_id = ?
        """,
        (transaction_id,),
    )
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None


def get_user_transaction_velocity(user_id: int, db_path: Path = DB_PATH) -> dict[str, Any]:
    """Compute deterministic spending velocity and chargeback history for a user."""
    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT
            user_id, first_name, last_name, account_tier,
            account_created_at, kyc_verified, home_country, baseline_risk_score
        FROM users
        WHERE user_id = ?
        """,
        (user_id,),
    )
    user_row = cursor.fetchone()
    if not user_row:
        conn.close()
        raise ValueError(f"User with user_id={user_id} not found.")

    cursor.execute(
        """
        WITH tx_windowed AS (
            SELECT
                t.transaction_id,
                t.user_id,
                t.merchant_name,
                t.merchant_category_code,
                t.amount_eur,
                t.country,
                t.is_3ds_authenticated,
                t.created_at,
                u.home_country,
                unixepoch(t.created_at) - unixepoch(
                    LAG(t.created_at) OVER (
                        PARTITION BY t.user_id
                        ORDER BY t.created_at
                    )
                ) AS seconds_since_prev_tx,
                LAG(t.merchant_name) OVER (
                    PARTITION BY t.user_id
                    ORDER BY t.created_at
                ) AS prev_merchant,
                LAG(t.amount_eur) OVER (
                    PARTITION BY t.user_id
                    ORDER BY t.created_at
                ) AS prev_amount_eur,
                AVG(t.amount_eur) OVER (
                    PARTITION BY t.user_id
                ) AS user_avg_amount_eur
            FROM transactions t
            JOIN users u ON t.user_id = u.user_id
            WHERE t.user_id = ? AND t.status = 'SETTLED'
        )
        SELECT
            COUNT(*) AS total_tx_count,
            ROUND(COALESCE(SUM(amount_eur), 0.0), 2) AS total_spend_eur,
            ROUND(COALESCE(AVG(amount_eur), 0.0), 2) AS avg_tx_amount_eur,
            ROUND(COALESCE(MAX(amount_eur), 0.0), 2) AS max_tx_amount_eur,
            ROUND(COALESCE(MAX(amount_eur) / NULLIF(AVG(amount_eur), 0), 0.0), 2) AS max_to_avg_ratio,
            MIN(seconds_since_prev_tx) AS min_seconds_between_tx,
            COALESCE(SUM(CASE WHEN seconds_since_prev_tx IS NOT NULL AND seconds_since_prev_tx <= 300 THEN 1 ELSE 0 END), 0) AS rapid_burst_tx_count,
            COALESCE(SUM(CASE WHEN seconds_since_prev_tx IS NOT NULL AND seconds_since_prev_tx <= 60
                      AND merchant_name = prev_merchant AND amount_eur = prev_amount_eur THEN 1 ELSE 0 END), 0) AS exact_duplicate_tx_count,
            COALESCE(SUM(CASE WHEN country != home_country THEN 1 ELSE 0 END), 0) AS foreign_tx_count,
            COALESCE(SUM(CASE WHEN country != home_country AND is_3ds_authenticated = 0 THEN 1 ELSE 0 END), 0) AS foreign_non_3ds_tx_count,
            ROUND(COALESCE(SUM(CASE WHEN country != home_country AND is_3ds_authenticated = 0 THEN amount_eur ELSE 0 END), 0.0), 2) AS foreign_non_3ds_spend_eur,
            COALESCE(SUM(CASE WHEN merchant_category_code IN ('6051', '7995', '5816') THEN 1 ELSE 0 END), 0) AS high_risk_mcc_tx_count
        FROM tx_windowed
        """,
        (user_id,),
    )
    velocity_row = cursor.fetchone()

    cursor.execute(
        """
        SELECT
            COUNT(*) AS total_prior_chargebacks,
            COALESCE(SUM(CASE WHEN outcome = 'WON' THEN 1 ELSE 0 END), 0) AS won_chargebacks,
            COALESCE(SUM(CASE WHEN outcome = 'LOST' THEN 1 ELSE 0 END), 0) AS lost_chargebacks,
            COALESCE(SUM(CASE WHEN outcome = 'FRIENDLY_FRAUD' THEN 1 ELSE 0 END), 0) AS friendly_fraud_chargebacks,
            ROUND(COALESCE(SUM(amount_eur), 0.0), 2) AS total_disputed_amount_eur
        FROM chargeback_history
        WHERE user_id = ?
        """,
        (user_id,),
    )
    cb_row = cursor.fetchone()
    conn.close()

    return {
        "user_profile": dict(user_row),
        "velocity_metrics": dict(velocity_row) if velocity_row else {},
        "chargeback_history_summary": dict(cb_row) if cb_row else {},
    }


if __name__ == "__main__":
    init_db()
    print(f"Database initialized and seeded at {DB_PATH}")
