#!/usr/bin/env python3
"""Minimal Civilisation Runtime (v36) — stdlib-only CLI & importable module.

Provides deterministic Tier-0 coordination primitives:
- check-scopes: validate disjoint single-writer cell write_scope ownership
- log-residual / query-residuals: append-only stigmergic failure/fix memory
- record-skill / summarize-skills: binary Tier-0 pass/fail + latency tracking
- run-gate: execute a Tier-0 gate, measure latency, auto-log residual on failure
- set-regime / regime-status / step-regime: bounded-cycle regime convergence & escalation
"""

from __future__ import annotations

import argparse
import fcntl
import functools
import json
import os
import posixpath
import shlex
import subprocess
import sys
import time
from datetime import datetime, timezone
from typing import Any

REPO_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_RESIDUALS_FILE = os.path.join(REPO_DIR, "residuals.jsonl")
DEFAULT_SKILLS_FILE = os.path.join(REPO_DIR, "skills_metrics.jsonl")
DEFAULT_REGIME_FILE = os.path.join(REPO_DIR, "regime.json")
DEFAULT_GATE_CMD = [sys.executable, os.path.join(REPO_DIR, "smoke_bench.py")]


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _norm_scope(scope: str) -> str:
    s = scope.strip().replace("\\", "/")
    if not s:
        return "."
    normed = posixpath.normpath(s)
    if len(normed) > 1:
        normed = normed.rstrip("/")
    return normed or "."


def _is_glob(s: str) -> bool:
    return any(ch in s for ch in ("*", "?", "["))


def _expand_char_class_match(pat_seg: str, idx: int, ch: str) -> tuple[bool, int]:
    """Match a simple [...] glob class starting at idx against ch."""
    end = pat_seg.find("]", idx + 1)
    if end == -1:
        return pat_seg[idx] == ch, idx + 1
    body = pat_seg[idx + 1 : end]
    neg = body.startswith("!") or body.startswith("^")
    if neg:
        body = body[1:]
    matched = ch in body
    return (not matched if neg else matched), end + 1


@functools.lru_cache(maxsize=4096)
def _seg_patterns_intersect(p: str, q: str) -> bool:
    """Return True if two single-segment glob/literal patterns can match a common string."""
    @functools.lru_cache(maxsize=None)
    def dp(pi: int, qi: int) -> bool:
        if pi == len(p) and qi == len(q):
            return True
        if pi < len(p) and p[pi] == "*":
            if dp(pi + 1, qi):
                return True
            if qi < len(q) and dp(pi, qi + 1):
                return True
            return False
        if qi < len(q) and q[qi] == "*":
            if dp(pi, qi + 1):
                return True
            if pi < len(p) and dp(pi + 1, qi):
                return True
            return False
        if pi == len(p) or qi == len(q):
            return False
        pc, qc = p[pi], q[qi]
        if pc == "?" or qc == "?" or pc == qc:
            return dp(pi + 1, qi + 1)
        if pc == "[":
            end = p.find("]", pi + 1)
            if end != -1 and qc != "[":
                ok, next_pi = _expand_char_class_match(p, pi, qc)
                return ok and dp(next_pi, qi + 1)
        if qc == "[":
            end = q.find("]", qi + 1)
            if end != -1 and pc != "[":
                ok, next_qi = _expand_char_class_match(q, qi, pc)
                return ok and dp(pi + 1, next_qi)
        return False

    return dp(0, 0)


def _globs_intersect(a_segs: tuple[str, ...], b_segs: tuple[str, ...]) -> bool:
    """Return True if two segment-level glob patterns can match a common path."""
    @functools.lru_cache(maxsize=None)
    def dp(ai: int, bi: int) -> bool:
        if ai == len(a_segs) and bi == len(b_segs):
            return True
        if ai < len(a_segs) and a_segs[ai] == "**":
            if dp(ai + 1, bi):
                return True
            if bi < len(b_segs) and dp(ai, bi + 1):
                return True
            return False
        if bi < len(b_segs) and b_segs[bi] == "**":
            if dp(ai, bi + 1):
                return True
            if ai < len(a_segs) and dp(ai + 1, bi):
                return True
            return False
        if ai == len(a_segs) or bi == len(b_segs):
            return False
        if _seg_patterns_intersect(a_segs[ai], b_segs[bi]):
            return dp(ai + 1, bi + 1)
        return False

    return dp(0, 0)


