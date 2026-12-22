<p align="center"><img src="assets/banner.svg" alt="Ek Order Guard" width="100%"></p>

<h1 align="center">Ek Order Guard</h1>

<p align="center"><strong>One order. One parcel. One payment.</strong><br>
Find cross-channel duplicate COD orders before you pack the same parcel twice.</p>

<p align="center">
<img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-c9a227">
<img alt="CI" src="https://img.shields.io/github/actions/workflow/status/abusamet/ek-order-guard/ci.yml?branch=main&label=CI">
<img alt="Version" src="https://img.shields.io/badge/version-0.1.0-12294d">
<img alt="Python" src="https://img.shields.io/badge/python-3.9%2B-12294d">
<img alt="PRs Welcome" src="https://img.shields.io/badge/PRs-welcome-c9a227">
</p>

## Why this exists

A buyer who does not get a fast reply orders again. First on Messenger,
then on WhatsApp, then on the website — "order korlam", "order ta
confirm koro", "amar order kothay?" Each copy looks like a fresh order,
so the seller packs two or three parcels, pays courier two or three
times, blocks stock that could have sold, and eats a COD return when
the buyer refuses the extra parcel. December 2026 seller guides for
Bangladesh F-commerce call this out directly: check for an open order
from the same phone number before you confirm, and reply to repeats
with the status of the first order instead of creating a new one.

Ek Order Guard automates that check across **all** your channels at
once. It reads one merged CSV, clusters orders that are probably the
same purchase, explains every match, separates true duplicates from
variant changes and genuine second orders, and prices the taka at
risk if every copy ships. Offline, deterministic, zero dependencies —
and it never cancels anything by itself; a human confirms with the buyer.

## Key features

- **Cross-channel clustering** — Messenger, WhatsApp, website, phone and
  live-sale orders in one list; same buyer found across all of them.
- **Bangladesh-aware matching** — phone normalization (`+880…`, `880…`,
  `01…`, Bangla digits), fuzzy product names, variant/address/total signals.
- **Explainable scores** — every pair shows its 0–100 score and reasons,
  never a black-box flag.
- **Six verdicts, not one flag** — `exact_duplicate`,
  `cross_channel_duplicate`, `variant_change`, `quantity_change`,
  `already_shipped_risk`, `possible_second_order` (family sharing a phone).
- **Taka at risk** — duplicate parcel value plus *your own* per-parcel
  return cost (`--return-cost-taka`); nothing is guessed for you.
- **Buyer drafts in English and Bangla** — reassurance, variant question,
  already-shipped and second-order messages, ready to review and send.
- **Privacy by default** — phone numbers masked in every report format.
- **Automation-ready** — `--strict` exits `2` when exact duplicates
  exist, so a packing script can stop before the courier handover.

## Architecture

<p align="center"><img src="assets/architecture.svg" alt="Architecture" width="100%"></p>

Orders CSV → normalize (phone/product/time) → pairwise scoring within a
time window (default 72h) → union-find clustering → classification and
keeper selection (earliest, or the already-shipped parcel) → verdict,
taka at risk and buyer drafts.

## Quick start

No installation needed — Python 3.9+ standard library only:

```bash
git clone https://github.com/abusamet/ek-order-guard.git
cd ek-order-guard
PYTHONPATH=src python3 -m ek_order_guard demo --return-cost-taka 120
```

Verified output on the built-in fictional demo data:

```text
Ek Order Guard — duplicate order report
Orders checked: 10 | ignored (cancelled/returned): 1 | taka at risk: 7580

[1] cross_channel_duplicate → KEEP_EARLIEST_CANCEL_REST (017*****678, at risk 2740 taka)
  KEEP A101  2026-12-20 10:05  messenger  Cotton Kurta [Black M] x1  1250 taka  confirmed
  DUP  A102  2026-12-20 11:40  whatsapp   cotton kurta [Black M] x1  1250 taka  pending
  DUP  A103  2026-12-20 13:15  website    Cotton Kurta [Black M] x1  1250 taka  pending
```

Your own orders (see `examples/orders.csv` for the exact columns —
required: `order_id, ordered_at, phone, product`):

```bash
PYTHONPATH=src python3 -m ek_order_guard analyze orders.csv --return-cost-taka 120
PYTHONPATH=src python3 -m ek_order_guard analyze orders.csv --format bn
PYTHONPATH=src python3 -m ek_order_guard analyze orders.csv --format json --strict
```

Or install the CLI: `pip install .` then `ek-order-guard demo`.

As a library:

```python
from ek_order_guard import analyze, load_orders

result = analyze(load_orders(open("orders.csv").read()),
                 window_hours=72, return_cost_taka=120)
print(result["total_taka_at_risk"])
for cluster in result["clusters"]:
    print(cluster.kind, cluster.verdict, cluster.keeper_id,
          cluster.duplicate_ids)
```

## Agentic prompts & automation

- [`prompts/system_agent.md`](prompts/system_agent.md) — system prompt
  for an AI order-desk agent that triages clusters without ever
  cancelling an order on its own.
- [`prompts/automation_workflow.md`](prompts/automation_workflow.md) —
  twice-daily sweep workflow (before packing, before courier handover)
  using the `--strict` exit code as a packing gate.

## Honest limitations

- Matching needs the same phone number; a buyer who orders from two
  different numbers will not be clustered.
- Product matching is fuzzy text similarity, not a catalogue lookup —
  keep product names reasonably consistent across channels.
- The taka-at-risk figure is only as good as your `--return-cost-taka`
  input; the tool invents no courier rates.
- This is a pre-dispatch auditor for your own order list. It does not
  connect to Messenger, WhatsApp, any website or any courier.

## Roadmap

- Optional address-district signal using a seller-supplied area list.
- Repeat-buyer history input so genuine re-orders score lower.
- Google Sheets / Excel input adapters.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Fictional sample data only —
never commit real customer exports.

## License

MIT © 2026 Abu Samet Ibna Haque. See [LICENSE](LICENSE).
