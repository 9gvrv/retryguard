# RetryGuard evaluation and demo

Run from the repository root with `uv sync --locked`. The examples are static
scan targets. Scan each service separately so its imports have the intended root.

## Demo

1. Run `uv run retryguard scan examples/order_processing`. Expect exit `1`
   and six errors. Follow `orders.dispatch` from `orders.py:13`: the worker
   waits between attempts but never stops (RET003). At line 16 it calls a
   helper that reaches a second retry policy (RET002). Each worker attempt
   generates another UUID at `references.py:8`, which reaches the carrier
   POST at `gateways.py:12` (RET001). If the carrier accepted the first
   request but its acknowledgement was lost, the new key can defeat deduplication.
2. Compare `orders.rebook`. It passes a saved key to the same carrier adapter
   and leaves retries to that adapter. This illustrates both fixes: keep the
   operation key stable and give one layer a finite retry budget.
3. Run `uv run retryguard scan examples/payment_service`. Expect exit `1` and
   five RET001 errors. `payments.pay_merchant` generates the key at
   `payments.py:74`; `provider.transfer` sends it at `provider.py:8`. Compare
   `orders.settle_order`, which generates its key before calling the retried
   `payments.capture_payment`.
4. Run `uv run retryguard scan src/retryguard`. Expect exit `0` and no findings.

## Reproduce the evaluation

```sh
uv run python evaluation/score.py
uv run python evaluation/score.py --held-out
```

The first command runs only the five development services. The second explicitly
selects the held-out service. The evaluator uses the scanner's structured output
and the [example manifest](../examples/manifest.json). Exit `0` means the
predictions matched the expected diagnostics, `1` indicates a mismatch, and
`2` indicates an incomplete scan or inconsistent scenario counts.

The scanner was frozen at `5f2f1fe` and its [held-out predictions](held-out-predictions.md)
were recorded before reading the answer key. No rule changes were made during
evaluation. Keep these results as a baseline. If the held-out examples guide
future tuning, use a fresh holdout for independent evaluation.

## Results at `5f2f1fe`

| Development (55 scenarios) | Error precision | Labelled error recall | Known-violation scenario recall |
| --- | ---: | ---: | ---: |
| RET001 | 7/7 | 7/7 | 7/9 (77.8%) |
| RET002 | 7/7 | 7/7 | 6/8 (75.0%) |
| RET003 | 7/7 | 7/7 | 7/8 (87.5%) |

**Held out (7 scenarios):** each rule matched its one expected error at the
correct location. The three negative scenarios and one indeterminate callback
produced no findings. One positive per rule is too small to estimate production
accuracy. Neither split contains expected or observed warnings, so advisory
precision and recall are undefined.

- **Precision** counts exact matches divided by predictions, separately by
  service, rule, severity, relative path and line. An unexpected report counts
  against precision even if its underlying behavior needs human review.
- **Labelled recall** counts matched diagnostics divided by expected diagnostics.
  Repeated predictions cannot earn extra credit.
- **Scenario recall** requires every expected finding for the rule in a known
  unsafe scenario. A single scenario can require two RET002 findings. Confirmed
  violations outside the reporting contract count as misses until reviewed and
  assigned expected sites. Indeterminate cases (14 development, 1 held out)
  are excluded from this denominator and remain unresolved.

The five development misses are documented in [edge cases](../examples/edge_cases/README.md):
manual retries and a custom wrapper for RET001 (`EDGE_013`, `EDGE_015`),
conditional and recursive paths for RET002 (`EDGE_004`, `EDGE_008`), and a
manual loop for RET003 (`EDGE_014`).
