# Frozen held-out predictions

Captured before opening the held-out labels or README. The scanner and example
sources were unchanged from commit `5f2f1fe0bf1b4ab968a1c32c848c3643c7a9c110`.
The `examples/held_out` Git tree was `c4a27c77bd20b9bc763dd039ccee5e311bb8326e`.

Python 3.12.14, `uv run --locked retryguard scan examples/held_out`, exit 1:

```text
labels.py:18: error RET001 Unstable idempotency key
  Evidence: labels.buy_label: uuid.uuid4() at labels.py:16 supplies a fresh Idempotency-Key to httpx POST on each retry attempt.
  Fix: Generate the key once per operation and pass it into labels.buy_label.
tracking.py:16: error RET002 Nested retry amplification
  Evidence: tracking.tracking_summary → tracking.last_scan. The outer policy retries inner failures. Up to 2 × 5 = 10 inner attempts.
  Fix: Keep retry ownership at one layer.
tracking.py:29: error RET003 Unbounded retry policy
  Evidence: Tenacity defaults to stop_never when stop is omitted. A wait only controls the delay between attempts.
  Fix: Set stop_after_attempt(n) or stop_after_delay(seconds).
Scan complete. Files scanned: 2. Errors: 3. Warnings: 0.
```
