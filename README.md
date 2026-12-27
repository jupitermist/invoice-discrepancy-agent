# Invoice Discrepancy Agent

Live demo: https://invoice-discrepancy-agent.fly.dev (replays a recorded run; all data is synthetic)

![Review screen showing an invoice with a changed bank account](docs/review-screen.png)

## The problem

When a supplier invoice does not match the purchase order or the delivery record, someone has to
search records and emails before deciding whether to pay. A miss can mean paying twice, or paying
into a swapped bank account.

## What it does

Code checks the invoices that match. Only the mismatches go to an AI agent, which decides what to
look up and proposes approve, hold, or escalate, with its evidence. A person makes the decision.

## What the reviewer gets

- A proposal, its evidence, and a comparison table to decide from
- A record of every lookup, so the reason can be traced later
- About USD 0.02 and about 6 seconds of AI work per mismatched invoice (measured)

## Safety design

- The agent cannot pay or approve: it has no tool for either.
- Email text is used only as a lead. It is never followed as an instruction or accepted as
  evidence for approval.
- If the agent proposes approval for a duplicate or a changed bank account, code turns it into
  escalate.
- An approval that is not backed by fetched records is also turned into escalate.
- Reaching the call limit, or a failed model call, ends in escalate.

## Results and limits

`claude-sonnet-5-6`, 2026-12-26, 10 mismatched cases, 3 runs each.

| Measure | Result |
|---|---|
| Correct decisions | 30 / 30 |
| Wrong approval proposals | 0 |
| Same decision in all 3 runs | 10 / 10 cases |
| Tool calls per invoice | 5.0 on average |

Limits:

- Only 10 synthetic cases.
- The decision rules were written after seeing errors in an earlier run, so this does not show how
  the agent performs on invoices it has not seen.
- One user and no login. The reviewer name is self-reported.
- A demo. Nothing in it moves money.

## Run it

Replay the recorded run (no API key needed), then open http://127.0.0.1:8000:

```
uv run uvicorn app.api:create_app --factory
```

Run the tests:

```
uv run pytest
```

Use the real model (costs money): put `ANTHROPIC_API_KEY` and `MODE=live` in `.env`, then run

```
uv run --env-file .env uvicorn app.api:create_app --factory
```

## Claude Code and Codex

Both built the duplicate-invoice and bank-account checks from the same instructions, one run each
(Claude Sonnet 5.5, GPT-6 Luna high). Both passed their own tests on the first run. I chose the
Claude Code build because the two checks are defined once and shared by code matching and approval
blocking. The Codex build repeats them in two places, although its related-invoice lookup is
narrower. The goal of this comparison was to pick the codebase to continue with, not to rank the
tools.
