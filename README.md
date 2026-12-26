# FirstPay

**Pay someone on Stellar who has no trustline yet — without the money getting stuck.**

## Problem

Paying a stablecoin (or any issued asset) to a Stellar newcomer fails if they
have not set up a trustline for that asset. Freelancers, merchants and payroll
senders hit this constantly: the recipient is not ready, so the payment cannot
even be sent. The usual workarounds — "go set up your wallet first, then tell
me" — lose people.

## How it works

FirstPay uses Stellar's native **claimable balances** with complementary time
predicates, so exactly one party can take the funds at any moment:

```
sender ──create claimable balance (25 USDX, 1h)──▶ [ balance on ledger ]
                                                      │
              recipient adds trustline, claims ───────┤  before expiry
                                                      │
              expiry passes, late claim REJECTED ─────┤
              sender reclaims ────────────────────────┘  after expiry
```

- Recipient claimant predicate: `before_relative_time(expiry)` — claim only
  inside the window, and only once they have added the trustline.
- Sender claimant predicate: `not(before_relative_time(expiry))` — reclaim
  only after the window closes.
- The ledger itself enforces both sides; no escrow contract, no custodian.

## Run it (testnet, one command)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python firstpay.py            # full lifecycle, ~3 min (waits out a 120s expiry)
.venv/bin/python firstpay.py --dry-run  # offline: build+sign every tx type, verify XDR
.venv/bin/python -m unittest            # predicate/status logic tests
```

The CLI creates ephemeral testnet keys (friendbot-funded), runs
create → claim and create → expiry → late-claim-rejected → reclaim, writes
public evidence to `run.json`, and injects the real tx hashes into
`index.html` / `SUBMISSION_DRAFT.md`. Secrets go to `.secrets.json`
(mode 600, gitignored) and are never printed.

## Web UI

`index.html` is a single zero-dependency page: paste a claimable balance ID
or a G… account and it reads Horizon testnet `claimable_balances`, showing
status (pending / expired-reclaimable / claimed-or-reclaimed), a countdown to
expiry, claimants with their predicates, and explorer links for the sample run.

## Honest limitations

- Testnet demo with a self-issued test asset (USDX); no mainnet funds, no
  real stablecoin issuer integration yet.
- The UI countdown approximates expiry as `last_modified_time + predicate
  seconds`; the ledger enforces the exact boundary.
- Claiming still requires the recipient to add a trustline (that is a Stellar
  protocol requirement) — FirstPay removes the *sender-side* failure and the
  stuck-funds risk, and gives the recipient a clear deadline.
- No notifications (email/SMS) to the recipient yet; the balance ID/link must
  be shared out of band.

## AI assistance disclosure

Built with AI assistance (Muse) for Stellar Hacks: Full Orbit; all
transactions, tests and claims in this repo were executed and verified by
running the code, not asserted from documentation.

## Who this is for

- **Freelance / gig platforms** paying first-time workers in a stablecoin: send
  now, the worker claims after a 2-minute wallet setup instead of the payment
  bouncing.
- **Payroll and remittance senders**: batch payments no longer fail per
  recipient; unclaimed amounts return automatically after the window, so
  accounting stays clean.
- **Merchants onboarding new users**: a first payment becomes an invitation
  with a deadline, not a support ticket.

## Roadmap

1. Mainnet mode with real issuers (e.g. USDC) behind explicit confirmation.
2. Shareable claim link + QR, and email/SMS notification to the recipient.
3. Wallet integration (Freighter) so claiming is one click after trustline.
4. Batch mode: CSV of recipients, one claimable balance each, auto-reclaim
   report.

## Links

- Live demo (lookup UI): https://luando-tester.github.io/firstpay/
- Repo: https://github.com/Luando-tester/firstpay
