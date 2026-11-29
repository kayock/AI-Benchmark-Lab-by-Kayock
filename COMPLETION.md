# AI Benchmark Lab 0.8.7 — qualification report

**Engineering preview; not fully hardware-qualified.** GitHub main is authoritative. The version number distinguishes this integrated development release from historical archive 0.7.0. Historical feature adaptations are not a byte-for-byte merge.

## Confirmed preceding baseline

Published 0.8.0 commit 801d0b6189c28865b566ec9404027c96696b886e
https://github.com/kayock/AI-Benchmark-Lab-by-Kayock/actions/runs/46188568038

- All eleven CI jobs successful: four Python regression matrix jobs (Windows and Ubuntu, 3.10/3.12), four installed startup/shutdown matrix jobs, Chromium, source package installation, and release publication.
- 169 backend tests passed on each Linux Python version, with one warning; three Chromium tests passed.
- Committed-source package contained 58 files, including source manifest, and passed integrity, installation, startup and cooperative shutdown checks.
- These are results for the named preceding commit; consult the release commit's own CI run for release qualification.

## Delivered engineering scope

- Independent hardware discovery, per-device memory estimates, model inventory and read-only backend preflight, exact runtime model IDs, bounded GGUF inspection, pinned HF downloads and public Ollama registry metadata.
- Deterministic benchmark suite, native tool execution, text-JSON agent workflows, restricted expression and function synthesis, streamed metrics and persistent results.
- Queue pause/resume/cancel, atomic failed-attempt archival, persistent download transfer history and recovery, model identity checks and evidence-gated rankings.
- Managed llama.cpp child process ownership; fresh/resident and backend-specific residency experiments with explicit load timing and limitations.
- Windows/Linux installation and cooperative shutdown, browser checks, paginated results, full exports, diagnostics, committed-source ZIP and checksums.

## Outstanding qualification

- Live inference against actual Ollama, LM Studio, llama.cpp and generic compatible runtimes, including real managed process startup and cancellation.
- Physical CPU/GPU telemetry and multi-GPU allocation verification; actual model loading and generation timing. OS and prompt caches and concurrent clients are not controlled.
- Live catalog/download compatibility, broader UI coverage, full security assessment and exact historical regression parity. The historical archive's feature groups were functionally adapted, not exhaustively proven equivalent.
- No physical model performance claims are made based on fixtures. No models, credentials or private user configuration are included.

## Release integrity

The package job creates the ZIP from committed blobs, verifies archive CRC and per-file SHA-256 values, and installs and runs the extracted source. The publish job requires every preceding CI job to succeed and publishes the same tested artifact. Release publication is a prerelease, not a production certification. No user machine or inference service is changed by publishing this source release.

## 0.8.1 audit remediation

The first two hardening commits passed all eleven workflow jobs: 2db926e (run 46189259217) and 0c3c4e9 (run 46189317520). The ranking hardening and final release commit have separate CI runs. The release job is gated on all test/install/package jobs. Observational results are not qualified rankings. Remaining limitations include uncontrolled external runtime clients and filesystem races, incomplete remote metadata validation, incomplete historical record coverage, and real runtime/hardware testing. No claim of exhaustive security or production qualification is made.

## 0.8.2 second audit qualification

Pre-release baseline 1f1394c219c85472f68797107e453e5b480e9a8d, workflow https://github.com/kayock/AI-Benchmark-Lab-by-Kayock/actions/runs/46194107216 : all 11 jobs successful. The release commit has a separate mandatory workflow. Automated fixtures do not establish live runtime behavior.

Repairs cover managed endpoint isolation, bounded streaming and terminal events, LM Studio ownership and queue cleanup, legacy Ollama compatibility, multi-turn cache evidence, complete trial coverage, optimization cohorts, stable dashboard selection and asynchronous refreshes, persistent process identity, bounded logs, GGUF content hashes and incomplete hardware sample isolation.

Known limitations: managed abandoned-process detection does not automatically terminate prior processes and cannot eliminate the brief crash window between process launch and persistence. File stamps do not prove immutability against a hostile local writer. Hashing warms the filesystem cache and is outside server startup timing. Remote or externally managed models lacking trustworthy content identity are not qualified rankings; some observations may only appear in history. Cancellation during blocked network reads remains subject to existing timeouts; browser pull cancellation does not guarantee backend termination. Real runtime interoperability, live catalog/download compatibility, exact historical archive parity, and independent hardware and security qualification remain open. No context limits, configured inference timeouts, credentials or user installations are changed.

