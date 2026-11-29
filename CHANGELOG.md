# Changelog

## 0.8.7 — seventh-audit performance and reliability

- Reduce chunked parsing, cancellation status checks, idle queue scans, redundant hardware probes and repeated task setup; retain the latency-safe non-chunked fallback.
- Require exact per-turn model identity and completion evidence; tighten answer-key scoring and restricted interpreters, with distinct measurement/scoring revisions and historical cohort isolation.
- Improve queue indexes, snapshot consistency, bounded ranking and export processing, atomic local catalog publication, shared filesystem identity verification and download collision validation.
- Validate capacity estimates and shard metadata; consolidate strict JSON and digest validation.
- Split browser assets, coordinate catalog requests and preserve discovery results and custom optimization inputs.
- Require exact runtime wheel locks on qualified Linux/Windows Python 3.10/3.12 combinations, verify installed inventory and hashes, audit vulnerabilities, and test disposable historical database migration and backup restoration.
- Include reproducible synthetic reporting and streaming performance evidence; do not generalize it to physical inference.
- Pre-release baseline ed07164 passed all twelve CI jobs (46263605092), with 600 backend tests and nine browser tests in the accumulated suite. Release commit requires its own full qualification.
- Preserve historical records, prior release assets, configured context limits and inference timeouts. Live runtime and physical hardware qualification remain outstanding.


## 0.8.6 — sixth-audit integrity

- Connect production GPU discovery to PCI reconciliation and validate portable fixtures.
- Commit validated generic backend inventories atomically; reserve backends during scans, isolate local measurement collection, and reject conflicting repeated-job evidence.
- Validate generic runtime controls, strict context readback, streaming event shapes and single-choice identity; scope experiment cleanup to owned managed generations.
- Validate residency metadata, GGUF scalar and array encodings, canonical booleans and finite metadata values; reject invalid explicit KV architecture dimensions.
- Revalidate interrupted download publication before unlinking; validate application lock identity before acquisition and initialization.
- Reject unsafe and colliding cross-platform archive paths while retaining committed-source manifests and checksums.
- Pre-release commit 6011523 passed all eleven CI jobs (46210909330): 383 backend tests on each of four Windows/Linux Python environments, five Chromium tests, and package/installer qualification. Release commit requires its own CI.
- Preserve existing release assets, records, context settings and configured inference timeouts. Live inference and physical hardware qualification remain outstanding.

## 0.8.5 — fifth-audit reliability

- Bound discovery and metadata collection, reconcile complete local scans, and validate registry JSON.
- Reject nonfinite new records; strengthen runtime lifecycle and verified shard publication checks.
- Require quantitative cache evidence, refine hardware identity, validate recommendation inputs, expand CSV evidence, and aggregate comparable repeated jobs.
- Match Linux NVIDIA devices by PCI identity and isolate inference sampling from setup/postflight.
- Strengthen residency completion/digest verification and malformed JSON scoring.
- Harden API inputs, aggregate queue size, endpoint consistency, and browser context approval; expose seeded ordering.
- Pre-release baseline 0626d6c passed all eleven CI jobs (46206124069), with 300 backend tests and five browser tests. Release commit requires independent qualification.
- Preserve prior releases, historical records, inference context and timeout settings. Live hardware and backend qualification remain outstanding.

## 0.8.4 — measurement integrity

- Validate numeric inference telemetry and completion states; join cancelled hardware samplers; parse pull events strictly.
- Bind ranking records to original queued tasks, capture pre-inference model catalog evidence, and require valid unchanged Ollama model digests.
- Bound metadata collection using existing request budgets; unify legacy HF discovery with revision-pinned transport.
- Record cache fractions, observed visible-character throughput, optional CPU/NVIDIA frequency, power-limit and thermal samples, and runtime build/version evidence.
- Record execution order and support deterministic per-trial case permutations through the queue API.
- Preserve historical records, existing context and timeout settings, and earlier releases. LM Studio-specific repairs excluded by request.
- Pre-release baseline affdaa6, CI 46200861374, passed all eleven jobs; Ubuntu 3.12 reported 273 backend tests. Release commit requires separate full CI qualification.

