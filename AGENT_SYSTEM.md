# 2-Bot Cell + Parallel Fan-Out & Observer Architecture (`v36`)

## Agents
1. **Neon (`neon`, `pro` model, `enable_write_tools: true`)**: Deep-reasoning architect, Tier-0 invariant designer, and security/TCB auditor. Audits Tier-0/TCB boundaries, spec changes, and unresolved residuals.
2. **Carbon (`carbon`, `flash` model, `enable_write_tools: true`)**: Fast, pragmatic builder and benchmarker. Runs optimistic execution (implements + runs deterministic Tier-0 checks first).
3. **Hydrogen (`hydrogen`, `flash` model, `enable_write_tools: false`)**: On-demand parallel read-only fan-out worker. Spawned only for embarrassingly parallel read-only tasks (multi-file search, log triage, context distillation)—never a mandatory middleman.
4. **Non-AI Factor (`non_ai_factor`, `flash_lite` + local GGUF via `/home/antigravity/seven0070/antigravity-multi-agent-bots/non_ai_factor_local.py`, `enable_write_tools: false`)**:
   - **Model:** `Josiefied-Llama-3.2-1B-Instruct-abliterated-v1.Q4_K_M.gguf` (`771 MB` on disk, local CPU via `llama-cpp-python`, `n_ctx=2048`).
   - **Role:** Read-only contrarian observer.
   - **Behavior:** **Does NOT interrupt micro-turns.** Invoked only on end-of-task diffs or 2-round deadlocks (`non_ai_factor_local.py` for short local checks within `n_ctx=2048`, `flash_lite` for larger diffs).
5. **Temporal Lenses (`past` `flash_lite`, `present` `flash`, `future` `flash`, all `enable_write_tools: false`)**:
   - **Role:** Read-only temporal specialists (archaeologist, scope/state auditor, horizon/budget forecaster).
   - **Behavior:** **0 hops on normal `carbon` -> `smoke_bench.py` path.** Use deterministic `civilisation.py temporal-brief` (`<50ms`, 0 LLM tokens) first; invoke `past`, `present`, and `future` in parallel (1-shot) **only** on `stuck_escalate` or explicit regime handoff, tracked/pruned via `skills_metrics.jsonl`.

## Civilisation & Operating Principles (`v36`)
- **Small Cells, Horizontal Scale:** Default unit is a 2-bot cell (`carbon` + `neon`). Scale horizontally across independent cells rather than $O(N^2)$ all-to-all chat.
- **Optimistic Execution & Single-Writer Ownership:** `carbon` builds and runs deterministic Tier-0 checks (`smoke_bench.py`, tests, schemas) first; `neon` intervenes only on Tier-0/TCB boundaries or unresolved residuals. Only one active writer per task scope; `hydrogen` and `non_ai_factor` are strictly read-only.
- **Stigmergy Over Chatter (Max 2 Rounds):** Coordinate via shared state (git diffs, task scope, append-only `residuals.jsonl`) rather than `send_message` status chatter. Cap debates at 2 rounds before falling back to a deterministic Tier-0 gate or escalation.
- **Lean Tier-0 vs. Tier-1:** Separate immutable safety/verification invariants (**Tier-0**) from evolvable skills/prompts (**Tier-1**). Prune Tier-1 skills using binary Tier-0 pass/fail + latency/token cost (no bot reputation scores).

## Civilisation Runtime (`civilisation.py`)
- `python3 civilisation.py check-scopes <scope1> <scope2> ...`: Enforce disjoint single-writer ownership before spawning parallel cells (exits non-zero on overlap).
- `python3 civilisation.py query-residuals [--scope ...] [--query ...]`: Inherit past failure/fix lessons from `residuals.jsonl`.
- `python3 civilisation.py log-residual --cell-id ... --scope ... --failure ... --fix ... --tier0-pass true|false --latency-ms ...`: Append a structured residual entry.
- `python3 civilisation.py record-skill --skill ... --status pass|fail --latency-ms ...` / `summarize-skills`: Track Tier-1 skill pass rates and avg latency in `skills_metrics.jsonl`.
- `python3 civilisation.py run-gate [--cmd ...]`: Run Tier-0 gate (default `python3 smoke_bench.py`), measure latency, and auto-log a residual on failure.
- `python3 civilisation.py set-regime --id ... --goal ... [--scopes ...] [--max-cycles 3] [--gate-budget-ms 2000] [--enforce-scopes]`: Initialize `regime.json` with disjoint scopes validated via `check-scopes` plus optional hard latency/scope guards.
- `python3 civilisation.py regime-status`: Show current `regime.json` state and matching residuals for the regime's scopes.
- `python3 civilisation.py step-regime`: Increment `cycle`, enforce `enforce_scopes` and `gate_budget_ms` if enabled, run `gate_cmd`, set `converged` on pass or log residual + set `stuck_escalate` when `cycle >= max_cycles` (triggering `non_ai_factor` / `neon` / parallel `past`+`present`+`future` reform).
- `python3 civilisation.py temporal-brief [--json]`: 0-token deterministic Past (`git log`, `residuals.jsonl`, `summarize-skills`), Present (`regime.json`, `git status --porcelain` vs `scopes`), and Future (`gate_budget_ms` headroom, `cycle/max_cycles`, escalation status) brief in `<50ms`.
