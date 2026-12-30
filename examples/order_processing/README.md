# Order Processing

Queue handlers allocate warehouse tickets, collect deposits, debit cards and arrange carrier pickups.

## Modules

- `fulfillment.py` — Prepare carrier bookings and warehouse pick instructions.
- `gateways.py` — Adapters for the carrier, warehouse and card processor.
- `orders.py` — Independent entry points for the order event queue.
- `policies.py` — Shared budgets for the order worker pool.
- `references.py` — Provider references for orders and shipment labels.

## Retry ownership and call paths

**Demo:** Start at `orders.dispatch`. Follow `fulfillment.reserve_pickup` into `references.booking_key → issue_reference`, then into `gateways.book_parcel`. A lost acknowledgment can produce a second booking when the worker restarts the inner sequence. Compare `orders.rebook` at the **same POST**: pass a saved key and keep only the bounded carrier retries. Next follow `orders.allocate → fulfillment.pick_ticket → gateways.bin_location`; keeping only the lookup budget reduces 24 potential calls to four. `policies` supplies the queue and carrier limits. For deposits, copy the allocation pattern in `orders.checkout`.

## Scenario guide

Read each row from its entry point. The [labels](expected.json) include source locations and analysis requirements. See the [dataset guide](../README.md) for classification and counting conventions.

### Expected findings

| ID | Scenario and entry point | Expected result | Evidence and guidance |
| --- | --- | --- | --- |
| ORD_001 | Outbound parcel dispatch<br>`orders.dispatch` | RET003 orders.py:13, RET002 orders.py:16, RET001 gateways.py:12 | Every outer attempt allocates another booking key. Carrier retries reuse it only within that attempt. Exhaustion reaches a worker with no stopping condition. |
| ORD_002 | Warehouse ticket fan-out<br>`orders.allocate` | RET002 orders.py:22, RET002 fulfillment.py:18 | Three policies can repeat the lookup. Count adjacent pairs once each; the whole path allows 2 × 3 × 4 = 24 bin requests. |
| ORD_003 | Custom order deposit<br>`orders.collect_deposit` | RET001 orders.py:28 | The deposit POST embeds a new UUID on each attempt under the imported dispatch budget. |

### Expected clean cases

| ID | Scenario and entry point | Expected result | Evidence and guidance |
| --- | --- | --- | --- |
| ORD_004 | Confirmed checkout<br>`orders.checkout` | no_finding | Checkout issues one UUID before the only retry boundary. The card adapter has three attempts using the same key. |
| ORD_005 | Resume a carrier booking<br>`orders.rebook` | no_finding | The same adapter used by dispatch receives a saved reference here. Only the finite carrier policy runs. |

### Ambiguous and partial cases

None.

### Unsupported cases

None.

## Illustrative expected CLI report

Projection for `retryguard scan examples/order_processing` from the repository root. This is expected output, never captured analyzer output. Paths are relative to the scan root.

```text
fulfillment.py:18 RET002 error: fulfillment.pick_ticket → gateways.bin_location permits 3 × 4 = 12 lookups per ticket invocation; 24 across allocation.
  Fix: Keep retries at one layer and remove the other retry policy.
gateways.py:12 RET001 error: Each dispatch attempt sends a newly allocated UUID to the carrier for the same order.
  Fix: Generate one key per operation before retrying and pass it to the write.
orders.py:13 RET003 error: The dispatch worker waits one second but never stops retrying.
  Fix: Set a finite attempt or time budget.
orders.py:16 RET002 error: orders.dispatch → fulfillment.reserve_pickup → gateways.book_parcel repeats carrier failures with no finite outer limit.
  Fix: Keep retries at one layer and remove the other retry policy.
orders.py:22 RET002 error: orders.allocate → fulfillment.pick_ticket permits 2 × 3 = 6 ticket attempts.
  Fix: Keep retries at one layer and remove the other retry policy.
orders.py:28 RET001 error: The deposit POST embeds a new UUID on each attempt under the imported dispatch budget.
  Fix: Generate one key per operation before retrying and pass it to the write.
6 errors, 0 warnings; exit 1
```
