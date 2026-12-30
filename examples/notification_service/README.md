# Notification Service

Account and billing workers send templated email and asynchronous mobile alerts through separate vendors.

## Modules

- `mail.py` — Transactional mail and delivery status queries.
- `service.py` — Notification workflows invoked by account and billing workers.
- `sms.py` — SMS gateway operations for mobile alerts.

## Retry ownership and call paths

The mail adapter re-raises exhausted failures. `welcome`, `renewal` and `fraud_alert` share it; let the adapter own retries or move them entirely to each worker. The status lookup has its own budget. `verify → sms.send_code → sms.deliver` separates status errors from timeouts. NOT_005 lists sibling calls in execution order. NOT_009 needs a decision on mixed failures.

## Scenario guide

Read each row from its entry point. The [labels](expected.json) include source locations and analysis requirements. See the [dataset guide](../README.md) for classification and counting conventions.

### Expected findings

| ID | Scenario and entry point | Expected result | Evidence and guidance |
| --- | --- | --- | --- |
| NOT_001 | Support timeline<br>`mail.delivery_summary` | RET002 mail.py:24 | mail.delivery_summary → mail.status propagates failures: 3 × 2 = 6 event requests. |
| NOT_002 | Onboarding mail<br>`service.welcome` | RET002 service.py:21 | service.welcome → mail.deliver retries the same vendor failure up to 3 × 4 = 12 times. |
| NOT_003 | Renewal templates<br>`service.renewal` | RET002 service.py:33 | service.renewal → service.render_notice → mail.deliver propagates failures for up to 2 × 4 = 8 sends. |
| NOT_004 | Fraud alert deadline<br>`service.fraud_alert` | RET002 service.py:39 | service.fraud_alert → mail.deliver can repeat vendor failures. A 15-second budget supplies no attempt count. |

### Expected clean cases

| ID | Scenario and entry point | Expected result | Evidence and guidance |
| --- | --- | --- | --- |
| NOT_005 | Sequential audit and confirmation<br>`service.audit_login` | no_finding | Both calls are siblings in an undecorated worker. Failure of the second cannot replay the first. |
| NOT_006 | Mobile shipping notice<br>`service.shipping_text` | no_finding | Only the worker retries. The same-named mail.deliver belongs to a different module. |
| NOT_007 | Optional digest<br>`service.optional_digest` | no_finding | Every ordinary mail failure becomes False. The outer default predicate only retries exceptions. |
| NOT_008 | Operator resend<br>`service.resend` | no_finding | The outer budget permits one call, so only the mail layer can repeat. |
| NOT_010 | Invitation wrapper<br>`service.invite` | no_finding | The invitation wrapper delegates all retry decisions to the mail vendor adapter. |

### Ambiguous and partial cases

| ID | Scenario and entry point | Expected result | Evidence and guidance |
| --- | --- | --- | --- |
| NOT_009 | Separate mobile error classes<br>`service.verify` | unknown | Timeouts bypass the outer status predicate. Status errors bypass the inner timeout predicate. A timeout followed by a status error can still restart the send. Review: Decide whether mixed failures count as the same failing operation before asserting amplification. |
| NOT_011 | Merchant suppression policy<br>`service.send_receipt` | unknown | The merchant callback determines whether an exhausted send is re-raised. Review: Inspect the suppression policy before claiming propagation or a product. |

### Unsupported cases

None.

## Illustrative expected CLI report

Projection for `retryguard scan examples/notification_service` from the repository root. This is expected output, never captured analyzer output. Paths are relative to the scan root.

```text
mail.py:24 RET002 error: mail.delivery_summary → mail.status propagates failures: 3 × 2 = 6 event requests.
  Fix: Keep retries at one layer and remove the other retry policy.
service.py:21 RET002 error: service.welcome → mail.deliver retries the same vendor failure up to 3 × 4 = 12 times.
  Fix: Keep retries at one layer and remove the other retry policy.
service.py:33 RET002 error: service.renewal → service.render_notice → mail.deliver propagates failures for up to 2 × 4 = 8 sends.
  Fix: Keep retries at one layer and remove the other retry policy.
service.py:39 RET002 error: service.fraud_alert → mail.deliver can repeat vendor failures. A 15-second budget supplies no attempt count.
  Fix: Keep retries at one layer and remove the other retry policy.
4 errors, 0 warnings; exit 1
```
