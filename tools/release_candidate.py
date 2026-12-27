# SPDX-License-Identifier: MIT OR Apache-2.0
"""Build and exercise candidate-bound Windows release assets."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib
import traceback

from profile_support import ROOT, ProbeFailure, cmake_tools, revision, run

sys.path.insert(0, str(ROOT / "python"))
from fcst_tools.release import (ASSETS, INSTALL, NATIVE, asset_manifest, clear_assets, digest,
                                encoded, files_in_zip, install_archive, installed_matches,
                                read_assets, zip_files)
from fcst_tools.privacy import POLICY_PATH, Scanner


def load(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encoded(value))


def failure_code(error):
    if isinstance(error, ValueError) and re.fullmatch(r"release_[a-z_]+", str(error)):
        return str(error)
    if isinstance(error, ProbeFailure) and error.stage in {"configure", "build", "install"}:
        codes = sorted({code for line in error.diagnostics for code in
                        re.findall(r"\b(?:C|LNK|MSB)[0-9]{4}\b", line)})[:8]
        return "release_" + error.stage + (" " + " ".join(codes) if codes else "")
    return "release_unexpected_error"


def release_build(candidate, folder, *, sanitize=False):
    cmake, _ = cmake_tools()
    folder.mkdir()
    build = folder / "build"
    run([cmake, "--preset", "windows-release", "-B", str(build),
         "-DFCST_SOURCE_REVISION=" + candidate, "-DBUILD_TESTING=" + ("OFF" if sanitize else "ON"),
         "-DFCST_SANITIZERS=" + ("ON" if sanitize else "OFF")],
        ROOT, folder / "configure.log", timeout=120)
    run([cmake, "--build", str(build), "--config", "Release", "--target", "fcst-worker",
         "--parallel", "2"], ROOT, folder / "build.log", timeout=900)
    run([cmake, "--install", str(build), "--config", "Release", "--prefix", str(folder / "install")],
        ROOT, folder / "install.log", timeout=60)
    return folder / "install" / NATIVE


def call(worker, operation, *, raw=None, capsule=None):
    if capsule:
        response = capsule.run([worker.name, operation], raw or b"")
    else:
        env = {name: os.environ[name] for name in ("SystemRoot", "WINDIR", "SystemDrive", "TEMP", "TMP")
               if name in os.environ}
        env["PATH"] = str(worker.parent)
        response = subprocess.run([str(worker), operation], input=raw or b"", env=env,
                                  cwd=worker.parent, capture_output=True, timeout=60)
    if response.returncode or response.stderr:
        raise ValueError("release_worker_execution")
    return json.loads(response.stdout)


def assemble(destination, logs, *, worker=None):
    candidate = revision()
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=normal"], cwd=ROOT):
        raise ValueError("release_requires_clean_candidate")
    logs.mkdir(parents=True, exist_ok=True)
    print("Building the release worker.", flush=True)
    worker = worker or release_build(candidate, logs / "first")
    print("Rebuilding the worker in a separate directory.", flush=True)
    independent = release_build(candidate, logs / "second")
    info = call(worker, "--build-info")
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    if (info["source_revision"], info["version"], info["engine"]) != (candidate, version, "fcst_native"):
        raise ValueError("release_build_identity")
    if revision() != candidate or subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT):
        raise ValueError("release_candidate_changed")

    print("Assembling and inspecting the release archives.", flush=True)
    source = subprocess.check_output(["git", "archive", "--format=zip", candidate], cwd=ROOT)
    source_files = files_in_zip(source)
    native = {NATIVE: worker.read_bytes(), "LICENSE": source_files["LICENSE"],
              "share/fcst/dependencies.json": source_files["ci/dependencies.json"],
              "share/fcst/build-info.json": encoded(info)}
    native.update((name, raw) for name, raw in source_files.items() if name.startswith("LICENSES/"))
    workbench = {}
    for name, raw in source_files.items():
        if name.startswith(("freecad/FCST/", "python/fcst_host/", "python/fcst_app/",
                            "python/fcst_contracts/")) or name in {"LICENSE", "docs/release.md"} or name.startswith("LICENSES/"):
            workbench["FCST/" + name.removeprefix("freecad/FCST/").removeprefix("python/")] = raw
    assets = dict(zip(ASSETS, (zip_files(native), zip_files(workbench), zip_files(source_files))))
    manifest = asset_manifest(candidate, version, assets)
    clearance = clear_assets(manifest, assets, expected_worker=independent.read_bytes())
    destination.mkdir(parents=True)
    for name, raw in assets.items():
        (destination / name).write_bytes(raw)
    write(destination / "release-manifest.json", manifest)
    write(destination / "asset-clearance.json", clearance)
    return manifest


def offline_proof(capsule, directory):
    outside = directory.parent / "outside.txt"
    outside.write_bytes(b"release isolation control")
    canaries = [outside, Path(sys.executable), ROOT / "CMakeLists.txt"]
    (directory / "denied.txt").write_text("\n".join(map(str, canaries)) + "\n", encoding="utf-8")
    with socket.socket() as listener:
        listener.bind(("localhost", 0))
        listener.listen(4)
        listener.settimeout(3)
        for control in range(2):
            with socket.create_connection(listener.getsockname(), timeout=3):
                connection, _ = listener.accept()
                connection.close()
            if control == 0:
                proof = capsule.run(["fcst-worker.exe", "--offline-probe", "denied.txt",
                                     str(listener.getsockname()[1])])
    if proof.returncode or proof.stderr:
        raise ValueError("release_native_isolation")
    data = json.loads(proof.stdout)
    if (data.get("status") != "passed" or data.get("app_container") is not True
            or data.get("capabilities") != 0 or data.get("network_denied") is not True
            or data.get("outside_files_denied") != len(canaries)):
        raise ValueError("release_native_isolation")
    return data


def native_acceptance(directory, candidate):
    from native_capsule import Capsule

    worker = directory / NATIVE
    fixture = (ROOT / "tests/fixtures/thermal/material-network.json").read_bytes()
    try:
        with Capsule(directory) as capsule:
            proof = offline_proof(capsule, directory)
            info = call(worker, "--build-info", capsule=capsule)
            backends = call(worker, "--thermal-capabilities", capsule=capsule)
            modules = call(worker, "--runtime-dependencies", capsule=capsule)["modules"]
            steady = call(worker, "--thermal-steady", raw=fixture, capsule=capsule)
            transient = call(worker, "--thermal-transient", raw=encoded({
                "thermal_input": json.loads(fixture), "transient": {
                    "start": 0, "end": 1, "output_times": [0, 1], "maximum_step": 0.05,
                    "include_steps": False}}), capsule=capsule)
    finally:
        (directory / "denied.txt").unlink(missing_ok=True)
        if (directory / "io").is_dir():
            shutil.rmtree(directory / "io")
    if info.get("source_revision") != candidate or info.get("engine") != "fcst_native":
        raise ValueError("release_build_identity")
    validate_analytic(steady, transient)
    return {"build": info, "backends": backends, "loaded_modules": modules, "isolation": proof}


def validate_analytic(steady, transient):
    import math

    def close(observed, expected, tolerance):
        if not math.isfinite(observed) or abs(observed - expected) > tolerance:
            raise ValueError("release_native_oracle")

    if steady["status"] != "passed" or transient["status"] != "passed":
        raise ValueError("release_native_oracle")
    # The fixture has two 2 W/K links in series, a 300 K anchor and a 5 W load.
    for row, expected in zip(steady["nodes"], (305, 302.5, 300), strict=True):
        close(row["temperature_K"], expected, 1e-8)
    close(steady["energy_defect_W"], 0, 1e-8)
    # The algebraic middle node is the mean of the endpoints, equivalent to
    # one 1 W/K link. The first node has 6 J/K total heat capacity.
    for row, seconds in zip(transient["samples"], (0, 1), strict=True):
        temperature = 305 - 5 * math.exp(-seconds / 6)
        for value, expected in zip(row["temperature_K"], (temperature, (temperature + 300) / 2, 300), strict=True):
            close(value, expected, 0.015)
        close(row["run_energy"]["defect_J"], 0, 1e-7)


def lifecycle(raw, location, exercise, *, prior=None, check_prior=None):
    """Keep the old/runtime data outside the new install until checks finish."""
    active = location / "active"
    rollback = location / "rollback"
    if prior is not None:
        install_archive(prior, active)
        check_prior(active)
        active.rename(rollback)
    try:
        install_archive(raw, active)
        details = exercise(active)
    finally:
        if active.exists():
            shutil.rmtree(active)
        if rollback.exists():
            rollback.rename(active)
    if prior is not None:
        if not installed_matches(active, files_in_zip(prior)):
            raise ValueError("release_rollback_bytes")
        check_prior(active)
        shutil.rmtree(active)
    if active.exists() or rollback.exists():
        raise ValueError("release_uninstall")
    return details


def smoke(directory, logs):
    manifest, assets = read_assets(directory)
    if manifest["candidate"] != revision():
        raise ValueError("release_checkout_identity")
    logs.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="portable-", dir=logs) as temporary:
        root = Path(temporary)
        native = lifecycle(assets[INSTALL["engine"]], root / "engine",
                           lambda active: native_acceptance(active, manifest["candidate"]))
        lifecycle(assets[INSTALL["workbench"]], root / "workbench",
                  lambda active: (active / "FCST/InitGui.py").read_bytes())
    return {"schema_version": 1, "candidate": manifest["candidate"], "assets": manifest["assets"],
            "scope": "isolated native and portable workbench installation smoke",
            "native": native, "status": "passed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("--worker", type=Path)
    test = sub.add_parser("smoke")
    test.add_argument("--report", type=Path, required=True)
    for command in (build, test):
        command.add_argument("--assets", type=Path, required=True)
        command.add_argument("--logs", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "build":
            assemble(args.assets.resolve(), args.logs.resolve(), worker=args.worker and args.worker.resolve())
        else:
            report = smoke(args.assets.resolve(), args.logs.resolve())
            scanner = Scanner(load(POLICY_PATH))
            scanner.scan(args.report.name, encoded(report))
            if scanner.findings:
                raise ValueError("release_report_clearance")
            write(args.report, report)
    except Exception as error:
        args.logs.mkdir(parents=True, exist_ok=True)
        (args.logs / "release-error.log").write_text(traceback.format_exc(), encoding="utf-8")
        print("WP-19 release candidate check failed (" + failure_code(error) + "). Diagnostics retained locally.")
        return 1
    print("WP-19 release candidate check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
