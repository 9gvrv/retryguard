# RetryGuard

RetryGuard is a Chainguard Check for Python teams using Tenacity. It flags
retries that can duplicate a write, multiply attempts across services, or
continue indefinitely.

## What it does

On each pull request, RetryGuard reads the target's Python files, resolves
imports and follows calls across modules. Each error includes the file, line,
evidence and a suggested fix. For example, in the
[notification service](examples/notification_service/service.py#L18-L21):

```text
service.py:21: error RET002 Nested retry amplification
  Evidence: service.welcome → mail.deliver. The outer policy retries inner failures. Up to 3 × 4 = 12 inner attempts.
  Fix: Keep retry ownership at one layer.
```

| Rule | Evidence | Fix |
| --- | --- | --- |
| RET001 | A new `uuid.uuid4()` supplies the `Idempotency-Key` header of a retried Requests or HTTPX write. | Generate one key per logical operation and pass it into the retry boundary. |
| RET002 | Two retry policies can repeat the same failure along a resolved call path. | Keep retries at one layer. Multiply attempt limits only when both are known. |
| RET003 | A repeatable policy omits `stop` or uses `stop_never`. A wait only controls the delay. | Set `stop_after_attempt(n)` or `stop_after_delay(seconds)`. |

On GitHub, open the **Checks** tab and select the failed check to read the
report. To gate merges, require the **Chainguard Checks (presubmit)** summary.
Passing individual checks may appear only in the summary.

## How to add it

1. [Enable Chainguard Checks](https://www.chainguard.dev/docs/chainguard/checks/getting-started/)
   for the GitHub repository. Install `chainctl` for local validation.
2. Copy **[`checks/retryguard.yaml`](checks/retryguard.yaml)** into the target:
   - New configuration: save it as `.chainguard/ci.yaml`.
   - Existing `.chainguard/ci.yaml`: add it alongside as `.chainguard/retryguard.yaml`.
   - Existing `.chainguard/ci/` directory: add the `retryguard` entry under
     `checks` in a workflow whose environment includes `python-3.13`. Keep
     the existing directory layout.
3. From the target repository root, validate the configuration and inspect the
   resolved command, then open a pull request with the change:

   ```sh
   chainctl checks validate .
   chainctl checks explain .
   ```

These commands work offline. They do not run a VM or verify Git access.
The reusable Check scans `.` on every presubmit. This project's own
[`.chainguard/ci.yaml`](.chainguard/ci.yaml) scans `src/retryguard` using the
code in the pull request, keeping deliberately unsafe examples out of its gate.

## What to change

The reusable Check needs only Python 3.13. Reserve `build/retryguard` for its
[Git input](https://www.chainguard.dev/docs/chainguard/checks/variations-services-caches/#check-out-another-repository).
It pins the evaluated scanner commit by full SHA. To upgrade, review the new
revision and change `inputs[].git.ref`. Keep the input under an excluded build
directory and update `PYTHONPATH` if you move it. No package publishing, target
dependency installation, credentials or API keys are required.

### Reproduce a finding locally

From the target checkout, with Python 3.13 and Git available:

```sh
scanner=$(mktemp -d)
git clone https://github.com/9gvrv/retryguard.git "$scanner"
git -C "$scanner" checkout --detach 5f2f1fe0bf1b4ab968a1c32c848c3643c7a9c110
PYTHONPATH="$scanner/src" python3.13 -B -P -S -m retryguard scan .
```

Use the SHA from your Check if you have upgraded it. The Python flags disable
bytecode writes, automatic insertion of the current directory into the import
path, and startup processing of site packages. The installed entry point
`retryguard scan .` invokes the same CLI.

| CLI exit | Meaning |
| --- | --- |
| `0` | Complete scan, no blocking findings. Warnings alone also return `0`. |
| `1` | At least one blocking finding. |
| `2` | Invalid invocation or incomplete scan, including syntax and read errors. |

The Check runs the command directly, preserving the scanner's status. An
incomplete scan takes precedence over findings.

## What it can reach

**None from the check VM.** Chainguard fetches the pinned public
`https://github.com/9gvrv/retryguard` input outside the VM. The scanner uses
Python's standard library, reads source as syntax trees and never imports or
executes the target application. No target HTTP calls are sent.

## My best save

The [order processing example](examples/order_processing/README.md) shows a
failure that spans four modules. A worker retries without a stop, a helper
creates a fresh booking reference, and the carrier adapter retries the POST.
If the carrier accepts a booking but its acknowledgement is lost, a new key
can turn the next attempt into a second booking.

Compare [`dispatch` and `rebook`](examples/order_processing/orders.py).
`rebook` passes a saved operation key and leaves retries with the bounded
carrier adapter. This is a reproducible example; a live pull-request result
has yet to be verified.

## How I built it

I used OpenCode to build the scanner in stages, starting from the rule
contracts in [AGENTS.md](AGENTS.md). The analyzer builds an in-memory index
for each scan. It follows qualified function calls and simple assignments,
then applies the three rules to the resulting evidence.

### Development and demo

From the RetryGuard checkout, use `uv` and Python 3.12 or newer:

```sh
uv sync --locked
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy .
uv run retryguard scan src/retryguard
uv run python evaluation/score.py
```

The two offline configuration tests require `chainctl`. To see the rules in
action, run each demo independently. Both deliberately exit `1`:

```sh
uv run retryguard scan examples/order_processing
uv run retryguard scan examples/payment_service
```

Expect six errors across all three rules in order processing and five RET001
errors in payments. See the [demo walkthrough and evaluation](evaluation/README.md)
for exact counts, held-out results and known misses.

### Limits

The scan skips generated build output, virtual environments, caches, VCS
metadata and symlinks. It uses the running Python interpreter's grammar.
Recognition is limited to statically resolved Tenacity decorators, ordinary
functions and supported module-level Requests and HTTPX calls. Dynamic
dispatch, client instances, custom wrappers, manual retry loops, conditional
paths and recursive retry chains can hide risks. Unknown behavior is left
unclassified. A clean scan means no supported violation was established.