def _glob_matches_under_dir(g_segs: tuple[str, ...], d_segs: tuple[str, ...]) -> bool:
    """Return True if glob g_segs can match d_segs or any descendant d_segs/..."""
    if _globs_intersect(g_segs, d_segs):
        return True

    @functools.lru_cache(maxsize=None)
    def reach_dir_end(gi: int, di: int) -> bool:
        if di == len(d_segs):
            return True
        if gi == len(g_segs):
            return False
        if g_segs[gi] == "**":
            return reach_dir_end(gi + 1, di) or reach_dir_end(gi, di + 1)
        if _seg_patterns_intersect(g_segs[gi], d_segs[di]):
            return reach_dir_end(gi + 1, di + 1)
        return False

    return reach_dir_end(0, 0)


def scopes_overlap(scope_a: str, scope_b: str) -> bool:
    """Return True if two write_scope paths or glob patterns can overlap."""
    a = _norm_scope(scope_a)
    b = _norm_scope(scope_b)

    if a == b:
        return True
    if a in (".", "*", "**") or b in (".", "*", "**"):
        return True

    a_glob = _is_glob(a)
    b_glob = _is_glob(b)

    if not a_glob and not b_glob:
        return b.startswith(a + "/") or a.startswith(b + "/")

    a_segs = tuple(a.split("/"))
    b_segs = tuple(b.split("/"))

    if not a_glob and b_glob:
        return _glob_matches_under_dir(b_segs, a_segs)
    if a_glob and not b_glob:
        return _glob_matches_under_dir(a_segs, b_segs)
    return _globs_intersect(a_segs, b_segs)


def check_scopes(scopes: list[str]) -> list[tuple[str, str]]:
    """Return list of overlapping (scope_a, scope_b) pairs."""
    conflicts: list[tuple[str, str]] = []
    for i in range(len(scopes)):
        for j in range(i + 1, len(scopes)):
            if scopes_overlap(scopes[i], scopes[j]):
                conflicts.append((scopes[i], scopes[j]))
    return conflicts


def _append_jsonl(path: str, record: dict[str, Any]) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def _read_jsonl(path: str) -> list[dict[str, Any]]:
    if not os.path.exists(path):
        return []
    entries: list[dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                entries.append(obj)
    return entries


def _write_json(path: str, data: dict[str, Any]) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "a+", encoding="utf-8") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            f.seek(0)
            f.truncate(0)
            f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            f.flush()
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def _read_json(path: str) -> dict[str, Any] | None:
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_SH)
        try:
            obj = json.load(f)
        except json.JSONDecodeError:
            return None
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    return obj if isinstance(obj, dict) else None


def log_residual(
    cell_id: str,
    scope: str,
    failure: str,
    fix: str,
    tier0_pass: bool,
    latency_ms: float,
    residuals_file: str = DEFAULT_RESIDUALS_FILE,
    ts: str | None = None,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "ts": ts or _utc_now(),
        "cell_id": cell_id,
        "scope": scope,
        "failure": failure,
        "fix": fix,
        "tier0_pass": bool(tier0_pass),
        "latency_ms": round(float(latency_ms), 2),
    }
    _append_jsonl(residuals_file, entry)
    return entry


