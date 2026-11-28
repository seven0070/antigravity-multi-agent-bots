# 2-Bot + Non-AI Factor Observer Architecture

## Agents
1. **Neon (`neon`, `pro` model)**: Primary deep-reasoning architect and invariant designer.
2. **Carbon (`carbon`, `flash` model)**: Primary fast, pragmatic executor and rapid edge-case triager.
3. **Non-AI Factor (`non_ai_factor`, local GGUF via `/home/antigravity/non_ai_factor_local.py`)**:
   - **Model:** `Josiefied-Llama-3.2-1B-Instruct-abliterated-v1.Q4_K_M.gguf` (`771 MB` on disk, local CPU via `llama-cpp-python`).
   - **Role:** Passive observer watching Neon and Carbon work and converse.
   - **Behavior:** **Does NOT interrupt by default.** Only chips in when it spots a genuinely **better flow** or a **better perspective** (real-world friction, blind spots, simpler path, or missing edge cases), and reports back at the end.
