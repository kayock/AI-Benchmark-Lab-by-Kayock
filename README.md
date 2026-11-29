# AI Benchmark Lab 0.8.7

Local-first, MIT-licensed engineering preview for evaluating installed language models. The GitHub main branch is the authoritative development source; this is an in-place evolution of the original application. The SQLite storage format, default location, local web interface, original routes, six original tests and installation/startup scripts are retained. No model, benchmark result, private configuration or credential is distributed in this archive.

## Seventh audit release

The engineering preview includes stronger per-turn measurement qualification, reduced streaming and cancellation overhead, bounded historical reporting, safer catalog reconciliation, coordinated browser requests, and exact hash-locked runtime installations on qualified platforms. See COMPLETION.md and release/seventh-audit-plan.md for evidence and remaining limitations. Synthetic performance reports are included in the archive; these are not physical inference benchmarks.

## Install or upgrade

Requires Python 3.10+ and a supported inference runtime installed separately. No cloud account or paid API is required. Installing Python dependencies may require internet access or a local wheel cache. Hugging Face discovery is optional and requires internet access.

**Upgrade:** stop the previous application, then copy the entire data directory (`~/.ai-benchmark-lab` by default, or the directory pointed to by `LAB_DATA`) to a safe backup location. Extract this ZIP into a new application directory. Run the installer, then start the new release using the same `LAB_DATA` setting. Do not copy or overwrite the database with example data. The new release uses the original `records` table and adds fields and record kinds only. Existing settings, endpoint records, model catalogs, jobs and results remain available. Interrupted running jobs become paused; previously committed cases are not repeated. Historical results remain inspectable; ranking cohorts distinguish measurement versions and verification evidence. Rollback: stop the server and restore the backup before starting 0.1.0, which does not understand all new fields.

Fresh installs update only the new virtual environment to the constrained pip version, install binary wheels rather than building source distributions, and remove unused bootstrap setuptools before verification. Platforms without compatible wheels fail closed; no system Python packages are changed. The installer validates dependency consistency using `pip check` and records the qualified environment inputs. Re-running it verifies an existing marked environment without modifying packages. Existing unmarked or mismatched environments are retained and rejected; extract into a new directory instead. A failed first installation leaves an unmarked environment for inspection; use a fresh directory to retry. The verifier also checks installed files that carry SHA-256 hashes in wheel RECORD metadata. This detects file changes relative to that metadata, not a hostile replacement of both metadata and files. Fresh x86-64 Linux and Windows installations with Python 3.10 or 3.12 use committed platform-specific wheel SHA-256 locks derived from CI 46233682193. Other platforms or Python versions remain version-constrained but are not hash-qualified; the installer prints this distinction. The lock is not a comprehensive vulnerability certification.

Linux:

```sh
chmod +x install.sh start.sh stop.sh
./install.sh
./start.sh
```

Windows (Command Prompt, inside the extracted directory):

```bat
install.bat
start.bat
```

Open **http://127.0.0.1:8765/**. Stop with Ctrl+C in the server terminal or run stop.sh / stop.bat with the same LAB_DATA. The data directory has an exclusive OS file lock; use one application process per directory. Do not bind the unauthenticated interface to the LAN. Start an independent runtime or explicitly launch a lab-owned llama.cpp child from a scanned local GGUF. The lab does not install runtimes, change drivers, create credentials or download models automatically. Managed startup requires llama-server on PATH and verified model, context and listening socket ownership. Before launch, all selected GGUF weights are hashed (one SHA-256 for a single file; a domain-separated ordered SHA-256 shard digest for split files). This adds disk I/O before server startup. File identity is rechecked during runtime qualification; external model paths are not trusted as content evidence. The persisted child identity detects abandoned servers without adopting or killing them. If ownership cannot be resolved, managed launch is blocked; explicitly resolve the previous process outside the lab. The runtime log retains its first 16 MiB and drains subsequent output.

