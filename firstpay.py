#!/usr/bin/env python3
"""FirstPay — pay someone who has no trustline yet, without stuck funds.

Runs the full claimable-balance lifecycle on Stellar TESTNET with ephemeral
keys:
  1. issuer creates test asset USDX; sender trusts it and receives funds
  2. sender creates a claimable balance for a recipient with NO trustline
     (recipient: claim before expiry; sender: reclaim after expiry)
  3. recipient adds the trustline and claims
  4. a second, short-expiry balance expires; the recipient's late claim is
     rejected by the ledger and the sender reclaims

Secrets are ephemeral testnet keys, written mode-600 to .secrets.json
(gitignored) and never printed. Public evidence lands in run.json.
"""
from __future__ import annotations

import json
import os
import stat
import sys
import time
import urllib.request
from datetime import datetime, timezone

from stellar_sdk import Asset, Keypair, Network, Server, TransactionBuilder
from stellar_sdk.exceptions import NotFoundError
from stellar_sdk import xdr as stellar_xdr

from firstpay_logic import expiry_claimants

HORIZON = "https://horizon-testnet.stellar.org"
FRIENDBOT = "https://friendbot.stellar.org"
ASSET_CODE = "USDX"
CLAIM_AMOUNT = "25"
RECLAIM_AMOUNT = "10"
CLAIM_EXPIRY_SECONDS = 3600
RECLAIM_EXPIRY_SECONDS = 120

server = Server(HORIZON)
run: dict = {"network": "testnet", "asset": ASSET_CODE, "steps": []}


def log(step: str, **fields) -> None:
    entry = {"step": step, "at": datetime.now(timezone.utc).isoformat(), **fields}
    run["steps"].append(entry)
    shown = " ".join(f"{k}={v}" for k, v in fields.items())
    print(f"[{step}] {shown}", flush=True)


def fund(public_key: str) -> None:
    for attempt in range(6):
        try:
            # requests, not urllib: friendbot's Cloudflare blocks urllib's
            # TLS/UA signature (error 1010) from some networks.
            import requests

            r = requests.get(FRIENDBOT, params={"addr": public_key}, timeout=30)
            if r.status_code == 200 or "already funded" in r.text:
                return
        except Exception as exc:  # friendbot rate-limits; back off and retry
            print(f"  friendbot attempt {attempt + 1} failed ({type(exc).__name__}), retrying")
        time.sleep(2**attempt)
    raise RuntimeError(f"friendbot could not fund {public_key}")


def submit(source: Keypair, build) -> dict:
    account = server.load_account(source.public_key)
    tx = build(
        TransactionBuilder(account, Network.TESTNET_NETWORK_PASSPHRASE, base_fee=100)
    ).set_timeout(120).build()
    tx.sign(source)
    return server.submit_transaction(tx)


def balance_id_from_result(result_xdr_b64: str) -> str:
    result = stellar_xdr.TransactionResult.from_xdr(result_xdr_b64)
    for op_result in result.result.results:
        tr = op_result.tr
        if tr and tr.create_claimable_balance_result:
            bid = tr.create_claimable_balance_result.balance_id
            return "00000000" + bid.v0.hash.hex()  # v0 type (4 bytes) + hash
    raise RuntimeError("no claimable balance id in transaction result")


