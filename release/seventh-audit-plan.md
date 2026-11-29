# Seventh pre-installation audit

Baseline: published v0.8.6, c0d0d10b260fe032b7c2ac83c2d63f75446777ec.
Baseline CI: 46211131133, 383 backend tests in each matrix environment, five browser tests, eleven successful jobs.
Target: v0.8.7 engineering preview, only after qualification. No local installation or changes to credentials, contexts or timeouts. Preserve prior release tags/assets and historical records.

## Finite repair register
- [ ] 1. Baseline: exact artifact inspection, inventory, dependencies, compatibility entry points, reproducible performance methodology.
- [ ] 2. Measurement: streaming and cancellation overhead, strict instruction scoring and answer keys, per-turn completion, model identity, timing and telemetry, distinct measurement/scoring revision and historical isolation.
- [ ] 3. Performance: idle polling, queue construction, database serialization, hardware sampling, GPU subprocesses, catalog/history/recommendations, metadata caching and safe checksum reuse, measured startup/shutdown and instrumentation overhead.
- [ ] 4. Consolidation: JSON/digest validators, reservations, operation validation, filesystem stamps and paths, shards, ordering, safe interpreter primitives, architecture normalization, unused imports, unreachable branches and dependency cycles; preserve legacy interfaces.
- [ ] 5. Persistence/concurrency: atomic local inventory, overlapping scans, strict serialization, indexes/query plans, transactions, lock ordering, worker lifecycle, recovery, database failures, bounded exports and stress tests.
- [ ] 6. Hardware/discovery: Linux and Windows device evidence, numeric validation, shared memory, sizes/context/dimensions, KV and placement estimates, quantization, malformed catalogs, scan budgets, HF/Ollama evidence, recommendations.
- [ ] 7. Runtime/security: route bounds, local-only access, credentials, URLs, redirects, child ownership, logs, links, download collisions, archives, restricted interpreters and tools, errors, dependencies.
- [ ] 8. Frontend: split files, coordinate asynchronous requests, bounded rendering, progress, dynamic backend controls, custom optimization, selection preservation, escaping and browser tests.
- [ ] 9. Tests: inspect every test, meaningful regressions, actual HTTP transport, concurrency, performance, answer keys, skips, coverage, static analysis.
- [ ] 10. Installation: dependency audit and reproducibility, isolated Linux/Windows clean installs, disposable upgrade and rollback, historical records, shutdown, failures, package inspection.
- [ ] 11. Release: final source review, full CI, performance evidence, documentation, version, package, gated publication, tag and checksum verification.

## Batch 1
Implemented generation-scoped in-memory cancellation checks for the queue worker. Persisted transition state and epoch remain unchanged; pause/resume cannot reactivate an old execution. Added tests for database-free checks, generation isolation and failed persistence. CI 46212527360 passed all eleven jobs; Ubuntu 3.12 reported 386 tests passed.

## Batch 2
Use bounded 8 KiB reads for HTTP chunked transfer framing, retaining byte reads for non-chunked framing to avoid delaying partial responses. Check cancellation between lines within a chunk. Add real HTTP first-event-before-completion tests for both framing modes, chunk-size bound and cancellation checks. CI 46212731846 passed all eleven jobs; Ubuntu 3.12 reported 390 passing tests. Throughput improvements not yet measured. Socket read timeouts remain unchanged, and blocked reads are not interruptible by checkpoints.

## Batch 3
Correct explicit case-sensitive scoring and qualify each inference turn against its own token budget, requiring exact reported model identity on every turn. Record explicit measurement/scoring revisions, isolate comparison cohorts and exclude mixed-revision groups, preserve historical records and include revision fields in CSV. CI 46213169927 failed one existing HTTP queue test in each backend matrix environment because its simulated responses omitted the newly mandatory model identity. Windows 3.12 reported 400 passed, one failed. Answer-key review and stricter tool-specific completion semantics remain open.

