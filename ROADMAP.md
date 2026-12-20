# Roadmap

What can be added if the project is extended.

- Bank account mismatch and duplicate invoices: two more tools (`get_vendor_record`,
  `find_related_invoices`), a `vendors` table, invoice number and date columns, and an 8-call
  limit. A duplicate counts as confirmed only when invoice number, date, amount, and PO match.
- More boundary cases: same-amount duplicate, rounding in tax, contradicting emails.
- A second model, to compare cost and latency against the baseline.
- A Playwright test of the approve and reject flow.
