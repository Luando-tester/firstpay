"""Tests for FirstPay predicate/status logic. Run: python -m pytest -q
(or plain unittest: python -m unittest -v)"""
import unittest
from datetime import datetime, timedelta, timezone

from stellar_sdk import Keypair
from stellar_sdk import xdr as stellar_xdr

from firstpay_logic import (
    balance_status,
    expiry_claimants,
    is_reclaim_predicate,
    predicate_expiry_seconds,
)

RECIPIENT = Keypair.random().public_key
SENDER = Keypair.random().public_key
NOW = datetime(2026, 12, 24, 19, 30, tzinfo=timezone.utc)


def record(created_seconds_ago: int, expiry: int = 120) -> dict:
    created = NOW - timedelta(seconds=created_seconds_ago)
    return {
        "id": "ab" * 32,
        "asset": "USDX:GISSUER",
        "amount": "10.0000000",
        "last_modified_time": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "claimants": [
            {"destination": RECIPIENT, "predicate": {"before_relative_time": str(expiry)}},
            {"destination": SENDER,
             "predicate": {"not": {"before_relative_time": str(expiry)}}},
        ],
    }


class TestPredicates(unittest.TestCase):
    def test_two_claimants_recipient_first_sender_second(self):
        claimants = expiry_claimants(RECIPIENT, SENDER, 120)
        self.assertEqual([c.destination for c in claimants], [RECIPIENT, SENDER])

    def test_recipient_predicate_is_before_relative_time(self):
        pred = expiry_claimants(RECIPIENT, SENDER, 120)[0].predicate.to_xdr_object()
        self.assertEqual(
            pred.type, stellar_xdr.ClaimPredicateType.CLAIM_PREDICATE_BEFORE_RELATIVE_TIME)
        self.assertEqual(pred.rel_before.int64, 120)

    def test_sender_predicate_is_not_before_relative_time(self):
        pred = expiry_claimants(RECIPIENT, SENDER, 120)[1].predicate.to_xdr_object()
        self.assertEqual(pred.type, stellar_xdr.ClaimPredicateType.CLAIM_PREDICATE_NOT)
        self.assertEqual(
            pred.not_predicate.type,
            stellar_xdr.ClaimPredicateType.CLAIM_PREDICATE_BEFORE_RELATIVE_TIME)
        self.assertEqual(pred.not_predicate.rel_before.int64, 120)

    def test_nonpositive_expiry_rejected(self):
        with self.assertRaises(ValueError):
            expiry_claimants(RECIPIENT, SENDER, 0)


class TestStatus(unittest.TestCase):
    def test_missing_record_means_settled(self):
        self.assertEqual(balance_status(None, NOW)["status"], "claimed_or_reclaimed")

    def test_fresh_balance_is_pending_with_countdown(self):
        result = balance_status(record(created_seconds_ago=30), NOW)
        self.assertEqual(result["status"], "pending")
        self.assertEqual(result["seconds_left"], 90)

    def test_old_balance_is_expired_reclaimable(self):
        result = balance_status(record(created_seconds_ago=200), NOW)
        self.assertEqual(result["status"], "expired_reclaimable")
        self.assertLess(result["seconds_left"], 0)

    def test_unconditional_balance(self):
        rec = record(10)
        rec["claimants"] = [{"destination": RECIPIENT, "predicate": {"unconditional": True}}]
        self.assertEqual(balance_status(rec, NOW)["status"], "unconditional")


class TestPredicateParsing(unittest.TestCase):
    def test_seconds_from_recipient_predicate(self):
        self.assertEqual(predicate_expiry_seconds({"before_relative_time": "3600"}), 3600)

    def test_seconds_from_reclaim_predicate(self):
        self.assertEqual(
            predicate_expiry_seconds({"not": {"before_relative_time": "120"}}), 120)

    def test_reclaim_predicate_detected(self):
        self.assertTrue(is_reclaim_predicate({"not": {"before_relative_time": "120"}}))
        self.assertFalse(is_reclaim_predicate({"before_relative_time": "120"}))
        self.assertFalse(is_reclaim_predicate({"unconditional": True}))


if __name__ == "__main__":
    unittest.main()