def query_residuals(
    scope: str | None = None,
    query: str | None = None,
    residuals_file: str = DEFAULT_RESIDUALS_FILE,
    limit: int = 10,
) -> list[dict[str, Any]]:
    entries = _read_jsonl(residuals_file)
    results: list[dict[str, Any]] = []
    q_terms = [t.lower() for t in query.split()] if query else []

    for entry in reversed(entries):
        if scope:
            entry_scope = str(entry.get("scope", ""))
            if not (scopes_overlap(entry_scope, scope) or scope.lower() in entry_scope.lower()):
                continue
        if q_terms:
            haystack = " ".join(
                str(entry.get(k, "")) for k in ("cell_id", "scope", "failure", "fix")
            ).lower()
            if not all(t in haystack for t in q_terms):
                continue
        results.append(entry)
        if len(results) >= limit:
            break
    return results


def record_skill(
    skill: str,
    tier0_pass: bool,
    latency_ms: float,
    skills_file: str = DEFAULT_SKILLS_FILE,
    ts: str | None = None,
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "ts": ts or _utc_now(),
        "skill": skill,
        "tier0_pass": bool(tier0_pass),
        "latency_ms": round(float(latency_ms), 2),
    }
    _append_jsonl(skills_file, entry)
    return entry


def summarize_skills(skills_file: str = DEFAULT_SKILLS_FILE) -> dict[str, dict[str, Any]]:
    entries = _read_jsonl(skills_file)
    stats: dict[str, dict[str, Any]] = {}
    for entry in entries:
        name = entry.get("skill")
        if not isinstance(name, str) or not name:
            continue
        bucket = stats.setdefault(name, {"runs": 0, "passes": 0, "total_latency_ms": 0.0})
        bucket["runs"] += 1
        if entry.get("tier0_pass"):
            bucket["passes"] += 1
        try:
            bucket["total_latency_ms"] += float(entry.get("latency_ms", 0.0) or 0.0)
        except (TypeError, ValueError):
            pass

    summary: dict[str, dict[str, Any]] = {}
    for name, b in sorted(stats.items()):
        runs = b["runs"]
        summary[name] = {
            "runs": runs,
            "passes": b["passes"],
            "pass_rate": round(b["passes"] / runs, 4) if runs else 0.0,
            "avg_latency_ms": round(b["total_latency_ms"] / runs, 2) if runs else 0.0,
        }
    return summary


def run_gate(
    cmd: str | list[str] | None = None,
    cell_id: str = "tier0-gate",
    scope: str = ".",
    residuals_file: str = DEFAULT_RESIDUALS_FILE,
    cwd: str = REPO_DIR,
    timeout: float = 120.0,
) -> tuple[int, float, str, str]:
    if cmd is None:
        argv = list(DEFAULT_GATE_CMD)
    elif isinstance(cmd, str):
        argv = shlex.split(cmd)
    else:
        argv = list(cmd)

    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            argv,
            shell=False,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        rc, out, err = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        rc = 124
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or f"Timed out after {timeout}s")

    latency_ms = (time.perf_counter() - t0) * 1000.0
    if rc != 0:
        err_tail = (err or out or "").strip().splitlines()[-3:]
        detail = " | ".join(err_tail) if err_tail else f"exit code {rc}"
        log_residual(
            cell_id=cell_id,
            scope=scope,
            failure=f"Gate '{' '.join(argv)}' failed (rc={rc}): {detail}",
            fix="pending",
            tier0_pass=False,
            latency_ms=latency_ms,
            residuals_file=residuals_file,
        )
    return rc, latency_ms, out, err


