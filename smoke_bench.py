#!/usr/bin/env python3
"""Fast deterministic Tier-0 smoke test for antigravity-multi-agent-bots (v36)."""

import importlib
import json
import os
import subprocess
import sys
import tempfile
import time

REPO_DIR = os.path.dirname(os.path.abspath(__file__))


def test_subagents_schema() -> None:
    path = os.path.join(REPO_DIR, "subagents.json")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data.get("version") == "v36", f"Expected version v36, got {data.get('version')}"
    assert isinstance(data.get("civilisation_protocol"), dict), "Missing civilisation_protocol block"
    for key in (
        "cell_topology",
        "optimistic_execution",
        "write_ownership",
        "stigmergy_and_budget",
        "tier_rules",
        "temporal_lenses",
    ):
        assert key in data["civilisation_protocol"], f"Missing protocol key: {key}"

    agents = {a["name"]: a for a in data.get("agents", [])}
    expected_agents = {"neon", "carbon", "non_ai_factor", "hydrogen", "past", "present", "future"}
    assert set(agents.keys()) == expected_agents, f"Unexpected agent set: {set(agents.keys())}"

    for name, agent in agents.items():
        for field in ("name", "recommended_model", "enable_write_tools", "description", "system_prompt"):
            assert field in agent, f"Agent '{name}' missing field '{field}'"

    for ro_name in ("non_ai_factor", "hydrogen", "past", "present", "future"):
        assert agents[ro_name]["enable_write_tools"] is False, (
            f"{ro_name} must have enable_write_tools: false"
        )
    assert agents["neon"]["enable_write_tools"] is True, "neon must have enable_write_tools: true"
    assert agents["carbon"]["enable_write_tools"] is True, "carbon must have enable_write_tools: true"


def test_docs_sync() -> None:
    agent_sys = os.path.join(REPO_DIR, "AGENT_SYSTEM.md")
    with open(agent_sys, "r", encoding="utf-8") as f:
        content = f.read()

    assert "/home/antigravity/non_ai_factor_local.py" not in content, (
        "AGENT_SYSTEM.md still contains stale non_ai_factor_local.py path"
    )
    assert "v36" in content, "AGENT_SYSTEM.md missing v36 reference"
    assert "hydrogen" in content.lower(), "AGENT_SYSTEM.md missing hydrogen"
    assert "residuals.jsonl" in content, "AGENT_SYSTEM.md missing residuals.jsonl convention"
    for term in ("past", "present", "future", "temporal-brief"):
        assert term in content.lower(), f"AGENT_SYSTEM.md missing {term}"