## Batch 4 — fixture qualification correction
Provide exact model identity in the real HTTP test fixture's successful response events, matching the protocol evidence the production qualifier requires. Keep the original concurrency/verification assertions and the new missing-identity rejection tests intact. CI 46213436483 passed all eleven jobs; Ubuntu 3.12 reported 401 passed.

## Batch 5
Distinguish OpenAI tool-call completion, Ollama stop semantics, ordinary final answers and explicit native LM Studio terminal evidence. Preserve individual tool-call evidence in turn metrics. Correct existing simulated tool responses to supply protocol finish reasons; add completion matrix and aggregation regression cases. CI 46213828477 passed; Ubuntu 3.12 reported 412 passing tests. Full answer-key audit remains open.

## Batch 6
Make context identifiers/codes, Python exception class names and chemical symbols case-sensitive; advance scoring revision to exact-identifier-v2. Add independent arithmetic, cache simulation, Python behavior, scheduling, generated math/tool and restricted expression reference oracles. No wrong curated key established in this review; the full generated coding, synthesis and agent answer-key audit remains open. CI 46214079612 passed; Ubuntu 3.12 reported 432 passing tests.

## Batch 7
Validate restricted expression syntax even in unreachable branches, reject rebinding function-interpreter builtins and unsupported static syntax, require ordinary completion in production text-agent scoring, and advance scoring revision to restricted-syntax-v3. Add independent generated coding, synthesis reference, and all twelve agent scenario checks. CI pending. No host code execution is introduced.

## Batch 8
Operator reported batch 7 CI passed. Remove periodic idle job-history scans: startup scans durable queued jobs, subsequent scans follow producer wake signals. Retain bounded event wait for stop-only callers and recheck queued candidates under lock; avoid reloading historical jobs. Add deterministic event/scan-count, signal-during-scan and stale-candidate regressions. CI pending. Historical scan on actual wake and hardware sampling optimization remain open.

## Batch 9
Operator screenshot confirms batch 8 CI 46214754420 succeeded, preserving existing v0.8.6 assets and tag. Precompute seeded ordering once per trial and validate settings/read endpoint/fingerprint once per target, preserving runtime endpoint-change checks and task order. Forward custom optimization cases to queue creation. Add operation-count and custom optimization regressions. CI pending; timing benchmarks and active worker database optimization remain open.

## Batch 10
Batch 9 CI 46214975797 completed successfully. Split dynamic sampling from static inventory, skipping disk, executable, CPU identification and Windows CIM discovery inside inference sampling while retaining NVIDIA and Linux dynamic GPU evidence. Advance measurement revision for changed instrumentation. Add operation-count and summary regressions. CI pending; real hardware timing and GPU subprocess consolidation remain open.

## Batch 10 correction
CI 46216090909 cancelled after all four pytest jobs stalled; both Windows logs showed 214 passed and KeyboardInterrupt. Source inspection identified test_sampler_discards_probe_completed_after_stop mocking hardware instead of hardware_sample, so its stop event was never signalled. Correct the mock, bound the test's thread join, preserve its discard assertion, and mock dynamic sampling in the real HTTP queue fixture. CI now prints test names, full interrupt traces and thread stacks after 30 seconds, with a ten-minute CI-step ceiling (not a runtime inference timeout change). Corrective CI pending.

## Batch 12
Operator confirms corrective CI for commit 8807d6c passed. Replace per-task full-record reads at job completion with batched exact-ID status counts in a single SQLite read transaction, preserving missing/failed run accounting and excluding attempts or unrelated records. Avoid duplicate case fingerprint calculations. Add connection/query-count, malformed legacy record, missing-record and status regressions. CI pending. GPU subprocess consolidation and broader query optimization remain open.

## Batch 13
Batch 12 CI 46221195058 passed; Ubuntu 3.12 reported 466 passing tests. Consolidate basic NVIDIA and optional clock/thermal queries into a single process where supported; retain basic PCI/legacy queries and separate optional evidence on failure or malformed combined output. Share clock parsing and preserve public helper compatibility. Advance measurement revision for instrumentation changes. Add five combined/fallback regressions and adjust dynamic-sampling operation-count expectation. CI pending. Older-driver fallback can require an additional probe; physical GPU validation and measured timing remain open.

