# Antigravity Multi-Agent Bots (`Neon` + `Carbon` + `Non-AI Factor`)

Portable 2+1 multi-agent system built for Antigravity projects:

1. **`neon` (`pro` model)**: Deep-reasoning architect, invariant designer, and security auditor.
2. **`carbon` (`flash` model)**: Fast, pragmatic executor, prototyper, and edge-case triager.
3. **`non_ai_factor` (`flash_lite` subagent + local `1B` GGUF via `non_ai_factor_local.py`)**: Passive contrarian observer watching Neon and Carbon work; **only chips in if it spots a genuinely better flow or better perspective**.
4. **`hydrogen` (`flash` model)**: Lightweight fast-response assistant bot.

## Files
- `subagents.json`: Exact `define_subagent` definitions (`name`, `recommended_model`, `description`, `system_prompt`) to recreate all bots in any Antigravity session.
- `AGENT_SYSTEM.md`: Architecture and observer rules.
- `non_ai_factor_local.py`: Local `llama-cpp-python` runner for `Josiefied-Llama-3.2-1B-Instruct-abliterated-v1.Q4_K_M.gguf` (`771 MB`).
- `setup_local_non_ai_factor.sh`: Installs `llama-cpp-python` + `huggingface_hub` and downloads the `1B` GGUF model.

## Using in Another Antigravity Project
Tell your Antigravity agent in any project:
> *"Clone `https://github.com/seven0070/antigravity-multi-agent-bots`, read `subagents.json` and `AGENT_SYSTEM.md`, and define `neon`, `carbon`, and `non_ai_factor` for this session."*
