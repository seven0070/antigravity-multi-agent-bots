# Antigravity Multi-Agent Bots (`Neon` + `Carbon` + `Non-AI Factor`)

Portable 2+1 multi-agent system built for Antigravity projects, upgraded with **fast batched execution** and **Ape → Human iterative evolution** workflows:

1. **`neon` (`pro` model)**: Deep-reasoning architect, invariant designer, and security/TCB auditor.
2. **`carbon` (`flash` model)**: Fast, pragmatic executor, prototyper, and speed optimizer.
3. **`non_ai_factor` (`flash_lite` subagent + local `1B` GGUF via `non_ai_factor_local.py`)**: Passive contrarian observer watching Neon and Carbon work; **only chips in if it spots a genuinely better flow or better perspective**.
4. **`hydrogen` (`flash` model)**: Lightweight fast-response assistant bot.

## Evolved Capabilities (`v35` Update)
- **Fast Batched Workflows:** Prioritizes in-process memoization, single-boot batched sandbox evaluation (`os.fork()` + `RLIMIT`), and invariant pruning instead of slow per-item overhead.
- **Error-Mask & Contrastive Evolution:** Turns concrete failure diffs into new predicates and repairs rather than guessing blindly.
- **Diagnostic Counterexamples & Mid-Run Renegotiation:** Generates targeted edge-case tests and renegotiates trade-offs mid-run when reality contradicts initial assumptions.
- **Companion Engine:** Pairs directly with [`seven0070/thaco-rsi-engine`](https://github.com/seven0070/thaco-rsi-engine) (`v35`, `6.8x–9.4x` speedup, `5/30` held-out ARC-AGI-2).

## Files
- `subagents.json`: Exact `define_subagent` definitions (`name`, `recommended_model`, `description`, `system_prompt`) to recreate all bots in any Antigravity session.
- `AGENT_SYSTEM.md`: Architecture, speed/evolution rules, and observer protocol.
- `non_ai_factor_local.py`: Local `llama-cpp-python` runner for `Josiefied-Llama-3.2-1B-Instruct-abliterated-v1.Q4_K_M.gguf` (`771 MB`).
- `setup_local_non_ai_factor.sh`: Installs `llama-cpp-python` + `huggingface_hub` and downloads the `1B` GGUF model.

## Using in Another Antigravity Project
Tell your Antigravity agent in any project:
> *"Clone `https://github.com/seven0070/antigravity-multi-agent-bots`, read `subagents.json` and `AGENT_SYSTEM.md`, and define `neon`, `carbon`, and `non_ai_factor` for this session."*