## Batch 14
Batch 13 CI 46221445543 passed; Ubuntu 3.12 reported 471 passing tests. Reject invalid sysfs memory/utilization, exclude impossible GPU/RAM capacity from fit decisions, use only positive integer context limits with valid architecture fallback, and safely sort unknown model sizes and malformed tags. Add 24 regression cases. CI pending; physical hardware evidence remains outstanding.

## Batch 15
Batch 14 CI 46221720338 passed. Bound repository file listings to 20,000 entries, reject malformed listings, validate shard numbering without allocating advertised-count lists, suppress direct download links for incomplete sets, reject aggregate size overflow, and reuse repository-level metadata. Add 13 regression cases. Oversized repositories are skipped rather than partially cataloged; this is a deliberate discovery limit, not a download size restriction. CI pending.

## Batch 15 correction
CI 46222426699 failed to compile lab/upgrade.py at line 199: the previous edit truncated the shard regex at its end anchor due to replacement-string interpolation. Restore the exact complete regex using literal line replacement and verify the resulting source line. Retain all shard validation regressions. Corrective CI pending.

## Batch 15 second correction
CI 46222528423 failed at line 271 due to a duplicate source suffix inserted by the same replacement-string interpolation defect. Remove the appended suffix; compare the entire unchanged prefix and post-grouping suffix to the last qualified source (allowing only the intended listing limit). Preserve shard tests and all intended catalog changes. Corrective CI pending.

## Batch 18
CI 46223026675 passed the second catalog correction. Serialize local scan observations and publication within the application process, atomically publish discovered records and reconcile absence in one SQLite transaction, and avoid advertised shard-count allocations. Add rollback, partial scan and concurrency regressions. CI pending. Filesystem mutation during observation and bounded directory enumeration remain open.

## Batch 19
Batch 18 CI 46223293211 passed. Replace eager os.walk enumeration with budgeted scandir iteration; count all entries including links, reject invalid budgets, avoid following symlink entries, check file identity before/during/after bounded metadata reads, and suppress absence reconciliation when observed directories change. Add six regressions. Partial scan ordering can differ because enumeration stops at the budget instead of sorting an unbounded directory. Best-effort stat checks are not a filesystem snapshot or a content hash and cannot eliminate all external mutation races. CI pending.

## Batch 19 correction
CI 46223535022 passed Linux, installers, browser and package but both Windows pytest jobs failed six local-scan tests (511 passed in Windows 3.12). The likely cause is Windows DirEntry.stat returning incomplete device/inode identity compared with lstat/fstat. Use directory-entry methods only for classification and obtain candidate identity from fresh path lstat on every platform. Keep all before/during/after identity checks and add a regression that refuses reliance on directory-entry stat. Windows confirmation pending.

## Batch 19 second correction
CI 46223777020 still failed Windows: 3 failures on 3.12 and 1 on 3.10, all Linux and ancillary jobs passed. Directory membership changes were missed, consistent with deferred/cached Windows directory timestamps; intermittent file identity rejection also remains. Recheck bounded directory membership on complete scans and compare Windows handle evidence without requiring CRT volume or permission representation to match path stat. Preserve full path identity checks before and after reads. Add membership regression independent of directory timestamp detection. Corrective CI pending; exact cause of intermittent rejection is not yet proven.

## Batch 19 third correction
CI 46223960227 passed every job except Windows Python 3.12 (517 passed, two local discovery failures). Avoid cross-interface exact timestamp comparisons on Windows, where precision and creation/change-time representation can differ. Retain regular-file, size and available inode checks across interfaces; compare full handle identity against itself before/after reading, and full path identity against itself before/during/after reading. Add deterministic cross-interface precision regression. This is a targeted compatibility correction, not proof of the intermittent root cause until CI confirms. No inference settings changed.

