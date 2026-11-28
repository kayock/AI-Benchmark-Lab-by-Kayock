## 0.2.3 — audit remediation baseline

- Reconciled public Ollama registry discovery from the recovered 0.7.0 archive, with bounded responses and stricter integrity checks.

- Read-only backend model/context inspection and URL normalization.
- Queue and download worker shutdown ownership; failed LM Studio load cleanup.
- Whole-layer hybrid memory estimates; independent GPU allocations.
- Stream identity and truncated tool request protection.
- Download reset, paginated history, full export, local diagnostics.
- Evidence-gated host RAM and parameter efficiency metrics.
- Single version source. Historical measurements retain their original revision.
- Managed loopback llama.cpp child and fresh/resident experiments, with ownership checks and cooperative cancellation.
- Centralized quantization hints, version-specific dependency constraints and Chromium smoke coverage.
- Installer synchronization and current qualification documentation.
- Physical inference qualification and byte-level archive reconciliation remain pending.

# Changelog

## 0.2.2

- Aggregate tool-interaction telemetry across inference turns; preserve per-turn evidence and validate token limits per turn.
- Reject mixed measurement revisions in comparison cohorts; report unique-case accuracy, repeatability and speed dispersion.
- Add regression tests for these changes. Live backend validation remains outstanding.

## 0.2.1

- Type-sensitive JSON scoring, duplicate-key and nonfinite rejection.
- Recommendations require completed comparable cohorts and matching backend digests, not isolated scores.
- Failed jobs are retryable; retain failed attempts and reject endpoint changes during queued runs.
- Restrict credential environment references; reconcile installed inventory after successful scans and deletions.
- Check streaming elapsed deadlines and bound accumulated response text; configure local port with LAB_PORT.
- 38 tests passed; live models and hardware remain unverified.

## 0.2.0

- Upgraded the supplied 0.1.0 source in place; retained the original SQLite table, app architecture, install/start scripts and original tests.
- Added deterministic workload rankings, explicit source capability tags, matching local case evidence and architecture-derived KV estimates with CPU/GPU placement.
- Added HF shard grouping, pinned revision links, optional bounded GGUF metadata extraction, Ollama architecture metadata and LM Studio native model inventory.
- Added LM Studio native SSE statistics and load/readback controls; llama.cpp timing, model/router loading and context readback; Ollama pre/post context checks.
- Added 215 deterministic objective cases across twelve categories and three nominal difficulty levels; actual allowlisted tool round trips.
- Added verified optimization matrix queuing, complete-coverage comparison cohorts, category and configuration charts, CSV evidence export and status labels.
- Added single-worker transition locking, exclusive data-directory lock, epoch-based pause/resume/cancellation, interrupted-attempt records and restart recovery.
- Added 27 new automated tests; all 33 pass in the release environment. The six original tests are unchanged.
- No credentials, external AI service, driver changes, downloaded models or simulated production records added.

## 0.1.0

Original initial engineering preview, retained as the development baseline. See the prior distribution for its release notes.