## Workflow

1. **Hardware:** inspect CPU, RAM, storage and individual GPU telemetry. Polling is opt-in. NVIDIA telemetry uses `nvidia-smi`; Linux DRM sysfs supplies supported AMD/Intel values; Windows CIM identifies non-NVIDIA adapters but does not invent VRAM figures. Runtime/tool presence does not prove working CUDA, ROCm or Vulkan inference.
2. **Backends:** scan Ollama, LM Studio, llama.cpp or a custom OpenAI-compatible API. For LM Studio and llama.cpp, choose the corresponding backend type and enter its `/v1` URL. Existing default endpoint IDs auto-select their adapters. Scan before starting a benchmark, then use an exact installed model key. `config.example.json` illustrates endpoints and controls. The core needs no tokens. If an operator already has an authenticated endpoint, an explicitly selected environment variable can supply its existing credential; the lab does not create or populate one.
3. **Discovery:** search live HF GGUF repositories; results are cached with retrieval dates, pinned revision URLs, size, quantization (when identifiable), license and source tags. Complete GGUF shards are grouped and their sizes summed; incomplete groups remain unknown. Where present, `config.json` is retrieved. The Files / metadata panel exposes pinned download links and an explicit **Read GGUF metadata** action that reads at most a 2 MiB prefix, never the full weights. The bounded GGUF v2/v3 reader extracts supported scalar architecture fields, stopping when the prefix is exhausted. Missing metadata remains unknown. `mmproj` sidecar files are excluded as standalone models. Cached HF records are not a guarantee that a download still exists or that access is authorized.
4. **Recommendations:** choose workload, context length, cache precision and GPU/CPU cache placement. Architecture-derived KV estimates use layer count, KV heads and key/value head dimensions; quantized cache sizes include the GGML block overhead. The engine accounts for per-device free VRAM, a per-device reserve, system RAM, model weights and runtime overhead. It does not merge devices physically. Explicit model tags and matching local verified scored cases / reported speeds are used as separate evidence. If architecture fields are absent or unsupported, enter a manual KV assumption or accept unknown compatibility. The estimator does not guarantee a model will allocate; MoE active parameters, MLA, recurrent/hybrid and sliding-window caches, tensor alignment, scratch buffers and unusual architectures may require different formulas. GPU split plans are capacity estimates, not applied runtime controls. Creative writing and general intelligence are not inferred from model name or parameter count.
5. **Benchmark:** add exact model IDs as targets, configure JSON settings, choose quick (7 cases), standard (the current deterministic suite), extended (three standard passes per requested trial) or custom. Each standard case has a deterministic answer key and difficulty. The suite includes coding/tracing, debugging, math, logical reasoning, context retention, instruction following, native tool execution, text-JSON agent tasks, bounded expression and function synthesis, reading, factual, hallucination, multi-step and structured JSON checks. The 13 original cases remain available through `/api/cases` for compatibility; they are not counted in the new standard suite. These tests are narrow capability probes, not a general intelligence certification. Creative tasks may be supplied as custom unscored cases (`null` expected answer).
6. **Optimization:** in the Benchmark tab, use the matrix box and explicitly confirm the sweep. Each supported combination is queued serially and must pass backend readback before inference. Up to 24 distinct configurations per sweep. Use Leaderboards → Optimization (same model) to compare verified configurations with identical cases, trials, sampling and comparable hardware. The normal queue also accepts per-target settings. Unsupported requested controls are rejected or result in an unverified ordinary run; no unverified optimization is ranked. The lab does not alter global server configuration or start new external servers. It may load the requested installed model; it does not unload other models or force a cold start. Existing loaded models can affect available memory; close other inference clients for fair comparisons.
7. **Results:** inspect each run's exact prompt, response, expected answer, scoring, backend telemetry, hardware samples, requested/read-back controls, model identity evidence and unique identifiers. Tool tests use an allowlisted integer-add function, validate arguments, actually execute it and send its result back to the model before checking the final answer. Model-generated expressions and functions are interpreted by bounded allowlisted AST evaluators, never by unrestricted Python execution. Native and text-JSON agent tools execute only deterministic in-memory operations. CSV and JSON exports are available. CSV text fields are escaped against spreadsheet formula execution; JSON preserves raw values.
8. **Leaderboards:** qualified rankings require full built-in suite coverage, valid model digest evidence, observed cache state and verified runtime configuration. Incomplete evidence and custom suites remain observational, not ranked or used for automatic recommendations. Groups are separated by ordered prompts, trials, settings, runtime family/readback, endpoint, detected hardware, protocol and known cache-reuse class. Model-revision evidence must stay consistent within a group; a mutable model path alone is not a verified digest. Select overall or a category; sort by accuracy, reported generation speed or observed time to first text. Bars compare only within each displayed group. Speed and latency summaries require complete metric coverage for eligible non-tool cases; multi-turn tool timing remains visible in detailed records but is not mixed into overall speed. Optimization groups permit verified runtime-control changes for the same model. No cross-cohort global winner is asserted. Custom test quality is the operator's responsibility. Other processes, ambient load, undocumented sampling defaults and unreported cache state can still affect measurements.

