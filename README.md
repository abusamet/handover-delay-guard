<p align="center"><img src="assets/banner.svg" alt="handover-delay-guard banner" width="100%"></p>

<h1 align="center">handover-delay-guard</h1>

<p align="center"><strong>Offline audit of plot/flat handover delays: compensation, rent while waiting, refund and cancellation deadlines — in English and Bangla.</strong></p>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-blue" alt="License MIT">
  <img src="https://img.shields.io/github/actions/workflow/status/abusamet/handover-delay-guard/ci.yml?branch=main" alt="CI">
  <img src="https://img.shields.io/badge/version-0.1.0-informational" alt="Version 0.1.0">
  <img src="https://img.shields.io/badge/python-3.9%2B-blue" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/PRs-welcome-brightgreen" alt="PRs Welcome">
</p>

## Why This Exists

A flat or plot handover date slips, then slips again. The buyer keeps paying rent, the developer asks for "a few more months", and nobody has one sheet that answers the only questions that matter: how many days late is each unit really (after grace and any agreed extension), what compensation does the agreement rate produce on the amount actually paid, what refund balance and deadline follow if the buyer chooses a refund, and what is owed — by when — if the buyer cancels voluntarily instead?

Existing material is prose: legal guides and checklists. `handover-delay-guard` turns your own booking sheet into that arithmetic, offline, with every rate and window as a configurable policy input. The defaults (15% compensation when the agreement is silent, 10% cancellation deduction, 6-month refund window in at most 3 instalments, 3-month cancellation refund) reflect commonly reported Bangladesh practice under the Real Estate (Development and Management) Act 2010 — **confirm them against your own agreement; this tool is an arithmetic aid, not legal advice.**

## Key Features

- **Effective deadline** = promised handover date + grace months + agreed extension months, with an explicit flag when an extension was recorded without compensation agreed.
- **Verdicts per unit**: `OVERDUE_REFUND_DUE`, `OVERDUE_WAITING`, `CANCEL_REFUND_DUE`, `CANCEL_REFUND_OVERDUE`, `CANCEL_REFUNDED`, `DUE_SOON`, `ON_TRACK`, `HANDED_OVER_LATE`, `HANDED_OVER_ON_TIME`, `MISSING_DATA`.
- **Compensation** from the agreement rate when present, otherwise a configurable default — the source of the rate is always printed, never hidden.
- **Rent during delay** estimated from monthly rent and exact delay days.
- **Refund balance and deadline** (counted from the notice date when recorded, flagged when it is not), plus a flag when refunds were split into more instalments than policy allows.
- **Voluntary cancellation** settlement: deduction, refund balance, and refund deadline from the application date.
- **Duplicate unit IDs** flagged so a refund is never double-counted; buyer phones are masked in every output.
- **Bangla digits and comma-formatted taka** parsed (`১০,০০,০০০` works).
- **EN/BN message drafts** for overdue, refund and cancellation cases, ready to review and send yourself.
- **Text, JSON and CSV** reports, per-project rollups, and a `--strict` exit code for scheduled checks.
- **Zero dependencies**: Python 3.9+ standard library only. No network, no accounts, your sheet never leaves your machine.

## Architecture

<p align="center"><img src="assets/architecture.svg" alt="handover-delay-guard architecture" width="100%"></p>

```
units.csv ──▶ read_csv ──▶ audit_unit (per unit, policy-driven) ──▶ audit_rows
                                                              │
                              summary + per-project rollup ◀──┘
                                                              │
                                        text (EN/BN) · JSON · CSV · --strict exit
```

## Quick Start

```bash
git clone https://github.com/abusamet/handover-delay-guard.git
cd handover-delay-guard
python3 -m handover_delay_guard examples/units.csv --as-of 2026-12-25
```

Output (verified against the bundled example):

```
Handover delay audit
As of: 2026-12-25  Units: 5
Verdicts: CANCEL_REFUND_OVERDUE=1, HANDED_OVER_ON_TIME=1, OVERDUE_REFUND_DUE=1, OVERDUE_WAITING=2
Paid: Tk 12,600,000  Compensation: Tk 1,200,000  Rent during delay: Tk 475,696  Refund balance: Tk 5,140,000  Max delay: 451d
```

More options:

```bash
python3 -m handover_delay_guard examples/units.csv --as-of 2026-12-25 --lang bn
python3 -m handover_delay_guard examples/units.csv --format json
python3 -m handover_delay_guard examples/units.csv --format csv --output report.csv
python3 -m handover_delay_guard examples/units.csv --strict   # exit 1 when action is due
python3 -m handover_delay_guard units.csv --default-compensation-pct 12 --cancel-deduction-pct 10
```

As a library:

```python
from datetime import date
from handover_delay_guard import Policy, audit_rows, read_csv, render_text

report = audit_rows(read_csv(open("units.csv", encoding="utf-8").read()), date(2026, 12, 25), Policy())
print(render_text(report, lang="bn"))
```

### Input columns

One row per booked unit. Required: `unit_id`, `promised_handover_date` (YYYY-MM-DD), `amount_paid_taka`. Optional: `buyer_name`, `buyer_phone`, `project`, `unit_type`, `grace_months`, `extension_months`, `extension_compensation_agreed`, `agreement_compensation_pct`, `monthly_rent_taka`, `notice_sent_date`, `buyer_choice` (`wait` / `refund` / `cancel` / `undecided`), `cancel_application_date`, `refund_paid_taka`, `refund_instalments_paid`, `actual_handover_date`. See `examples/units.csv` — all sample data is fictional.

## Agentic Prompts & Automation

The `prompts/` directory ships ready-to-use structured prompts so an AI agent can run this audit safely:

- `prompts/system_agent.md` — system prompt: run the audit, explain verdicts, never invent a rate, date or legal conclusion, and always show the rate source.
- `prompts/automation_workflow.md` — weekly scheduled workflow: export the sheet, run `--strict`, summarise new overdue units, draft (never auto-send) EN/BN follow-ups for human approval.

## Honest Limitations

- Arithmetic only. It does not read your agreement, allotment letter or receipts, and it is not legal advice; compensation entitlement, force majeure and dispute routes need a lawyer and your documents.
- Default policy values are configurable starting points, not a statement of what any developer owes you.
- Rent during delay is a straight-line estimate from the monthly rent you enter.
- Dates must be `YYYY-MM-DD`; amounts are taka numbers (Bangla digits accepted).

## Roadmap

- Per-buyer payment-schedule join (instalment-by-instalment paid totals).
- Notice-letter pack export (Markdown) from the EN/BN drafts.
- Optional MCP wrapper so agents can call the audit as a tool.

## Contributing

Issues and pull requests are welcome. Keep the zero-dependency rule, add a test for every new verdict or flag, and never commit real buyer data — sample rows must stay obviously fictional. See `CONTRIBUTING.md`.

## License

MIT — Copyright (c) 2026 Abu Samet Ibna Haque. See `LICENSE`.
