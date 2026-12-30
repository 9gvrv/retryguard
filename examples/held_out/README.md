# Parcel service — held-out evaluation

Reserve this directory for evaluation after freezing the detection rules.
Record the scan results before opening the [answer key](expected.json) or
reading further. The [dataset guide](../README.md) describes the split.

## Operations

`labels.py` handles purchases and credits. Keep one purchase reference across
attempts; tracing can use a fresh identifier. `tracking.py` serves confirmations
and dashboard previews through `last_scan`. Let that client own retries. Both
depot lookups need a finite budget.

| Scenario | Entry point | Expected result and evidence |
| --- | --- | --- |
| HLD_001 | `labels.buy_label` | RET001: the UUID alias supplies a fresh purchase key on each attempt. Pass the key from the caller. |
| HLD_002 | `labels.buy_return_label` | Clean: only the trace ID changes. |
| HLD_003 | `labels.claim_credit` | Unknown: verify whether the supplied reference callback is stable. |
| HLD_004 | `tracking.tracking_summary` | RET002: `last_scan` re-raises failures, permitting ten calls. Remove the summary retry. |
| HLD_005 | `tracking.tracking_preview` | Clean: the preview handles `last_scan` failures and returns a fallback. |
| HLD_006 | `tracking.depot_cutoff` | RET003: waiting and re-raising leave attempts unlimited. Add a stop. |
| HLD_007 | `tracking.depot_opening` | Clean: the elapsed-time stop bounds retries. |

There are no unsupported scenarios in this split.

## Illustrative expected CLI report

Expected output for `retryguard scan examples/held_out`, based on the contracts:

```text
labels.py:18 RET001 error: The aliased UUID generator supplies a new purchase key for each POST.
  Fix: Allocate purchase before calling buy_label and pass it in.
tracking.py:16 RET002 error: tracking.tracking_summary → tracking.last_scan propagates failures for up to 2 × 5 = 10 lookups.
  Fix: Keep retries only on last_scan.
tracking.py:29 RET003 error: Waiting and re-raising supply no stopping policy.
  Fix: Set a finite retry budget for the cutoff request.
3 errors, 0 warnings; exit 1
```
