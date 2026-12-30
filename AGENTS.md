# RetryGuard

RetryGuard is a reusable Chainguard Check for Python pull requests. It uses static analysis to identify retry policies that can duplicate side effects, multiply attempts, or run indefinitely. A developer should be able to reproduce a CI finding locally.

## MVP scope

- Scan the full target repository on every run, including the first. Build indexes in memory and discard them on exit. A change in one module can affect a caller in another.
- Start with Tenacity retry decorators, Requests and HTTPX calls, simple assignments, and statically resolvable Python functions across files.
- Read source with `pathlib` and parse it with `ast`. Never import or execute the target project, install its dependencies, or send HTTP requests.
- Defer diff-only scans, persistent caches, databases, hosted services, LLM analysis, PyPI publishing, and full control-flow analysis.

## Detection philosophy

RetryGuard prioritizes precision over recall for CI-blocking
findings while actively working to minimize false negatives.

Developer trust is a core product requirement.

### Confidence and reporting

- High confidence: Report an error and fail CI when sufficient
  static evidence establishes the unsafe pattern.
- Medium confidence: Report an actionable, non-blocking warning
  when concrete evidence suggests a potential issue.
- Insufficient evidence: Skip the finding. Do not classify
  unresolved behavior as safe or unsafe.

Determine confidence through explicit evidence-based conditions.
Do not introduce arbitrary confidence scores.

### Analysis principles

- Never assume that unresolved function calls are unsafe.
- Never infer behavior solely from identifier names.
- Distinguish known-safe, known-unsafe and unknown states.
- Preserve uncertainty throughout the analysis pipeline.
- Every blocking finding must explain the evidence that
  established the violation.
- Avoid noisy warnings that provide no actionable information.
- Document unsupported patterns and analysis limitations.
- Treat scanner failures separately from unresolved code behavior.

### Evaluation and regression testing

- Maintain labelled fixtures containing unsafe, safe and
  ambiguous examples for every rule.
- Include realistic edge cases and cross-module examples.
- Track precision and recall independently for each rule.
- Measure blocking findings separately from advisory findings.
- Record known false negatives and unsupported unsafe cases.
- Add regression tests for discovered false positives and
  false negatives.
- Do not improve precision by silently removing supported
  detection capabilities.
- Do not improve recall by introducing speculative blocking
  findings.
- Review changes to both precision and recall whenever
  detection logic changes.

## Repository layout

Keep application code outside `.chainguard/`. Follow existing repository conventions where names differ. Create modules only when the implementation needs them.

| Path                                   | Responsibility                                                                                                                |
| -------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `.chainguard/ci.yaml`                  | Configure the Check and invoke the same CLI used locally. Verify the filename and schema against the generated configuration. |
| `src/retryguard/cli.py`, `__main__.py` | Parse arguments with `argparse`, invoke the analyzer, and return the process status.                                          |
| `src/retryguard/analyzer.py`           | Coordinate discovery, indexing, analysis, and rule execution.                                                                 |
| `src/retryguard/models.py`             | Define shared dataclasses for source locations, retry policies, and findings.                                                 |
| `src/retryguard/analysis/`             | Resolve imports and names in `symbols.py`, call edges in `call_graph.py`, and simple value origins in `data_flow.py`.         |
| `src/retryguard/rules/`                | Keep one rule per module in `unstable_key.py`, `nested_retry.py`, and `unbounded_retry.py`.                                   |
| `src/retryguard/reporter.py`           | Format findings and the final summary.                                                                                        |
| `tests/`, `tests/fixtures/`            | Keep rule tests, integration tests, and small source samples here.                                                            |
| `examples/payment_service/`            | Demonstrate cross-file behavior with `orders.py` and `payments.py`.                                                           |

## Analysis pipeline

1. Discover Python files in stable path order. Skip virtual environments, VCS metadata, caches, and build output. Keep deliberately unsafe demo inputs out of the project's own clean CI scan while allowing explicit fixture scans.
2. Parse each file once. Index module-qualified functions, decorators, imports, aliases, and call sites before resolving cross-file calls.
3. Identify retry boundaries and their stop conditions. Distinguish a known default from an expression the analyzer cannot resolve.
4. Trace relevant calls and assignments from each retry boundary. Guard against cycles. Never connect functions solely because they share a short name.
5. Run rules over shared facts. Return structured findings from rules and leave printing and exit codes to the CLI layer.

## Rule contracts

### RET001 — Unstable idempotency key

Flag a fresh value such as `str(uuid.uuid4())` generated on each attempt and used as the `Idempotency-Key` header of a retried write. Trace simple assignments from the generator to the header. Recommend generating the key once per logical operation and passing it into the retried function.

Test that a key passed in by the caller stays clean. An unrelated UUID used for logging is insufficient evidence. A missing header alone does not establish RET001.

### RET002 — Nested retry amplification

Flag a retried function calling another retried function when both policies can repeat the same failing operation. Show the call path. If the outer policy allows three attempts and the inner one allows four, report up to twelve inner attempts. Only give a numeric bound when the policies support it.

Test a cross-module call and a single retry boundary. Two independently retried functions called in sequence do not establish nesting. Recommend assigning retry ownership to one layer.

### RET003 — Unbounded retries

Flag a known Tenacity policy with no stopping condition, including bare `@retry` or explicit `stop_never`. A wait policy controls the delay between attempts. It does not limit the number of attempts.

Test a finite attempt limit, a finite time limit, and an unresolved custom stop expression. Keep the unresolved case out of blocking findings. Recommend a finite attempt or time budget.

## Reporting and CI

- Include relative path, line, rule ID, severity, evidence, and a suggested fix. Sort by path, line, and rule ID. Deduplicate repeated findings.
- Fail the Check on high-confidence errors. Keep uncertain findings advisory. Never report an incomplete scan as a clean pass.
- Unless the CLI already defines a different contract, use exit code `0` for clean or warnings only, `1` for blocking findings, and `2` for invocation or scan failures. Surface unreadable files and syntax errors with their paths.
- Keep `chainctl` separate from the scanner. Use it for Chainguard setup, configuration validation, and remote runs or logs. Preserve the scanner's exit status in CI.

## Development and verification

Use `uv` with `pyproject.toml` and `uv.lock`. Prefer the standard library for runtime code. Use pytest and Ruff for development. Once the package and CLI entry point are configured, run from the repository root.

```sh
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run retryguard scan src/retryguard
uv run retryguard scan examples/payment_service
```

For a target checkout, run `retryguard scan .` with the scanner installed. The demo may intentionally return a failing status. Verify the exact rule IDs and locations against its expected findings.

For each rule change, add a triggering case and a similar safe case. Assert the CLI status and stable output in integration tests. Report which checks ran, which were skipped, and any remaining analysis limitations. Distinguish local verification from a successful remote Chainguard run.
