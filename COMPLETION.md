# AI Benchmark Lab — current qualification report

**Status: engineering preview, not fully hardware-qualified.** Main is the authoritative development source. See VERSION for application version and CHANGELOG.md for changes. The original 0.2.0 qualification report is preserved in the GitHub repository at release/qualification-0.2.0.md.

## Last confirmed baseline

Commit 830e2f98d6d4bb815afd12293b2e6dad441837d0: https://github.com/kayock/AI-Benchmark-Lab-by-Kayock/actions/runs/46182214567

- All nine CI jobs passed: four backend matrix jobs, four installer/startup matrix jobs, and Chromium.
- Linux Python 3.10 and 3.12: 130 backend tests each.
- Chromium: 3 tests passed.

These are historical results for the named commit, not a claim about untested subsequent commits. Fixture inference is not real model inference.

## Delivered scope

- Hardware discovery and conservative independent-device memory estimates; bounded GGUF and catalog inspection, pinned verified downloads and partial recovery.
- Deterministic quality suite, restricted expression execution, safe tool round trips, streamed runtime telemetry, queue transitions and persistent results.
- Backend preflight, exact model IDs, runtime readback, equivalent-condition cohorts and evidence-gated efficiency metrics.
- Explicit loopback managed llama.cpp child with startup verification and owned process cleanup. Fresh/resident experiment history; cancellation is cooperative.
- Paginated results, complete exports, local diagnostics and browser smoke automation.

## Remaining acceptance criteria

- Real inference on actual Ollama, LM Studio and llama.cpp versions; hardware telemetry and independent multi-GPU allocation checks.
- Real managed child startup, fresh/resident timing, cancellation and cleanup on target systems; OS file cache is uncontrolled and requested GPU offload is not proof of placement.
- Live catalog/download qualification, broader browser scenarios, package installation verification for the new source archive, dependency pin verification and full security review.
- A byte-level comparison against the separate historical 0.7.0 ZIP has not been completed. Do not label this GitHub release as a verified merge of that archive.

No benchmark data, credentials, drivers or user machine configurations are included or changed by the source-code development.