## Batch 23
CI 46224198857 passed the local scan correction; Windows 3.12 confirmed 520 passing tests. Share download/reset filename preflight, reject case-folded and Unicode-normalized destination collisions, unsafe path components and reserved Windows device names before any filesystem mutation. Preserve valid nested catalog paths flattened to basename and existing checksum/no-clobber behavior. Add 14 regression cases. Portable filename policy is deliberately conservative and may reject names accepted on a case-sensitive Linux filesystem. CI pending.

## Batch 24
CI 46224413939 passed the portable download filename repair. Consolidate identical strict JSON and SHA-256 digest validators into a dependency-free shared module, retaining all four existing import names and exact acceptance/rejection semantics. Add 17 regression cases covering strict JSON, valid inputs, digest forms and compatibility aliases. No measurement or scoring revision change because behavior is unchanged. CI and archive inclusion pending.

## Batch 24 correction
CI 46224589051 failed one nesting regression on each Python 3.12 matrix (550 passed each); Python 3.10 and ancillary jobs passed. Python decoder recursion thresholds are version dependent. Explicitly reject container nesting beyond 128 levels using iterative depth-first traversal with depth-bounded auxiliary memory; retain decoder recursion-error handling and all strict JSON checks. Add boundary and wide-input regressions. This is a deliberate new input limit affecting both metadata and benchmark scoring; ordinary shallow documents retain behavior. Corrective CI pending.

## Batch 26
Batch 25 CI passed per operator confirmation. Project queued job IDs and active status in SQLite instead of decoding every historical task payload on worker wake or six backend-idle guards. Preserve oldest-first order and locked status recheck, fail closed on malformed JSON for backend mutation guards, and update deterministic worker fixtures. Add two regressions including 100 historical jobs with task payloads and malformed records. SQL still examines stored job rows; indexed status projection and measured timing remain open. CI pending.

## Batch 27
CI 46225757552 passed batch 26. Add idempotent SQLite partial indexes for job status and active/malformed jobs during initialization; preserve existing records and row order. Guard JSON extraction during indexing to tolerate malformed legacy JSON. Add three regressions covering legacy upgrade, status transitions and query-plan index selection. Startup index construction has a one-time cost and each job write maintains indexes. Timing measurements and CI remain pending.

## Batch 27 correction
CI 46225935664 failed the query-plan assertion in every backend matrix (557 passed each); ancillary jobs passed. Replace the broad job-status expression index with a queued-only partial index and explicitly select the queued and active partial indexes in production queries. Drop only the superseded audit-created index; preserve data. Verify production query plans and bound SQLite VM instruction counts on a fixture with 5,000 historical jobs. This guarantees intended index selection rather than relying on planner statistics. Corrective CI pending; real timing remains open.

## Batch 29
CI 46226156854 passed the indexed queue correction, including bounded SQL instruction counts. Remove unbounded advertised trial-count range allocation from historical leaderboard coverage, group category records in one pass, compute quartiles once, reuse shared mapping helper and calculate recommendation host identity once per request. Add six regression cases for huge/sparse trial counts, valid coverage and host-key reuse. Preserve ranking/cohort semantics for valid inputs. CI pending; full history materialization and measured timing remain open.

## Batch 30
CI 46226868526 passed reporting repairs. Separate persisted catalog data from search results so backend endpoint refresh does not overwrite discovery results; keep installed and managed model choices sourced from stored catalog, guard download-status responses against stale completion, and forward custom optimization cases. Add two real-browser regressions with intercepted fixture API requests. Shared catalog fetch races and background polling behavior still require further review; CI pending.

## Batch 30 correction
CI 46228298082 passed all four backend and installer matrices and package; browser reported six passed and one failed. The new custom optimization browser test attempted to fill a textarea inside a closed native details element. Open the actual custom-case disclosure via user interaction, assert editor visibility, then submit using the actual optimization button. Preserve the custom payload assertion and all production behavior. Corrective browser CI pending.

