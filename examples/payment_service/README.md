# Payment Service

Card checkout, refunds and settlement with a separate bank adapter and accounting ledger.

## Modules

- `ledger.py` — Record card activity in the accounting system.
- `orders.py` — Translate checkout events into provider operations.
- `payments.py` — Card authorizations, reversals and merchant balance operations.
- `provider.py` — Wire format for the acquiring bank's legacy transfer endpoint.

## Retry ownership and call paths

`orders.settle_order → payments.capture_payment` keeps one reference across attempts. Compare `payments.pay_merchant → provider.transfer`, where allocation happens inside the retry. `ledger.create_transaction` imports the allocator from `orders`; the module dependency through `payments` does not imply another retry call. Move allocation before each affected boundary and pass the resulting key through the adapter.

## Scenario guide

Read each row from its entry point. The [labels](expected.json) include source locations and analysis requirements. See the [dataset guide](../README.md) for classification and counting conventions.

### Expected findings

| ID | Scenario and entry point | Expected result | Evidence and guidance |
| --- | --- | --- | --- |
| PAY_001 | Authorization at checkout<br>`payments.create_payment` | RET001 payments.py:19 | The authorization POST constructs a new UUID in its idempotency header on every attempt. |
| PAY_002 | Refund reference aliases<br>`payments.refund` | RET001 payments.py:48 | Each refund regenerates refund_id and copies it through reference into the POST headers. |
| PAY_003 | Dispute desk reference<br>`payments.open_dispute` | RET001 payments.py:64 | The dispute helper returns a fresh UUID for each POST attempt. |
| PAY_004 | Ledger allocation alias<br>`ledger.create_transaction` | RET001 ledger.py:18 | The imported allocator generates a UUID inside each ledger attempt. |
| PAY_005 | Merchant sweep<br>`payments.pay_merchant` | RET001 provider.py:8 | Each sweep passes a new UUID to the bank adapter as the transfer header. |

### Expected clean cases

| ID | Scenario and entry point | Expected result | Evidence and guidance |
| --- | --- | --- | --- |
| PAY_006 | One capture per shipment<br>`orders.settle_order` | no_finding | Checkout allocates the key before capture starts. All capture attempts reuse that argument. |
| PAY_007 | Support trace<br>`payments.void_hold` | no_finding | Only the log receives the UUID. The void request uses the caller’s key. |
| PAY_008 | Receipt request tracing<br>`payments.attach_receipt` | no_finding | The UUID identifies a request for tracing, not an idempotency token. |
| PAY_009 | Statement export<br>`payments.request_statement` | no_finding | A missing header alone does not prove key regeneration. Duplicate exports remain a business risk. |

### Ambiguous and partial cases

| ID | Scenario and entry point | Expected result | Evidence and guidance |
| --- | --- | --- | --- |
| PAY_010 | Tenant fee reference<br>`ledger.post_fee` | unknown | A tenant callback supplies the fee key on each attempt. Review: Check whether the callback allocates or retrieves a reference. |
| PAY_011 | Batch registry<br>`ledger.reconcile` | unknown | The mapping is supplied by the job runner and read on each attempt. Review: Confirm whether the registry can change during reconciliation. |

### Unsupported cases

None.

## Illustrative expected CLI report

Projection for `retryguard scan examples/payment_service` from the repository root. This is expected output, never captured analyzer output. Paths are relative to the scan root.

```text
ledger.py:18 RET001 error: The imported allocator generates a UUID inside each ledger attempt.
  Fix: Generate one key per operation before retrying and pass it to the write.
payments.py:19 RET001 error: The authorization POST constructs a new UUID in its idempotency header on every attempt.
  Fix: Generate one key per operation before retrying and pass it to the write.
payments.py:48 RET001 error: Each refund regenerates refund_id and copies it through reference into the POST headers.
  Fix: Generate one key per operation before retrying and pass it to the write.
payments.py:64 RET001 error: The dispute helper returns a fresh UUID for each POST attempt.
  Fix: Generate one key per operation before retrying and pass it to the write.
provider.py:8 RET001 error: Each sweep passes a new UUID to the bank adapter as the transfer header.
  Fix: Generate one key per operation before retrying and pass it to the write.
5 errors, 0 warnings; exit 1
```
