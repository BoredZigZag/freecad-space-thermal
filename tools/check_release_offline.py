# SPDX-License-Identifier: MIT OR Apache-2.0
"""Qualify exact candidate and prior Windows assets on a disconnected machine."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import traceback

from profile_support import ROOT, cmake_tools, revision, run
from release_candidate import (INSTALL, NATIVE, POLICY_PATH, Scanner, digest, encoded,
                               files_in_zip, installed_matches, lifecycle, load, native_acceptance,
                               read_assets, write)


def disconnected():
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-Command",
                             "$ErrorActionPreference='Stop'; "
                             "if (@(Get-NetAdapter -IncludeHidden | Where-Object Status -eq 'Up').Count) { exit 1 }"],
                            capture_output=True, timeout=30)
    if result.returncode or result.stderr:
        raise ValueError("release_machine_connected")


def prepare_host(archive, wheel, folder):
    profile = load(ROOT / "ci/host-profile.json")["platforms"]["Windows"]
    if archive.stat().st_size != profile["bytes"] or digest(archive.read_bytes()) != profile["sha256"]:
        raise ValueError("release_host_digest")
    cmake, _ = cmake_tools()
    host = folder / "host"
    host.mkdir()
    run([cmake, "-E", "tar", "xf", str(archive)], host, folder / "host-extract.log", timeout=300)
    executables = list(host.glob("*/bin/FreeCAD.exe"))
    if len(executables) != 1:
        raise ValueError("release_host_identity")
    from cache_downloads import wheel_hashes
    # Use the same reviewed wheel lock as Foundation and keep the wheel's
    # third-party notices and bundled HDF5 runtime with the staged dependency.
    raw = wheel.read_bytes()
    pins = wheel_hashes([ROOT / "ci/requirements.lock"])
    if wheel.name != "h5py-3.12.1-cp311-cp311-win_amd64.whl" or digest(raw) not in pins[("h5py", "3.12.1")]:
        raise ValueError("release_host_runtime_digest")
    runtime = folder / "runtime"
    for name, data in files_in_zip(raw).items():
        path = runtime / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return executables[0], runtime, profile["sha256"], digest(raw)


def host_acceptance(active, host, runtime, worker, logs, *, candidate=None):
    from check_host import check
    report = logs / "host.json"
    check(worker, report, installed_addon=active / "FCST", installed_host=host,
          runtime=runtime, workspace=logs / "gui", worker_candidate=candidate)
    return load(report)


def compatibility(worker, logs):
    from fcst_app.persistence import Package, downgrade_export, migrate_project, semantic_hash
    from fcst_host.review import example_model
    from fcst_contracts import ContractError
    from fcst_tools.mcp import assess

    model = example_model()
    legacy = logs / "legacy.json"
    legacy.write_bytes(downgrade_export(Package.create(model), "0.9"))
    migrated = logs / "migrated.fcst"
    migrate_project(legacy, migrated)
    converted = Package.open(migrated)
    if (semantic_hash(converted.model) != semantic_hash(model)
            or converted.files["sources/migration-input.json"] != legacy.read_bytes()):
        raise ValueError("release_migration")
    too_new = {**model, "minimum_reader": "999.0.0"}
    try:
        Package.create(too_new)
    except ContractError as error:
        if error.diagnostic.code != "version":
            raise
    else:
        raise ValueError("release_minimum_reader")
    report = logs / "mcp.json"
    run([sys.executable, str(ROOT / "tools/check_mcp.py"), "--worker", str(worker),
         "--report", str(report)], ROOT, logs / "mcp.log", timeout=300)
    data = load(report)
    assess(data, revision(), digest(worker.read_bytes()))
    return data


def qualify(directory, previous, archive, wheel, logs, *, rehearsal=False):
    if not rehearsal:
        disconnected()
    manifest, assets = read_assets(directory)
    prior, prior_assets = read_assets(previous)
    if manifest["candidate"] != revision() or prior["candidate"] == manifest["candidate"]:
        raise ValueError("release_checkout_or_rollback_identity")
    logs.mkdir(parents=True)
    host, runtime, host_hash, wheel_hash = prepare_host(archive, wheel, logs)
    started = time.monotonic()
    with TemporaryDirectory(prefix="clean-", dir=logs) as temporary:
        clean = Path(temporary)
        workbench_content = files_in_zip(assets[INSTALL["workbench"]])
        prior_content = files_in_zip(prior_assets[INSTALL["workbench"]])
        # The installation retained by lifecycle is the worker that will be restored.
        prior_worker = clean / "engine/rollback" / NATIVE
        prior_checks = []

        def check_candidate(engine_dir):
            worker = engine_dir / NATIVE
            native = native_acceptance(engine_dir, manifest["candidate"])

            def exercise_workbench(active):
                report = host_acceptance(active, host, runtime, worker, logs)
                if not installed_matches(active, workbench_content):
                    raise ValueError("release_workbench_changed")
                return report

            def check_prior_workbench(active):
                phase = "before" if not prior_checks else "restored"
                checked = host_acceptance(active, host, runtime, prior_worker, logs / phase,
                                          candidate=prior["candidate"])
                if not installed_matches(active, prior_content):
                    raise ValueError("release_workbench_rollback")
                prior_checks.append({"phase": phase, "worker_sha256": checked["worker_sha256"],
                                     "workbench_sha256": prior["assets"][INSTALL["workbench"]],
                                     "status": checked["gate"]["status"]})

            wb = lifecycle(assets[INSTALL["workbench"]], clean / "workbench", exercise_workbench,
                           prior=prior_assets[INSTALL["workbench"]], check_prior=check_prior_workbench)
            return native, wb, compatibility(worker, logs)

        native, workbench, mcp = lifecycle(assets[INSTALL["engine"]], clean / "engine", check_candidate,
                                         prior=prior_assets[INSTALL["engine"]],
                                         check_prior=lambda active: native_acceptance(active, prior["candidate"]))
    if not rehearsal:
        disconnected()
    return {"schema_version": 2, "candidate": manifest["candidate"], "assets": manifest["assets"],
            "prior_checks": prior_checks,
            "previous_candidate": prior["candidate"], "previous_assets": prior["assets"],
            "host_sha256": host_hash, "host_hdf5_wheel_sha256": wheel_hash,
            "native": native, "workbench": workbench, "mcp": mcp, "migration": "passed",
            "minimum_reader": "passed", "uninstall": "passed", "rollback": "passed",
            "network": "unchecked" if rehearsal else "no_up_adapter_before_or_after",
            "seconds": round(time.monotonic() - started, 3),
            "status": "rehearsed" if rehearsal else "passed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rehearsal", action="store_true",
                        help="Exercise installation on a connected machine. Never qualifies Q1.")
    for arg in ("assets", "previous", "host-archive", "host-wheel", "logs", "report"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    try:
        args.report.unlink(missing_ok=True)
        value = qualify(args.assets.resolve(), args.previous.resolve(), args.host_archive.resolve(),
                        args.host_wheel.resolve(), args.logs.resolve(), rehearsal=args.rehearsal)
        scanner = Scanner(load(POLICY_PATH))
        scanner.scan(args.report.name, encoded(value))
        if scanner.findings:
            raise ValueError("release_offline_report_clearance")
        write(args.report, value)
    except Exception:
        args.logs.mkdir(parents=True, exist_ok=True)
        (args.logs / "release-offline-error.log").write_text(traceback.format_exc(), encoding="utf-8")
        print("WP-19 offline qualification failed. Diagnostics retained locally.")
        return 1
    print("WP-19 installation rehearsed. Offline qualification pending." if args.rehearsal
          else "WP-19 offline qualification passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