## Batch 32
CI 46229157411 passed the browser correction. Coalesce simultaneous stored catalog reads, permit explicit fresh reads after mutations, and refresh only the downloaded model in search results instead of replacing the search catalog. Deduplicate completed-transfer refreshes and retain download status generation guards. Add two Chromium fixture regressions. CI pending; background refresh after a completed transfer is intentionally once per transfer unless the request fails, and manual refresh remains available.

## Batch 33
CI 46229322673 passed batch 32. Extract existing dashboard CSS and JavaScript verbatim into separate source assets, serve only the two explicit asset paths through the existing local guard, and revalidate browser cache after updates. Existing package allowlist already includes CSS/JS. Extend actual installer/archive smoke to fetch and compare asset bytes and add an isolated API regression for content types, local guard and unknown assets. No intended UI behavior change. Inline event attributes remain for compatibility; deeper modularization remains open. CI pending.

## Batch 34
CI 46229542054 passed the asset separation. Installation scripts now refuse to overwrite existing unverified environments and verify marked environments without changing packages. Fresh installs run pip check and import checks before writing an atomic completion marker recording interpreter, input hashes and direct package versions. Document fresh-directory retry and upgrade policy; no dependency versions changed. Existing legacy environments are intentionally not adopted automatically. Full transitive hash locking, vulnerability assessment and failure injection remain open. CI pending.

## Batch 35
CI 46229733518 passed batch 34. Record the complete installed distribution inventory with normalized names, reject duplicates and detect transitive version drift. Preserve existing markers, use unique temporary files and no-clobber marker publication; failed dependency checks leave no marker. Add three isolated regressions and rerun the real installer in smoke tests. Marker publication requires hardlink support; unsupported filesystems fail closed. Inventory is not a wheel hash lock or vulnerability scan. CI pending.

## Batch 36
CI 46229939239 passed batch 35. Add CI-only OSV PyPI querybatch vulnerability checks against each of the four verified installed dependency inventories, including bootstrap packages. Treat service errors, incomplete or paginated responses, and reported advisories as qualification failures; do not silently suppress advisories. Add eight offline regressions covering request attribution and incomplete results. No local application network behavior or package versions changed. This is known-advisory coverage only, not a complete security certification; service availability can block CI. Actual scan results pending.

## Batch 36 correction
CI 46231421664: all backend/browser/package jobs and both Windows installer advisory scans passed. Ubuntu 3.10 reported advisories for pip 23.0.1 and setuptools 79.0.1; Ubuntu 3.12 reported pip 25.0.1 only. Windows inventories reported no findings with pip 26.2.2 and no setuptools, but both Windows installer jobs actually used the >=3.11 application dependency set, so Python 3.10 installer selection also needs correction. Constrain fresh virtual-environment pip to observed clean 26.2.2, require wheels, remove unused bootstrap setuptools after dependency installation and retain pip check/import verification and all OSV gates. Audit extracted archive dependencies too. Python 3.10 compatibility of the pinned bootstrap version and wheel availability remain subject to CI; no advisory suppressed. Existing environments untouched.

## Batch 38
CI 46231799669 passed the bootstrap vulnerability remediation, including all configured advisory gates and extracted package. Fix installer matrix interpreter selection using explicit LAB_INSTALL_PYTHON=python on setup-python PATH; preserve default platform selection for normal installs. Validate actual installed interpreter major/minor from the completion marker against matrix expectations, including extracted package. No user machine or interpreter configuration modified. True Windows 3.10 installer qualification remains pending corrective CI.

## Batch 39
CI 46231980048 passed the actual interpreter matrix correction. Verify SHA-256 hashes recorded for installed distribution files on fresh install and installer rerun; reject missing file inventories, unsupported hash algorithms, out-of-environment paths and mismatches. Stream files in bounded chunks. Add three isolated tampering and inventory regressions. Wheel RECORD metadata is not an independent trust anchor; unhashed files are excluded and a complete wheel artifact hash lock remains outstanding. CI pending.

