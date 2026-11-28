# AI Benchmark Lab 0.8.1 — qualification report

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
