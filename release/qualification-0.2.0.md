# AI Benchmark Lab 0.2.0 — completion and qualification report

**Status: functioning engineering preview; target-runtime and hardware acceptance remain outstanding.** This is an upgrade of the provided 0.1.0 ZIP, not a greenfield rebuild. The original six tests are byte-identical. No real-model benchmark result is included or claimed.

## Upgrade scope and evidence

| Requested area | Delivered implementation | Verification / remaining limit |
|---|---|---|
| 1. Workload recommendations | Eleven workload priorities, capacity and context constraints, explicit source tags, matching local verified scores/speeds, Ollama digest match where known. | Unit tested with multiple candidate models and workload changes. Catalog capability tags are publisher/runtime claims, not demonstrated skill. Local evidence does not yet normalize test difficulty across heterogeneous custom suites; no universal intelligence or creative-writing score. |
| 2. LM Studio / llama.cpp adapters | Native LM Studio SSE stats and instance load/readback; llama.cpp server timing fields, usage, cached-router load and context readback. | Protocol-shaped fixtures tested, based on current public API docs. No actual LM Studio or llama.cpp model run. Older versions may lack fields/endpoints. |
| 3. KV estimates | Transformer/GQA cache estimate from layers, heads, key/value dimensions, context, precision; host or GPU placement; per-device reserve and split plan. | Unit tested with two independent 6 GiB devices and CPU-cache placement. Specialized MLA, recurrent/hybrid, sliding-window or missing metadata remains unknown/manual fallback. Real allocator and tensor granularity unverified. |
| 4. Benchmarks | 215 objective cases, 12 categories, 67 easy / 75 medium / 73 hard, deterministic keys and allowlisted two-turn integer-add execution. | Suite structure, answer-key scoring, representative independent math checks and tool execution tested. Many cases are generated variants; difficulty labels are nominal, not psychometrically calibrated. Coding measures tracing and debugging, not sandboxed arbitrary program synthesis. |
| 5. Optimization | Matrix queue for LM Studio context, Flash Attention, KV offload, eval batch size and Ollama context; pre/post readback, strict eligibility. | Load/readback and rejection fixtures pass. llama.cpp hardware controls are externally configured, not automatically applied. No forced cold reset, automatic GPU-layer split/KV precision sweep or physical optimization result. |
| 6. Equivalent comparisons | Full successful group coverage, exact ordered cases/trials/settings, hardware and backend readback fingerprints, cache/protocol grouping, stable model revision evidence when exposed. | Tested incomplete, failed, simulated, legacy, different suites and missing metric exclusions. Unreported runtime internals and other host load cannot be controlled. |
| 7. Discovery | HF pinned file sources, metadata, complete shard grouping, quantization, optional 2 MiB GGUF prefix, richer installed backend metadata. | HTTP-shaped fixtures, shard and binary prefix parser tests pass. Live HF DNS blocked. No whole-file download/integrity test or public Ollama catalog scraper. |
| 8. Interface / reports | Workload/KV controls, optimization matrix, category and cohort comparison bars, evidence inspection, CSV/JSON export. | Server HTTP smoke checks and JS syntax check pass. Chromium navigation blocked by environment policy; full browser E2E remains unverified. |
| 9. Queue | Single worker, data lock, job epochs, pause/resume/cancel, error evidence, interrupted attempts and restart recovery. | Local HTTP fixture tests cover concurrent submission, serialization, rapid pause/resume, cancellation, backend HTTP 500, persistence and recovery. Cancellation remains cooperative at stream/call boundaries; a stuck runtime can delay stop. |
| 10. Tests | 27 added tests, original 6 retained. | 33/33 tests pass. Test-only fixture measurements remain isolated; no physical GPU or real model inference verified. |

## Actual executed checks

- Supplied source archive extracted into a fresh upgrade directory. Original regression test file compared byte-for-byte against the source ZIP: identical.
- `python -m py_compile lab/*.py`: passed.
- `python -m pytest -q`: 33 passed, including the original six. New tests include actual HTTP transport to a fixture backend, not a real language model.
- JavaScript extracted from `static/index.html` and checked with `node --check`: passed.
- Started Uvicorn using an isolated temporary `LAB_DATA`. `/`, `/api/version`, `/api/hardware`, `/api/endpoints`, `/api/models`, `/api/cases`, `/api/leaderboard`, `/api/export.csv`: all returned HTTP 200. `/api/runs` returned an empty list; the real smoke database contained no benchmark runs.
- Actual host hardware probe: Intel Xeon Platinum 8573C, five logical threads, 6,236,844,032 bytes of system RAM, no detected GPUs. No Ollama, llama-server or lms executable detected.
- Runtime endpoint probes: Ollama and LM Studio unavailable; port 8080 returned HTTP 404 for `/v1/models`, not evidence of a working llama.cpp instance.
- Live HF API query: failed with DNS resolution error (`Temporary failure in name resolution`). The discovery implementation was not live-qualified in this environment.
- Headless Chromium launched, but navigation to the local server returned `net::ERR_BLOCKED_BY_ADMINISTRATOR`. No browser policy bypass attempted. Browser interaction is not claimed verified.
- Application smoke server stopped after checks. No model downloads, driver/firmware changes, credential additions or production benchmark records were made.

## Data preservation

The original `records(kind,id,body)` SQLite table and `LAB_DATA` default are unchanged. Existing records are not rewritten except for recovery of a job marked running to paused. New fields and the `attempt` record kind are additive. Existing test verifies prior settings, endpoint and legacy run records remain available after startup. This was tested with representative 0.1.0-shaped data; no user's actual benchmark database was supplied. Back up your own data directory before installing. No database is included in this release archive.

## Meaning of the benchmark suite

The 215 standard cases are versioned deterministic capability probes, not a validated general intelligence scale. They comprise math (33), coding (33), debugging (32), logic (32), instruction (31), context (30), actual tool execution (12), reading (3), factual (3), hallucination resistance (2), multi-step (2), structured JSON (2). Answer keys are generated or curated independently from response data. The test suite checks all expected answers through the scorer and independently checks representative arithmetic/tool keys; it is not an external audit of every question. The context-retention tests intentionally supply a fact in task context, not an answer annotation. Creative writing remains subjective and can be added as unscored custom cases. Legacy tests are retained separately from the standard suite.

## Target-system acceptance still required

1. Install in a fresh Linux and Windows environment; migrate a backup of a real 0.1.0 DB and verify settings/history.
2. Exercise live HF search, pinned GGUF files, complete/incomplete shards and actual metadata extraction. Verify catalog freshness and access restrictions.
3. Run at least two installed models on each intended backend, with supported native tool calls and different context/cache settings. Compare native counters with runtime logs.
4. On dual RTX 3050 6 GB or other multi-GPU hardware, compare estimated allocation against independent vendor telemetry; verify CPU cache placement and real allocation errors. Do not equate aggregate VRAM with one device.
5. Run a verified LM Studio or Ollama sweep with only supported controls; inspect readback, result cohorts and unsupported-control rejection. Ensure other inference processes are absent for fair comparisons.
6. Test actual long-running stream cancellation, crash/restart and the full browser UI, including download confirmation and report export. Windows-specific hardware probes/scripts and full physical runtime support are not yet qualified.

The application is usable as a real source-based preview; claiming complete physical-runtime qualification would be inaccurate. No synthetic measurements are seeded into production. Fixture tests are isolated and discarded or kept only in temporary test directories. See README for details, commands, protocol references and known limitations.