## Backend support and controls

| Runtime | Inference / telemetry | Read-back optimization |
|---|---|---|
| Ollama | `/api/chat` streaming; native eval/prompt counts and nanosecond durations; `/api/show` metadata | `/api/ps` context readback before/after; empty `/api/generate` can load an installed model at requested context. `num_gpu`, `num_thread`, `num_batch` are sent for ordinary runs but cannot be independently confirmed by this adapter and are never ranked as verified optimizations. |
| LM Studio 0.4+ native REST | `/api/v1/chat` SSE and `chat.end` stats, native loading time, first-text timestamps; OpenAI-compatible chat for tools or explicit seed | `/api/v1/models` inventory and instance config, `/api/v1/models/load` for context, Flash Attention, eval batch size and KV offload. Config rechecked after inference. Older API fallback can infer via OpenAI but cannot verify load controls. |
| llama.cpp | OpenAI streaming `usage` and server `timings`; `/models/load` for supported router versions with a cached unloaded model, load-request wall time separately | Read-only `/props` context/model path/build information before and after. External server settings remain externally configured. The managed child supports explicit context and requested GPU-layer settings; actual GPU-layer allocation is not independently verified. |
| Generic OpenAI-compatible | Real streamed text and usage when supplied | No hardware settings readback. Runs are visible as incomplete/unverified, not optimization winners. |

Example LM Studio optimization matrix:

```json
{"context":[4096,8192],"flash_attention":[true,false],"offload_kv_cache_to_gpu":[true,false]}
```

Example Ollama matrix: `{"context":[4096,8192]}`. Use sizes your hardware supports. Backend versions vary, and capability readback may be unavailable; failures are recorded instead of guessing settings. LM Studio config loading may leave multiple instances resident, and llama.cpp router may apply its own configured eviction policy. The lab does not attempt to manage unrelated instances. The optimization endpoint rejects unsupported control keys rather than pretending they are applied.

## Measurements and status semantics

- **verified:** an actual inference request completed, its runtime settings were confirmed by the supported backend, the server URL is loopback, and known truncation is absent. This is an application-level evidence label, not proof of an independently audited physical GPU or model weights.
- **incomplete:** real response without adequate configuration readback, a remote endpoint whose hardware is not local, known truncation, or an interrupted attempt. A missing metric is unavailable, not zero.
- **failed:** backend, allocation, protocol or configuration error; retained with diagnostic text.
- **simulated:** reserved label excluded from verified rankings. Production has no synthetic benchmark generator or simulation endpoint. Automated test fixtures use isolated temporary databases and are never shipped as results.
- **legacy/unverified:** older records remain available for inspection, but are not eligible for verified leaderboards.

