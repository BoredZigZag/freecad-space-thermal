# SPDX-License-Identifier: MIT OR Apache-2.0
"""Measure the native sparse solve and bounded post-load inspection on the same field."""

import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import traceback

from check_numerical import hardware
from profile_support import ROOT, cmake_tools, revision, run
from release_candidate import call, digest, encoded, load, write


def check_json_limits(worker):
    from fcst_contracts import MAX_BYTES, MAX_MODEL_BYTES

    def exercise(args, raw, accepted):
        result = subprocess.run([str(worker), *args], input=raw, cwd=worker.parent,
                                capture_output=True, timeout=30)
        data = json.loads(result.stdout)
        if (result.stderr or result.returncode != (0 if accepted else 1)
                or data.get("status") != ("passed" if accepted else "failed")
                or not accepted and data.get("code") != "invalid_json"):
            raise ValueError("release_capacity_limit")
        return data

    fixtures = ROOT / "tests/fixtures/thermal"
    model = load(fixtures / "material-network.json")
    transient = dict(thermal_input=load(fixtures / "transient-single.json"),
                     transient=dict(start=0, end=2, output_times=[0, 1, 2],
                                    absolute_temperature_tolerance=1e-5, relative_temperature_tolerance=0))
    # Use valid documents at the exact byte boundary. One extra whitespace byte
    # remains valid JSON, so only the length check can reject the oversized copy.
    for args, value in [(("--contract", "model"), model["model"]), (("--thermal-prepare",), model),
                        (("--thermal-steady",), model), (("--thermal-transient",), transient)]:
        raw = encoded(value).ljust(MAX_MODEL_BYTES)
        exercise(args, raw, True)
        exercise(args, raw + b" ", False)
    operation = (ROOT / "tests/fixtures/contracts/operation-nested-expression.json").read_bytes().ljust(MAX_BYTES)
    exercise(("--contract", "operation"), operation, True)
    exercise(("--contract", "operation"), operation + b" ", False)
    return MAX_MODEL_BYTES


def check(subject, worker, logs):
    logs.mkdir(parents=True)
    hardware_profile = hardware()
    reference = load(ROOT / "ci/numerical-reference.json")["hardware"]
    env = dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    resources = {}
    run([str(subject), "--export-review"], logs, logs / "sparse.json",
        env=env, timeout=120, resources=resources)
    observed = load(logs / "sparse.json")
    if (observed["nodes"], observed["links"], observed["nonzeros"]) != (100_000, 1_000_000, 2_100_000):
        raise ValueError("release_performance_workload")
    info = call(worker, "--build-info")
    if (info["source_revision"] != revision() or observed["candidate"] != revision()
            or observed["configuration"] != "Release" or info["engine"] != "fcst_native"
            or observed["compiler_version"] != info["compiler_version"]):
        raise ValueError("release_performance_candidate")
    if (not math.isfinite(observed["solve_seconds"]) or not 0 < observed["solve_seconds"]
            or not math.isfinite(observed["maximum_error_K"]) or not 0 <= observed["maximum_error_K"] <= 1e-8):
        raise ValueError("release_performance_oracle")
    json_limit = check_json_limits(worker)
    application = {}
    run([sys.executable, str(ROOT / "tools/release_review.py"), str(worker)], logs, logs / "review.json",
        env=env, timeout=240, resources=application)
    review = load(logs / "review.json")
    policy = load(ROOT / "ci/release-qualification.json")
    if (review["review"]["topology_sha256"] != policy["topology_sha256"]
            or review["application"]["input_sha256"] != policy["network_sha256"]):
        raise ValueError("release_review_topology")
    return {"schema_version": 3, "candidate": revision(), "worker_sha256": digest(worker.read_bytes()),
            "model_json_limit_bytes": json_limit,
            "subject_sha256": digest(subject.read_bytes()),
            "workload_sha256": digest((ROOT / "engine/tests/release_subject.cpp").read_bytes()),
            "hardware_sha256": digest(encoded(hardware_profile)), "reference_hardware": hardware_profile == reference,
            "sparse": {**observed, "peak_worker_commit_bytes": resources["peak_process_commit_bytes"],
                       "targets_met": observed["solve_seconds"] <= 60
                       and resources["peak_process_commit_bytes"] <= 16 * 1024**3},
            "application_peak_commit_bytes": application["peak_process_commit_bytes"], **review}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--subject", type=Path)
    sources.add_argument("--build-dir", type=Path, help="Reuse the first Release worker build tree")
    for name in ("worker", "logs", "report"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    args.report.unlink(missing_ok=True)
    try:
        if args.build_dir:
            cmake, _ = cmake_tools()
            run([cmake, "--build", str(args.build_dir.resolve()), "--config", "Release",
                 "--target", "fcst-release-subject", "--parallel", "2"], ROOT,
                args.build_dir / "subject-build.log", timeout=300)
            args.subject = args.build_dir / "Release/fcst-release-subject.exe"
        write(args.report, check(args.subject.resolve(), args.worker.resolve(), args.logs.resolve()))
    except Exception:
        args.logs.mkdir(parents=True, exist_ok=True)
        (args.logs / "performance-error.log").write_text(traceback.format_exc(), encoding="utf-8")
        print("WP-19 performance observation failed. Raw diagnostics retained locally.")
        raise SystemExit(1)
