# Inventory Service

Supplier reads and independently scheduled jobs keep a regional stock mirror up to date.

## Modules

- `jobs.py` — Background tasks dispatched independently by the warehouse scheduler.
- `policies.py` — Budgets shared by catalog maintenance jobs.
- `supplier.py` — Read warehouse quantities and supplier catalog metadata.

## Retry ownership and call paths

Supplier reads and jobs are separate scheduler entries. `supplier.catalog_page` imports a policy value from `policies`, not another worker. A request timeout bounds an individual network wait. Give each unbounded job its own attempt or elapsed-time stop, retaining backoff for rate control. Elapsed-time stops are checked between attempts; they cannot interrupt an in-flight request.

## Scenario guide

Read each row from its entry point. The [labels](expected.json) include source locations and analysis requirements. See the [dataset guide](../README.md) for classification and counting conventions.

### Expected findings

| ID | Scenario and entry point | Expected result | Evidence and guidance |
| --- | --- | --- | --- |
| INV_001 | Live availability<br>`supplier.availability` | RET003 supplier.py:14 | Bare @retry uses the never-stop default. A request timeout only ends one attempt. |
| INV_002 | Depot discovery<br>`supplier.list_depots` | RET003 supplier.py:22 | Calling retry() leaves the default stop unchanged, so directory failures can repeat indefinitely. |
| INV_003 | Manifest polling<br>`supplier.manifest_version` | RET003 supplier.py:30 | Explicit stop_never allows unlimited polls even with a two-second wait. |
| INV_004 | Snapshot synchronization<br>`jobs.sync_stock` | RET003 jobs.py:14 | The aliased decorator supplies only a fixed wait; no stop limits failed uploads. |
| INV_005 | Index backoff<br>`jobs.refresh_index` | RET003 jobs.py:20 | The exponential maximum caps sleep at 30 seconds. It does not stop rebuild attempts. |
| INV_006 | Checkpoint recovery<br>`jobs.read_watermark` | RET003 jobs.py:28 | The imported keep_polling alias resolves to stop_never. |

### Expected clean cases

| ID | Scenario and entry point | Expected result | Evidence and guidance |
| --- | --- | --- | --- |
| INV_007 | Pick list reservations<br>`supplier.reserved` | no_finding | The third failed lookup ends the retry cycle. |
| INV_008 | Daily reporting cutoff<br>`jobs.publish_summary` | no_finding | The elapsed-time stop ends retries after the budget is reached, regardless of the fixed wait. |
| INV_009 | Snapshot retirement<br>`jobs.archive_snapshot` | no_finding | The OR combination stops at five attempts or twenty seconds, whichever triggers first. |
| INV_010 | Interactive price check<br>`supplier.unit_price` | no_finding | PRICE_LIMIT binds a three-second stop in the same module. |
| INV_011 | Shared catalog budget<br>`supplier.catalog_page` | no_finding | PAGE_LIMIT resolves to four attempts in policies.py. |

### Ambiguous and partial cases

| ID | Scenario and entry point | Expected result | Evidence and guidance |
| --- | --- | --- | --- |
| INV_012 | Returns worker mode<br>`jobs.sync_returns` | unknown | Continuous mode selects stop_never; the alternative stops after thirty seconds. Review: Deployment settings determine which policy is active. |

### Unsupported cases

None.

## Illustrative expected CLI report

Projection for `retryguard scan examples/inventory_service` from the repository root. This is expected output, never captured analyzer output. Paths are relative to the scan root.

```text
jobs.py:14 RET003 error: The aliased decorator supplies only a fixed wait; no stop limits failed uploads.
  Fix: Set a finite attempt or time budget.
jobs.py:20 RET003 error: The exponential maximum caps sleep at 30 seconds. It does not stop rebuild attempts.
  Fix: Set a finite attempt or time budget.
jobs.py:28 RET003 error: The imported keep_polling alias resolves to stop_never.
  Fix: Set a finite attempt or time budget.
supplier.py:14 RET003 error: Bare @retry uses the never-stop default. A request timeout only ends one attempt.
  Fix: Set a finite attempt or time budget.
supplier.py:22 RET003 error: Calling retry() leaves the default stop unchanged, so directory failures can repeat indefinitely.
  Fix: Set a finite attempt or time budget.
supplier.py:30 RET003 error: Explicit stop_never allows unlimited polls even with a two-second wait.
  Fix: Set a finite attempt or time budget.
6 errors, 0 warnings; exit 1
```