Generation speed is taken from backend generation counters/durations or explicit generation telemetry, never total request duration or text length. TTFT in the UI means elapsed time to first streamed answer text; native LM Studio token TTFT is separately retained where available. Preflight load time and request time are separate. Backend-reported load durations and client load request wall time have different field names. Explicit fresh/resident experiments are available separately; forced OS cache flushing is not implemented. GPU utilization, temperature, memory and power are whole-host sampled telemetry; brief peaks may be missed. No per-process memory accounting is claimed. Remote endpoint hardware cannot be inferred from the lab host. Streaming inference checks an elapsed deadline between received lines; an unresponsive socket or preflight call may still delay cancellation.

## Queue and recovery

The queue uses one worker, transition locking, an exclusive application data lock and job epochs to prevent a fast pause/resume from reviving an old attempt. Multiple jobs can be submitted concurrently; inference requests are intentionally serialized. Pause/cancel is cooperative between stream chunks or backend calls; an unresponsive backend can delay the actual stop until its configured timeout. The UI state changes immediately, but a paused or cancelled request may still be winding down. A resume retries failed and unfinished cases, retaining previous failed attempts. A job with failed requests is marked error rather than completed. Endpoint edits invalidate queued tasks. Interrupted attempts are retained separately. After a crash/restart, running jobs are paused and prior committed results persist. The service does not control other applications accessing the same runtime. Do not run multiple independent data directories against one inference server if you need isolated benchmark conditions.

## Data, API and security

Credential references must be explicitly named LAB_API_KEY_*; unrelated environment variables are rejected. Set LAB_PORT to change the local listening port. Default data path: `~/.ai-benchmark-lab` (override `LAB_DATA`). Stop the server before copying the database directory, including WAL files. API documentation is at `/docs`. New routes: `/api/version`, `/api/model-metadata`, `/api/optimization`, `/api/export.csv`. Existing endpoint, model, recommendation, queue, run and Ollama management routes remain. Download/delete requires explicit confirmation. Cancelling an Ollama pull closes the client stream; server-side interruption/resume is runtime dependent. HF downloads require explicit confirmation, pinned revisions, expected file sizes and SHA-256 checksums; partial files may be resumed or explicitly reset without deleting verified weights. All model text and repository metadata are untrusted, not executable. Do not expose the API beyond localhost; explicit remote endpoint configurations and HF searches send network requests to those services.

## Tests and release

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Use the application virtual environment on an installed system. `tests/test_lab.py` is byte-identical to 0.1.0. `tests/test_v2.py` uses isolated SQLite data, deterministic fixtures and a localhost HTTP test server. The test server is never started by the production application. The verified baseline commit 830e2f9 passed all nine CI jobs, including Windows/Linux Python 3.10/3.12 regression and installer jobs and three Chromium browser tests. New commits require their own CI confirmation. Real model inference and physical GPU qualification remain outstanding. `COMPLETION.md` contains actual execution evidence and limitations; `CHANGELOG.md` lists changes. For a future release: run tests, live catalog checks, actual model runs on each target backend, compare telemetry against vendor tools, test browser controls and Windows scripts, then archive source excluding virtual environments, caches, databases, tokens and downloaded weights.

### Runtime documentation used for implementation

- LM Studio native REST model loading: https://lmstudio.ai/docs/developer/rest/load
- LM Studio model list/readback: https://lmstudio.ai/docs/developer/rest/list
- LM Studio streaming events: https://lmstudio.ai/docs/developer/rest/streaming-events
- LM Studio chat: https://lmstudio.ai/docs/developer/rest/chat
- llama.cpp server API: https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md

These are protocol references, not evidence that an actual local model was run during this release's development.

## Managed runtime and current verification