def test_local_runner() -> None:
    if REPO_DIR not in sys.path:
        sys.path.insert(0, REPO_DIR)
    mod = importlib.import_module("non_ai_factor_local")
    assert hasattr(mod, "run_non_ai_factor"), "Missing run_non_ai_factor"
    assert mod.DEFAULT_THREADS == min(4, os.cpu_count() or 2), "Unexpected DEFAULT_THREADS"

    # Missing model should raise FileNotFoundError cleanly
    try:
        mod.run_non_ai_factor("ping", model_path="/nonexistent/model.gguf")
        raise AssertionError("Expected FileNotFoundError for missing GGUF model")
    except FileNotFoundError:
        pass

    script = os.path.join(REPO_DIR, "non_ai_factor_local.py")
    proc = subprocess.run(
        [sys.executable, script, "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--threads" in proc.stdout, "--help output missing --threads flag"


def test_civilisation_runtime() -> None:
    if REPO_DIR not in sys.path:
        sys.path.insert(0, REPO_DIR)
    civ = importlib.import_module("civilisation")
    civ_script = os.path.join(REPO_DIR, "civilisation.py")

    # 1. check-scopes: disjoint pass & overlap reject (both API and CLI)
    assert civ.check_scopes(["src/a.py", "tests/test_a.py", "docs/"]) == []
    assert civ.check_scopes(["src/*.py", "src/*.txt"]) == []
    assert civ.check_scopes(["src/*.py", "src/sub/"]) == []
    assert civ.check_scopes(["src/*.py", "src/a.py"]) != []
    assert civ.check_scopes(["src/**", "src/sub/b.py"]) != []
    assert civ.check_scopes(["**/*.py", "src/sub/"]) != []
    assert civ.check_scopes(["src/*/*.py", "src/sub/"]) != []
    assert civ.check_scopes(["a/**/file.py", "a/file.py"]) != []
    assert civ.check_scopes(["src/../a.py", "a.py"]) != []

    ok_proc = subprocess.run(
        [sys.executable, civ_script, "check-scopes", "src/a.py", "tests/test_a.py"],
        capture_output=True,
        text=True,
    )
    assert ok_proc.returncode == 0, f"Expected exit 0 for disjoint scopes, got {ok_proc.returncode}"

    bad_proc = subprocess.run(
        [sys.executable, civ_script, "check-scopes", "src/", "src/a.py"],
        capture_output=True,
        text=True,
    )
    assert bad_proc.returncode != 0, "Expected non-zero exit for overlapping scopes"

    with tempfile.TemporaryDirectory() as tmpdir:
        res_file = os.path.join(tmpdir, "residuals.jsonl")
        skills_file = os.path.join(tmpdir, "skills_metrics.jsonl")

        # 2. log-residual & query-residuals (+ malformed JSONL resilience)
        civ.log_residual(
            cell_id="cell-1",
            scope="src/a.py",
            failure="missing import",
            fix="added import os",
            tier0_pass=True,
            latency_ms=12.5,
            residuals_file=res_file,
        )
        with open(res_file, "a", encoding="utf-8") as f:
            f.write("{broken json line\n")
            f.write('"not a dict"\n')
        civ.log_residual(
            cell_id="cell-2",
            scope="docs/README.md",
            failure="typo",
            fix="fixed typo",
            tier0_pass=True,
            latency_ms=5.0,
            residuals_file=res_file,
        )
        assert len(civ._read_jsonl(res_file)) == 2
        by_scope = civ.query_residuals(scope="src/", residuals_file=res_file)
        assert len(by_scope) == 1 and by_scope[0]["cell_id"] == "cell-1"
        by_query = civ.query_residuals(query="import", residuals_file=res_file)
        assert len(by_query) == 1 and by_query[0]["fix"] == "added import os"

        # 3. record-skill & summarize-skills (+ malformed/incomplete line resilience)
        civ.record_skill("fast_patch", True, 100.0, skills_file=skills_file)
        with open(skills_file, "a", encoding="utf-8") as f:
            f.write("{corrupt\n")
            f.write('{"tier0_pass": true}\n')
        civ.record_skill("fast_patch", False, 200.0, skills_file=skills_file)
        summary = civ.summarize_skills(skills_file=skills_file)
        assert summary["fast_patch"]["runs"] == 2
        assert summary["fast_patch"]["passes"] == 1
        assert summary["fast_patch"]["pass_rate"] == 0.5
        assert summary["fast_patch"]["avg_latency_ms"] == 150.0

        # 4. run-gate failure auto-logs residual (shell=False)
        rc, _, _, _ = civ.run_gate(
            cmd=[sys.executable, "-c", "import sys; sys.exit(1)"],
            cell_id="gate-test",
            scope="src/a.py",
            residuals_file=res_file,
            cwd=tmpdir,
        )
        assert rc == 1
        logged = civ.query_residuals(query="gate-test", residuals_file=res_file)
        assert len(logged) == 1 and logged[0]["tier0_pass"] is False


def test_regime_lifecycle() -> None:
    if REPO_DIR not in sys.path:
        sys.path.insert(0, REPO_DIR)
    civ = importlib.import_module("civilisation")
    civ_script = os.path.join(REPO_DIR, "civilisation.py")

    with tempfile.TemporaryDirectory() as tmpdir:
        reg_file = os.path.join(tmpdir, "regime.json")
        res_file = os.path.join(tmpdir, "residuals.jsonl")

        # 1. Overlapping scopes rejected on set-regime
        try:
            civ.set_regime(
                regime_id="bad-reg",
                goal="should fail",
                scopes=["src/", "src/a.py"],
                regime_file=reg_file,
            )
            raise AssertionError("Expected ValueError for overlapping regime scopes")
        except ValueError:
            pass

        # 2. set-regime + step-regime pass -> converged
        reg = civ.set_regime(
            regime_id="pass-reg",
            goal="verify pass",
            gate_cmd=[sys.executable, "-c", "print('ok')"],
            scopes=["src/a.py", "tests/test_a.py"],
            max_cycles=3,
            regime_file=reg_file,
        )
        assert reg["status"] == "active" and reg["cycle"] == 0

        rc, updated, _, _, _ = civ.step_regime(
            regime_file=reg_file,
            residuals_file=res_file,
            cwd=tmpdir,
        )
        assert rc == 0
        assert updated["cycle"] == 1
        assert updated["status"] == "converged"

        # 3. set-regime + step-regime fail -> active -> stuck_escalate
        civ.set_regime(
            regime_id="fail-reg",
            goal="verify escalation",
            gate_cmd=[sys.executable, "-c", "import sys; sys.exit(1)"],
            scopes=["src/a.py", "docs/"],
            max_cycles=2,
            regime_file=reg_file,
        )
        rc1, st1, _, _, _ = civ.step_regime(regime_file=reg_file, residuals_file=res_file, cwd=tmpdir)
        assert rc1 == 1 and st1["cycle"] == 1 and st1["status"] == "active"

        # Test CLI step-regime on final cycle -> non-zero exit & stuck_escalate
        proc = subprocess.run(
            [
                sys.executable,
                civ_script,
                "step-regime",
                "--file",
                reg_file,
                "--residuals-file",
                res_file,
            ],
            capture_output=True,
            text=True,
        )
        assert proc.returncode == 1
        cur, matched = civ.regime_status(regime_file=reg_file, residuals_file=res_file)
        assert cur is not None
        assert cur["cycle"] == 2 and cur["status"] == "stuck_escalate"
        assert len(matched) == 2

        # 4. temporal-brief returns past/present/future and gate_budget_ms breach fails Tier-0
        civ.set_regime(
            regime_id="budget-reg",
            goal="verify gate_budget_ms and temporal-brief",
            gate_cmd=[sys.executable, "-c", "import time; time.sleep(0.05)"],
            scopes=["src/a.py"],
            max_cycles=2,
            gate_budget_ms=5.0,
            enforce_scopes=True,
            regime_file=reg_file,
        )
        brief = civ.temporal_brief(
            regime_file=reg_file,
            residuals_file=res_file,
            cwd=tmpdir,
        )
        assert "past" in brief and "present" in brief and "future" in brief
        assert brief["future"]["gate_budget_ms"] == 5.0
        assert brief["future"]["enforce_scopes"] is True
        assert brief["present"]["scopes_clean"] is True

        brief_proc = subprocess.run(
            [
                sys.executable,
                civ_script,
                "temporal-brief",
                "--file",
                reg_file,
                "--residuals-file",
                res_file,
                "--json",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        brief_json = json.loads(brief_proc.stdout)
        assert brief_json["future"]["cycle_progress"] == "0/2"

        rc_budget, st_budget, lat_budget, _, _ = civ.step_regime(
            regime_file=reg_file,
            residuals_file=res_file,
            cwd=tmpdir,
        )
        assert rc_budget == 1, f"Expected rc=1 on gate_budget_ms breach, got {rc_budget}"
        assert lat_budget > 5.0
        assert st_budget["status"] == "active"
        budget_res = civ.query_residuals(query="gate_budget_ms", residuals_file=res_file)
        assert len(budget_res) >= 1 and budget_res[0]["tier0_pass"] is False

        # 5. Corrupt regime.json handled safely (JSONDecodeError)
        with open(reg_file, "w", encoding="utf-8") as f:
            f.write("{corrupt json")
        bad_reg, bad_res = civ.regime_status(regime_file=reg_file, residuals_file=res_file)
        assert bad_reg is None and bad_res == []


def main() -> None:
    t0 = time.perf_counter()
    tests = [
        ("subagents_schema", test_subagents_schema),
        ("docs_sync", test_docs_sync),
        ("local_runner", test_local_runner),
        ("civilisation_runtime", test_civilisation_runtime),
        ("regime_lifecycle", test_regime_lifecycle),
    ]
    for name, fn in tests:
        fn()
        print(f"[PASS] {name}")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    print(f"All {len(tests)} smoke checks passed in {elapsed_ms:.1f} ms")


if __name__ == "__main__":
    main()