def set_regime(
    regime_id: str,
    goal: str,
    gate_cmd: str | list[str] | None = None,
    scopes: list[str] | None = None,
    max_cycles: int = 3,
    cycle: int = 0,
    status: str = "active",
    regime_file: str = DEFAULT_REGIME_FILE,
) -> dict[str, Any]:
    scope_list = list(scopes) if scopes else ["."]
    conflicts = check_scopes(scope_list)
    if conflicts:
        pairs = ", ".join(f"'{a}' vs '{b}'" for a, b in conflicts)
        raise ValueError(f"Overlapping regime scopes: {pairs}")

    if gate_cmd is None:
        cmd_argv = list(DEFAULT_GATE_CMD)
    elif isinstance(gate_cmd, str):
        cmd_argv = shlex.split(gate_cmd)
    else:
        cmd_argv = list(gate_cmd)

    regime: dict[str, Any] = {
        "id": regime_id,
        "goal": goal,
        "gate_cmd": cmd_argv,
        "scopes": scope_list,
        "max_cycles": int(max_cycles),
        "cycle": int(cycle),
        "status": status,
        "updated_at": _utc_now(),
    }
    _write_json(regime_file, regime)
    return regime


def regime_status(
    regime_file: str = DEFAULT_REGIME_FILE,
    residuals_file: str = DEFAULT_RESIDUALS_FILE,
    limit: int = 10,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    regime = _read_json(regime_file)
    if regime is None:
        return None, []
    scopes = regime.get("scopes") or ["."]
    if not isinstance(scopes, list):
        scopes = ["."]
    seen: set[str] = set()
    matched: list[dict[str, Any]] = []
    for sc in scopes:
        for entry in query_residuals(scope=str(sc), residuals_file=residuals_file, limit=limit):
            key = json.dumps(entry, sort_keys=True, ensure_ascii=False)
            if key not in seen:
                seen.add(key)
                matched.append(entry)
    matched.sort(key=lambda r: str(r.get("ts", "")), reverse=True)
    return regime, matched[:limit]


def step_regime(
    regime_file: str = DEFAULT_REGIME_FILE,
    residuals_file: str = DEFAULT_RESIDUALS_FILE,
    cwd: str = REPO_DIR,
    timeout: float = 120.0,
) -> tuple[int, dict[str, Any], float, str, str]:
    regime = _read_json(regime_file)
    if regime is None:
        raise FileNotFoundError(f"Missing or invalid regime file: {regime_file}")

    cycle = int(regime.get("cycle", 0)) + 1
    max_cycles = int(regime.get("max_cycles", 3))
    scopes = regime.get("scopes") or ["."]
    primary_scope = str(scopes[0]) if isinstance(scopes, list) and scopes else "."
    regime_id = str(regime.get("id", "regime"))
    gate_cmd = regime.get("gate_cmd") or list(DEFAULT_GATE_CMD)

    rc, latency_ms, out, err = run_gate(
        cmd=gate_cmd,
        cell_id=f"regime:{regime_id}",
        scope=primary_scope,
        residuals_file=residuals_file,
        cwd=cwd,
        timeout=timeout,
    )

    if rc == 0:
        status = "converged"
    elif cycle >= max_cycles:
        status = "stuck_escalate"
    else:
        status = "active"

    regime["cycle"] = cycle
    regime["status"] = status
    regime["last_rc"] = rc
    regime["last_latency_ms"] = round(latency_ms, 2)
    regime["updated_at"] = _utc_now()
    _write_json(regime_file, regime)
    return rc, regime, latency_ms, out, err


def _parse_bool(val: str) -> bool:
    low = val.strip().lower()
    if low in ("true", "1", "yes", "pass"):
        return True
    if low in ("false", "0", "no", "fail"):
        return False
    raise argparse.ArgumentTypeError(f"Invalid boolean/pass value: {val}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="civilisation.py",
        description="Minimal Civilisation Runtime (v36)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_scopes = sub.add_parser("check-scopes", help="Validate disjoint single-writer scopes")
    p_scopes.add_argument("scopes", nargs="+", help="Write-scope paths or glob patterns")

    p_log = sub.add_parser("log-residual", help="Append a residual entry to residuals.jsonl")
    p_log.add_argument("--cell-id", required=True)
    p_log.add_argument("--scope", required=True)
    p_log.add_argument("--failure", required=True)
    p_log.add_argument("--fix", required=True)
    p_log.add_argument("--tier0-pass", type=_parse_bool, required=True)
    p_log.add_argument("--latency-ms", type=float, required=True)
    p_log.add_argument("--file", default=DEFAULT_RESIDUALS_FILE)

    p_query = sub.add_parser("query-residuals", help="Query past residuals by scope or text")
    p_query.add_argument("--scope", default=None)
    p_query.add_argument("--query", default=None)
    p_query.add_argument("--limit", type=int, default=10)
    p_query.add_argument("--file", default=DEFAULT_RESIDUALS_FILE)
    p_query.add_argument("--json", action="store_true")

    p_rec = sub.add_parser("record-skill", help="Record Tier-0 pass/fail + latency for a skill")
    p_rec.add_argument("--skill", required=True)
    p_rec.add_argument("--status", type=_parse_bool, required=True, help="pass/fail or true/false")
    p_rec.add_argument("--latency-ms", type=float, required=True)
    p_rec.add_argument("--file", default=DEFAULT_SKILLS_FILE)

    p_sum = sub.add_parser("summarize-skills", help="Summarize skill pass rate and avg latency")
    p_sum.add_argument("--file", default=DEFAULT_SKILLS_FILE)
    p_sum.add_argument("--json", action="store_true")

    p_gate = sub.add_parser("run-gate", help="Run Tier-0 gate and auto-log residual on failure")
    p_gate.add_argument("--cmd", default=None)
    p_gate.add_argument("--cell-id", default="tier0-gate")
    p_gate.add_argument("--scope", default=".")
    p_gate.add_argument("--residuals-file", default=DEFAULT_RESIDUALS_FILE)
    p_gate.add_argument("--timeout", type=float, default=120.0)

    p_set_reg = sub.add_parser("set-regime", help="Initialize or update regime.json")
    p_set_reg.add_argument("--id", required=True, dest="regime_id")
    p_set_reg.add_argument("--goal", required=True)
    p_set_reg.add_argument("--gate-cmd", default=None)
    p_set_reg.add_argument("--scopes", nargs="+", default=["."])
    p_set_reg.add_argument("--max-cycles", type=int, default=3)
    p_set_reg.add_argument("--cycle", type=int, default=0)
    p_set_reg.add_argument("--status", default="active")
    p_set_reg.add_argument("--file", default=DEFAULT_REGIME_FILE)

    p_reg_stat = sub.add_parser("regime-status", help="Show regime state and matching residuals")
    p_reg_stat.add_argument("--file", default=DEFAULT_REGIME_FILE)
    p_reg_stat.add_argument("--residuals-file", default=DEFAULT_RESIDUALS_FILE)
    p_reg_stat.add_argument("--limit", type=int, default=10)
    p_reg_stat.add_argument("--json", action="store_true")

    p_step_reg = sub.add_parser("step-regime", help="Increment cycle, run regime gate, update status")
    p_step_reg.add_argument("--file", default=DEFAULT_REGIME_FILE)
    p_step_reg.add_argument("--residuals-file", default=DEFAULT_RESIDUALS_FILE)
    p_step_reg.add_argument("--timeout", type=float, default=120.0)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "check-scopes":
        conflicts = check_scopes(args.scopes)
        if conflicts:
            for a, b in conflicts:
                print(f"CONFLICT: '{a}' overlaps '{b}'", file=sys.stderr)
            return 1
        print(f"OK: {len(args.scopes)} disjoint scopes")
        return 0

    if args.command == "log-residual":
        entry = log_residual(
            cell_id=args.cell_id,
            scope=args.scope,
            failure=args.failure,
            fix=args.fix,
            tier0_pass=args.tier0_pass,
            latency_ms=args.latency_ms,
            residuals_file=args.file,
        )
        print(json.dumps(entry, ensure_ascii=False))
        return 0

    if args.command == "query-residuals":
        results = query_residuals(
            scope=args.scope,
            query=args.query,
            residuals_file=args.file,
            limit=args.limit,
        )
        if args.json:
            print(json.dumps(results, ensure_ascii=False, indent=2))
        elif not results:
            print("No matching residuals.")
        else:
            for r in results:
                status = "PASS" if r.get("tier0_pass") else "FAIL"
                print(
                    f"[{r.get('ts')}] ({status}, {r.get('latency_ms')}ms) "
                    f"cell={r.get('cell_id')} scope={r.get('scope')} | "
                    f"failure={r.get('failure')} -> fix={r.get('fix')}"
                )
        return 0

    if args.command == "record-skill":
        entry = record_skill(
            skill=args.skill,
            tier0_pass=args.status,
            latency_ms=args.latency_ms,
            skills_file=args.file,
        )
        print(json.dumps(entry, ensure_ascii=False))
        return 0

    if args.command == "summarize-skills":
        summary = summarize_skills(skills_file=args.file)
        if args.json:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        elif not summary:
            print("No skill metrics recorded.")
        else:
            for name, s in summary.items():
                print(
                    f"{name}: pass_rate={s['pass_rate']*100:.1f}% "
                    f"({s['passes']}/{s['runs']}), avg_latency={s['avg_latency_ms']:.1f}ms"
                )
        return 0

    if args.command == "run-gate":
        rc, latency_ms, out, err = run_gate(
            cmd=args.cmd,
            cell_id=args.cell_id,
            scope=args.scope,
            residuals_file=args.residuals_file,
            timeout=args.timeout,
        )
        if out:
            print(out, end="" if out.endswith("\n") else "\n")
        if err:
            print(err, end="" if err.endswith("\n") else "\n", file=sys.stderr)
        tag = "GATE PASS" if rc == 0 else "GATE FAIL (residual logged)"
        print(f"[{tag}] rc={rc} latency={latency_ms:.1f}ms")
        return rc

    if args.command == "set-regime":
        try:
            regime = set_regime(
                regime_id=args.regime_id,
                goal=args.goal,
                gate_cmd=args.gate_cmd,
                scopes=args.scopes,
                max_cycles=args.max_cycles,
                cycle=args.cycle,
                status=args.status,
                regime_file=args.file,
            )
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(regime, ensure_ascii=False, indent=2))
        return 0

    if args.command == "regime-status":
        regime, residuals = regime_status(
            regime_file=args.file,
            residuals_file=args.residuals_file,
            limit=args.limit,
        )
        if regime is None:
            print(f"No valid regime found at {args.file}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps({"regime": regime, "residuals": residuals}, ensure_ascii=False, indent=2))
        else:
            print(
                f"Regime '{regime.get('id')}' status={regime.get('status')} "
                f"cycle={regime.get('cycle')}/{regime.get('max_cycles')} "
                f"scopes={regime.get('scopes')}"
            )
            print(f"Goal: {regime.get('goal')}")
            if not residuals:
                print("Matching residuals: none")
            else:
                print(f"Matching residuals ({len(residuals)}):")
                for r in residuals:
                    st = "PASS" if r.get("tier0_pass") else "FAIL"
                    print(
                        f"  [{r.get('ts')}] ({st}, {r.get('latency_ms')}ms) "
                        f"cell={r.get('cell_id')} scope={r.get('scope')} | "
                        f"failure={r.get('failure')} -> fix={r.get('fix')}"
                    )
        return 0

    if args.command == "step-regime":
        try:
            rc, regime, latency_ms, out, err = step_regime(
                regime_file=args.file,
                residuals_file=args.residuals_file,
                timeout=args.timeout,
            )
        except FileNotFoundError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        if out:
            print(out, end="" if out.endswith("\n") else "\n")
        if err:
            print(err, end="" if err.endswith("\n") else "\n", file=sys.stderr)
        print(
            f"[REGIME {regime.get('status').upper()}] id={regime.get('id')} "
            f"cycle={regime.get('cycle')}/{regime.get('max_cycles')} "
            f"rc={rc} latency={latency_ms:.1f}ms"
        )
        return rc

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