def main() -> int:
    issuer, sender, recipient = Keypair.random(), Keypair.random(), Keypair.random()
    secrets = {
        "issuer": issuer.secret,
        "sender": sender.secret,
        "recipient": recipient.secret,
    }
    with open(".secrets.json", "w") as fh:
        json.dump(secrets, fh)
    os.chmod(".secrets.json", stat.S_IRUSR | stat.S_IWUSR)  # 600
    run["accounts"] = {
        "issuer": issuer.public_key,
        "sender": sender.public_key,
        "recipient": recipient.public_key,
    }
    log("keys", issuer=issuer.public_key, sender=sender.public_key,
        recipient=recipient.public_key)

    for kp in (issuer, sender, recipient):
        fund(kp.public_key)
    log("funded", via="friendbot")

    asset = Asset(ASSET_CODE, issuer.public_key)

    # Sender trusts USDX; issuer pays sender. Recipient deliberately does NOT
    # add a trustline yet — that is the whole point of FirstPay.
    resp = submit(sender, lambda b: b.append_change_trust_op(asset))
    log("sender_trustline", tx=resp["hash"])
    resp = submit(issuer, lambda b: b.append_payment_op(sender.public_key, asset, "1000"))
    log("issuer_pays_sender", tx=resp["hash"], amount="1000 USDX")

    # 1) Claimable balance for a recipient without a trustline.
    resp = submit(sender, lambda b: b.append_create_claimable_balance_op(
        asset, CLAIM_AMOUNT,
        expiry_claimants(recipient.public_key, sender.public_key, CLAIM_EXPIRY_SECONDS)))
    balance1 = balance_id_from_result(resp["result_xdr"])
    run["claim_balance_id"] = balance1
    run["tx_create"] = resp["hash"]
    log("create_claimable_balance", tx=resp["hash"], balance_id=balance1,
        amount=f"{CLAIM_AMOUNT} USDX", expiry_s=CLAIM_EXPIRY_SECONDS)

    # Recipient gets ready (trustline), then claims.
    resp = submit(recipient, lambda b: b.append_change_trust_op(asset))
    log("recipient_trustline", tx=resp["hash"])
    resp = submit(recipient, lambda b: b.append_claim_claimable_balance_op(balance1))
    run["tx_claim"] = resp["hash"]
    log("recipient_claims", tx=resp["hash"], balance_id=balance1)

    # 2) Short-expiry balance: recipient never claims in time.
    resp = submit(sender, lambda b: b.append_create_claimable_balance_op(
        asset, RECLAIM_AMOUNT,
        expiry_claimants(recipient.public_key, sender.public_key, RECLAIM_EXPIRY_SECONDS)))
    balance2 = balance_id_from_result(resp["result_xdr"])
    run["reclaim_balance_id"] = balance2
    run["tx_create_short_expiry"] = resp["hash"]
    log("create_short_expiry_balance", tx=resp["hash"], balance_id=balance2,
        amount=f"{RECLAIM_AMOUNT} USDX", expiry_s=RECLAIM_EXPIRY_SECONDS)

    wait = RECLAIM_EXPIRY_SECONDS + 15
    print(f"  waiting {wait}s for expiry...", flush=True)
    time.sleep(wait)

    # The ledger itself must reject a late claim (predicate enforcement).
    try:
        submit(recipient, lambda b: b.append_claim_claimable_balance_op(balance2))
        run["late_claim"] = "UNEXPECTEDLY_SUCCEEDED"
        log("late_claim", result="UNEXPECTEDLY_SUCCEEDED")
    except Exception as exc:
        run["late_claim"] = f"rejected ({type(exc).__name__})"
        log("late_claim", result=f"rejected ({type(exc).__name__})")

    # Sender reclaims the expired balance — funds are never stuck.
    last_error = None
    for attempt in range(5):
        try:
            resp = submit(sender, lambda b: b.append_claim_claimable_balance_op(balance2))
            break
        except Exception as exc:
            last_error = exc
            print(f"  reclaim attempt {attempt + 1} failed ({type(exc).__name__}), retrying")
            time.sleep(10)
    else:
        raise RuntimeError(f"reclaim failed: {last_error}")
    run["tx_reclaim"] = resp["hash"]
    log("sender_reclaims", tx=resp["hash"], balance_id=balance2)

    # Final balances as on-chain proof.
    for name, kp in (("sender", sender), ("recipient", recipient)):
        acct = server.accounts().account_id(kp.public_key).call()
        for bal in acct["balances"]:
            if bal.get("asset_code") == ASSET_CODE:
                run[f"{name}_usdx_balance"] = bal["balance"]
                log("final_balance", account=name, usdx=bal["balance"])

    with open("run.json", "w") as fh:
        json.dump(run, fh, indent=2)
    print("\nDone. Public evidence in run.json (secrets stay in .secrets.json, mode 600).")
    return 0


def dry_run() -> int:
    """Offline check: build + sign every transaction type, verify the XDR.

    No network. Proves predicate encoding and op construction before the
    live testnet run.
    """
    from stellar_sdk import Account

    issuer, sender, recipient = Keypair.random(), Keypair.random(), Keypair.random()
    asset = Asset(ASSET_CODE, issuer.public_key)
    dummy_balance = "00000000" + "ab" * 32
    cases = {
        "change_trust": (sender, lambda b: b.append_change_trust_op(asset)),
        "payment": (issuer, lambda b: b.append_payment_op(sender.public_key, asset, "1000")),
        "create_claimable_balance": (sender, lambda b: b.append_create_claimable_balance_op(
            asset, CLAIM_AMOUNT,
            expiry_claimants(recipient.public_key, sender.public_key, RECLAIM_EXPIRY_SECONDS))),
        "claim_claimable_balance": (recipient, lambda b: b.append_claim_claimable_balance_op(dummy_balance)),
    }
    for name, (kp, build) in cases.items():
        account = Account(kp.public_key, 100)
        tx = build(TransactionBuilder(
            account, Network.TESTNET_NETWORK_PASSPHRASE, base_fee=100)
        ).set_timeout(120).build()
        tx.sign(kp)
        envelope = stellar_xdr.TransactionEnvelope.from_xdr(tx.to_xdr())
        ops = envelope.v1.tx.operations
        assert len(ops) == 1, name
        print(f"dry-run {name}: signed XDR ok, 1 op, hash={tx.hash().hex()[:16]}...")
    print("dry-run OK: all transaction types build, sign and round-trip offline.")
    return 0


def finalize(run_data: dict) -> None:
    """Inject real hashes into index.html + SUBMISSION_DRAFT.md placeholders."""
    replacements = {
        "__TX_CREATE__": run_data.get("tx_create", ""),
        "__TX_CLAIM__": run_data.get("tx_claim", ""),
        "__TX_RECLAIM__": run_data.get("tx_reclaim", ""),
        "__BALANCE_CLAIM__": run_data.get("claim_balance_id", ""),
        "__BALANCE_RECLAIM__": run_data.get("reclaim_balance_id", ""),
        "__SENDER__": run_data.get("accounts", {}).get("sender", ""),
        "__RECIPIENT__": run_data.get("accounts", {}).get("recipient", ""),
    }
    for path in ("index.html", "SUBMISSION_DRAFT.md"):
        try:
            text = open(path).read()
        except FileNotFoundError:
            continue
        for placeholder, value in replacements.items():
            text = text.replace(placeholder, value)
        open(path, "w").write(text)
        print(f"finalize: hashes injected into {path}")


if __name__ == "__main__":
    if "--dry-run" in sys.argv:
        sys.exit(dry_run())
    code = main()
    if code == 0:
        finalize(run)
    sys.exit(code)
