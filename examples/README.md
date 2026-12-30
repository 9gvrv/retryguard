# RetryGuard example applications

These are **static scan targets**. Read or parse the source without importing it.
The services use fictional `.example` hosts. Some retries never stop, and one
extension is deliberately absent. No installation, running worker, database or
network connection is needed. Treat each directory as an independent package
root for resolving relative imports; module names in labels are local to that
application.

For a manual comparison, choose one directory, for example
`retryguard scan examples/order_processing`, and compare with its README and
`expected.json`. All reports are projections from the rule contracts. Their
wording is illustrative. No analyzer output was used as ground truth.

## Development and held-out evaluation

Use only applications with `split: "development"` in [manifest.json](manifest.json)
for implementation, tuning and demos. Scan those five directories separately;
scanning the entire `examples/` tree would include the held-out application.

Reserve `held_out/` (7 scenarios) for evaluation after freezing the rules.
Record predictions before consulting its README or labels. The answers are
versioned alongside the source, so this is a procedural holdout. Once results
influence tuning, retire those cases to regression coverage and reserve fresh
ones for the next evaluation.

| Development application | Scenarios | Expected errors | Start here |
| --- | ---: | ---: | --- |
| [Payment service](payment_service/README.md) | 11 | 5 | Follow a UUID into a bank transfer, then compare a capture. |
| [Notification service](notification_service/README.md) | 11 | 4 | Compare retry propagation, suppression and sequential calls. |
| [Inventory service](inventory_service/README.md) | 12 | 6 | Resolve defaults, waits, aliases and stop budgets. |
| [Order processing](order_processing/README.md) | 5 | 6 | Demonstrate three findings on one dispatch and a 24-attempt lookup. |
| [Edge cases](edge_cases/README.md) | 16 | 0 | Investigate limits of inference and known misses. |

## Reading the labels

[manifest.json](manifest.json) indexes the six label files. Each scenario has
an ID, a business description, the observed behavior in `reasoning`, and four
separate judgments:

1. `ground_truth` concerns the behavior under the named rules. `violation`
   includes known retry bugs even outside Tenacity. `no_violation` only covers
   the stated contract and assumptions. `indeterminate` preserves missing
   runtime evidence or an unresolved interpretation.
2. `scope` describes whether the MVP can establish the result: `supported`,
   `partial` (recognizable pieces with missing semantics), or `unsupported`.
   A supported negative may require skipping a candidate when evidence is
   insufficient, even if proving safety would need deeper analysis.
3. `expected_action` is the MVP expectation. `error` requires every listed
   finding. `no_finding` includes deliberate exclusions. `unknown` means
   withhold a diagnostic and retain the uncertainty for review. It is not
   a CLI severity. No case here has a contractually clear advisory threshold,
   so the projections contain no `warning` findings.
4. `requires_human_review` points to the question in `expected_unknowns`.
   These rows must not be counted as confirmed clean predictions.

`category` groups examples for selection. Combined and unsupported examples
have their own categories. For example, EDGE_013–015 are unsupported known
violations, while EDGE_016 is unsupported and bounded. EDGE_002 assumes a
serialized worker and an intact cache. EDGE_004 and EDGE_008 contain real
amplification on particular inputs; reporting for conditional calls and
recursive self-edges needs review.

## Source and counting conventions

- Paths are relative to the application. Lines are one-based. `entrypoint`
  and `locations` identify function definitions. `retry_boundaries` point to
  decorators, manual loops or the factory's wrapping statement. RET001 points
  to the HTTP write, RET002 to the outer function's first call along the
  nested path, and RET003 to the decorator.
- `call_path` follows local functions. `call_sites` records the actual edges.
  Separate `sibling_paths` avoid implying nesting. `key_source_path` records
  an allocation branch, `data_flow` follows values into external calls, and
  `wrapped_function` identifies a deferred factory target.
- Apply `must_not_report` **only to the given entry point, locations and call
  context**. ORD_001 and ORD_005 share a POST. A full scan should report it
  once for dispatch; rebooking provides no evidence for that finding.
- A retry limit counts the initial attempt. A `null` maximum gives no numeric
  upper bound; consult `limit` to distinguish time, unknown and unbounded
  policies. No amplification count is assigned to clean or unresolved paths.
  EDGE_004 gives a conditional bound only for the enabled branch.
- Count one RET002 finding per adjacent pair of retry boundaries with
  repeatable failures, including intervening plain helpers. Each finding's
  `max_attempts` covers that pair. `amplified_path_max_attempts` covers the
  whole chain. ORD_002 has two findings and a path maximum of 24; the pair
  bounds share the middle policy and must not be multiplied together.
- `by_rule.scenarios` counts membership in `rules_evaluated`, including clean
  and unresolved cases. A scenario can exercise several rules. Finding counts
  count individual diagnostics. The 62 scenarios include 21 with expected
  errors, yielding 24 findings. Report the two splits separately. Review unsupported misses separately from
  supported precision and recall, and keep advisories separate from errors.

## Suggested development sequence

Use `required_analysis` to select cases as capabilities become available.
The list describes the analysis needed to explain a case; advanced capabilities
are not commitments to expand the MVP.

| Phase | Examples | Check |
| --- | --- | --- |
| Parsing and decorators | INV_001–005 | Bare, called, aliased and async decorators |
| Symbols and policies | INV_006–012, NOT_006 | Local and imported limits, matching names, unresolved modes |
| Local value tracking | PAY_001–002, PAY_007–009 | Header provenance versus logs and traces |
| Cross-file calls and arguments | PAY_003–006, NOT_001–005 | Return values, aliases, forwarding, sibling calls |
| Exception handling | NOT_007–011, EDGE_004–008 | Suppression, one attempt, disjoint predicates, recursion |
| Integration and reporting | ORD_001–005 | Shared writes, deduplication, multiple diagnostics and bounds |
| Scope checks | EDGE_009–016 | Unknown policies, runtime wrapping, loops and other libraries |
