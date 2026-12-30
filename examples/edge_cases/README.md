# Edge Cases

Partner extensions, configurable feeds and legacy transports exercise the limits of static evidence.

## Modules

- `budgets.py` — Deployment-specific controls for supplier feed workers.
- `credits.py` — Tenant-specific store credit and loyalty integrations.
- `legacy.py` — Older partner adapters retained during migration to the worker platform.
- `routing.py` — Regional routing for partner notifications.

## Retry ownership and call paths

`credits` depends on tenant input and caching. `routing.forward`, `replay` and `guarded_publish` share `publish`; `notify_owner` calls itself. `budgets` models external configuration, including a deliberately unavailable `warehouse_extensions` plugin. `legacy` uses loops, a wrapper and the separate `backoff` library. Prefer a single bounded owner and allocate operation keys before it. A zero-error projection here leaves real risks unresolved.

## Scenario guide

Read each row from its entry point. The [labels](expected.json) include source locations and analysis requirements. See the [dataset guide](../README.md) for classification and counting conventions.

### Expected findings

None.

### Expected clean cases

None.

### Ambiguous and partial cases

| ID | Scenario and entry point | Expected result | Evidence and guidance |
| --- | --- | --- | --- |
| EDGE_001 | Voucher fallback<br>`credits.redeem` | unknown | A truthy terminal reference survives retries. A missing or empty value creates a UUID each time. Review: Check terminal inputs; allocate any fallback before retrying. |
| EDGE_002 | Serialized credit worker<br>`credits.apply_credit` | unknown | For one serialized worker with no cache clearing, the same event hits the cache on subsequent attempts. Review: Confirm cache lifetime and serialization; plain function tracing would miss memoization. |
| EDGE_003 | Tenant header selection<br>`credits.grant_points` | unknown | A UUID is regenerated but the tenant supplies the header name. Review: Check whether the configured field is Idempotency-Key. |
| EDGE_004 | Rollout gate<br>`routing.forward` | unknown | With enabled=True both layers replay publication failures; the disabled branch does nothing. Review: The contract does not prescribe reporting for conditional edges. Six applies only on the enabled path. Keep retries on publish alone. |
| EDGE_006 | Partner replay flag<br>`routing.replay` | unknown | The custom predicate reads a provider-specific error attribute. Review: Determine whether exhausted exceptions can carry replay_allowed. |
| EDGE_007 | Escalation callback<br>`routing.guarded_publish` | unknown | The error handler may return normally or raise after publication fails. Review: Inspect the incident handler for propagation. |
| EDGE_008 | Recursive account routing<br>`routing.notify_owner` | unknown | A path with a slash re-enters the decorated function. Repeated leaf failure can restart the descent. Review: Depth depends on the path. The contract does not define self-edge reporting. Resolve the root first and retry only the final POST. |
| EDGE_009 | Supervisor cancellation<br>`budgets.drain_feed` | unknown | A supervisor flag can terminate the job, but the custom callback supplies no guaranteed deadline. Review: Check supervisor behavior; arbitrary stop callbacks are opaque. |
| EDGE_010 | Daemon selection<br>`budgets.fetch_delta` | unknown | An environment value selects unlimited polling or two attempts at import time. Review: Check the deployment mode before classifying the active policy. |
| EDGE_011 | Regional feed extension<br>`budgets.fetch_prices` | unknown | The extension supplying feed_stop is outside the source tree. Review: Obtain the external policy definition; an explicit unknown stop is not the default. |

### Unsupported cases

| ID | Scenario and entry point | Expected result | Evidence and guidance |
| --- | --- | --- | --- |
| EDGE_005 | Transport registry<br>`routing.route` | unknown | The dictionary lookup can return a retried or plain transport. Review: Inspect runtime registrations before attributing another boundary. |
| EDGE_012 | Late-bound feed reader<br>`budgets.configure_reader` | unknown | The factory returns a decorated reader whose stop is supplied at runtime. Review: Inspect the factory argument. The path records wrapping, not a call during configuration. |
| EDGE_013 | Warranty resubmission<br>`legacy.submit_claim` | no_finding | A timeout re-enters the loop and allocates a new claim key on the next POST. Allocate a claim reference before the loop. |
| EDGE_014 | Queue reconnection<br>`legacy.read_queue` | no_finding | Persistent connection failures keep the worker in the manual loop forever. Limit reconnect attempts and return control to the scheduler. |
| EDGE_015 | Return authorization<br>`legacy.submit_return` | no_finding | The reconnect wrapper repeats the submission on a connection error, regenerating the header. Supply one return reference from outside the wrapper. |
| EDGE_016 | Vendor SDK backoff<br>`legacy.lookup_claim` | no_finding | The backoff library caps calls at three. Its decorators are outside the Tenacity contract. |

## Illustrative expected CLI report

Projection for `retryguard scan examples/edge_cases` from the repository root. This is expected output, never captured analyzer output. Paths are relative to the scan root.

```text
0 errors, 0 warnings; exit 0
```
