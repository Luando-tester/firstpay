"""FirstPay pure logic: claim predicates + claimable-balance status.

No network, no secrets here — everything in this module is unit-testable.
"""
from __future__ import annotations

from datetime import datetime, timezone

from stellar_sdk import Claimant, ClaimPredicate


def expiry_claimants(recipient: str, sender: str, expiry_seconds: int) -> list[Claimant]:
    """Recipient may claim only before expiry; sender may reclaim only after.

    The two predicates are exact complements, so the funds are claimable by
    exactly one party at any moment and can never get stuck.
    """
    if expiry_seconds <= 0:
        raise ValueError("expiry_seconds must be positive")
    return [
        Claimant(recipient, ClaimPredicate.predicate_before_relative_time(expiry_seconds)),
        Claimant(
            sender,
            ClaimPredicate.predicate_not(
                ClaimPredicate.predicate_before_relative_time(expiry_seconds)
            ),
        ),
    ]


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def predicate_expiry_seconds(predicate: dict) -> int | None:
    """Seconds from a Horizon predicate JSON, or None if not time-based."""
    if not isinstance(predicate, dict):
        return None
    if "before_relative_time" in predicate:
        return int(predicate["before_relative_time"])
    if "not" in predicate:
        return predicate_expiry_seconds(predicate["not"])
    return None


def is_reclaim_predicate(predicate: dict) -> bool:
    """True for not(before_relative_time) — the sender's reclaim window."""
    return (
        isinstance(predicate, dict)
        and "not" in predicate
        and predicate_expiry_seconds(predicate) is not None
    )


def balance_status(record: dict | None, now: datetime | None = None) -> dict:
    """Classify a Horizon claimable_balances record.

    Returns {status, expires_at, seconds_left} where status is one of:
    - "claimed_or_reclaimed": record gone from Horizon (already settled)
    - "pending": recipient window still open
    - "expired_reclaimable": recipient window closed, sender may reclaim
    - "unconditional": no time predicate

    Expiry is approximated as last_modified_time + predicate seconds; the
    ledger enforces the exact boundary, this is for display/countdown.
    """
    now = now or datetime.now(timezone.utc)
    if record is None:
        return {"status": "claimed_or_reclaimed", "expires_at": None, "seconds_left": None}

    seconds = None
    for claimant in record.get("claimants", []):
        found = predicate_expiry_seconds(claimant.get("predicate", {}))
        if found is not None:
            seconds = found
            break
    if seconds is None:
        return {"status": "unconditional", "expires_at": None, "seconds_left": None}

    created = _parse_time(record["last_modified_time"])
    expires_at = created.timestamp() + seconds
    seconds_left = int(expires_at - now.timestamp())
    return {
        "status": "pending" if seconds_left > 0 else "expired_reclaimable",
        "expires_at": datetime.fromtimestamp(expires_at, timezone.utc).isoformat(),
        "seconds_left": seconds_left,
    }
