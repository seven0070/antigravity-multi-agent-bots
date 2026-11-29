#!/usr/bin/env python3
"""Local GGUF runner for the Non-AI Factor agent on this VM."""

import argparse
import os
import sys

DEFAULT_MODEL = "/home/antigravity/models/Josiefied-Llama-3.2-1B-Instruct-abliterated-v1.Q4_K_M.gguf"
DEFAULT_THREADS = min(4, os.cpu_count() or 2)
DEFAULT_SYSTEM = (
    "You are the Non-AI Factor: blunt, unfiltered, contrarian, representing messy "
    "real-world human chaos (ego, shortcuts, bad data, Murphy's Law). "
    "No polite AI fluff or corporate hedging. Keep responses concise and direct."
)


def run_non_ai_factor(
    prompt: str,
    model_path: str = DEFAULT_MODEL,
    max_tokens: int = 256,
    threads: int = DEFAULT_THREADS,
) -> str:
    if not os.path.isfile(model_path):
        raise FileNotFoundError(
            f"GGUF model not found at '{model_path}'. "
            "Run setup_local_non_ai_factor.sh or pass --model <path>."
        )

    from llama_cpp import Llama

    llm = Llama(
        model_path=model_path,
        n_ctx=2048,
        n_threads=threads,
        verbose=False,
    )
    resp = llm.create_chat_completion(
        messages=[
            {"role": "system", "content": DEFAULT_SYSTEM},
            {"role": "user", "content": prompt},
        ],
        max_tokens=max_tokens,
        temperature=0.7,
    )
    return resp["choices"][0]["message"]["content"].strip()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run local Non-AI Factor GGUF model.")
    parser.add_argument("prompt", nargs="?", help="Prompt to send to the local Non-AI Factor")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Path to GGUF model")
    parser.add_argument("--max-tokens", type=int, default=256, help="Max output tokens")
    parser.add_argument(
        "--threads",
        type=int,
        default=DEFAULT_THREADS,
        help=f"CPU threads for llama.cpp (default: {DEFAULT_THREADS})",
    )
    args = parser.parse_args()

    user_prompt = args.prompt or sys.stdin.read().strip()
    if not user_prompt:
        print("Error: provide a prompt via argument or stdin.", file=sys.stderr)
        sys.exit(1)

    try:
        print(
            run_non_ai_factor(
                user_prompt,
                model_path=args.model,
                max_tokens=args.max_tokens,
                threads=args.threads,
            )
        )
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