- In Backends, choose a scanned GGUF, context, GPU layers and an unused port. Launch or stop only the lab-owned server with confirmation. Independent servers remain unmanaged.
- Find exact model IDs on the Benchmark tab; readback context is available where the runtime exposes it.
- Fresh/resident experiments start an owned child, measure two requests, record startup separately and clean up. Cancel is cooperative; blocked HTTP calls can delay cancellation. The OS file cache is not cleared. Results are separate from normal comparison cohorts.
- Results loads paginated summaries and retrieves full details individually. JSON/CSV export includes complete benchmark history.
- Diagnostics is available at /api/diagnostics. Efficiency rankings require complete evidence and use host memory peaks, not isolated model memory.
- Installers and CI use constraints.txt, with version-specific Python 3.10 dependencies. Constraints include the transitive versions recovered from passing CI; package hashes are not locked.

See COMPLETION.md for current scope and evidence. No physical GPU or real model run is claimed by the CI suite.

### Source packaging

Run `python scripts/package_release.py` from a Git checkout. The allowlisted source ZIP and SHA-256 sidecar appear under `dist/`; the CI package job extracts and installs the archive before uploading it as an Actions artifact. No models, databases, virtual environments or private settings are packaged. A package artifact is not a hardware qualification or a tagged final release.

Public Ollama discovery: enter an exact public library name or name:tag in Discovery. The registry lookup caches bounded manifest/config metadata and checks the config digest. It does not pull weights, install a model or prove benchmark capabilities. Redirected registry responses are refused.

Download transfers have persistent SQLite history, including cancellation, errors and restart interruption. Open Download history in Discovery. To request graceful shutdown of an application started by start.sh/start.bat, run stop.sh/stop.bat with the same LAB_DATA. The stop request is scoped to that launch generation and never signals a PID or an unrelated server. Wait for the foreground application to exit; blocked inference requests can delay cleanup. Direct uvicorn launches still use Ctrl+C. No remote shutdown API is exposed.

Ollama residency experiments use an exact installed model tag and digest, verify nonresidency before the first request and matching residency/context before the repeat, and retain both measurements in experiment history. Explicit unload permission is separate from experiment confirmation; aliases sharing the digest block the experiment. Five-minute keep_alive is requested, and no automatic cleanup unload is performed. External clients and prompt/OS caches are uncontrolled. This does not certify cold disk I/O.

LM Studio and llama.cpp router residency experiments require an exact initially unloaded model. Explicit load duration is separate from first inference and resident repeat. LM Studio verifies context and the returned instance ID, then requests cleanup of that newly created instance only. Router models are left resident; the router does not provide exclusive ownership evidence. Existing loaded models are refused. External activity, prompt and OS caches are uncontrolled. Live backend compatibility remains to be qualified.

## Release provenance and qualification

Version 0.8.1 is the audit-hardened unified engineering preview, integrating the independently evolved GitHub application and selected capabilities recovered from historical 0.7.0 source. It does not claim byte-level archive parity or full historical test equivalence. The release ZIP is built from committed Git blobs; SOURCE-MANIFEST.json identifies the commit and each included file's SHA-256. Verify the accompanying ZIP checksum before extraction. GitHub Actions is the authority for actual regression and packaging results. See COMPLETION.md and the repository release/archive-reconciliation.md for scope and outstanding acceptance criteria. Real inference and physical hardware qualification remain outstanding; fixture tests do not establish production performance.

## 0.8.1 hardening

Backend requests reject redirects, managed loopback traffic bypasses proxy environment settings and verifies the owned listening socket before requests, and remote GGUF inspection uses the model-download redirect allowlist. Model pulls/deletions and endpoint edits are excluded during active benchmark work. Streamed model identities, tool-call limits, finite JSON and terminal events are checked. Interrupted verified hardlink publication is recoverable; launcher stop requests require matching process creation identity. Rankings with incomplete evidence remain visible as observational results. This does not constitute a comprehensive security assessment or real-runtime certification.