## 0.8.3 third-audit qualification

Verified preceding development baseline: 1fae28f0fbf16452f686e8a773012e980cd66d23, https://github.com/kayock/AI-Benchmark-Lab-by-Kayock/actions/runs/46196614652. All eleven workflow jobs successful. The publication step on that baseline preserved the existing v0.8.2 release rather than replacing its assets. The v0.8.3 release commit independently runs the full matrix, browser, installer and package checks before publication.

Third-audit repairs cover SQLite lifetime and atomic catalog updates, bounded external metadata reads and trusted redirects, partial download descriptor and publication identity, Windows native file identity, defensive hardware and GGUF metadata handling, conservative shared-memory classification, active managed model recommendation identity, and explicit Ollama pull terminal outcomes. Existing download progress throttling was confirmed in source.

Limitations: local hostile filesystem writers can still race path operations; Windows native handle checks improve consistency but are not an exhaustive filesystem security boundary. Metadata byte limits do not establish a global wall-clock deadline for all remote operations. Shared-memory identification is heuristic, and unknown GPU capacity is not measured. Managed recommendation identity is limited to the active verified server; offline models do not inherit performance automatically. Browser disconnect does not guarantee backend pull termination. No actual model inference, physical GPU validation, exhaustive historical archive parity or comprehensive security certification is established by these CI fixtures. Source publication does not change any local installation, credentials, context limits or inference timeouts.

## 0.8.4 fourth-audit qualification

Pre-release baseline affdaa6fd5c1eb3b5fe36c651ca607b6e65c2961: https://github.com/kayock/AI-Benchmark-Lab-by-Kayock/actions/runs/46200861374 . All eleven jobs successful; verified Ubuntu Python 3.12 log reports 273 passed and one dependency deprecation warning. Release commit independently runs all four regression and installer environments, browser checks, package smoke checks and checksum-gated publication.

Fourth-audit repairs cover telemetry and completion validation, sampler cancellation, strict pull parsing, task-bound rankings, pre-inference identity and Ollama digests, bounded metadata collection, legacy discovery, cache fractions, observed character throughput, optional CPU and NVIDIA telemetry, runtime build evidence and reproducible ordering. LM Studio-specific changes were expressly excluded. Existing release tags/assets are preserved.

Limitations: no physical GPU or live inference certification; optional driver measurements are incomplete, sampling can miss transients, AMD/Intel equivalent clocks/throttling are unavailable, and observed character throughput is not independent token throughput. Runtime versions and cache fractions may be unknown. API-only seeded ordering does not randomize target order or control other clients, ambient load or thermals. Metadata checkpoints cannot interrupt a blocked read. The previous audit's filesystem, remote-runtime and historical-parity limitations remain applicable. No local installation, credential, context limit or configured inference timeout was changed.

## 0.8.5 fifth-audit qualification

Pre-release development commit 0626d6ce54162fec1914d818a185cf1b9f363323, https://github.com/kayock/AI-Benchmark-Lab-by-Kayock/actions/runs/46206124069 . All eleven jobs successful; 300 backend tests and five Chromium tests. Release commit independently requires full CI and checksum-gated publication.

The finite fifth audit addressed model discovery and metadata, database serialization, managed lifecycle, download publication identity, cache qualification and comparison cohorts, recommendation inputs and repeated-job aggregation, Linux PCI GPU discovery, sampling phase boundaries, residency evidence, scoring, API validation and dashboard controls. Startup/shutdown and packaging scripts were inspected. Earlier release tags and assets remain unchanged. The release uses the existing SQLite schema and retains historical records.

Remaining limitations: physical hardware and live inference have not been qualified; sampling overhead has not been measured and short requests may have no samples. Sampling measures whole-host activity, including scoring, not isolated model resource use. Windows NVIDIA reconciliation remains conservative; older drivers without PCI evidence may omit devices. Network checkpoints do not interrupt blocked socket reads. Local filesystem identity checks do not eliminate races with hostile writers. Legacy nonfinite stored records are not migrated. Unknown runtime builds, external clients, historical parity and live catalog compatibility remain limitations. Job-level aggregation is not pooled raw timing or a confidence interval. No comprehensive security certification is claimed. LM Studio-specific remediation remains excluded. No local machines, credentials, inference context limits or configured inference timeouts were modified.

## 0.8.6 sixth-audit qualification