## Batch 40
CI 46232525051 passed installed RECORD verification. Collect actual wheel hashes from the verified package inventory in every installer matrix, reject missing/unexpected/duplicate wheels, and exercise pip --require-hashes against the downloaded wheel set without network access. Upload candidate lock artifacts and print hashes for review. Add five regression cases. These candidate locks are not yet trusted release inputs: the next stage must reconcile and commit them, then use them for fresh installation. No dependency versions or local installation behavior changed. CI pending.

## Batch 41
CI 46233682193 passed all eleven jobs. Retrieve all four candidate wheel locks directly from successful installer logs (82 platform-specific entries), validate counts and unique names, and commit the observed hashes without manual transcription. Use pip --require-hashes for matching x86-64 Linux/Windows Python 3.10/3.12 installations; preserve explicit version-constrained fallback for other combinations rather than silently claiming coverage. Include locks in deterministic packages and record the selected lock input hash in the installation marker. CI pending; no physical user installation changed.

## Batch 42
CI 46233903519 passed committed hash-lock installs. Change stored leaderboard and recommendation evidence retrieval to process one completed job and its exact expected run IDs at a time in a consistent SQLite read snapshot, using 500-ID query batches. Preserve the existing in-memory ranking API and global cohort ordering; exclude unrelated and incomplete jobs from loading. Add three regressions covering exact retrieval, reference parity and snapshot isolation. The result list and each individual job remain materialized; long read snapshots may delay WAL checkpointing. CI pending.

## Batch 43
CI 46234146809: four backend jobs failed compilation of the new ranking snapshot regression due to a missing closing quote in the run ID on line 34. Browser, four installer jobs and package passed. Correct the test literal without changing production behavior or weakening assertions. Backend qualification pending.

## Batch 44
CI 46234649610 passed the ranking fixture correction. Generate JSON and CSV history exports incrementally from a single read snapshot in legacy run/attempt ordering, using a temporary disk file and FileResponse with normal-completion cleanup. Close the snapshot before delivering headers, preserving complete-or-error serialization and preventing slow clients from holding the snapshot. Preserve CSV escaping and existing csv_runs API. Add three regressions for content parity, failure cleanup and snapshot isolation. Disk space now scales with export size; abrupt termination or interrupted response can leave temporary files, and a single large record remains materialized. CI pending.

## Batch 45
CI 46234912685 passed bounded-memory history exports. Own temporary export cleanup in an ASGI response finally block, including send failure and cancellation; disable path-send extensions that could outlive the file, and mark exported benchmark history no-store. Exercise actual ASGI response delivery and add two interrupted-send regressions. Abrupt process death before cleanup or a filesystem unlink failure can still leave a temporary file; do not sweep unrelated system temporary files. CI pending.

## Batch 46
CI 46235182364: Python 3.10 passed both platforms; Python 3.12 had 590 passed and three failed export response fixtures on both platforms. Newer Starlette observes the immediate mock disconnect before body delivery. Make the mock receive wait for cancellation and explicitly declare ASGI 2.4. Verify interrupted send was actually reached and temporary file removed regardless of framework cancellation propagation. No production changes. CI pending.

## Batch 47
CI 46235401412 passed export cancellation fixture correction. Add a synthetic reporting comparison in a fresh temporary database with 100 completed jobs, 600 run records and 16 KiB response payloads. Compare full-history reference retrieval against current per-job ranking and incremental disk JSON export; require exact output parity and report three alternating trials of wall time and Python allocation peaks. No performance claims or timing thresholds until evidence is collected; tracemalloc is not process RSS, and synthetic results cannot predict physical model inference speed. Add required CI reporting-performance artifact. CI pending.

