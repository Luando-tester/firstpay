# DoraHacks field-ready package — FirstPay (Stellar Hacks: Full Orbit)

Admin Jeremy confirmed 26/12/2026: "Yes that's fine" — a second separate
project from the same DoraHacks account is allowed. Submit before
20:00 VN 29/12/2026 (deadline 30/12 03:00 VN). Entry 1 = Stellar Tx QA
(BUIDL 56063); this is a different project, not a duplicate.

- **Project name:** FirstPay
- **Tagline:** Pay a Stellar newcomer who has no trustline yet — they claim
  when ready, you reclaim if the deadline passes. Funds never get stuck.
- **Track/category:** Full Orbit (main track; pick the same track as Tx QA
  if the form lists tracks)
- **GitHub repo:** https://github.com/Luando-tester/firstpay
- **Live demo:** https://luando-tester.github.io/firstpay/
- **Demo video:** video/firstpay-demo.mp4 (85.7s, screen-only, machine
  voice) — upload to YouTube (channel donguyenthanhluan123) and paste URL;
  video is optional per rules, so submit without it rather than miss deadline.
- **Contacts:** Telegram @Luando1996 · Discord luando
- **Telegram group joined?** Yes (Luân is inside the Stellar Hacks group)

## Description (paste as-is)

Paying an issued asset on Stellar fails when the recipient has no trustline —
exactly the situation with every new user. FirstPay turns that failed payment
into a claimable balance with a deadline: the recipient claims once they have
set up their trustline, and if the window closes the sender reclaims. The two
claimant predicates (`before_relative_time` for the recipient,
`not(before_relative_time)` for the sender) are exact complements, so the
ledger guarantees exactly one party can take the funds at any moment — no
escrow contract, no custodian, no stuck money.

The demo runs the full lifecycle on testnet in one command with ephemeral
keys: issue a test asset, create a claimable balance for a recipient with no
trustline, recipient adds trustline and claims; then a second 120-second
balance expires, the recipient's late claim is rejected by the ledger, and
the sender reclaims. A zero-dependency web UI looks up any balance ID or
account on Horizon and shows pending/expired/settled status with a countdown.

Built for freelance payouts, payroll and remittance senders: send now, the
recipient claims when ready, unclaimed money returns automatically.

## On-chain evidence (Stellar testnet, verified successful=true 26/12/2026)

- Create claimable balance (25 USDX, recipient had no trustline):
  tx `29b90998dcbe8794e8ec8f7be5327865ca9c3f867c82041780182b832c07848a` · balance `0000000019489c8dc98d7d74c0839fe65b1e906e985b4037d8077e9b2c10bee6830e33e0`
- Recipient claims after adding trustline: tx `2628789ad1308ad542241f8219512f691e30c8fd122a2fcebec63f2bacf51a21`
- Expired balance reclaimed by sender (late claim rejected first):
  tx `027a090641f7ffd9e150811064e1aeeb8fa7ab425d1fc7ecd74d62caf4ebf799` · balance `00000000522bbc63dae4cd71386858ba7eed54c0493e4c4796188cd1a40a241028cad4d9`
- Sender `GCFLAETXODBXDC46THXMMTDQ3LMUF3IVXWBKHSFILRV7KXBAMLEBMECY` · Recipient `GAXTWOGUD56NHFCSF5PYNL47HPQBF255ON45VQM4EGMYARWTKW3AOU3N` (recipient now holds 25 USDX)

## Built with

Python + stellar-sdk 11.1.0 (pinned), Horizon testnet, friendbot; static
HTML/JS UI (zero dependencies), GitHub Pages. Tests 11/11. MIT license.
AI assistance disclosed in README. Honest scope: testnet demo with a
self-issued test asset; no mainnet funds yet.