## Third-audit safeguards (0.8.3)

Backend and Hugging Face JSON reads are bounded to 8 MiB of decompressed content; duplicate keys and nonfinite values are rejected. Hugging Face metadata redirects are restricted to trusted download hosts. Model downloads validate partial-file descriptors and verify published file identity; Windows uses native handle metadata consistently. Catalog refreshes preserve evidence only for matching immutable revisions and file manifests. Potentially shared AMD memory is excluded conservatively from dedicated VRAM totals, rather than asserting an integrated GPU classification. Active owned managed GGUF models can participate in digest-matched recommendations after live identity checks. Ollama pulls require an explicit backend success event; the browser displays a failure if the stream lacks a confirmed terminal outcome. Disconnecting the browser does not guarantee cancellation on the backend. These safeguards do not replace physical runtime and hardware qualification.

## Fourth-audit measurement integrity (0.8.4)

Pre-release baseline affdaa6 passed the full CI matrix (run 46200861374; 273 backend tests in the Ubuntu 3.12 job). Release qualification requires the release commit's own successful workflow.

The queue API accepts an optional top-level `order_seed` integer from 0 through 4294967295, independent of the inference sampling seed. Omit it for canonical case order. Seeded case permutations are deterministic per trial and identical across targets. The seed, order policy and queue index are recorded; the ranking engine checks exact suite order. In 0.8.5 this option is also available in the dashboard. Targets still execute serially, so external load, thermal drift and target-order bias are not eliminated.

Qualified results require matching original task evidence and valid runtime/model evidence. Contradictory records are excluded; historical records with insufficient task binding remain observational. Ollama requires matching valid model digests before and after inference. Runtime version evidence is optional where the runtime does not expose it; a detected version change invalidates verification. Known runtime builds and observed cache fractions separate comparison cohorts. Unknown cache fractions are not zero. Reported token throughput is distinct from independently observed visible characters per wall-clock second, which is not token throughput or audio latency.

Optional CPU frequency and NVIDIA clocks, power limits and thermal event samples are collected where supported. Missing fields remain unavailable. Sampling covers the whole host and does not prove isolated model resource use or capture every transient event. AMD/Intel equivalent clock/throttle telemetry is not implemented. Metadata elapsed-time checks operate between chunks and redirect requests; a blocked socket remains subject to the existing network timeout. LM Studio-specific fourth-audit remediation was excluded by operator request.

## Fifth-audit reliability (0.8.5)

The preceding development baseline 0626d6c passed all eleven CI jobs (run 46206124069), with 300 backend tests and five Chromium tests. Release publication requires a fresh full CI run.

Discovery bounds directory entries as well as files; complete scans reconcile missing local models, while incomplete scans retain previous evidence. Registry and GGUF metadata use bounded reads and defensive validation. New database writes reject nonfinite numbers, and verified download shard identities are rechecked before catalog publication. Runtime log identity and exited-process reporting have been hardened.

Qualified rankings require quantitative cache evidence; optimization comparisons separate cache fractions. Recommendations use equal-weight job accuracy and median of job median speeds within comparable cohorts, with distinct cases and qualifying job counts reported separately. GPU discovery uses PCI identity where available on Linux. Hardware sampling excludes runtime setup and postflight; it still includes scoring and whole-host activity, can miss brief inference, and has unmeasured overhead. Windows NVIDIA reconciliation and older-driver PCI evidence remain incomplete. Residency verification requires terminal completion and valid Ollama digest identity. Browser context changes require explicit approval, and optional case-order seeds are exposed. Aggregate queued case text is limited to 32 Mi characters; existing per-request context and timeout limits are unchanged.

Existing historical records are retained; old records without sufficient evidence remain observational. No LM Studio-specific remediation, credentials, or user installation changes were made. See COMPLETION.md for remaining limitations.