## Batch 48
CI 46235621129 passed all twelve jobs and exact reporting parity. Preserve complete trial JSON from job 141260876709 in committed source and package allowlist; document observed memory reductions and execution-time tradeoff in COMPLETION.md. These results are synthetic Python allocation measurements only. Continue remaining source review and separate streaming performance measurement. CI pending.

## Batch 49
CI 46236174497 passed batch 48. Add synthetic streaming and cancellation microbenchmarks to the required performance job. Compare the current byte-read fallback with chunked parsing on 2,000 identical events; require exact event parity. Compare 5,000 isolated SQLite job-status probes with in-memory event checks. Record three alternating trials and payload identity. This is not a historical executable comparison, transport throughput test, or live inference measurement. CI pending.

## Batch 50
CI 46236681450 passed all twelve jobs and exact synthetic stream parity. Retain complete streaming trial JSON from job 141264154814 in source and release archive; document measured parser and cancellation probe overhead with explicit scope limitations. No inference settings changed. CI pending.

## Batch 51
CI 46236960507 passed evidence packaging. Final installer review found that pip may accept an already-satisfied bootstrap distribution without verifying its wheel hash. Force reinstall from the committed hash lock on a fresh qualified environment, validate the narrow lock syntax before invoking pip, and compare the entire installed inventory against the lock before publishing or verifying a marker. Add three regressions for exact inventory, duplicate lock entries and the hash-enforced reinstall command. Existing marked environments are still verified without mutation; unsupported platform fallback remains explicitly unqualified. CI pending.

## Batch 52
CI 46237306240 passed exact lock enforcement. Consolidate regular GGUF scan identity on the existing shared file_identity path/handle helpers, including native Windows volume and file index evidence with consistent timestamps. Keep ordinary directory stat and membership rechecks. Reject handle identity failures as incomplete scans rather than publishing them as metadata parse errors. Retain the legacy handle_matches helper for compatibility; production scans now compare normalized identities directly. Add two regressions for same-size wrong handle identity and reparse refusal. Windows CI must qualify the stricter path/handle comparison; filesystem races are not eliminated and this is not content hashing. CI pending.

## Batch 53
CI 46245500520 passed shared filesystem identity qualification. Restrict local absence reconciliation to records matching the explicit root and source via guarded SQLite JSON extraction; preserve unrelated and malformed legacy records without Python decoding. Retain the existing atomic transaction and legacy truthiness semantics for local_present. Add two regressions for malformed and unrelated record preservation and decode-count reduction. SQLite still examines model rows and materializes matching records; no indexed or constant-memory catalog claim is made. CI pending.

## Batch 54
CI 46246690067 passed catalog reconciliation. Extend actual installed application startup/shutdown smoke qualification with a disposable records-only legacy schema, preserving endpoint, model, completed job, result and attempt records; recover interrupted job as paused without inference. Verify API history/export parity, then restore the stopped database from its pre-start backup and compare every original record. This exercises database restore, not execution of the historic application binary, and does not touch the operator's installation. CI pending.

## Batch 55 — release candidate
CI 46263605092 passed all twelve jobs, including disposable legacy database restoration. Advance VERSION, README, CHANGELOG and COMPLETION to 0.8.7; include this register in the archive and authorize the existing gated prerelease workflow for 0.8.7 only. Prior tags and assets remain untouched. The release commit must pass all twelve jobs before publication.

## Register disposition for engineering preview
The batches above document implemented and qualified repairs in measurement, performance, consolidation, persistence, discovery, security, frontend, tests and installation. The broad phase checkboxes remain unchecked where full scope is not independently established. In particular, independent binary inspection of prior release assets, exhaustive static/coverage analysis and every historical test, real backend and hardware validation, complete catalog interoperability, metadata cache/checksum reuse and physical startup/inference performance are not certified. Cache/checksum reuse is deferred rather than risking stale identity evidence. Existing compatibility helpers and routes are retained. Publication is an engineering preview, not a claim of exhaustive completion. Final artifact/tag/checksum verification remains pending.

Report verified outcomes only. Do not mark an entire phase complete merely because a subset of its checks passed.
