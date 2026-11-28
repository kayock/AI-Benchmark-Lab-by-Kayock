# Historical archive reconciliation

Source: AI-Benchmark-Lab-0.7.0.zip, SHA-256 34c7a86870130e62596af364344ed6c3eab11e4a4959e3b77977e01c149c25cc. ZIP CRC integrity verified locally. GitHub main remains authoritative; no wholesale file replacement.

Integrated in this batch: public Ollama registry lookup, with bounded response reads, explicit redirect rejection, config size/hash validation and unverified publisher metadata labeling. Added UI and regression fixtures.

Pending: text-agent workflow, coding synthesis comparison, launcher/stop scripts, download history, backend residency experiment controls, historical test reconciliation. Live registry and real inference not qualified.

Text-agent capability: integrated as a separate agent_text category with 12 deterministic tasks, four-turn budget, strictly validated lookup/add actions, aggregate per-turn telemetry and separate protocol identity. Native tool tests remain unchanged. Historical source byte equivalence is not claimed.

Function synthesis: independently integrated as coding_synthesis, four hidden-input function tasks, bounded AST interpretation, explicit call/statement allowlists and operation/iteration limits. Existing expression evaluator retained. Historical byte equivalence is not claimed.

Download history and standalone shutdown: integrated persistent transfer journal and generation-scoped cooperative launcher/stop scripts. Existing partial files and data lock preserved. Installer CI now tests the actual stop scripts. Historical byte equivalence not claimed.

Ollama residency experiments integrated with exact tag/digest readback, explicit selected-model unload confirmation, alias detection, before/after context evidence, cancellation and persistent history. LM Studio and llama.cpp router residency controls remain pending. Real runtime qualification outstanding.

LM Studio and llama.cpp router residency experiments integrated: explicit load timing separated from inference, initially unloaded model required, runtime readback on each request, persistent experiment records. LM Studio cleanup limited to newly returned instance IDs; router remains resident. Mock regression coverage added; actual backend qualification remains pending.

Final audit batch: atomic failed-attempt archival, explicit rejection of mismatched streamed model identity, older Ollama preflight fallback regression, and committed-blob release packaging with a per-file SHA-256 manifest. Full historical test equivalence and live backend qualification are not claimed.

Unified engineering preview version 0.8.0: tracked feature adaptations complete; historical test parity remains unproven. GitHub Actions baseline e4b5024 passed all ten jobs. The release is gated on the new commit's complete CI workflow. No live inference results are claimed.
