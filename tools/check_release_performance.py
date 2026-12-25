# SPDX-License-Identifier: MIT OR Apache-2.0
"""Measure the frozen WP-19 sparse workload and record application capacity holds."""

import argparse
import math
import os
from pathlib import Path
import subprocess

from check_numerical import hardware
from profile_support import ROOT, revision, run
from release_candidate import call, digest, encoded, load, write


def check(subject, worker, logs):
    logs.mkdir(parents=True, exist_ok=True)
    hardware_profile = hardware()
    reference = load(ROOT / "ci/numerical-reference.json")["hardware"]
    env = dict(os.environ, OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    resources = {}
    run([str(subject)], logs, logs / "sparse.json", env=env, timeout=120, resources=resources)
    observed = load(logs / "sparse.json")
    if (observed["nodes"], observed["links"], observed["nonzeros"]) != (100_000, 1_000_000, 2_100_000):
        raise ValueError("release_performance_workload")
    info = call(worker, "--build-info")
    if info["source_revision"] != revision():
        raise ValueError("release_performance_candidate")
    if (not math.isfinite(observed["solve_seconds"]) or not 0 < observed["solve_seconds"]
            or not math.isfinite(observed["maximum_error_K"]) or not 0 <= observed["maximum_error_K"] <= 1e-8):
        raise ValueError("release_performance_oracle")
    # Current schema limits are exercised on the real worker entry point.
    from fcst_contracts import MAX_BYTES
    excess = b" " * MAX_BYTES + b"{}"
    rejected = subprocess.run([str(worker), "--contract", "model"], input=excess,
                              cwd=worker.parent, capture_output=True, timeout=30)
    if rejected.returncode != 1:
        raise ValueError("release_capacity_limit")
    return {"schema_version": 1, "candidate": revision(), "worker_sha256": digest(worker.read_bytes()),
            "subject_sha256": digest(subject.read_bytes()),
            "workload_sha256": digest((ROOT / "engine/tests/release_subject.cpp").read_bytes()),
            "hardware_sha256": digest(encoded(hardware_profile)), "reference_hardware": hardware_profile == reference,
            "sparse": {**observed, "peak_worker_commit_bytes": resources["peak_process_commit_bytes"],
                       "targets_met": observed["solve_seconds"] <= 60
                       and resources["peak_process_commit_bytes"] <= 16 * 1024**3},
            "application_inspection": "contract_input_capacity_hold",
            "large_application_paging": "contract_input_capacity_hold"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("subject", "worker", "logs", "report"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    args.report.unlink(missing_ok=True)
    try:
        write(args.report, check(args.subject.resolve(), args.worker.resolve(), args.logs.resolve()))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        print("WP-19 performance observation failed. Raw diagnostics retained locally.")
        raise SystemExit(1)