Pre-release development commit 60115231da557d072197b809300012fbae652037, https://github.com/kayock/AI-Benchmark-Lab-by-Kayock/actions/runs/46210909330 : all eleven jobs successful. Each of Windows and Ubuntu on Python 3.10 and 3.12 reported 383 passing backend tests and one warning; Chromium reported five passing tests. All four installer jobs and the committed-source package installation and smoke check passed. The pre-release package contained 100 files. Its checksum is specific to that pre-release commit and is not the checksum of the final release. The release commit independently requires the full workflow and checksum-gated publication.

Compared with published v0.8.5 (99e001bb724a8968f2e6078b24753fbe184fbd00), this baseline includes twelve commits, including a portable fixture correction, and 83 additional backend regression cases. Repairs cover production GPU discovery, atomic generic inventory transactions, scan/benchmark coordination, local measurement isolation, repeated-job integrity, runtime controls and strict streaming, generation-scoped experiment cleanup, residency metadata, GGUF encoding and KV dimensions, interrupted download publication, application lock identity and safe archive path validation.

Remaining limitations: filesystem identity checks cannot eliminate every race with external writers; lock files must not be removed while an application owns them. Network checkpoints cannot interrupt blocked reads. Generic remote telemetry and compatibility estimates are evidence-limited and do not prove physical model performance. CI uses automated fixtures and does not establish live backend behavior, physical hardware compatibility, exhaustive historical parity or comprehensive security certification. LM Studio-specific remediation remains excluded. No user installations, credentials, inference context limits or configured inference timeouts are changed by publication. Earlier releases and tags are preserved.

## Seventh audit: measured historical reporting performance

CI 46235621129, commit a5c92c125f3867821b044c95ca86ab9fb64fe69e, passed all twelve jobs. Three alternating synthetic trials on 100 completed jobs and 600 run records (16 KiB response payloads) preserved exact leaderboard and JSON export output. Median Python allocation peaks fell from 10,936,248 to 523,482 bytes for rankings and 22,020,861 to 136,531 bytes for exports. Median elapsed time changed from 142.76 to 122.97 ms and 90.57 to 99.55 ms respectively. Export processing deliberately trades temporary disk storage and a small measured elapsed-time increase for much lower Python allocation peaks. The complete trial evidence is in release/reporting-performance-46235621129.json. Tracemalloc does not measure total RSS, and the synthetic comparison excludes HTTP transfer and physical inference. No hardware-wide speed claim is made.

## Seventh audit: measured streaming and cancellation overhead

CI 46236681450, commit 54d144d91407384d65dd3ea2ed7c12ca50afdfe6, passed all twelve jobs. Three alternating trials parsed 2,000 identical synthetic events (248,890 bytes) with exact output parity. Median elapsed time for the current byte-read fallback was 130.499 ms; chunked parsing took 1.629 ms (approximately 80.1 times faster). For 5,000 isolated cancellation probes, median SQLite status retrieval took 782.265 ms and in-memory event checks took 0.341 ms (approximately 2,294 times faster). Complete trial evidence is retained in release/streaming-performance-46236681450.json. The parser comparison uses synthetic iter_content chunks, not live sockets, and cancellation probes isolate status lookup overhead. Neither benchmark compares historical executables or measures physical inference speed. Non-chunked responses retain the latency-safe byte-read fallback and blocked socket reads remain subject to existing timeouts.

## 0.8.7 seventh-audit qualification

Pre-release baseline ed07164c3414d5443933536fd61bfce789d2f57f, workflow https://github.com/kayock/AI-Benchmark-Lab-by-Kayock/actions/runs/46263605092, passed all twelve jobs. The accumulated regression inventory is 600 backend tests and nine Chromium tests. The release commit requires its own complete workflow. Installed application smoke tests on Windows/Linux Python 3.10/3.12 and extracted package now exercise a disposable legacy database, historical result/attempt preservation, interrupted job recovery, cooperative shutdown and backup restoration. Runtime dependencies on the four qualified combinations use committed exact wheel hashes, installed inventory and RECORD verification, and CI vulnerability checks. Other combinations remain version-constrained rather than hash-qualified. The complete audit register and synthetic performance reports accompany the archive.

Remaining scope: live backend/model and physical hardware qualification, complete historical feature parity, exhaustive static analysis and coverage measurement, broad catalog interoperability, and uncontrolled external filesystem/runtime races are not certified. Metadata caching and checksum reuse were not enabled without stronger invalidation evidence. No claim of production readiness or exhaustive defect elimination is made. Existing context and timeout settings, historical records and prior release assets are preserved.
