# SPDX-License-Identifier: MIT OR Apache-2.0
"""Parse workflow YAML and verify foundation security/coverage invariants."""
import re
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


def validate_public_workflow(document):
    assert document.get("permissions") == {"contents": "read"}, "Non-minimal default permissions"
    assert set(document["on"]) <= {"push", "pull_request", "workflow_dispatch"}, "Unexpected privileged trigger"
    assert document.get("jobs"), "No workflow jobs"
    for job in document["jobs"].values():
        assert "permissions" not in job, "Job overrides read-only permissions"
        runner = job["runs-on"]
        if runner == "${{ matrix.os }}":
            matrix = job["strategy"]["matrix"]
            runners = list(matrix.get("os", []))
            # Includes may introduce an additional OS even with an explicit axis.
            for row in matrix.get("include", []):
                if "os" in row or "os" not in matrix:
                    runners.append(row.get("os"))
            assert runners and set(runners) == {"windows-2022"}, "Unexpected matrix runner"
        else:
            assert runner == "windows-2022", "Unexpected workflow runner"


def validate():
    workflows = {}
    for path in sorted((ROOT / ".github/workflows").iterdir()):
        if path.suffix not in {".yml", ".yaml"}:
            continue
        document = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        workflows[path.name] = document
        validate_public_workflow(document)
        assert document["concurrency"] == {
            "group": "${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}",
            "cancel-in-progress": "${{ github.event_name == 'pull_request' }}"}, "Obsolete PR runs not cancelled safely"
        assert document["on"]["push"]["branches"] == ["main", "release/**"], "Duplicate branch/PR workflows"
        for job in document["jobs"].values():
            for step in job.get("steps", []):
                if "run" in step:
                    assert isinstance(step["run"], str), "Run must be a scalar string"
                if "uses" in step:
                    assert re.fullmatch(r"actions/[a-z-]+(?:/(?:restore|save))?@[a-f0-9]{40}", step["uses"]), "Unpinned workflow dependency"
            steps = job.get("steps", [])
            for index, step in enumerate(steps):
                if step.get("uses", "").startswith("actions/cache/"):
                    assert step["with"]["path"] == ".local/public-download-cache", "Unsafe online cache path"
                    assert "restore-keys" not in step["with"], "Unbounded cache fallback"
                    assert "hashFiles(" in step["with"]["key"] and "ci/publication-policy.json" in step["with"]["key"], "Cache lock/policy identity absent"
                    if step["uses"].startswith("actions/cache/save@"):
                        assert "success()" in step.get("if", "") and "steps.cache-clear.outcome == 'success'" in step["if"], "Cache save lacks exact-byte clearance"
                        assert index > 0 and steps[index-1].get("id") == "cache-clear" and "cache_downloads.py seal" in steps[index-1].get("run", ""), "Cache clearance must immediately precede upload"
    workflow = workflows["ci.yml"]
    for job in workflow["jobs"].values():
        for step in job.get("steps", []):
            if step.get("uses", "").startswith("actions/checkout@"):
                assert step.get("with", {}).get("ref") == "${{ github.event.pull_request.head.sha || github.sha }}", "Every handoff job must test the same published candidate"
    presets = [row["preset"] for row in workflow["jobs"]["build"]["strategy"]["matrix"]["include"]]
    assert sorted(presets) == ["windows-debug", "windows-release"], "Windows-only build matrix required"
    budgets = {row["preset"]: row.get("acceptance_jobs") for row in workflow["jobs"]["build"]["strategy"]["matrix"]["include"]}
    assert budgets == {"windows-debug": "3", "windows-release": "2"}, "Reviewed acceptance worker budgets required"
    assert workflow["jobs"]["gate"]["if"] == "always()", "Aggregate gate can be skipped"
    assert set(workflow["jobs"]["gate"]["needs"]) == {"build", "host", "dependencies", "dwg"}, "Profile jobs absent from required gate"
    native=workflow['jobs']['dwg']['steps']
    assert any('build_independent_dwg.py' in step.get('run','') for step in native), 'Independent backend build absent'
    assert any('publication_preflight.py' in step.get('run','') and 'dwg-backend.json' in step['run'] for step in native), 'Native report lacks clearance'
    assert any(step.get('with',{}).get('name')=='foundation-dwg' for step in native), 'Native report absent from handoff'
    assert workflow["jobs"]["host"]["strategy"]["matrix"]["os"] == ["windows-2022"], "Windows-only host matrix required"
    assert "spatial.json" in str(workflow["jobs"]["build"]), "Spatial reports absent"
    assert "jobs.json" in str(workflow["jobs"]["build"]), "WP-06 lifecycle reports absent"
    build_steps = workflow["jobs"]["build"]["steps"]
    assert workflow["jobs"]["build"]["timeout-minutes"] == "60", "Worker benchmark lacks a bounded job deadline"
    inputs = workflow["on"]["workflow_dispatch"]["inputs"]
    assert set(inputs) == {"benchmark_workers"} and inputs["benchmark_workers"]["type"] == "boolean" and inputs["benchmark_workers"]["default"] == "false", "Benchmark must be opt-in"
    guard = "github.event_name == 'workflow_dispatch' && inputs.benchmark_workers && matrix.preset == 'windows-debug'"
    assert any(guard + " && '--paired-workers' || ''" in step.get("run", "") for step in build_steps), "Paired driver dispatch guard absent"
    evidence = ".local/worker-benchmark/${{ github.run_id }}-${{ github.run_attempt }}/*.json"
    exact_files = [evidence.replace("*.json", f"attempt-{i}.json") for i in range(5)] + [evidence.replace("*.json", "summary.json")]
    uploads = [(index, step) for index, step in enumerate(build_steps) if step.get("with", {}).get("name") == "worker-benchmark"]
    assert len(uploads) == 1, "Paired evidence upload missing or duplicated"
    index, upload = uploads[0]
    clearance = build_steps[index-1]
    assert (upload["with"]["path"].splitlines() == exact_files and upload["if"] == "success() && " + guard + " && steps.benchmark-clear.outcome == 'success'"
            and clearance.get("id") == "benchmark-clear" and clearance.get("if") == guard
            and clearance.get("run") == "python tools/publication_preflight.py" + "".join(" --file " + path for path in exact_files)), "Paired evidence lacks exact clearance"
    assert workflow["jobs"]["build"]["needs"] == "unit", "Unit receipt lacks a current-run owner"
    assert any('--unit-report .local/unit-owner/unit-tests.json' in step.get('run','') and '--jobs ${{ matrix.acceptance_jobs }}' in step['run'] for step in build_steps), "Bounded current-run verification absent"
    units = workflow["jobs"]["unit"]["steps"]
    assert any('check_security.py --report .local/unit/unit-tests.json' in step.get('run','') for step in units), "Complete unit owner absent"
    assert any('publication_preflight.py --file .local/unit/unit-tests.json' in step.get('run','') for step in units), "Unit receipt lacks clearance"
    assert any('mcp-requirements.lock' in step.get('run','') for step in build_steps), 'MCP SDK lock absent'
    assert any('publication_preflight.py' in step.get('run','') and 'mcp.json' in step['run'] for step in build_steps), 'MCP report lacks clearance'
    assert any('mcp.json' in step.get('with',{}).get('path','') for step in build_steps if step.get('uses','').startswith('actions/upload-artifact@')), 'MCP report absent'
    assert any('publication_preflight.py' in step.get('run','') and 'radiation.json' in step['run'] for step in build_steps), 'WP-12 report lacks clearance'
    assert any('radiation.json' in step.get('with',{}).get('path','') for step in build_steps if step.get('uses','').startswith('actions/upload-artifact@')), 'WP-12 report absent'

    assert any('publication_preflight.py' in step.get('run','') and 'thermal.json' in step['run'] for step in build_steps), 'WP-11 preparation report lacks clearance'
    assert any('thermal.json' in step.get('with',{}).get('path','') for step in build_steps if step.get('uses','').startswith('actions/upload-artifact@')), 'WP-11 preparation report absent'
    assert any('publication_preflight.py' in step.get('run','') and 'thermal-references.json' in step['run'] for step in build_steps), 'Independent reference report lacks clearance'
    assert any('thermal-references.json' in step.get('with',{}).get('path','') for step in build_steps if step.get('uses','').startswith('actions/upload-artifact@')), 'Independent reference report absent'
    assert any("publication_preflight.py" in step.get("run", "") and "exchange.json" in step["run"] for step in build_steps), "WP-07 report lacks pre-upload clearance"
    assert any("exchange.json" in step.get("with", {}).get("path", "") for step in build_steps if step.get("uses", "").startswith("actions/upload-artifact@")), "WP-07 report absent"
    assert any("publication_preflight.py" in step.get("run", "") and "td.json" in step["run"] for step in build_steps), "WP-08 report lacks pre-upload clearance"
    assert any("td.json" in step.get("with", {}).get("path", "") for step in build_steps if step.get("uses", "").startswith("actions/upload-artifact@")), "WP-08 report absent"
    assert any('publication_preflight.py' in step.get('run','') and 'esatan.json' in step['run'] for step in build_steps), 'WP-09 report lacks pre-upload clearance'
    assert any('esatan.json' in step.get('with',{}).get('path','') for step in build_steps if step.get('uses','').startswith('actions/upload-artifact@')), 'WP-09 report absent'
    assert "fem_probe.py" in str(workflow["jobs"]["host"]), "FEM probes absent"
    assert "check_foundation_handoff.py" in str(workflow["jobs"]["gate"]), "TST-022 aggregate absent"
    packages = workflow["jobs"]["dependencies"]["strategy"]["matrix"]
    assert packages["os"] == ["windows-2022"], "Windows-only package matrix required"
    assert set(packages["candidate"]) == {"sundials", "hdf5", "embree", "occt"}, "Incorrect active Windows package candidates"
    assert packages.get("include") == [
        {"candidate": "sundials", "compiler_jobs": "2"}, {"candidate": "hdf5", "compiler_jobs": "2"},
        {"candidate": "embree", "compiler_jobs": "4"}, {"candidate": "occt", "compiler_jobs": "4"}], "Reviewed compiler worker budgets required"
    assert any('--jobs 2' in step.get('run','') for step in workflow['jobs']['dependencies']['steps']), "Bounded dependency compilation absent"
    assert any('--compiler-jobs ${{ matrix.compiler_jobs }}' in step.get('run','') for step in workflow['jobs']['dependencies']['steps']), "Bounded compiler budget absent"
    gate_steps = workflow['jobs']['gate']['steps']
    assert any('summarize_ci_performance.py' in step.get('run','') for step in gate_steps), "Continuous CI timing comparison absent"
    assert any('publication_preflight.py' in step.get('run','') and '--file .local/ci-performance.json' in step['run'] for step in gate_steps), "CI performance summary lacks publication clearance"
    assert any('qualify --gate P0' in step.get('run','') for step in gate_steps), 'P0 aggregate absent'
    assert any('publication_preflight.py' in step.get('run','') and '--file .local/p0.json' in step['run'] for step in gate_steps), 'P0 aggregate lacks publication clearance'
    assert any('.local/p0.json' in step.get('with',{}).get('path','') for step in gate_steps if step.get('uses','').startswith('actions/upload-artifact@')), 'P0 aggregate report absent'
    release = workflows["release-qualification.yml"]
    candidate = release["jobs"]["candidate"]
    assert candidate["if"] == "github.event_name != 'push' || startsWith(github.ref, 'refs/heads/release/')"
    assert "permissions" not in candidate and candidate.get("timeout-minutes") == "25"
    release_steps = candidate["steps"]
    assert all(step.get("with", {}).get("ref") == "${{ github.event.pull_request.head.sha || github.sha }}"
               and step["with"].get("persist-credentials") == "false"
               for step in release_steps if step.get("uses", "").startswith("actions/checkout@"))
    assert any("release_candidate.py build" in step.get("run", "") for step in release_steps)
    assert any("release_candidate.py smoke" in step.get("run", "") for step in release_steps)
    assert any("check_release_security.py" in step.get("run", "") for step in release_steps)
    assert any("check_release_performance.py" in step.get("run", "") for step in release_steps)
    assert any("cache_downloads.py prepare --lock ci/requirements.lock --lock ci/mcp-requirements.lock"
               in step.get("run", "") for step in release_steps), "Release job restores the unit wheel cache"
    uploads = [i for i, step in enumerate(release_steps) if step.get("uses", "").startswith("actions/upload-artifact@")]
    assert len(uploads) == 1
    upload = release_steps[uploads[0]]
    clear = release_steps[uploads[0] - 1]
    paths = [".local/wp19/assets/release-manifest.json", ".local/wp19/assets/asset-clearance.json",
             ".local/wp19/smoke.json", ".local/wp19/security.json", ".local/wp19/performance.json"]
    assert (upload["if"] == "success() && steps.clear.outcome == 'success'" and clear["id"] == "clear"
            and upload["with"]["path"].splitlines() == paths
            and clear["run"] == "python tools/publication_preflight.py" + "".join(" --file " + path for path in paths))


if __name__ == "__main__":
    try:
        validate()
        print("Workflow structure: passed")
    except (AssertionError, KeyError, TypeError, OSError, yaml.YAMLError):
        print("Workflow structure: failed")
        raise SystemExit(1)
