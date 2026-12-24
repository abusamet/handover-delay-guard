# Automation Workflow — weekly handover-delay check

## Schedule
Run every Monday morning (skip the team's weekly holiday) against the latest exported booking sheet.

## Steps
1. Export the booking sheet to `units.csv` (columns per README "Input columns").
2. Run the audit in strict mode and keep the JSON:
   ```bash
   python3 -m handover_delay_guard units.csv --format json --strict > report.json
   ```
   Exit code 1 means at least one unit needs action (`OVERDUE_*`, `CANCEL_REFUND_OVERDUE`, `MISSING_DATA`).
3. Diff against last week's `report.json`: list newly overdue units, refund deadlines inside 30 days, and units whose delay crossed 6/12 months.
4. Prepare EN/BN follow-up drafts from the report for those units.
5. Present the summary and drafts to the owner for approval. **Never auto-send** a message, notice or refund instruction.
6. Archive `report.json` with the date so delay history is auditable.

## Guardrails
- Confirm policy values (`--default-compensation-pct`, `--cancel-deduction-pct`, refund windows) match the current agreement template before each run; log any change.
- Keep the CSV and reports private — they contain buyer names and amounts. Phones stay masked in outputs.
- If a row lands in `MISSING_DATA`, fix the sheet first; do not estimate dates or amounts.