## 0.8.3 — third-audit remediation

- Close SQLite connections explicitly, serialize revision-bound catalog updates, preserve verified metadata and download evidence, and reject stale concurrent updates.
- Harden partial-file opening and publication identity checks; use consistent native Windows file identity for model hashing and partial downloads.
- Bound backend and Hugging Face metadata JSON responses, restrict metadata redirects, reject duplicate keys and nonfinite numbers, validate immutable catalog revisions.
- Improve GPU discovery resilience and conservatively exclude ambiguous shared-memory capacity; validate GGUF scalar and architecture metadata.
- Match active managed-model recommendations by verified content hash, digest scheme, exact runtime model and endpoint.
- Require explicit Ollama pull success, bounded events, terminal error reporting and frontend validation.
- Add regression tests across Windows and Linux. Pre-release baseline 1fae28f passed all eleven CI jobs (46196614652); the release commit must pass its own workflow.
- Live inference, physical hardware and exhaustive historical parity remain unqualified.

## 0.8.2 — second audit remediation

- Protect managed loopback transport and streaming event size, timing and terminal handling; preserve ordinary legacy Ollama compatibility.
- Verify LM Studio instance and model-key ownership before cleanup; serialize experiment endpoint selection with backend reservation.
- Require complete trial coverage and cache evidence for qualified comparisons; isolate optimization cohorts and report successful agent/tool latency.
- Use stable model IDs in dashboard actions, reject stale responses, serialize polling and export full history.
- Persist managed child PID and creation time; detect abandoned or unverifiable processes without adopting or terminating them.
- Bound managed logs to 16 MiB; validate file descriptors before truncation; hash all managed GGUF shards and recheck file identity.
- Isolate incomplete hardware samples and preserve conservative ranking evidence. External backends lacking trustworthy identity or cache evidence remain observational or unqualified.
- Pre-release baseline 1f1394c passed the complete workflow (46194107216). The release commit must independently pass all tests, installers, browser and package checks before publication. Live backend and physical hardware qualification remain outstanding.

## 0.8.1 — audit-hardened engineering preview

- Reject backend redirects; bypass environment proxies for managed loopback; verify listener ownership repeatedly and protect managed logs from linked destinations.
- Apply trusted redirect handling to GGUF prefix inspection.
- Coordinate destructive model operations, endpoint edits, queue submission and residency experiments.
- Enforce bounded tool calls, exact reported model identity, finite JSON and stream termination.
- Recover verified interrupted hardlink publication and detect stale launcher identities.
- Separate qualified built-in benchmark rankings from observational comparisons; require digest and known cache evidence, report agent latency and use unique-case accuracy for recommendations.
- Add targeted regressions. Live backend, physical hardware, exhaustive historical test parity and comprehensive security qualification remain outstanding.

## 0.8.0 — unified engineering preview

- Preserves the independently improved GitHub implementation while integrating selected historical 0.7.0 capabilities.
- Adds exact public Ollama registry metadata lookup, deterministic text-agent tool workflows and bounded function synthesis with hidden tests.
- Adds persistent download history, interrupted transfer recovery and cooperative launch-generation-scoped stop scripts on Windows and Linux.
- Adds Ollama, LM Studio and llama.cpp router residency experiments, with explicit authorization and evidence-gated measurements; preserves managed llama.cpp experiments.
- Adds atomic failed-run archival, streamed identity rejection and older Ollama inventory fallback regression coverage.
- Packages committed Git blobs with a source revision and individual file SHA-256 manifest, alongside the ZIP checksum.
- Qualifies the preceding development baseline with 169 backend tests on Linux Python 3.10 and 3.12, three Chromium tests and ten successful CI jobs. The release commit has its own CI run.
- Live model/backend qualification, complete historical test equivalence and independent hardware validation remain outstanding.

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
