---
name: retryguard-analysis
description: Guidelines for implementing and testing
  RetryGuard's static code analysis and detection rules.
---

# Analysis guidelines

- Prefer deterministic analysis wherever possible.
- Never execute the source code being analyzed.
- Keep detection rules independent and testable.
- Separate detection logic from report generation.
- Include file paths and line numbers in findings.
- Avoid claiming certainty when evidence is insufficient.
- Handle malformed and unsupported source files gracefully.
- Test true positives, false positives and edge cases.
- Keep analysis stateless.
- Do not introduce caching or incremental analysis for the MVP.
- Avoid unnecessary dependencies and abstractions.
