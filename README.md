# Antigravity Multi-Agent Bots (`Neon` + `Carbon` + `Hydrogen` + `Non-AI Factor`)

Portable `v36` multi-agent system built for Antigravity projects, using **optimistic execution**, **2-bot cells**, and **residual-driven evolution**:

1. **`neon` (`pro` model, `enable_write_tools: true`)**: Deep-reasoning architect, Tier-0 invariant designer, and security/TCB auditor.
2. **`carbon` (`flash` model, `enable_write_tools: true`)**: Fast, pragmatic builder and benchmarker (runs optimistic execution + deterministic Tier-0 checks first).
3. **`hydrogen` (`flash` model, `enable_write_tools: false`)**: On-demand parallel read-only fan-out worker for multi-file search, log triage, or independent context distillation (never a mandatory middleman).
4. **`non_ai_factor` (`flash_lite` + local `1B` GGUF via `non_ai_factor_local.py`, `enable_write_tools: false`)**: Read-only contrarian observer invoked on end-of-task diffs or 2-round deadlocks.
5. **`past` (`flash_lite`), `present` (`flash`), `future` (`flash`) (`enable_write_tools: false`)**: Read-only temporal lenses invoked in parallel (1-shot) **only** on `stuck_escalate` or explicit regime handoff (0 hops on normal `carbon` -> `smoke_bench.py` path).

## Evolved Capabilities (`v36` Update)
- **Civilisation Cell Architecture:** Defaults to a 2-bot cell (`carbon` + `neon`) with single-writer task ownership and horizontal scaling across independent cells—avoiding $O(N^2)$ message chatter.
- **Optimistic Execution & Stigmergy:** `carbon` builds and runs deterministic Tier-0 checks first; `neon` audits only Tier-0/TCB boundaries or unresolved residuals. Coordination happens via shared diffs and append-only `residuals.jsonl` (max 2 debate rounds).
- **Lean Tier-0 vs. Tier-1:** Immutable safety/verification gates (**Tier-0**) vs. evolvable skills (**Tier-1**), pruned by binary Tier-0 pass/fail + latency/token cost.
- **Companion Engine:** Pairs directly with [`seven0070/thaco-rsi-engine`](https://github.com/seven0070/thaco-rsi-engine) (`v35`, `6.8x–9.4x` speedup, `5/30` held-out ARC-AGI-2).

## Files
- `subagents.json`: Exact `v36` `define_subagent` definitions (`name`, `recommended_model`, `enable_write_tools`, `description`, `system_prompt`) and `civilisation_protocol`.
- `AGENT_SYSTEM.md`: Architecture, cell scaling rules, `residuals.jsonl` convention, and observer protocol.
- `non_ai_factor_local.py`: Local `llama-cpp-python` runner for `Josiefied-Llama-3.2-1B-Instruct-abliterated-v1.Q4_K_M.gguf` (`771 MB`), with configurable `--threads` and missing-model checks.
- `civilisation.py`: Minimal stdlib-only Civilisation Runtime CLI (`check-scopes`, `log-residual`, `query-residuals`, `record-skill`, `summarize-skills`, `run-gate`, `set-regime`, `regime-status`, `step-regime`, `temporal-brief`).
- `regime.json`: Active regime state (`id`, `goal`, `gate_cmd`, `scopes`, `cycle`, `max_cycles`, `status`).
- `residuals.jsonl`: Append-only stigmergic log of past failures, fixes, and Tier-0 gate results.
- `smoke_bench.py`: Fast deterministic validation of `subagents.json` schema, read-only permissions, doc path sync, `non_ai_factor_local.py`, and `civilisation.py`.
- `setup_local_non_ai_factor.sh`: Installs `llama-cpp-python` + `huggingface_hub` and downloads the `1B` GGUF model.

## Civilisation Runtime CLI
```bash
python3 civilisation.py check-scopes src/a.py tests/test_a.py
python3 civilisation.py query-residuals --scope subagents.json
python3 civilisation.py log-residual --cell-id c1 --scope src/a.py --failure "..." --fix "..." --tier0-pass true --latency-ms 42
python3 civilisation.py record-skill --skill fast_patch --status pass --latency-ms 120
python3 civilisation.py summarize-skills
python3 civilisation.py run-gate
python3 civilisation.py set-regime --id v36-civilisation --goal "..." --scopes civilisation.py smoke_bench.py --gate-budget-ms 2000 --enforce-scopes
python3 civilisation.py regime-status
python3 civilisation.py step-regime
python3 civilisation.py temporal-brief
```

## Using in Another Antigravity Project
Tell your Antigravity agent in any project:
> *"Clone `https://github.com/seven0070/antigravity-multi-agent-bots`, read `subagents.json` and `AGENT_SYSTEM.md`, and define `neon`, `carbon`, `hydrogen`, and `non_ai_factor` for this session."*
